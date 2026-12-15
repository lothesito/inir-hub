"""Run the desktop widget's reader and paths in Qt with repeatable /proc counters."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

repo = Path(__file__).resolve().parents[2]
widget = repo/'widgets/net-traffic'
runtime = Path.home()/'.local/share/inir/runtime/current'


def reader(source):
    # Stub only the host state, timer, IO and clock. Use the real reader, sample
    # bindings, path generator and units for the reference and the patched card.
    body = source[source.index('    readonly property bool sampling:'):source.index('    readonly property string kind:')]
    body = body[:body.index('    Timer {')] + body[body.index('    readonly property bool online:'):]
    body = re.sub(r'FileView \{\s+id: (\w+)\s+path: "[^"]+"\s+printErrors: false\s+onLoaded: \{',
                  r'QtObject { id: \1; property string input; function text() { return input } function load() {', body)
    body = body.replace('Date.now()', 'root.now').replace('GlobalStates.', 'root.').replace('NiriService.', 'root.')
    body = body.replace('pointer.hovered', 'root.mouseOver')
    return '''import QtQuick
import "traffic.js" as Logic
Item {
    id: root
    property bool motionActive: true
    property bool powerActive: true
    property bool widgetEditMode: false
    property bool overviewOpen: false
    property bool inOverview: false
    property bool mouseOver: false
    property int now: 0
    property int publications: 0
    property int curves: 0
    onSamplesChanged: publications++
    function _readConfigKey(key) { return "bytes" }
    function receive(i, link) {
        now += 1000
        routes.input = "Iface Destination\\n" + link + " 00000000 00000000 0001 0 0 2 00000000 0 0 0"
        routes.load()
        counters.input = link + ": " + (501*i*i) + " 0 0 0 0 0 0 0 " + (37*i*i + 170*i)
        counters.load()
    }
    function drop() { counters.input = ""; counters.load() }
    function result() {
        return JSON.stringify([samples, downRate, upRate, got, sent, peak, peakUp, graph.inLine, graph.outLine])
    }
    TrafficHorizon {
        id: graph
        width: 320; height: 120
        downs: root.downLevels; ups: root.upLevels; filled: root.filled
        onInLineChanged: root.curves++
        onOutLineChanged: root.curves++
    }
''' + body + '}\n'


app = '''import QtQuick
Window {
    visible: true
    width: 340; height: 160
    Baseline { id: old }
    Candidate { id: card }
    function check(ok, msg) { if (!ok) throw Error(msg) }
    function tick(i, link) {
        old.receive(i, link)
        card.receive(i, link)
    }
    Timer {
        interval: 10; running: true
        onTriggered: {
            for (let i = 0; i <= 3; i++) tick(i, "eth0")
            check(old.result() === card.result() && card.samples.length === 3, "initial")
            old.motionActive = card.motionActive = false
            const frozen = card.result()
            old.curves = card.curves = old.publications = card.publications = 0
            for (let i = 4; i <= 75; i++) tick(i, "eth0")
            check(old.publications === 72 && old.curves > 0, "baseline")
            check(!card.curves && !card.publications && frozen === card.result(), "hidden")
            console.log("covered updates", old.publications, card.publications, "path changes", old.curves, card.curves)
            card.motionActive = true
            check(card.publications === 1 && card.samples.length === 60, "reveal")
            check(card.result() === old.result() && card.got === 501*(75*75 - 15*15), "minute and paths")
            for (const flag of ["widgetEditMode", "overviewOpen", "inOverview", "mouseOver"]) {
                card.motionActive = false
                tick(card.now/1000, "eth0")
                card[flag] = true
                check(old.result() === card.result(), flag)
                tick(card.now/1000, "eth0")
                check(old.result() === card.result(), flag + " live")
                card[flag] = false
            }
            tick(100, "wlan0")
            check(!card.ready, "switch")
            tick(101, "wlan0")
            card.motionActive = true
            check(card.samples.length === 1 && old.result() === card.result(), "new interface")
            card.motionActive = false
            tick(102, "wlan0")
            card.drop()
            card.motionActive = true
            check(!card.ready && card._rx === -1, "offline")
            card.receive(103, "wlan0")
            card.receive(104, "wlan0")
            check(card.ready, "reconnected")
            card.powerActive = false
            card.receive(105, "wlan0")
            card.powerActive = true
            card.receive(106, "wlan0")
            check(!card.ready && card._rx >= 0, "no stale read after pause")
            console.log("PASS network minute, paths, visibility, route, disconnect and pause")
            Qt.quit()
        }
    }
}
'''

with tempfile.TemporaryDirectory() as folder:
    base = Path(folder)
    original = subprocess.check_output(['git', 'show', 'edfd44bcd7a6761308c28aaae3155e9fa5177c11:widgets/net-traffic/Traffic.qml'],
                                      cwd=repo, text=True)
    (base/'Baseline.qml').write_text(reader(original))
    (base/'Candidate.qml').write_text(reader((widget/'Traffic.qml').read_text()))
    shutil.copy(widget/'traffic.js', base)
    graph = (widget/'TrafficHorizon.qml').read_text().replace('import qs.modules.common.functions', '')
    (base/'TrafficHorizon.qml').write_text(re.sub(r'ColorUtils.applyAlpha\(([^,]+), [^)]+\)', r'\1', graph))
    (base/'main.qml').write_text(app)
    env = dict(HOME=folder, PATH='/usr/bin', LANG='C.UTF-8', XDG_RUNTIME_DIR=folder,
               QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software', QML_DISABLE_DISK_CACHE='1',
               QML_IMPORT_PATH=str(runtime/'qml'), QT_PLUGIN_PATH=str(runtime/'plugins'),
               LD_LIBRARY_PATH=str(runtime/'lib'))
    result = subprocess.run(['/usr/bin/qml6', base/'main.qml'], env=env, timeout=8, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(result.stdout, end='')
    assert result.returncode == 0 and 'PASS network minute' in result.stdout
    assert not re.search(r'Error|binding loop|Unable to assign', result.stdout, re.I)
