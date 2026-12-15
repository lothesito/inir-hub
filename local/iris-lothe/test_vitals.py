"""Run the CPU dial from the installed family with controlled readings and no desktop."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
family = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parents[1]/'families/iris'
runtime = Path.home()/'.local/share/inir/runtime/current'
source = (family/'components/IrisBubbleFace.qml').read_text()
shape = source[source.index('    component GaugeMark:'):source.index('    readonly property color plateColor:')]
start = source.index('                    GaugeMark {', source.index('id: vitalsBody'))
dial = source[start:source.index('                    FaceText {', start)]
app = '''pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes
Window {
    id: root
    width: 32
    height: 32
    visible: true
    property real d: 1
    property bool compactCell: false
    property color ink: "white"
    property bool motion: true
    property int feedbackEasing: Easing.OutCubic
    function duration(ms) { return motion ? ms : 0 }
    function trackOf(tint) { return tint }
    function arcInk(tint, length, stroke) { return tint }
''' + shape.replace('IrisStyle.', 'root.') + '''
    Item {
        id: vitalsFace
        property color state: "skyblue"
        property real load: 0.10
''' + dial.replace('IrisStyle.', 'root.') + '''
    }
    readonly property var gauge: vitalsFace.children[0]
    property int writes: 0
    Connections {
        target: root.gauge
        function onProgressChanged() { root.writes++ }
    }
    function check(ok, label) {
        if (!ok) { console.error(label, gauge.progress, vitalsFace.load, writes); Qt.exit(1); throw Error(label) }
    }
    Timer {
        property int step: 0
        interval: 330
        running: true
        repeat: true
        onTriggered: {
            root.check(root.gauge.progress === vitalsFace.load, "inexact final reading")
            switch (step++) {
            case 0:
                root.writes = 0
                vitalsFace.load += 0.75 / root.gauge.arcPixels
                root.check(root.gauge.progress === vitalsFace.load, "subpixel change started a sweep")
                break
            case 1:
                root.check(root.writes === 1, "animated tiny change")
                root.writes = 0
                vitalsFace.load = 0.88
                root.check(root.gauge.progress !== vitalsFace.load, "missing sweep")
                break
            case 2:
                root.check(root.writes > 1, "lost motion on larger change")
                vitalsFace.load = 0.23
                retarget.start()
                break
            case 3:
                root.check(vitalsFace.load === 0.49, "retarget")
                vitalsFace.load -= 0.85 / root.gauge.arcPixels
                root.check(root.gauge.progress === vitalsFace.load, "falling subpixel reading")
                vitalsFace.visible = false
                vitalsFace.load = 0.75
                root.check(root.gauge.progress === 0.75, "hidden dial")
                vitalsFace.visible = true
                root.motion = false
                vitalsFace.load = 0
                root.check(root.gauge.progress === 0, "disabled animations")
                console.log("PASS CPU dial, tiny change, large motion, retarget, hidden and reduced motion")
                Qt.quit()
            }
        }
    }
    Timer { id: retarget; interval: 60; onTriggered: vitalsFace.load = 0.49 }
}
'''
with tempfile.TemporaryDirectory() as folder:
    qml = Path(folder)/'main.qml'
    qml.write_text(app)
    env = dict(HOME=folder, PATH='/usr/bin', LANG='C.UTF-8', XDG_RUNTIME_DIR=folder, QT_QPA_PLATFORM='offscreen',
               QT_QUICK_BACKEND='software', QML_DISABLE_DISK_CACHE='1', QML_IMPORT_PATH=str(runtime/'qml'),
               QT_PLUGIN_PATH=str(runtime/'plugins'), LD_LIBRARY_PATH=str(runtime/'lib'))
    result = subprocess.run(['/usr/bin/qml6', qml], env=env, timeout=6, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(result.stdout, end='')
    if result.returncode or 'qml: PASS' not in result.stdout or re.search(r'Error|binding loop|Unable to assign', result.stdout, re.I):
        sys.exit(1)
