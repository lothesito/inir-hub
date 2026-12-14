"""Exercise the island's actual cache, click target and expiry code without opening a desktop."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
family = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parents[1]/'families/iris'
runtime = Path.home()/'.local/share/inir/runtime/current'
island = (family/'bar/IrisIsland.qml').read_text()


def fragment(start, end):
    pos = island.index(start)
    return island[pos:island.index(end, pos)]


app = '''import QtQuick
Item {
    id: root
    property bool dashboardMode: false
    property bool deferredPanelsReady: false
    property bool screenLocked: false
    property bool cluster: true
    property bool focusedOutput: true
    property bool suppressed: false
    property bool editingDesktop: false
    property string layout: "island"
    property string design: "halo"
    property string custom: ""
    function skin(part) { return custom }
    property bool expanded: false
    property bool pointerOnIsland: false
    property string primary: "media"
    property string islandActivity: ""
    property bool privacyLive: false
    property bool hasSystemActivity: privacyLive
    property bool hasMedia: true
    property string page: ""
''' + fragment('readonly property string tapPage:', 'readonly property bool hasSystemActivity:') + fragment(
    'function pageFor(', 'readonly property var navKinds:') + '''
    Loader {
        id: details
        opacity: 0
''' + fragment('readonly property bool keepClock:', 'readonly property real presentation:') + '''
        sourceComponent: Item {}
    }
    Loader {
        id: controlsLoader
        property bool resident: root.effectivePage === "controls" && details.active
''' + fragment('property Timer warm: Timer {', 'Layout.fillWidth:') + re.search(
    r'active: controlsPage.resident[^\n]+', island)[0].replace('controlsPage.', 'controlsLoader.') + '''
        sourceComponent: Item {}
    }
    function check(ok, name) {
        if (!ok) { console.error(name); Qt.exit(1); throw Error(name) }
    }
    Component.onCompleted: Qt.callLater(() => {
        check(!details.active, "during startup")
        deferredPanelsReady = true
        check(details.active && effectivePage === "desktop" && !details.warm, "clock with media")
        check(!controlsLoader.warm.running && !controlsLoader.active, "no background controls")
        for (const key of ["screenLocked", "suppressed", "editingDesktop", "privacyLive"]) {
            root[key] = true
            check(!details.active, key)
            root[key] = false
        }
        for (const key of ["focusedOutput", "visible", "cluster"]) {
            root[key] = false
            check(!details.active, key)
            root[key] = true
        }
        custom = "other.qml"
        check(!details.active, "custom page")
        custom = ""
        pointerOnIsland = true
        check(details.warm && controlsLoader.warm.running, "pointer")
        page = "controls"
        expanded = true
        check(controlsLoader.active && details.keepControls && effectivePage === "controls", "explicit controls")
        pointerOnIsland = false
        expanded = false
        check(pageWarmth.running && pageWarmth.interval === 8000, "retention")
        pageWarmth.triggered()
        check(details.active && !details.warm && !controlsLoader.active && !controlsLoader.warm.running, "expired")
        check(page === "" && effectivePage === "desktop", "return to clock")
        screenLocked = true
        check(!details.active, "release on lock")
        console.log("PASS clock target, eligibility and controls expiry")
        Qt.quit()
    })
}
'''
if 'if (root.dashboardMode)' in island:
    app = app.replace('        custom = "other.qml"', """
        dashboardMode = true
        check(!details.keepClock && effectivePage === "desktop", "dashboard stays on demand")
        page = "calendar"
        check(effectivePage === "calendar", "dashboard navigation")
        page = ""
        dashboardMode = false
        custom = "other.qml" """)
for singleton in ('GlobalStates', 'IrisStyle', 'IrisDesign'):
    app = app.replace(singleton + '.', 'root.')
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
