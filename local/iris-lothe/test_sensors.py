"""Exercise the patched iNiR services using a temporary shell, synthetic inputs."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
import time


H = Path.home()
runtime = H / '.local/share/inir/runtime/current'
root = H / '.config/quickshell/inir'


def create(p, s):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s)
    if s.startswith('#!'):
        p.chmod(0o700)


def setup(d, source):
    for path, body in {
        'modules/common/Directories': 'readonly property string accelPath: Quickshell.env("INIR_ACCEL")',
        'modules/common/Config': 'property bool ready: true; property int period: 3000; property bool gpu: true; readonly property var options: ({resources:{monitorGpu:gpu,updateInterval:period}})',
        'modules/common/Plugins': 'property string active: "iris"; function flag(f,k){return true}',
        'modules/common/functions/ShellExec': """function parentBoundArgs(args) { return [Quickshell.env("INIR_CLI"),"__parent-bound",String(Quickshell.processId),...args] }""",
        'services/NiriService': 'property var casts: []; property var windows: []',
        'services/DeviceEvents': 'property bool udevAvailable: true; signal videoDevicesChanged()',
    }.items():
        create(
            d / (path + '.qml'),
            'pragma Singleton\nimport QtQuick\nimport Quickshell\nSingleton { ' + body + ' }\n',
        )
    for name in ('ResourceUsage', 'Privacy'):
        s = (source / 'services' / (name + '.qml')).read_text()
        if name == 'Privacy':
            s = s.replace('import Quickshell.Services.Pipewire', '').replace(
                'Pipewire.links?.values ?? []', '[]'
            )
            s = s.replace('/dev/video', str(d / 'video'))
        else:
            s = s.replace(
                '    function _readNvidia(parts: var): void {',
                '    property int samples: 0\n    function _readNvidia(parts: var): void {\n        root.samples++;',
            )
            # Simulate a primary device without reading the host's GPU topology.
            s = s.replace(
                'if [[ $# == 1 && -r "$gpu/boot_vga" && $(<"$gpu/boot_vga") == 1 ]]; then', 'if true; then'
            )
        create(d / 'services' / (name + '.qml'), s)
    create(
        d / 'scripts/lib/accel-run',
        """#!/bin/sh
if test "$1" = detect-sensors; then
    printf 'gpuDevice:/fake/0000:01:00.0\\ngpuVendor:0x10de\\n'
else
    echo scan >> "$HOME/scans"
    if test -f "$HOME/use"; then echo '{"hasCamera":true,"apps":["test-app"]}'
    else echo '{"hasCamera":true,"apps":[]}'; fi
fi
""",
    )
    create(
        d / 'bin/nvidia-smi',
        """#!/bin/sh
echo "$*" >> "$HOME/queries"
case "$*" in
  *--loop-ms=*)
    if test -f "$HOME/hang"; then exec sleep 9; fi
    echo 'diagnostic'
    echo '26, 58, 2048, 16384, 31.5, 1000, 7001'
    exec sleep 9;;
  *) echo '11, 55, 1024, 16384, 21, 711, 7001';;
esac
""",
    )


def env(d):
    (d / 'run').mkdir(mode=0o700)
    return dict(
        HOME=str(d),
        PATH=str(d / 'bin') + ':/usr/bin',
        LANG='C.UTF-8',
        XDG_RUNTIME_DIR=str(d / 'run'),
        QT_QPA_PLATFORM='offscreen',
        QT_QUICK_BACKEND='software',
        QML_DISABLE_DISK_CACHE='1',
        QS_DISABLE_CRASH_HANDLER='1',
        INIR_DISABLE_HOT_RELOAD='1',
        QML_IMPORT_PATH=str(runtime / 'qml'),
        QT_PLUGIN_PATH=str(runtime / 'plugins'),
        LD_LIBRARY_PATH=str(runtime / 'lib'),
        INIR_CLI=str(H / '.local/share/inir/cli/inir'),
        INIR_ACCEL=str(d / 'scripts/lib/accel-run'),
    )


head = """import QtQuick
import Quickshell
import Quickshell.Io
import qs.services
import qs.modules.common
ShellRoot {
    id: kit
    Component.onCompleted: { ResourceUsage.keepAlive(kit); console.log("starting",Privacy.hasCamera) }
"""
app = (
    head
    + """
    Process { id: change }
    function check(ok, label) {
        if (!ok) {
            console.error("FAIL",label, Privacy.hasCamera, ResourceUsage._streamNvidia, ResourceUsage.gpuUsage)
            Qt.exit(1)
            throw Error(label)
        }
    }
    Timer {
        property int step: 0
        interval: 650
        running: true
        repeat: true
        onTriggered: {
            switch (step++) {
            case 0:
                kit.check(Privacy.hasCamera && !Privacy.cameraActive, "camera idle")
                kit.check(ResourceUsage.gpuUsage === 0.26 && ResourceUsage.gpuTemp === 58 && ResourceUsage.gpuMemoryUsedGb === 2 && ResourceUsage.gpuMemoryTotalGb === 16 && ResourceUsage.gpuPower === 31.5 && ResourceUsage.gpuCoreClockMhz === 1000 && ResourceUsage.gpuMemoryClockMhz === 7001, "seven fields")
                change.exec(["touch",Quickshell.env("HOME")+"/use"])
                DeviceEvents.videoDevicesChanged()
                break
            case 1:
                kit.check(Privacy.cameraActive && Privacy.cameraApps[0] === "test-app", "open")
                change.exec(["rm",Quickshell.env("HOME")+"/use"])
                DeviceEvents.videoDevicesChanged()
                break
            case 2:
                kit.check(!Privacy.cameraActive,"close")
                DeviceEvents.videoDevicesChanged()
                Config.period = 1600
                break
            case 3:
                kit.check(!Privacy.cameraActive,"refresh")
                change.exec(["touch",Quickshell.env("HOME")+"/use"])
                DeviceEvents.videoDevicesChanged()
                ResourceUsage._pollGpu()
                break
            case 4:
                kit.check(Privacy.cameraActive,"hotplug")
                kit.check(ResourceUsage.samples === 2,"interval change")
                DeviceEvents.udevAvailable = false
                Config.gpu = false
                kit.check(!ResourceUsage.gpuPollingAllowed,"stop on disable")
                change.exec(["touch",Quickshell.env("HOME")+"/hang"])
                break
            case 5:
                kit.check(!ResourceUsage.gpuPollingAllowed && ResourceUsage.gpuTemp === 0, "disabled")
                kit.check(Privacy.hasCamera,"udev fallback")
                Config.gpu = true
                ResourceUsage._pollGpu()
                change.exec(["chmod","-x",Directories.accelPath])
                DeviceEvents.videoDevicesChanged()
                break
            case 7:
                kit.check(Privacy._cameraLegacy && !Privacy.hasCamera,"missing helper")
                Config.ready = false
                break
            case 9:
                kit.check(!Privacy.cameraActive && !Privacy.hasCamera,"privacy stop")
                kit.check(!ResourceUsage._streamNvidia && ResourceUsage.gpuUsage === 0.11,"timeout fallback")
                ResourceUsage.stop()
                console.log("PASS sensors")
                Qt.quit()
            }
        }
    }
}
"""
)


def run(source):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        setup(d, source)
        create(d / 'shell.qml', app)
        p = sp.run(
            [runtime / 'bin/qs', '--no-color', '-p', d / 'shell.qml'],
            env=env(d),
            stdout=sp.PIPE,
            stderr=sp.STDOUT,
            text=True,
            timeout=12,
        )
        print(p.stdout)
        assert (
            p.returncode == 0
            and 'qml: PASS' in p.stdout
            and not re.search(
                r'Error|binding loop|Unable to assign|ReferenceError|not defined', p.stdout, re.I
            )
        )
        queries = (d / 'queries').read_text().splitlines()
        assert len(queries) >= 4 and '--loop-ms=3000' in queries[0]
        assert '--loop-ms=1600' in queries[1] and '--loop-ms=' not in queries[-1]
        assert len((d / 'scans').read_text().splitlines()) >= 4


def camera_events(source, broken=False):
    """Observe real opens on private files. Only the test process can be a camera holder."""
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        setup(d, source)
        e = env(d)
        a, b = d / 'video0', d / 'video1'
        a.touch()
        create(d / 'shell.qml', """import QtQuick
import Quickshell
import Quickshell.Io
import qs.services
import qs.modules.common
ShellRoot {
    Component.onCompleted: console.log("initial", Privacy.hasCamera)
    IpcHandler {
        target: "fixture"
        function hotplug(): void { DeviceEvents.videoDevicesChanged() }
        function disable(): void { Config.ready = false }
        function done(): void { Qt.quit() }
    }
    Timer { running: true; interval: 20000; onTriggered: Qt.exit(1) }
}""")
        create(d / 'scripts/lib/accel-run', f"""#!/bin/sh
echo scan >> "$HOME/scans"
apps=
for fd in /proc/{os.getpid()}/fd/*; do
    if test "$fd" -ef "$HOME/video0"; then apps="$apps,\\"a\\""; fi
    if test "$fd" -ef "$HOME/video1"; then apps="$apps,\\"b\\""; fi
done
printf '{{"hasCamera":true,"apps":[%s]}}\\n' "${{apps#,}}"
""")
        if broken:
            # A monitor that dies after its acknowledgement must restore polling.
            create(d / 'bin/inotifywait', """#!/bin/sh
echo 'Watches established.' >&2
sleep 0.4
exit 1
""")
        cmd = [runtime / 'bin/qs', '--no-color', '-p', d / 'shell.qml']

        def call(target, method):
            return sp.check_output([*cmd, 'ipc', 'call', target, method], env=e, timeout=2, text=True)

        def scans():
            return len((d / 'scans').read_text().splitlines()) if (d / 'scans').exists() else 0

        def wait_for(check, limit=2):
            deadline = time.monotonic() + limit
            while not check():
                assert time.monotonic() < deadline, (check, scans(), log.read_text())
                time.sleep(0.05)

        def expect(*apps):
            wait_for(lambda: set(json.loads(call('privacy', 'status'))['camera']) == set(apps))

        log = d / 'session.log'
        with log.open('w') as out, sp.Popen(cmd, env=e, stdout=out, stderr=sp.STDOUT) as p:
            try:
                wait_for(lambda: scans() >= 2)
                if broken:
                    time.sleep(0.6)
                    n = scans()
                    assert n == 2, 'failed monitor repeatedly relaunched'
                    with a.open():
                        wait_for(lambda: scans() > n, 6.5)
                        expect('a')
                else:
                    n = scans()
                    time.sleep(5.4)
                    assert scans() == n, 'unexpected idle scan'
                    with a.open():
                        expect('a')
                        b.touch()
                        call('fixture', 'hotplug')
                        wait_for(lambda: scans() >= n + 3)
                        with b.open():
                            expect('a', 'b')
                        expect('a')
                    expect()
                    n = scans()
                    for _ in range(12):
                        with a.open():
                            pass
                    time.sleep(0.8)
                    assert scans() == n + 1, 'burst should trigger a single scan'
                    with b.open():
                        expect('b')
                        call('fixture', 'disable')
                        expect()
                    time.sleep(0.4)
                    assert scans() == n + 2, 'stopped monitor still scanning'
            finally:
                if p.poll() is None:
                    call('fixture', 'done')
                code = p.wait(timeout=3)
                assert code == 0, log.read_text()
        assert not re.search('Error|binding loop|Unable to assign', log.read_text(), re.I), log.read_text()
        print('PASS camera', 'monitor failure' if broken else 'idle, hotplug, holders, burst, disable')


if __name__ == '__main__':
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else root
    run(source)
    camera_events(source, broken=True)
    if shutil.which('inotifywait', path='/usr/bin'):
        camera_events(source)
