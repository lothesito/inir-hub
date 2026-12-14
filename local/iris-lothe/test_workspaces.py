"""Exercise the real Quickshell repeaters and bindings without a compositor or user settings."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
family = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parents[1]/'families/iris'
runtime = Path.home()/'.local/share/inir/runtime/current'
source = (family/'bar/island/IslandWorkspaces.qml').read_text()
source = re.sub(r'^import qs\..*$', '', source, flags=re.M)
source = re.sub(r'\b(NiriService|CompositorService|IrisStyle|AppSearch|IrisPieces|Translation)\.', 'fixture.', source)
# Expose the delegates without adding test IDs to the installed component.
for component, ids in (('Repeater', ('cardsView', 'appsView')), ('IrisText', ('nameView', 'leadView'))):
    names = iter(ids)
    source = re.sub(component + r' \{', lambda m: m[0] + ' id: ' + next(names), source)
source = source.replace('id: card\n', """id: card
                    readonly property alias gridView: appsView
                    readonly property alias label: nameView.text
                    readonly property alias detail: leadView.text
""")
source = source.replace('id: strip\n', '''id: strip
    required property var fixture
    readonly property alias view: cardsView
    component Glyph: Text { property real iconSize }
    component GlyphButton: Item { property string glyph; property real glyphSize; signal clicked() }
    component IrisText: Text {}
    component SmartAppIcon: Item { property string icon; property string fallback; property real iconSize }
''')
app = '''import QtQuick
import Quickshell
ShellRoot {
    id: kit
    property bool isJay: false
    property var windows: []
    property var spaces: []
    property int density: 1
    property int radiusRow: 8
    property int typeLabel: 13
    property int typeMeta: 11
    property int feedbackDuration: 0
    property int feedbackEasing: Easing.Linear
    property color fill: "black"
    property color fillHover: "grey"
    property color fillQuiet: "black"
    property color text: "white"
    property color textSecondary: "white"
    property color textTertiary: "white"
    property color accent: "blue"
    function weight(x) { return x }
    function tr(x) { return x }
    function pressScale(x) { return x }
    function lookupDesktopEntry(id) { return { name: id } }
    function appIcon(id) { return id }
    function jayWorkspaceWindows(output, id) { return windows.filter(w => w.workspace_id === id) }
    function workspace(id, active, front) { return {id, idx:id, is_active:active, active_window_id:front, canActivate:true} }
    function win(id, where, app, active) { return {id, workspace_id:where, app_id:app, is_focused:active} }
    function check(test, message) {
        if (!test) { console.error(message); Qt.exit(1); throw Error(message) }
    }
    Strip { id: strip; width: 540; height: implicitHeight; visible: false; fixture: kit; workspaces: kit.spaces }
    Timer {
        interval: 40
        running: true
        repeat: true
        property int step: 0
        property var first
        property var icon
        onTriggered: {
            const a = strip.view.itemAt(0)
            const b = strip.view.itemAt(1)
            switch (step++) {
            case 0:
                kit.windows = [kit.win(10,1,"a",true),kit.win(11,1,"b",false),kit.win(12,2,"c",false)]
                kit.spaces = [kit.workspace(1,true,10),kit.workspace(2,false,12),kit.workspace(3,false,null)]
                break
            case 1:
                kit.check(strip.view.count===2 && a.lead.id===10 && b.canBring, "initial cards")
                first = a
                icon = a.gridView.itemAt(1)
                kit.check(icon.icon==="b", "initial icon")
                kit.spaces = [Object.assign(kit.workspace(1,true,11), {name:"Renamed"}), kit.workspace(2,false,12)]
                kit.windows = kit.windows.map(w => Object.assign({},w,{is_focused:w.id===11}))
                break
            case 2:
                kit.check(a===first && a.gridView.itemAt(1)===icon, "recreated card or icon on focus")
                kit.check(a.lead.id===11 && strip.focused.id===11 && !a.canBring && b.canBring, "stale focus")
                kit.check(a.label==="Renamed" && a.detail.endsWith(" · b"), "stale workspace or app label")
                strip.visible = true
                kit.windows = [kit.win(11,1,"b",true),kit.win(10,1,"a",false),kit.win(12,2,"c",false)]
                break
            case 3:
                kit.check(a.gridView.itemAt(0).icon==="b" && a.gridView.itemAt(1).icon==="a", "icon order")
                kit.windows = [kit.win(10,1,"a",false),kit.win(11,2,"b",true)]
                kit.spaces = [kit.workspace(2,true,11),kit.workspace(1,false,10)]
                break
            case 4:
                kit.check(a.here && !b.here && a.lead.id===11 && b.lead.id===10 && b.canBring, "move and reorder")
                kit.check(b.gridView.count===0 && a.apps[0]==="b", "single window")
                kit.windows = []
                break
            case 5:
                kit.check(strip.view.count===1 && !a.canBring && !a.lead && a.apps.length===0, "empty active space")
                kit.isJay = true
                break
            case 6:
                kit.check(strip.view.count===2 && !a.canBring && !b.canBring && b.canActivate, "Jay workspaces")
                console.log("PASS workspace identity, focus, icons, order, move, close and Jay")
                Qt.quit()
            }
        }
    }
}
'''
with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory(dir=os.getenv('XDG_RUNTIME_DIR', '/tmp')) as run:
    temp = Path(folder)
    (temp/'Strip.qml').write_text(source)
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
