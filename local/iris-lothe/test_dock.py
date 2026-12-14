"""Check iRiS dock indicators with the installed Qt runtime and no user session."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap

here = Path(__file__).resolve().parent
family = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parents[1]/'families/iris'
runtime = Path.home()/'.local/share/inir/runtime/current'
source = (family/'dock/IrisDock.qml').read_text()
# Keep the original grid, Repeater, focus lookup and Behaviors. Supply only the surrounding slot.
grid = re.search(r'^( +)Grid \{\n +id: indicators\n.*?^\1\}$', source, re.M | re.S)
assert grid, 'Dock indicators moved'
grid = textwrap.dedent(grid[0]).replace('Repeater {', 'Repeater { id: marks')
grid = re.sub(r'\b(NiriService|CompositorService|MinimizedWindows|IrisStyle)\.', 'kit.', grid)
app = '''pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
ShellRoot {
    id: kit
    property bool isNiri: true
    property var activeWindow: ({id: 1})
    property bool minimized: false
    property bool urgent: false
    function countMinimizedForApp(id) { return minimized ? 2 : 0 }
    property bool plateSelection: false
    property color text: "white"
    property color textSecondary: "silver"
    property color textTertiary: "grey"
    property color secondaryAccent: "red"
    property int morphDuration: 120
    property var morphCurve: [0.3, 0, 0.7, 1, 1, 1]
    property int feedbackEasing: Easing.Linear
    function duration(ms) { return ms }
    component IrisPulse: Rectangle {
        property bool pulsing
        property int halfPeriod
        property color borderColor
        property real borderWidth
    }
    Item {
        id: root
        property bool vertical: false
        property bool atTop: false
        property bool atRight: false
        property bool atLeft: vertical
        property bool atBottom: !vertical
        property real d: 1
        function appUrgent(app) { return kit.urgent }
        Item { id: dock; opacity: 0 }
        Item { id: appButton; property point iconCentreInSlot: Qt.point(24, 24) }
        Item { id: appSlot; property bool running: true; property bool focused: kit.activeWindow !== null }
        Item {
            id: entry
            property var modelData: ({appId: "test"})
            property var app: ({toplevels: [{niriWindowId: 1}, {niriWindowId: 2}]})
        }
        GRID
    }
    function check(ok, reason) {
        if (!ok) { console.error("FAIL", reason); Qt.quit() }
    }
    Timer {
        property int phase: 0
        interval: 200
        running: true
        repeat: true
        onTriggered: {
            const a = marks.itemAt(0), b = marks.itemAt(1)
            switch (phase++) {
            case 0:
                kit.activeWindow = {id: 2}
                kit.check(a.along === 4 && b.along === 12 && b.color === kit.text, "hidden focus")
                kit.urgent = true
                kit.check(!b.pulsing && b.color === kit.secondaryAccent, "hidden alert")
                dock.opacity = 1
                kit.check(b.pulsing && b.along === 12, "reveal current alert")
                kit.urgent = false
                break
            case 1:
                kit.activeWindow = {id: 1}
                kit.check(a.along === 4 && b.along === 12 && b.color === kit.text, "animate visible focus")
                break
            case 2:
                kit.check(a.width === 12 && b.width === 4 && a.color === kit.text, "visible target")
                dock.opacity = 0
                root.vertical = true
                kit.activeWindow = null
                kit.check(a.height === 4 && a.color === kit.textTertiary, "hidden loss of focus")
                kit.minimized = true
                kit.check(a.color.a === 0 && a.borderWidth > 0, "hidden minimization")
                kit.minimized = false
                kit.activeWindow = {id: 2}
                dock.opacity = 1
                kit.check(b.height === 12 && b.width === 4 && b.color === kit.text, "vertical reveal")
                break
            case 3:
                console.log("PASS hidden focus, alerts, visible motion, minimize and vertical reveal")
                Qt.quit()
            }
        }
    }
}
'''.replace('GRID', grid)
with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory(dir=os.getenv('XDG_RUNTIME_DIR', '/tmp')) as run:
    temp = Path(folder)
    (temp/'shell.qml').write_text(app)
    env = dict(HOME=folder, PATH='/usr/bin', LANG='C.UTF-8', XDG_RUNTIME_DIR=run,
               QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software', QML_DISABLE_DISK_CACHE='1',
               QS_DISABLE_CRASH_HANDLER='1', INIR_DISABLE_HOT_RELOAD='1', QML_IMPORT_PATH=str(runtime/'qml'),
               QT_PLUGIN_PATH=str(runtime/'plugins'), LD_LIBRARY_PATH=str(runtime/'lib'))
    result = subprocess.run([runtime/'bin/qs', '--no-color', '-p', temp/'shell.qml'], env=env, timeout=6,
                            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(result.stdout, end='')
    if result.returncode or 'qml: PASS' not in result.stdout or re.search(r'Error|binding loop|Unable to assign', result.stdout, re.I):
        sys.exit(1)
