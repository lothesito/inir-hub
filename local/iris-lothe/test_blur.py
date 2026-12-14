"""Check which effects exist when switching widget materials, with Qt's real loaders."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from textwrap import dedent

here = Path(__file__).resolve().parent
family = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parents[1]/'families/iris'
runtime = Path.home()/'.local/share/inir/runtime/current'
face = (family/'widgets/IrisWidgetFace.qml').read_text()


def block(start, end):
    i = face.index(start)
    return dedent(face[i:face.index(end, i)])


frost = block('            Loader {\n                id: frostLoader', '            // Wide enough')
shadow = block('            ShaderEffectSource {\n                id: bodyCopy', '            Loader {\n                id: designPrint')
app = '''pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Effects
Item {
    id: root
    width: 160; height: 90
    property bool lensed: true
    property bool ownPlate: true
    property bool clear: false
    property bool lightBackdrop: false
    property real radius: 5
    property real textShadow: 0
    property var widget: ({look:{blur:0.7}})
    Item {
        id: glassPane
        anchors.fill: parent
        property Item directTexture: null
        property point at: Qt.point(4,5)
        property point into: Qt.point(12,9)
        property real margin: 12
        property real blur: 9
        Item { id: crop; x:-12; y:-9; width:184; height:108; layer.enabled:true }
        @FROST@
        property alias plate: frostLoader
    }
    Item {
        id: slider
        anchors.fill: parent
        Item { id: body; anchors.fill: parent }
        property Item shadowed: body
        @SHADOW@
    }
    function check(ok, label) { if (!ok) throw Error(label) }
    function effects(item) {
        let found = item instanceof MultiEffect ? 1 : 0
        for (const child of item.children) found += effects(child)
        return found
    }
    function test() {
        const tex = glassPane.plate.item.texture
        check(tex.sourceItem instanceof LiquidGlass && effects(glassPane) === 0, "unused blur on liquid")
        check(tex.sourceItem.width === 160 && tex.sourceItem.mapToItem(glassPane.plate.item,0,0).x === 12 && tex.sourceRect.width === 0, "lens position")
        check(effects(slider) === 0, "shadow disabled")
        root.lensed = false
        check(tex.sourceItem instanceof MultiEffect && effects(glassPane) === 1, "normal blur")
        check(tex.sourceItem.width === 184 && tex.sourceRect.x === 12 && tex.sourceRect.width === 160, "crop")
        root.textShadow = 1
        check(effects(slider) === 1, "shadow visible")
        slider.shadowed = null
        check(effects(slider) === 0, "no caster")
        slider.shadowed = body
        root.textShadow = 0.05
        check(effects(slider) === 0, "cutoff")
        root.width = 176
        root.lensed = true
        check(tex.sourceItem instanceof LiquidGlass && tex.sourceItem.width === 176 && effects(root) === 0, "switch back")
        root.ownPlate = false
        check(!glassPane.plate.item, "unload")
        console.log("PASS blur / lens / crop / shadow / resize / unload")
    }
    Component.onCompleted: Qt.callLater(function() {
        try { test() } catch (e) { console.error(e, e.stack) }
        Qt.quit()
    })
}
'''
with tempfile.TemporaryDirectory() as folder:
    tmp = Path(folder)
    (tmp/'main.qml').write_text(app.replace('@FROST@', frost).replace('@SHADOW@', shadow))
    (tmp/'qmldir').write_text('singleton IrisStyle 1.0 IrisStyle.qml\n')
    (tmp/'IrisStyle.qml').write_text('''pragma Singleton
import QtQuick
QtObject {
    property real glow: 0; property color plateShadow: "black"; property real frostShadow: 1
    property int glassBlurMax: 48; property real widgetGlassSaturation: 0.3
}''')
    (tmp/'LiquidGlass.qml').write_text('''import QtQuick
Item {
    property real radius; property Item backdrop; property real blur; property real screenX; property real screenY
    property real screenWidth; property real screenHeight; property bool readable; property real rimStrength
    property real tintOpacity
}''')
    env = dict(HOME=folder, PATH='/usr/bin', LANG='C.UTF-8', XDG_RUNTIME_DIR=folder, QT_QPA_PLATFORM='offscreen',
               QT_QUICK_BACKEND='software', QML_DISABLE_DISK_CACHE='1', QML_IMPORT_PATH=str(runtime/'qml'),
               QT_PLUGIN_PATH=str(runtime/'plugins'), LD_LIBRARY_PATH=str(runtime/'lib'))
    p = subprocess.run(['/usr/bin/qml6', tmp/'main.qml'], env=env, text=True, timeout=6,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(p.stdout, end='')
    if p.returncode or 'qml: PASS' not in p.stdout or any(x in p.stdout for x in ('Error', 'binding loop', 'Unable to assign')):
        sys.exit(1)
