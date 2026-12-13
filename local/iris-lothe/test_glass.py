"""Exercise the field's actual bindings and glass loader without a desktop or GPU."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
family = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parents[1]/'families/iris'
runtime = Path.home()/'.local/share/inir/runtime/current'


def component(name):
    text = (family/f'field/{name}.qml').read_text()
    return re.sub(r'^import (?:qs\..*|Quickshell)$', '', text, flags=re.M)


field = component('IrisField').replace('root.QsWindow.contentItem', 'null').replace('root.QsWindow.window', 'null')
# Count reads of the packed vectors during motion without adding a QML dependency on the counter.
field = field.replace('id: pass', """id: pass
        readonly property var reads: ({ total: 0 })
        function readSlot(value) { reads.total++; return value }""")
field = re.sub(r'pass\.packed\.(?:geometry|corners|link)\[\d+\]', r'pass.readSlot(\g<0>)', field)
vectors = re.findall(r'property vector4d \w+: IrisStyle\.(\w+)\s*\n', field)
singletons = {
    'IrisStyle': '\n'.join(f'property vector4d {v}: Qt.vector4d(0,0,0,0)' for v in vectors) + '''
        property color bodySurface: "red"; property color rim: "blue"; property color shadow: "transparent"
        property color glassEdgeColour: "white"; property real density: 1; property real devicePx: 1
        property real glassEdgeLight: 0; property real glassEdgeLine: 0; property bool edgeLit: false
        property real edgeWidth: 0; property real fuse: 8; property bool light: false
        property bool glassCompositor: false; property bool glassWallpaper: true; property bool liquidGlass: true
        property bool afterglow: false; property bool leak: false; property bool streak: false
        property int streakTrails: 0; property int afterglowReach: 0; property int leakReach: 0; property int streakReach: 0
        property real glassTint: 0.5; property real glassLip: 0; property vector4d lens: Qt.vector4d(1,1,1,1)
        property real glassSaturation: 0; property real glassBlurAmount: 0; property int glassBlurMax: 2
        function streakLightOn(s,e) { return lens }
    ''',
    'IrisFrame': '''
        property bool framed: true; property int band: 4; property int cornerRadius: 8
        property int musicAppearanceCode: 0; property color musicInk: "blue"; property real musicLight: 0
        property real musicLightWidth: 0; property real holoLight: 0; property real holoHalo: 0; property real holoSpill: 0
        property int islandEdge: 0; property bool rinField: true
        function cornersOf(s) { return {tl:1,tr:2,br:3,bl:4} }
    ''',
    'LiquidStyle': 'property real bulge: 1; property real adapt: 1',
    'IrisCompositorBlur': 'property bool active: true',
    'Wallpapers': 'property real desktopSaturation: 0; property real desktopContrast: 0',
    'IrisGlassBackdrops': 'function find(w, other) { return null }',
}
view = '''import QtQuick
Item {
    property var screen
    property bool live; property int decodeFps; property bool provideTexture; property size decodeSize
    property bool ready: true; property bool glyphTextureReady: false; property bool needsMap: false
    property bool mipmapped: IrisStyle.liquidGlass
    property Item textureItem: Item {}
}
'''
app = '''import QtQuick
Item {
    IrisGlassSource { id: source; screen: ({width:320,height:200}) }
    IrisField { id: field; width: 320; height: 200; backdropOverride: source; compositorAllowed: true }
    function check(ok, label) { if (!ok) throw Error(label) }
    function test() {
        const view = source.children[0], loader = source.children[1]
        function direct(expected) {
            check(source.ready && source.direct === expected && loader.active !== expected
                && (source.texture === source.clearTexture) === expected, "direct="+expected)
        }
        direct(false)
        view.needsMap = true
        direct(true)
        view.mipmapped = false
        direct(false)
        view.mipmapped = true
        source.width = 319
        direct(false)
        source.width = 320
        direct(true)
        IrisStyle.glassSaturation = 0.25
        direct(false)
        IrisStyle.glassSaturation = 0
        direct(true)
        IrisStyle.glassBlurAmount = 1
        direct(false)
        IrisStyle.glassBlurAmount = 0
        Wallpapers.desktopSaturation = 0.1
        direct(false)
        Wallpapers.desktopSaturation = 0
        Wallpapers.desktopContrast = -0.2
        direct(false)
        Wallpapers.desktopContrast = 0
        IrisStyle.liquidGlass = false
        direct(false)
        IrisStyle.glassBlurMax = 48
        for (const level of [0.25, 0.5, 0.6, 1, 0.35, 0.2, 0]) {
            IrisStyle.glassBlurAmount = level
            const fx = source.texture
            const expected = level === 0 || level >= 0.6 ? 48 : level <= 0.3 ? 16 : 32
            check(fx.blurMax === expected && fx.blurEnabled === (level > 0), "blur levels "+level)
            check(Math.abs(fx.blur * fx.blurMax - level * 48) < 0.00001, "radius "+level)
        }
        IrisStyle.liquidGlass = true
        IrisStyle.glassBlurAmount = 1
        for (const max of [4, 8, 13, 30, 48, 64]) {
            IrisStyle.glassBlurMax = max
            check(source.texture.blurMax === max && source.texture.blur === 1, "liquid radius "+max)
        }
        IrisStyle.glassBlurAmount = 0
        IrisStyle.glassBlurMax = 2
        view.needsMap = false
        view.glyphTextureReady = true
        direct(true)
        view.ready = false
        check(!source.ready && !loader.active, "loading")
        view.ready = true
        const pass = field.children.find(c => c.packed !== undefined)
        const body = (id,joins,glass) => ({id:id, joins:joins, glass:glass, x:1,y:2,width:10,height:6, radius:4})
        const island = body("main", "frame", "inherit"), child = body("child", "main", false)
        const grandchild = body("extra", ["missing","child"], "compositor")
        const cycle = body("a","b",false)
        field.shapes = [island,child,grandchild,cycle,body("b","a",false)]
        check(pass.link0.w===1 && pass.link1.w===1 && pass.link2.w===1 && pass.link3.w===0, "joined")
        check(pass.link0.y===-1 && pass.link1.y===1 && pass.link2.y===0 && pass.link2.z===2, "join slots")
        field.frameGlass = 0
        check(pass.link0.w===0 && pass.link2.w===0 && !field.wantsBackdrop, "solid frame")
        field.framed = false
        check(pass.link0.w===1 && pass.link1.w===0 && pass.link2.w===2 && field.wantsBackdrop, "floating")
        field.framed = true
        field.frameGlass = 1
        let visits = 0
        const simple = body("simple","frame",true)
        Object.defineProperty(simple,"joins",{get:function(){++visits;return "frame"}})
        check(field.glassOf(simple)===1 && visits===0, "redundant join traversal")
        IrisStyle.glassWallpaper = false
        field.frameGlass = 0
        field.shapes = [island]
        check(!field.wantsBackdrop && pass.link0.w===0 && !pass.packed.glassy, "glass disabled")
        IrisStyle.glassWallpaper = true
        field.frameGlass = 1
        const full = Array.from({length:21}, (_,i)=>body("s"+i, "frame", true))
        full[19].frost = 0.5
        full[1].corners = {tl:1,tr:2,br:3,bl:4}
        field.shapes = full
        check(pass.corners0.x===4 && pass.corners0.z===4, "uniform radius")
        check(pass.corners1.x===1 && pass.corners1.z===3, "unequal corners")
        check(pass.packed.count===20 && Math.abs(pass.link19.w-0.8)<0.001, "capacity and frost")
        for (const n of [1,0,6,20,2]) {
            field.shapes = full.slice(0,n)
            for (let i=0;i<20;i++) {
                check(pass["shape"+i].z===(i<n ? 5 : 0) && pass["corners"+i].w===(i<n ? 4 : 0)
                    && pass["link"+i].y===(i<n ? -1 : 0), "stale slot "+i)
            }
        }
        for (const n of [1,6,20,2,0]) {
            field.shapes = full.slice(0,n)
            pass.reads.total = 0
            field.shapes = full.slice(0,n).map(s => Object.assign({},s,{x:19}))
            if (n) check(pass.shape0.x===24, "moving body")
            check(pass.reads.total===3*n, "body count "+n+", slot reads "+pass.reads.total)
        }
        field.width = 500
        field.height = 500
        field.shapes = [{x:240,y:240,width:20,height:20}]
        check(field.quietRect.x===260+field.reach+32 && field.quietRect.y<100, "equal clear areas")
        field.shapes = [{x:0,y:0,width:500,height:500}]
        check(field.quietRect.z===0 && field.quietRect.w===0, "fully covered field")
        console.log("PASS glass / colour / loading / joins / frost / capacity / shrinking")
    }
    Component.onCompleted: Qt.callLater(function() {
        try { test() } catch (e) { console.error(e, e.stack) }
        Qt.quit()
    })
}
'''
with tempfile.TemporaryDirectory() as folder:
    tmp = Path(folder)
    for name, body in singletons.items():
        (tmp/f'{name}.qml').write_text('pragma Singleton\nimport QtQuick\nQtObject {\n'+body+'\n}\n')
    (tmp/'qmldir').write_text(''.join(f'singleton {name} 1.0 {name}.qml\n' for name in singletons))
    (tmp/'IrisWallpaperView.qml').write_text(view)
    (tmp/'IrisGlassSource.qml').write_text(component('IrisGlassSource'))
    (tmp/'IrisField.qml').write_text(field)
    (tmp/'main.qml').write_text(app)
    env = dict(HOME=folder, PATH='/usr/bin', LANG='C.UTF-8', XDG_RUNTIME_DIR=folder, QT_QPA_PLATFORM='offscreen',
               QT_QUICK_BACKEND='software', QML_DISABLE_DISK_CACHE='1', QML_IMPORT_PATH=str(runtime/'qml'),
               QT_PLUGIN_PATH=str(runtime/'plugins'), LD_LIBRARY_PATH=str(runtime/'lib'))
    p = subprocess.run(['/usr/bin/qml6', tmp/'main.qml'], env=env, text=True, timeout=6,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(p.stdout, end='')
    if p.returncode or 'qml: PASS' not in p.stdout or re.search(r'Error|binding loop|Unable to assign', p.stdout, re.I):
        sys.exit(1)
