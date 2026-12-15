"""Exercise the real artwork Loader with controlled decode events and a texture stand-in."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

family = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]/'families/iris'
runtime = Path.home()/'.local/share/inir/runtime/current'
source = (family/'components/IrisArtwork.qml').read_text()
begin = source.index('    Loader {\n        id: leaving')
loader = source[begin:source.index('    GlyphField {', begin)]
app = '''pragma ComponentBehavior: Bound
import QtQuick
Item {
    id: root
    property string source: ""
    property bool melting: false
    property real radius: 16
    width: 32; height: 32
    Item { id: cover; property bool painted: false }
    @LOADER@
    function check(ok, step) {
        if (!ok) { console.error("Error", step); Qt.exit(1); throw Error(step) }
    }
    Timer {
        running: true
        interval: 1
        onTriggered: {
            check(!leaving.item, "allocated before any request")
            root.source = "one"
            const effect = leaving.item
            check(effect && !effect.visible && !effect.source, "first request")
            cover.painted = true
            check(effect.visible && effect.source === cover, "first decode")
            root.source = "two"
            check(effect.visible && leaving.item === effect, "keep previous while loading")
            cover.painted = false
            check(!effect.visible && !effect.source, "release input after error")
            root.source = ""
            check(!leaving.visible && leaving.item === effect, "preserve sampler across empty state")
            root.source = "three"
            cover.painted = true
            check(leaving.item === effect && effect.visible && effect.source === cover, "reuse")
            console.log("PASS artwork delayed creation, replacement, release and reuse")
            Qt.quit()
        }
    }
}
'''
sampler = '''import QtQuick
Item {
    property string surface
    property Item source
    property bool corner
    property real radius
    property real way
    property real start
    property real end
    property real grain
    property real points
    property real pitch
    property real ragged
}
'''
with tempfile.TemporaryDirectory() as folder:
    tmp = Path(folder)
    (tmp/'GlyphDissolve.qml').write_text(sampler)
    (tmp/'main.qml').write_text(app.replace('@LOADER@', loader))
    env = dict(HOME=folder, PATH='/usr/bin', LANG='C.UTF-8', XDG_RUNTIME_DIR=folder,
               QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software', QML_DISABLE_DISK_CACHE='1',
               QML_IMPORT_PATH=str(runtime/'qml'), QT_PLUGIN_PATH=str(runtime/'plugins'),
               LD_LIBRARY_PATH=str(runtime/'lib'))
    result = subprocess.run(['/usr/bin/qml6',tmp/'main.qml'], env=env, text=True, timeout=5,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(result.stdout, end='')
    if result.returncode or 'qml: PASS artwork' not in result.stdout or re.search(
            r'Error|binding loop|Unable to assign', result.stdout, re.I):
        sys.exit(1)
