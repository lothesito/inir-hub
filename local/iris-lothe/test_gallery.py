"""Exercise the actual theme grid with the installed Qt, without starting a desktop."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
edit = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parents[1] / 'families/iris/edit'
qt = Path.home() / '.local/share/inir/runtime/current'
bar = (edit / 'IrisEditBar.qml').read_text()
card = (edit / 'IrisThemeCard.qml').read_text()
width = re.search(r'id: sheetContent\s+(?://[^\n]*\n\s*)*width: (.*)', bar)[1]
grid = re.search(r'            GridLayout \{\n                id: cells\n.*?\n            \}', bar, re.S)[0]
stage = edit / 'IrisThemeStage.qml'
if stage.is_file():
    assert 'previewSize: card.previewSize' in card
    assert 'Math.max(150 * root.d, cardWidth * 0.8)' in grid
    size = re.search(r'decodeSize: (.*)', stage.read_text())[1].replace('root.previewSize', 'card.previewSize')
else:
    size = re.search(r'decodeSize: (.*)', card)[1]
filter_reset = 'onFilterChanged: sheetFlick.contentY = 0' if 'onFilterChanged: sheetFlick.contentY = 0' in bar else ''
island = (edit.parent / 'bar/IrisIsland.qml').read_text()
clock = re.search(r'property real now: Date.now\(\)\s+(Timer \{.*?\n    \})', island, re.S)[1]
qml = """
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
Window {
    id: root
    visible: true
    property real d: 1
    property int flips: 0
    property bool switching: false
    property var screenData: null
    width: 800; height: 1200
    property int step: 0
    property real now: 0
    property bool suppressed: false
    property bool micLive: false
    property string compactMode: "mic"
    property var tasks: []
    @CLOCK@
    Item {
        width: Math.min(root.width, 720 * root.d)
        height: Math.min(root.height * 0.70, sheetContent.implicitHeight + Math.round(32 * root.d))
        Flickable {
            id: sheetFlick
            anchors.fill: parent
            anchors.margins: Math.round(16 * root.d)
            contentHeight: sheetContent.implicitHeight
            clip: true
            ColumnLayout {
                id: sheetContent
                width: @WIDTH@
                onWidthChanged: if (root.switching && ++root.flips > 12) {
                    root.switching = false
                    console.log("UNSTABLE", width)
                    Qt.exit(33)
                }
                ColumnLayout {
                    id: themes
                    Layout.fillWidth: true
                    property string filter: "all"
                    @FILTER@
                    readonly property var list: Array.from({length: filter === "anime" ? 6 : 28}, (_, i) => ({id: i, name: "test"}))
                    spacing: Math.round(12 * root.d)
                    Item { implicitHeight: 16; Layout.fillWidth: true }
                    Item { implicitHeight: 34; Layout.fillWidth: true }
@GRID@
                }
            }
        }
    }
    function check() {
        if (step === 0) {
            if (activityClock.running) { Qt.exit(21); return }
            micLive = true
            if (!activityClock.running) { Qt.exit(22); return }
            tasks = [{progress: -1}]
            micLive = false
            if (!activityClock.running) { Qt.exit(23); return }
            suppressed = true
            if (activityClock.running) { Qt.exit(24); return }
            now = 0
            suppressed = false
            if (!activityClock.running || now <= 0) { Qt.exit(25); return }
            tasks = []
        }
        const slots = cells.children
        let loaded = 0, visible = 0, blank = 0
        let sizes = new Set()
        for (let i = 0; i < slots.length; ++i) {
            const s = slots[i]
            if (s instanceof Repeater) continue
            const c = s instanceof Loader ? s.item : s
            const y = cells.y + s.y - sheetFlick.contentY
            if (y < sheetFlick.height && y + s.height > 0) {
                visible++
                if (!c || c.width <= 0 || c.height <= 0 || c.theme.id !== i) blank++
            }
            if (c) {
                loaded++
                sizes.add(c.decodeSize.width + "x" + c.decodeSize.height)
            }
        }
        console.log("stage", step, "loaded", loaded, "visible", visible, "blank", blank, "sizes", sizes.size)
        if (!visible || blank || (step > 0 && sizes.size > 1) ||
            (step === 1 && (loaded !== 6 || flips > 1)) ||
            (step === 3 && (loaded >= 28 || sheetFlick.contentY <= 0)) ||
            (step === 4 && (loaded !== 6 || sheetFlick.contentY !== 0))) {
            Qt.exit(12); return
        }
        switch (++step) {
        case 1: switching = true; themes.filter = "anime"; break
        case 2: switching = false; themes.filter = "all"; break
        case 3: sheetFlick.contentY = sheetFlick.contentHeight - sheetFlick.height; break
        case 4: themes.filter = "anime"; break
        case 5: root.width = 420; root.d = 1.25; themes.filter = "all"; break
        case 6: root.width = 610; root.d = 1; break
        default: console.log("PASS"); Qt.quit()
        }
    }
    Timer { interval: 55; repeat: true; running: true; onTriggered: root.check() }
}
""".replace('@WIDTH@', width).replace('@FILTER@', filter_reset).replace('@GRID@', grid).replace(
    '@CLOCK@', clock.replace('Timer {', 'Timer { id: activityClock'))
stub = """
import QtQuick
Item {
    id: card
    required property var theme
    property var screen
    property size previewSize
    readonly property size decodeSize: @SIZE@
    implicitHeight: Math.round(Math.max(132, width * 0.66))
    signal shareRequested()
}
""".replace('@SIZE@', size)
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp/'IrisThemeCard.qml').write_text(stub)
    (tmp/'main.qml').write_text(qml)
    env = dict(HOME=str(tmp), PATH='/usr/bin', LANG='C.UTF-8', XDG_RUNTIME_DIR=str(tmp),
               QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software', QML_DISABLE_DISK_CACHE='1',
               QML_IMPORT_PATH=str(qt/'qml'), QT_PLUGIN_PATH=str(qt/'plugins'), LD_LIBRARY_PATH=str(qt/'lib'))
    res = subprocess.run(['/usr/bin/qml6', tmp/'main.qml'], env=env, timeout=5,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(res.stdout, end='')
    if res.returncode or 'qml: PASS' not in res.stdout or 'Error' in res.stdout or 'loop' in res.stdout.lower():
        sys.exit(res.returncode or 1)
