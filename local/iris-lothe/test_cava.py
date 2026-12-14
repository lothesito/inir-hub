"""Run CavaService in an offscreen shell with fake routes and no audio devices."""
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile

from test_sensors import create, env, root, runtime

app = """import QtQuick
import Quickshell
import qs.services.deferred
import qs.modules.common
ShellRoot {
    id: kit
    property int request: 0
    Component.onCompleted: request = CavaService.subscribe(50)
    function check(ok, message) {
        if (!ok) { console.error("FAIL", message); Qt.exit(1); throw Error(message) }
    }
    Timer {
        property int step: 0
        interval: 550
        running: true
        repeat: true
        onTriggered: {
            const c = CavaService
            switch (++step) {
            case 1:
                kit.check(c.audioSignalActive && c.points.length === 50 && c.frameAverage === 8, "frame")
                c.unsubscribe(kit.request)
                break
            case 2:
                kit.request = c.subscribe(50)
                break
            case 3:
                kit.check(c.audioSignalActive, "short hide")
                c.unsubscribe(kit.request)
                break
            case 5:
                kit.check(!c.active, "hidden")
                kit.request = c.subscribe(50)
                break
            case 6:
                kit.check(c.points.length === 50 && c.framePeak === 9, "reopened")
                Config.blocked = ["test"]
                break
            case 7:
                kit.check(c._sourceUnavailable && c.points.length === 0 && !c.audioSignalActive, "filtered")
                Config.blocked = []
                break
            case 9:
                kit.check(c.audioSignalActive && c.framePeak === 10, "unblocked")
                c.unsubscribe(kit.request)
                break
            case 11:
                console.log("PASS lifecycle")
                Qt.quit()
            }
        }
    }
}
"""


def test(source):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        for path, body in {
            'modules/common/Directories': 'readonly property string accelPath: Quickshell.env("INIR_ACCEL")',
            'modules/common/Config': 'property var blocked: []; property var options: ({appearance:{cava:{blockedApps:blocked}}})',
            'modules/common/functions/FileUtils': 'function trimFileProtocol(url) {return String(url).replace("file://","")}',
            'modules/common/functions/ShellExec': 'function parentBoundArgs(args) {return [Quickshell.env("INIR_CLI"),"__parent-bound",String(Quickshell.processId),...args]}',
            'services/Pipewire': 'property var links: ({values: []})',
            'services/Audio': 'property var outputAppNodes: []; property var rawSink: null',
            'services/SystemInfo': 'function runtimeHas(args) {return true}',
            'services/MprisController': 'property var activePlayer: null; signal trackChanged()',
            'services/YtMusic': 'property bool isPlaying: false; property string currentVideoId: ""',
        }.items():
            create(d / (path + '.qml'), 'pragma Singleton\nimport QtQuick\nimport Quickshell\nSingleton { ' + body + ' }\n')
        service = 'services/deferred/CavaService.qml'
        create(d / service, (source / service).read_text().replace('import Quickshell.Services.Pipewire', ''))
        create(d / 'shell.qml', app)
        create(d / 'scripts/lib/accel-run', r"""#!/bin/sh
[ "$1" = cava-config ] && [ "$8" = '[]' ] || exit 1
printf '[general]\nbars = %s\n' "$5" > "$2"
printf 'CAVA_CONFIG\n'
cat "$2"
""")
        create(d / 'bin/cava', r"""#!/bin/bash
set -eu
[[ $PIPEWIRE_PROPS == *'node.dont-reconnect = true'* && $1 == -p && -f $2 ]]
echo "$$" >> "$HOME/starts"
level=$((7 + $(wc -l < "$HOME/starts")))
for ((i=0;i<50;i++)); do printf '%d;' "$level"; done
printf '\n'
exec sleep 10
""")
        helper = d / '.local/share/iris-lothe/cava/run'
        helper.parent.mkdir(parents=True)
        shutil.copy(Path(__file__).parent / 'cava/run', helper)
        result = sp.run([runtime / 'bin/qs', '--no-color', '-p', d / 'shell.qml'],
                        env=env(d), stdout=sp.PIPE, stderr=sp.STDOUT, text=True, timeout=12)
        print(result.stdout)
        assert result.returncode == 0 and 'qml: PASS lifecycle' in result.stdout
        assert not re.search('FAIL|Error|Binding loop|Unable to assign', result.stdout, re.I)
        starts = (d / 'starts').read_text().splitlines()
        assert len(starts) == 3 and all(not Path('/proc', pid).exists() for pid in starts)
        print('PASS frames, hide, teardown, filter, resume and PATH fallback')


if __name__ == '__main__':
    test(Path(sys.argv[1]) if len(sys.argv) > 1 else root)
