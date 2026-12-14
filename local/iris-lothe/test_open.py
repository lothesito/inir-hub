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


camera_cache = 'readonly property string clockTarget:' in island
preload = 'readonly property string clockTarget:' if camera_cache else 'readonly property bool keepClock:'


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
''' + fragment(preload, 'readonly property real presentation:') + '''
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
if camera_cache:
    # Use the two real loader gates. A retained parent alone can still rebuild
    # the desktop or construct an unseen activity page on every camera change.
    app = app.replace('property string islandActivity: ""', '''
    property bool cameraTile: false
    property string islandActivity: cameraTile ? "camera" : ""
    property int builds: 0
    property int activityBuilds: 0
    Item { id: desktopPage; property bool resident: root.effectivePage === "desktop" }
    Item { id: activityPage; property bool resident: root.effectivePage === "activity" }
    ''').replace('property bool hasSystemActivity: privacyLive', 'property bool hasSystemActivity: privacyLive || cameraTile')
    app = app.replace('sourceComponent: Item {}', '''sourceComponent: Item {
            property alias desktop: clock.item
            property alias activity: activity.item
            Loader {
                id: clock
                ''' + re.search(r'active: desktopPage.resident[^\n]+', island)[0] + '''
                sourceComponent: Item { Component.onCompleted: ++root.builds }
            }
            Loader {
                id: activity
                ''' + re.search(r'active: activityPage.resident[^\n]+', island)[0] + '''
                sourceComponent: Item { Component.onCompleted: ++root.activityBuilds }
            }
        }''', 1)
    app = app.replace('property int builds: 0', """
    property int builds: 0
    property int slotsBuilt: 0
    readonly property var navEntries: cameraTile ? [{kind: "activity"}, {kind: "desktop"}] : [{kind: "desktop"}]
    Item {
        Repeater {
""" + fragment("id: navRepeater", "delegate: Item {") + """
            delegate: Item {
                required property var modelData
                Component.onCompleted: ++root.slotsBuilt
            }
        }
    }
""")
    app = app.replace('        pointerOnIsland = true', '''
        const slots = root.slotsBuilt
        check(slots === 1 && navRepeater.count === 1, "initial navigation")
        const clock = details.item.desktop
        const builds = root.builds
        const activities = root.activityBuilds
        for (let i = 0; i < 7; ++i) {
            cameraTile = true
            check(tapPage === "activity" && effectivePage === "activity", "camera target")
            check(clockExpiry.running && clockExpiry.interval === 8000, "bounded retention")
            check(details.parked && details.item.desktop === clock && !details.item.activity, "idle camera")
            cameraTile = false
            check(!clockExpiry.running && details.item.desktop === clock && effectivePage === "desktop", "clock retained")
        }
        check(root.slotsBuilt === slots, "no hidden navigation rebuilds")
        check(builds === root.builds && activities === root.activityBuilds, "no rebuilds")
        cameraTile = true
        clockExpiry.stop()
        clockExpiry.triggered()
        check(!details.active && activities === root.activityBuilds, "no transient load at expiry")
        cameraTile = false
        cameraTile = true
        pointerOnIsland = true
        check(navRepeater.count === 2 && navRepeater.itemAt(0).modelData.kind === "activity", "refresh on hover")
        cameraTile = false
        check(navRepeater.count === 1 && navRepeater.itemAt(0).modelData.kind === "desktop", "refresh while visible")
        cameraTile = true
        check(!details.parked && details.item.activity && !details.item.desktop, "camera interaction")
        expanded = true
        check(details.item.activity && effectivePage === "activity", "camera tap")
        pointerOnIsland = false
        expanded = false
        clockExpiry.stop()
        clockExpiry.triggered()
        pageWarmth.triggered()
        check(!details.active, "warmth expires after interaction")
        cameraTile = false
        cameraTile = true
        screenLocked = true
        check(!details.active && !clockExpiry.running, "lock cancels grace period")
        screenLocked = false
        check(!details.active && !clockExpiry.running, "camera alone cannot preload")
        cameraTile = false
        check(details.active && details.item.desktop, "clock returns after unlock")
        cameraTile = true
        expanded = true
        check(navRepeater.count === 2 && details.item.activity, "refresh on direct open")
        cameraTile = false
        expanded = false
        pointerOnIsland = true''')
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
