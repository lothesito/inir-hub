"""Run the panel's picker, brightness timer and transport code with local stand-ins."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
family = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parents[1]/'families/iris'
runtime = Path.home()/'.local/share/inir/runtime/current'
panel = (family/'control/IrisQuickPanel.qml').read_text()
grid = (family/'control/IrisControlGrid.qml').read_text()
timer = panel[panel.index('    Timer {'):panel.index('    readonly property real d:')]
start = panel.index('                Item {\n                    id: pickerStack')
stack = panel[start:panel.index('\n            }', start)]
transport = grid[grid.index('    component Transport:'):grid.rindex('\n}')]
player = next(line for line in grid.splitlines() if 'PlayerBase { id: media;' in line)
app = '''pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
Item {
    id: root
    width: 360; height: 220
    property string picker: ""
    property real d: 1
    property real listRadius: 8
    property bool editing: false
    property var targetScreen: ({name:"test"})
    @TIMER@
    @STACK@
    @TRANSPORT@
    Item {
        id: nowPlaying
        @PLAYER@
        Transport { id: first; player: media; live: true }
        Transport { id: second; player: media; live: true; visible: false }
        Transport { id: third; player: media; live: true; visible: false }
    }
    function check(ok, label) { if (!ok) throw Error(label) }
    function buttons(t) { return t.children.filter(c => c.quiet === true) }
    function test() {
        console.log("initial lists", Probe.lists, "buttons", Probe.buttons, "position timer", media.positionUpdatesActive)
        check(Probe.lists === 0, "built a picker before first use")
        check(!media.positionUpdatesActive, "unused playback position")
        check(Probe.buttons === 3 && buttons(first).length === 3, "hidden controls")
        const row = buttons(first)
        check(row[1].children[0].text === "play_arrow", "play icon")
        for (const b of row) b.clicked()
        check(media.actions === "previous,toggle,next,", "actions")
        check(row[1] === buttons(first)[1] && row[1].children[0].text === "pause"
            && Probe.buttons === 3, "recreated buttons on play")
        row[1].clicked()
        check(row[1].children[0].text === "play_arrow" && Probe.buttons === 3, "pause")
        first.visible = false
        second.visible = true
        check(buttons(second).length === 3 && buttons(first).length === 0, "new layout")
        root.editing = true
        check(!buttons(second)[0].enabled, "editing")
        root.editing = false
        const kinds = ["network", "display", "bluetooth", "system", "devices"]
        for (let i=0; i<kinds.length; ++i) {
            root.picker = kinds[i]
            check(Probe.lists === i+1, "extra picker "+root.picker)
            const shown = pickerStack.children.filter(c=>c.visible)
            check(shown.length === 1 && shown[0].item.kindName === root.picker, "wrong picker")
            check(pickerStack.implicitHeight === 60+i && shown[0].item.width === pickerStack.width, "picker geometry")
            if (i===0) shown[0].item.draft = "kept"
            if (i===1) check(shown[0].item.targetScreen === root.targetScreen, "screen binding")
        }
        root.picker = ""
        check(!pickerStack.children.some(c=>c.visible), "picker still showing")
        root.picker = "network"
        root.listRadius = 15
        const network = pickerStack.children.find(c=>c.visible).item
        check(Probe.lists === 5 && network.draft === "kept" && network.rowRadius === 15, "picker state")
        check(Probe.scans===2, "expected one scan per reveal, got "+Probe.scans)
        check(!probeTimer.running, "no brightness control")
        root.picker = "display"
        check(probeTimer.running, "display picker")
        root.enabled = false
        check(!probeTimer.running, "collapsed island")
        root.enabled = true
        root.picker = ""
        IrisControlOptions.gridModules = ["levels"]
        check(!probeTimer.running, "audio levels only")
        IrisControlOptions.levelIds = ["brightness"]
        check(probeTimer.running, "grouped level")
        root.visible = false
        check(!probeTimer.running, "hidden panel")
        root.visible = true
        IrisControlOptions.gridModules = ["brightness"]
        check(probeTimer.running, "direct level")
        console.log("PASS pickers / state / geometry / transport / brightness")
    }
    Component.onCompleted: Qt.callLater(function() {
        try { root.test() } catch (e) { console.error(e, e.stack) }
        Qt.quit()
    })
}
'''
app = (app.replace('@TIMER@', timer.replace('Timer {', 'Timer { id: probeTimer;', 1))
       .replace('@STACK@', stack).replace('@TRANSPORT@', transport).replace('@PLAYER@', player))
singletons = {
    'Probe': 'property int lists: 0; property int buttons: 0; property int scans: 0',
    'Brightness': 'function getMonitorForScreen(s) {return null}',
    'MprisController': 'property var activePlayer: ({})',
    'IrisControlOptions': 'property var gridModules: []; property var levelIds: []',
    'IrisStyle': 'property color text: "red"; property color textTertiary: "gray"; function capsule(h) {return h/2}',
}
with tempfile.TemporaryDirectory() as folder:
    tmp = Path(folder)
    for name, body in singletons.items():
        (tmp/f'{name}.qml').write_text('pragma Singleton\nimport QtQuick\nQtObject {\n'+body+'\n}\n')
    (tmp/'qmldir').write_text(''.join(f'singleton {name} 1.0 {name}.qml\n' for name in singletons))
    for i, name in enumerate(['Network', 'Display', 'Bluetooth', 'System', 'Device']):
        kind = 'devices' if name == 'Device' else name.lower()
        (tmp/f'Iris{name}List.qml').write_text('''import QtQuick
import QtQuick.Layouts
ColumnLayout {
    property real rowRadius; property var targetScreen; property string draft
    property string kindName: "%s"
    function scan() { if (visible && kindName==="network") Probe.scans++ }
    Component.onCompleted: { Probe.lists++; scan() }
    onVisibleChanged: scan()
    Item { Layout.fillWidth: true; implicitHeight: %d }
}''' % (kind, 60+i))
    (tmp/'PlayerBase.qml').write_text('''import QtQuick
QtObject {
    property var player; property bool positionUpdatesActive: true
    property bool effectiveIsPlaying: false; property string actions: ""
    function previous() { actions+="previous," }
    function next() { actions+="next," }
    function togglePlaying() { actions+="toggle,"; effectiveIsPlaying=!effectiveIsPlaying }
}''')
    (tmp/'IrisButton.qml').write_text('''import QtQuick
Item {
    property bool quiet; property real buttonRadius
    signal clicked()
    Component.onCompleted: Probe.buttons++
}''')
    (tmp/'MaterialSymbol.qml').write_text('''import QtQuick
Item { property string text; property int fill; property real iconSize; property color color }''')
    env = dict(HOME=folder, PATH='/usr/bin', LANG='C.UTF-8', XDG_RUNTIME_DIR=folder, QT_QPA_PLATFORM='offscreen',
               QT_QUICK_BACKEND='software', QML_DISABLE_DISK_CACHE='1', QML_IMPORT_PATH=str(runtime/'qml'),
               QT_PLUGIN_PATH=str(runtime/'plugins'), LD_LIBRARY_PATH=str(runtime/'lib'))
    # IPC may request a picker before the panel itself exists.
    initial = app.replace('property string picker: ""', 'property string picker: "network"')
    initial = initial[:initial.index('        console.log("initial lists"')] + '''
        check(Probe.lists===1 && Probe.scans===1 && pickerStack.implicitHeight===60, "initial picker")
        console.log("PASS initial picker")
    }
''' + initial[initial.index('    Component.onCompleted: Qt.callLater'):]
    for source in (app, initial):
        (tmp/'main.qml').write_text(source)
        result = subprocess.run(['/usr/bin/qml6', tmp/'main.qml'], env=env, text=True, timeout=6,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        print(result.stdout, end='')
        if result.returncode or 'qml: PASS' not in result.stdout or re.search(r'Error|binding loop|Unable to assign', result.stdout, re.I):
            sys.exit(1)
