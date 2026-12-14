"""Exercise both installed icon resolvers with a counted fallback and mutable catalog."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
family = Path(sys.argv[1]) if len(sys.argv) > 1 else here.parents[1]/'families/iris'
runtime = Path.home()/'.local/share/inir/runtime/current'
# Run the same contracts for the independent Hub widget without importing family internals.
if family.is_file():
    source = family.read_text()
    resolver = source[source.index('    function iconOf('):source.index('    Column {')].replace('function iconOf(', 'function appIcon(')
else:
    source = (family/'pieces/IrisPieces.qml').read_text()
    resolver = source[source.index('    function appPieceId('):source.index('    function appEntry(')]
app = '''import QtQuick
Item {
    id: root
    property string appPrefix: "app:"
    QtObject {
        id: catalog
        property var preppedIcons: []
        property var list: []
        property bool sloppySearch: false
        property real scoreThreshold: 0.2
        property string declared: ""
        property var counter: ({ calls: 0 })
        function lookupDesktopEntry(id) { return declared ? { icon: declared } : null }
        function guessIcon(id) {
            counter.calls++
            return id === "unknown" ? "" : id + "-" + preppedIcons.length + "-" + theme.currentTheme
        }
    }
    QtObject {
        id: theme
        property string currentTheme: "light"
        property string dockTheme: ""
        function smartIconName(icon, id) {
            // The shell retries lookup and guessing when given an empty icon.
            if (!icon) return (catalog.lookupDesktopEntry(id)?.icon ?? catalog.guessIcon(id)) || "application-x-executable"
            return "resolved/" + icon
        }
    }
''' + resolver.replace("AppSearch.", "catalog.").replace("IconThemeService.", "theme.") + '''
    property var windowRow: ({ appId: "web", focus: false })
    readonly property string visibleIcon: appIcon(windowRow.appId)
    function check(ok, label) {
        if (!ok) { console.error(label); Qt.exit(1); throw Error(label) }
    }
    Component.onCompleted: Qt.callLater(() => {
        check(visibleIcon === "resolved/web-0-light", "fallback")
        for (let i = 0; i < 10; ++i) {
            windowRow = { appId: "web", focus: i % 2 === 0 }
            check(appIcon("web") === visibleIcon, "same icon across surfaces")
        }
        check(catalog.counter.calls === 1, "repeated fallback on focus")
        catalog.preppedIcons = ["new"]
        check(visibleIcon === "resolved/web-1-light", "catalog refresh")
        theme.currentTheme = "dark"
        check(visibleIcon === "resolved/web-1-dark", "theme refresh")
        const count = catalog.counter.calls
        catalog.sloppySearch = true
        theme.dockTheme = "other"
        catalog.scoreThreshold = 0.5
        check(visibleIcon === "resolved/web-1-dark" && catalog.counter.calls > count, "refresh on preferences")
        const calls = catalog.counter.calls
        catalog.declared = "official"
        check(visibleIcon === "resolved/official" && appIcon("other") === "resolved/official", "declared icon wins")
        check(catalog.counter.calls === calls, "no guessing for declared icons")
        catalog.declared = ""
        check(visibleIcon === "resolved/web-1-dark", "removed entry")
        check(appIcon("__proto__") === "resolved/__proto__-1-dark", "arbitrary app id")
        const initial = catalog.counter.calls
        check(appIcon("unknown") === "application-x-executable", "missing icon")
        check(catalog.counter.calls === initial + 1, "duplicate cold lookup for missing icon")
        check(appIcon("unknown") === "application-x-executable" && catalog.counter.calls === initial + 1, "cached miss")
        for (let i = 0; i < 65; ++i) appIcon("app" + i)
        const before = catalog.counter.calls
        appIcon("web")
        check(catalog.counter.calls === before + 1, "bounded storage")
        console.log("PASS repeated focus, app catalog, theme, direct icons, missing icons and eviction")
        Qt.quit()
    })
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
