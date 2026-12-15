"""Exercise the desktop's actual Qt trace with deterministic sensor history."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

runtime = Path.home()/'.local/share/inir/runtime/current'
face = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]/'families/iris/widgets/IrisVitalsFace.qml'
source = face.read_text()
curve = source[source.index('    function curve('):source.index('    function short(')]
trace = source[source.index('    component Trace:'):source.index('    component Reading:')]
app = '''pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes
Window {
    id: root
    x: 300; y: 200; width: 240; height: 80; visible: true
    property bool motionActive: false
    property bool widgetEditMode: false
    property bool overviewOpen: false
    property bool inOverview: false
    property var cpuUsageHistory: [0.1,0.2]
    property color hairline: "grey"
    property int changes: 0
    property var counter: ({ n: 0 })
    function tint(key) { return "blue" }
    function dp(value) { return value }
''' + curve.replace('root.widget.motionActive','root.motionActive').replace('NiriService.', 'root.').replace('GlobalStates.', 'root.').replace('ResourceUsage.', 'root.').replace('const values = key', 'root.counter.n++; const values = key') + trace.replace('ColorUtils.applyAlpha','Qt.alpha') + '''
    Trace {
        id: chart
        key: "cpu"
        anchors.fill: parent
        onSamplesChanged: root.changes++
    }
    function check(ok, msg) {
        if (!ok) { console.error(msg); Qt.exit(1); throw Error(msg) }
    }
    Timer {
        property int step: 0
        interval: 35; running: true; repeat: true
        onTriggered: {
            switch(step++) {
            case 0:
                root.check(chart.samples.length === 2, "cold start")
                root.changes = root.counter.n = 0
                root.cpuUsageHistory = [0.2,0.3]
                break
            case 1:
                root.check(chart.samples[1] === 0.2 && !root.changes && !root.counter.n, "covered work")
                root.motionActive = true
                break
            case 2:
                root.check(chart.samples[1] === 0.3, "uncover")
                root.cpuUsageHistory = [-0.1,1.1]
                break
            case 3:
                root.check(chart.samples[0] === 0 && chart.samples[1] === 1, "visible update")
                root.motionActive = false
                break
            case 4:
                root.changes = root.counter.n = 0
                root.cpuUsageHistory = Array.from({ length: 56 }, (_, i) => i/100)
                break
            case 5:
                root.check(chart.samples[1] === 1 && !root.changes && !root.counter.n, "cover again")
                root.overviewOpen = true
                break
            case 6:
                root.check(chart.samples.length === 40 && chart.samples[0] === 0.16 && chart.samples[39] === 0.55, "overview")
                root.overviewOpen = false
                root.widgetEditMode = true
                root.cpuUsageHistory = [0.4,0.5]
                break
            case 7:
                root.check(chart.samples[1] === 0.5, "editor")
                root.widgetEditMode = false
                root.inOverview = true
                root.cpuUsageHistory = []
                break
            case 8:
                root.check(chart.samples.length === 0, "Niri overview")
                console.log("PASS covered startup, repeated cover, latest history, editor and overview")
                Qt.quit()
            }
        }
    }
}'''
with tempfile.TemporaryDirectory() as folder:
    qml = Path(folder)/'main.qml'
    qml.write_text(app)
    env = dict(HOME=folder, PATH='/usr/bin', LANG='C.UTF-8', XDG_RUNTIME_DIR=folder, QT_QPA_PLATFORM='offscreen',
               QT_QUICK_BACKEND='software', QML_DISABLE_DISK_CACHE='1', QML_IMPORT_PATH=str(runtime/'qml'),
               QT_PLUGIN_PATH=str(runtime/'plugins'), LD_LIBRARY_PATH=str(runtime/'lib'))
    result = subprocess.run(['/usr/bin/qml6', qml], env=env, timeout=6, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(result.stdout, end='')
    if result.returncode or 'qml: PASS' not in result.stdout or re.search(r'Error|binding loop|Unable to assign|not a function', result.stdout, re.I):
        sys.exit(1)
