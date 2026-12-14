"""Test idle, resume and Cava updates on the two actual QML faces with an isolated Qt window."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
family = Path(sys.argv[1]) if len(sys.argv)>1 else here.parents[1]/'families/iris'
runtime = Path.home()/'.local/share/inir/runtime/current'
source = (family/'components/IrisMorphSurface.qml').read_text()
gate = re.search(r'active: ([^\n]+)\n\s+sourceComponent: IrisGlassPane',source)[1]
style = """pragma Singleton
import QtQuick
QtObject {
    readonly property color danger: "red"
    readonly property color text: "white"
    readonly property int density: 1
    readonly property int visualizerBars: 5
    readonly property string visualizerStyle: "capsules"
    property bool motionEnabled: true
    readonly property int feedbackEasing: Easing.Linear
    function duration(n) {return motionEnabled ? n : 0}
    function capsule(w) {return w/2}
}
"""
live = """import QtQuick
Loader {
    property bool live: false
    property Component content
    sourceComponent: content
    onLoaded: item.drawing = true
}
"""
cava = """import QtQuick
Item {
    objectName: "cava"
    property bool active: false
    property var points: []
    property real normalizationCeiling: 100
}
"""
app = """import QtQuick
Window {
    id: root
    width: 400; height: 100; visible: true
    property string material: "wallpaper"
    property int step: 0
    property int changes: 0
    property int displayChanges: 0
    property int pulses: 0
    property real since: 0
    Item { id: chassis; visible: false }
    Loader { id: glass; active: @GATE@; sourceComponent: Item {} }
    Item {
        id: host; visible: false
        IrisVisualizer {id: viz; running: true; width: implicitWidth; height: implicitHeight}
        IrisPulse {id: pulse; width: 8; height: 8; pulsing: false; @SAMPLE@}
    }
    function test(ok, name) {
        if (!ok) { console.error("FAIL", step, name); Qt.exit(1); throw new Error(name) }
    }
    function checkBands(bars, points, ceiling, expected) {
        viz.bars = bars
        const audio = root.samples()
        audio.normalizationCeiling = ceiling
        audio.points = points
        const face = root.signal()
        face.refresh()
        root.test(JSON.stringify(face.levels) === JSON.stringify(expected), "bin boundaries")
        const prior = face.levels
        audio.points = points.slice()
        face.refresh()
        root.test(face.levels === prior, "same levels keep the same target")
    }
    function checkSettled() {
        const values = root.signal().displayed
        root.test(JSON.stringify(values) === JSON.stringify(root.signal().levels), "reaches target")
        root.test(root.displayChanges > 0 && root.displayChanges < 10, "bounded redraws")
        root.since = Date.now()
    }
    function layer(face) { return face.children[0].item }
    function signal() { return layer(viz).item }
    function samples() { return signal().children.find(v => v.objectName === "cava") }
    Timer {
        interval: 30; repeat: true; running: true
        onTriggered: {
            switch(root.step++) {
            case 0:
                root.test(!glass.item && !root.layer(viz) && !root.layer(pulse), "hidden")
                root.test(viz.implicitWidth > 0, "layout")
                chassis.visible = true; host.visible = true
                break
            case 1:
                root.test(glass.item && root.layer(pulse).color.toString() === "#ff0000", "static dot and glass")
                root.test(root.samples().active, "subscribe")
                root.signal().levelsChanged.connect(() => { root.changes++ })
                root.samples().points = [10,20,30,40,50,60,70,80,90,100]
                root.samples().normalizationCeiling = 200
                pulse.pulsing = true
                break
            case 2:
                root.test(root.layer(pulse).item.drawing, "pulse")
                root.layer(pulse).item.opacityChanged.connect(() => { root.pulses++ })
                root.test(root.changes === 1 && JSON.stringify(root.signal().levels) === "[0.1,0.2,0.3,0.4,0.5]", "single update")
                root.samples().points = [10,20,30,40,50,60,70,80,90,100]
                break
            case 3:
                root.test(root.changes === 1, "unchanged bins")
                root.material = "compositor"; viz.style = "ring"; viz.bars = 2
                break
            case 4:
                root.test(!glass.item && root.signal().levels.length === 2,"resize")
                const dot = root.layer(pulse).item
                root.test(root.pulses > 0 && dot.opacity >= 0.35 && dot.opacity <= 1, "pulse range")
                dot.drawing = false
                root.test(dot.opacity === 1, "stop former surface")
                root.pulses = 0
                viz.style = "wave"; root.signal().drawing = false
                break
            case 5:
                root.test(!root.samples().active && !root.signal().levels.length, "handoff")
                root.test(root.pulses === 0, "inactive pulse sleeps")
                root.layer(pulse).item.drawing = true
                root.test(Math.abs(root.layer(pulse).item.opacity - root.layer(pulse).item.level()) < 0.02, "resume in phase")
                viz.running = false; pulse.pulsing = false
                break
            case 6:
                root.test(!root.layer(viz).drawing && !root.layer(pulse).drawing, "paused")
                root.material = "wallpaper"; chassis.visible = false
                viz.running = true; viz.style = "dots"
                break
            case 7:
                root.test(root.samples().active && !glass.item, "resume")
                root.test(Array.isArray(root.signal().displayed), "audio clock")
                root.signal().displayedChanged.connect(() => { root.displayChanges++ })
                root.samples().points = [20,50]
                root.since = Date.now()
                break
            case 8:
                if (Date.now() - root.since < 180) {root.step--; break}
                root.checkSettled()
                root.displayChanges = 0
                root.samples().points = [20,50]
                break
            case 9:
                if (Date.now() - root.since < 130) {root.step--; break}
                root.test(root.displayChanges === 0, "held note sleeps")
                viz.style = "rise"
                root.samples().points = [100,0]
                root.since = Date.now()
                break
            case 10:
                if (Date.now() - root.since < 180) {root.step--; break}
                root.checkSettled()
                const first = root.signal().children[1].children[0].children[0]
                root.test(first.height === viz.height && first.y === 0, "rise geometry")
                IrisStyle.motionEnabled = false
                pulse.pulsing = true
                viz.style = "ring"
                root.samples().points = [0,100]
                break
            case 11:
                root.test(!root.layer(pulse).drawing && root.layer(pulse).opacity === 1, "motion disabled")
                root.test(JSON.stringify(root.signal().displayed) === "[0,1]", "no animation")
                root.checkBands(5, [], 100, [0.45,0.8,0.6,0.9,0.5])
                root.checkBands(5, [20,80], 100, [0.2,0.2,0.2,0.8,0.8])
                root.checkBands(3, [90,20,60,30,40,50,10], 100, [0.9,0.6,0.5])
                root.checkBands(3, [90,20,60,30,40,50,10], 50, [1,1,1])
                root.checkBands(2, [0,0], 0, [0,0])
                IrisStyle.motionEnabled = true
                viz.style = "capsules"
                root.samples().points = [40,20]
                break
            case 12:
                root.signal().drawing = false
                root.test(!root.samples().active && root.signal().displayed.length === 0, "cancel tail")
                root.since = Date.now()
                break
            case 13:
                if (Date.now() - root.since < 150) {root.step--; break}
                root.test(root.signal().displayed.length === 0, "no late redraw")
                host.visible = false
                break
            case 14:
                root.test(!root.layer(viz) && !root.layer(pulse), "release")
                console.log("PASS idle / glass / pulse / audio / coalescing / resume / settling / pause"); Qt.quit()
            }
        }
    }
}
"""
camera = (family/'bar/IrisIsland.qml').read_text().split('id: cameraRow', 1)[-1].split('id: clockRow', 1)[0]
app = app.replace('@SAMPLE@', 'samplePulse: true' if 'samplePulse: true' in camera else '')
with tempfile.TemporaryDirectory() as folder:
    tmp=Path(folder)
    for name in ('IrisPulse','IrisVisualizer'):
        content=(family/f'components/{name}.qml').read_text()
        (tmp/f'{name}.qml').write_text(re.sub(r'^import qs\..*$', '', content, flags=re.M))
    for name,body in [('LiveLayer.qml',live),('CavaProcess.qml',cava),('IrisStyle.qml',style),
                      ('qmldir','singleton IrisStyle 1.0 IrisStyle.qml\n'),('main.qml',app.replace('@GATE@',gate))]:
        (tmp/name).write_text(body)
    env=dict(HOME=folder,PATH='/usr/bin',LANG='C.UTF-8',XDG_RUNTIME_DIR=folder,QT_QPA_PLATFORM='offscreen',
             QT_QUICK_BACKEND='software',QML_DISABLE_DISK_CACHE='1',QML_IMPORT_PATH=str(runtime/'qml'),
             QT_PLUGIN_PATH=str(runtime/'plugins'),LD_LIBRARY_PATH=str(runtime/'lib'))
    p=subprocess.run(['/usr/bin/qml6',tmp/'main.qml'],env=env,text=True,timeout=6,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    print(p.stdout,end='')
    if p.returncode or 'qml: PASS' not in p.stdout or re.search(r'Error|binding loop|ReferenceError|Unable to assign',p.stdout,re.I):
        sys.exit(1)
