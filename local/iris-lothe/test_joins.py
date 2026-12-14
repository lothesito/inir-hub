"""Exercise the chassis join calculation in Quickshell with no user session."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
family = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parents[1]/'families/iris'
runtime = Path.home()/'.local/share/inir/runtime/current'
source = (family/'bar/IrisBar.qml').read_text()
start = source.index('const framed = shape =>')
end = source.index('if (all.length <= chassisField.capacity)', start)
app = '''import QtQuick
import Quickshell
ShellRoot {
    function links(island, hung) {
        CALCULATION
        return all
    }
    function box(id, x, y, fuse, joins = "frame") {
        return {id, x, y, width: 10, height: 10, fuse, joins}
    }
    function verify() {
        const a = box("a", 0, 0, 5, ["frame"])
        const b = box("b", 13, 14, 6)
        const banner = box("notice", 1, 1, 10, "island")
        const multi = box("pair", 2, 2, 10, ["frame", "a"])
        const blank = box("", 1, 1, 10)
        const extras = [banner, multi, blank]
        if (links([], []).length || links([a], extras)[0] !== a) return "single frame join"
        const first = links([a], [b].concat(extras))
        if (first[0] !== a || first[1].joins.join() !== "frame,a") return "strict diagonal threshold"
        if (!extras.every((s, i) => first[i + 2] === s)) return "unrelated shapes"
        const c = box("c", -12, 0, 0)
        const d = box("d", 0, -12, 0)
        const near = links([a], [b, c, d])
        if (near[0].joins.join() !== "frame,c" || near[2] !== c) return "nearest and first tie"
        if (a.joins.length !== 1 || b.joins !== "frame") return "input mutation"
        const e = box("e", 0, 0, 0)
        if (links([a, b, d], [e])[0].joins.join() !== "frame,e") return "overlap"
        return ""
    }
    Component.onCompleted: {
        const result = verify()
        if (result) console.error("FAIL", result)
        else console.log("PASS frame joins, thresholds, ties, order and overlap")
        Qt.quit()
    }
}
'''.replace('CALCULATION', source[start:end])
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
