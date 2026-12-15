"""Check the update mark's timing with Qt Quick offscreen and a controlled layer handoff."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

family = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]/'families/iris'
runtime = Path.home()/'.local/share/inir/runtime/current'
source = (family/'components/IrisBubbleFace.qml').read_text()
a = source.index('                        Item {\n                            id: markHost')
b = source.index('\n                        }', a)+len('\n                        }')
mark = source[a:b].replace('IrisMark {','Item {\n                                property real implicitSize; property color color')
app = '''pragma ComponentBehavior: Bound
import QtQuick
Window {
    id: root
    visible: true
    width: 48; height: 48
    property real absorb: 0
    property real d: 1
    property color highlight: "orange"
    property int writes: 0
    property double started: 0
    Item {
        id: shellUpdateFace
        anchors.fill: parent
        property bool moving: true
        @MARK@
    }
    function check(ok, msg) {
        if (!ok) { console.error("Error",msg); Qt.exit(1); throw Error(msg) }
    }
    Connections {
        target: updateMark
        function onRotationChanged() { ++root.writes }
    }
    function atClock() {
        const t = Date.now()
        const deg = 360 * (t % 9000) / 9000
        const delta = Math.abs(updateMark.rotation - deg)
        check(Math.min(delta,360-delta) < 0.4, "orbit phase")
        check(Math.abs(updateMark.anchors.verticalCenterOffset - Math.cos(2*Math.PI*(t%3800)/3800)) < 0.02, "vertical phase")
    }
    function reset() {
        check(updateMark.rotation === 0 && updateMark.anchors.verticalCenterOffset === 0, "resting position")
    }
    Timer {
        property int step: 0
        running: true; repeat: true; interval: 350
        onTriggered: {
            switch (++step) {
            case 1:
                root.reset()
                markHost.drawing=true
                root.atClock()
                root.writes=0
                root.started=Date.now()
                break
            case 3:
                const hz=1000*root.writes/(Date.now()-root.started)
                console.log("cadence",hz)
                root.check(hz>8 && hz<=35, "unexpected update cadence")
                markHost.drawing=false
                root.reset()
                root.writes=0
                break
            case 4:
                root.check(root.writes===0, "hidden layer still moving")
                markHost.drawing=true
                root.atClock()
                shellUpdateFace.moving=false
                root.reset()
                root.writes=0
                break
            case 5:
                root.check(root.writes===0, "suppressed animation still moving")
                shellUpdateFace.moving=true
                root.atClock()
                console.log("PASS update mark cadence, clock, handoff, suppression and resume")
                Qt.quit()
            }
        }
    }
}
'''.replace('@MARK@',mark)
with tempfile.TemporaryDirectory() as folder:
    qml = Path(folder)/'main.qml'
    qml.write_text(app)
    env = dict(HOME=folder, PATH='/usr/bin', LANG='C.UTF-8', XDG_RUNTIME_DIR=folder,
               QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software', QML_DISABLE_DISK_CACHE='1',
               QML_IMPORT_PATH=str(runtime/'qml'), QT_PLUGIN_PATH=str(runtime/'plugins'),
               LD_LIBRARY_PATH=str(runtime/'lib'))
    p = subprocess.run(['/usr/bin/qml6',qml],env=env,timeout=7,text=True,
                       stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    print(p.stdout,end='')
    if p.returncode or 'qml: PASS update mark' not in p.stdout or re.search(r'Error|binding loop|Unable to assign',p.stdout,re.I):
        sys.exit(1)
