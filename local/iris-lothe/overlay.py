"""Apply local iRiS changes and version-checked iNiR sensor patches."""
from datetime import date, datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import sensors

HOME = Path.home()
BASE = Path(__file__).resolve().parent
STATE = HOME / '.local/state/iris-lothe'
PLUGIN = HOME / '.local/share/inir/plugins/iris'
LINK = HOME / '.config/quickshell/inir/modules/iris'
FILES = ('edit/IrisThemeCard.qml', 'edit/IrisEditBar.qml', 'bar/IrisIsland.qml',
         'components/IrisMorphSurface.qml', 'components/IrisPulse.qml', 'components/IrisVisualizer.qml',
         'field/IrisField.qml', 'field/IrisGlassSource.qml', 'widgets/IrisWidgetFace.qml',
         'control/IrisQuickPanel.qml', 'control/IrisControlGrid.qml', 'pieces/IrisPieces.qml')
# The Hub moved the wallpaper preview into a separate component in 2.33.177.
STAGE = 'edit/IrisThemeStage.qml'
if (PLUGIN / STAGE).is_file():
    FILES += (STAGE, 'components/IrisBubbleFace.qml', 'bar/island/IslandWorkspaces.qml', 'dock/IrisDock.qml', 'bar/IrisBar.qml', 'bar/island/IslandActivityPage.qml',
              'components/IrisArtwork.qml', 'IrisConfigSchema.qml', 'settings/IrisOptions.qml', 'stage/IrisCardContent.qml',
              'stage/IrisStage.qml', 'bar/island/IslandDesktopPage.qml', 'widgets/IrisVitalsFace.qml', 'components/qmldir')
# Empty backup entries denote assets absent from the Hub package.
ADDITIONS = ('components/IrisAgentMonitor.qml', 'components/IrisAgentSpark.qml',
             'components/IrisAgentPanel.qml', 'components/iris_agents.py',
             'components/IrisAgentsGlyph.qml', 'components/agent-claude.svg',
             'components/agent-codex.svg', 'components/agent-opencode.svg') if (PLUGIN / STAGE).is_file() else ()
# Each optional desktop widget can be updated separately from the family.
LANES = 'workspaces/WorkspaceLanes.qml'
TRAFFIC = 'net-traffic/Traffic.qml'
NETWORK_JS = 'net-traffic/traffic.js'
WIDGET_PATCHES = {LANES: '140-lanes.patch', TRAFFIC: '230-traffic.patch'}
RECORD = STATE / 'current.json'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
    try:
        if path.exists():
            shutil.copymode(path, tmp)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def snapshot(path, names=FILES):
    return {name: (path / name).read_bytes() for name in names}


def installed(bundle=None):
    if LINK.resolve() != PLUGIN:
        raise RuntimeError('iRiS usa otra instalación. Se conserva intacta.')
    paths = {name: PLUGIN / name for name in ADDITIONS + FILES}
    for name in (*WIDGET_PATCHES, NETWORK_JS) if bundle else WIDGET_PATCHES:
        path = HOME / '.config/inir/widgets' / name
        if path.is_file():
            paths[name] = path
    if any(path.resolve() != path for path in paths.values()):
        raise RuntimeError('Los archivos son enlaces. Se conservan intactos.')
    return paths


def read_files(paths):
    files = {}
    for name, path in paths.items():
        if name in ADDITIONS and not path.exists():
            files[name] = b""
        else:
            files[name] = path.read_bytes()
            if name in ADDITIONS and not files[name]:
                raise RuntimeError(f"Empty file already exists: {name}")
    return files


def write_file(name, path, data):
    if name in ADDITIONS and not data:
        path.unlink(missing_ok=True)
    else:
        atomic(path, data)


def patch(stage):
    if (stage / STAGE).is_file():
        # The native lens already loads only its chosen effect. Keep that implementation.
        patches = ('177-gallery.patch', '40-idle.patch', '177-island.patch', '50-glass.patch',
                   '177-blur.patch', '70-controls.patch', '90-icons.patch', '100-vitals.patch',
                   '110-workspaces.patch', '120-dock.patch', '130-joins.patch', '170-playback.patch',
                   '180-camera.patch', '190-microphone.patch', '200-artwork.patch', '210-orbit.patch',
                   '220-device.patch', '240-hidden-vitals.patch', '250-trends.patch', '260-agents.patch')
    else:
        patches = ('10-geometry.patch', '20-cards.patch', '30-clock.patch', '40-idle.patch',
                   '50-glass.patch', '60-blur.patch', '70-controls.patch', '80-clock-open.patch',
                   '90-icons.patch')
    patches += tuple(file for name, file in WIDGET_PATCHES.items() if (stage / name).is_file())
    for file in patches:
        cmd = ['git', 'apply', '--no-index', '-p2' if file in WIDGET_PATCHES.values() else '-p3']
        def fits(*options):
            return subprocess.run([*cmd, '--check', *options, BASE / file],
                                  cwd=stage, stderr=subprocess.PIPE).returncode == 0
        if fits('--reverse'):
            continue
        if file == '10-geometry.patch' and 'width: Math.max(0, sheetFlick.width - Math.round(10 * root.d))' in (
                stage / 'edit/IrisEditBar.qml').read_text():
            continue
        subprocess.run([*cmd, BASE / file], cwd=stage, check=True)


def install(paths, before, after, restore=False, previous=None, bundle=None):
    stamp = date.today().strftime('%Y-%m')
    backup = HOME / 'work/_backups' / stamp / 'iris-lothe' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup.mkdir(parents=True, mode=0o700)
    for name in paths:
        (backup / name).parent.mkdir(exist_ok=True)
        (backup / name).write_bytes((previous or before)[name])
    if RECORD.is_file():
        shutil.copy2(RECORD, backup / RECORD.name)
    if installed(bundle) != paths or read_files(paths) != before:
        raise RuntimeError('La instalación cambió durante la comprobación. Se aplaza el ajuste.')
    done = []
    try:
        for name in (reversed(paths) if restore else paths):
            if before[name] != after[name]:
                write_file(name, paths[name], after[name])
                done.append(name)
        if installed(bundle) != paths or read_files(paths) != after:
            raise RuntimeError('No se pudo verificar la copia instalada.')
        if restore:
            RECORD.unlink(missing_ok=True)
        else:
            atomic(RECORD, json.dumps(dict(backup=str(backup), files={
                name: digest(after[name]) for name in paths})).encode())
    except BaseException:
        for name in reversed(done):
            if read_files({name: paths[name]})[name] == after[name]:
                write_file(name, paths[name], before[name])
        raise
    print('Copia anterior en', backup)


def run(mode):
    os.umask(0o077)
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / 'lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if mode == 'apply' and (STATE / 'disabled').exists():
            print('Ajustes locales en pausa.')
            return
        store = STATE / 'forks.json'
        bundle = json.loads(store.read_bytes()) if store.exists() else None
        if (STATE / 'forks-enabled').exists() and not bundle:
            raise RuntimeError('No verified forks yet')
        if mode == 'restore-sensors':
            return sensors.sync('restore', atomic, bundle)
        paths = installed(bundle)
        before = read_files(paths)
        saved = json.loads(RECORD.read_text()) if RECORD.is_file() else {}
        old = saved.get('files', {})
        hashes = {k: digest(v) for k, v in before.items()}
        if mode == 'guard':
            if bundle:
                for name, value in hashes.items():
                    if value not in (old.get(name), bundle['hub'][name][0]):
                        raise RuntimeError('Unrecognized local file: ' + name)
                sensors.sync('check', atomic, bundle)
            return
        if mode == 'status':
            if bundle and any(h != bundle['hub'][n][1] for n, h in hashes.items()):
                return 3
            return sensors.sync(mode, atomic, bundle) if old == hashes else 3
        if mode == 'restore':
            if not saved:
                return sensors.sync(mode, atomic, bundle)
            if hashes != old:
                raise RuntimeError('El Hub o el usuario ya cambió los archivos. No se sobrescriben.')
            sources = snapshot(Path(saved['backup']), paths)
            sensors.sync(mode, atomic, bundle)
            install(paths, before, sources, restore=True, bundle=bundle)
            return
        with tempfile.TemporaryDirectory(dir=STATE) as tmp:
            stage = Path(tmp)
            # The Hub can replace the family or any widget independently.
            # Reuse the originals of every package that still matches its record.
            previous = before.copy()
            widgets = set(WIDGET_PATCHES) | {NETWORK_JS}
            groups = [old.keys() - widgets - set(ADDITIONS)]
            # A Hub reinstall can replace just the original files, leaving these behind.
            for name in ADDITIONS:
                if before[name] and hashes[name] != old.get(name):
                    raise RuntimeError(f"Local file conflict: {name}")
                previous[name] = b""
            groups.extend({name} for name in old.keys() & widgets)
            for group in groups:
                if group and group <= hashes.keys() and all(hashes[k] == old[k] for k in group):
                    previous.update(snapshot(Path(saved['backup']), group))
            for name, data in previous.items():
                (stage / name).parent.mkdir(exist_ok=True)
                if bundle:
                    source, target = bundle['hub'][name]
                    if digest(data) != source:
                        raise RuntimeError('Unexpected original: ' + name)
                    (stage / name).write_bytes(sensors.read_blob(STATE / 'blobs', target))
                elif name not in ADDITIONS:
                    (stage / name).write_bytes(data)
            if not bundle:
                patch(stage)
            after = snapshot(stage, paths)
            if before == after and old == hashes:
                print('iRiS ya contiene los ajustes.')
                return sensors.sync(mode, atomic, bundle)
            subprocess.run([sys.executable, BASE / 'test_gallery.py', stage / 'edit'], check=True, timeout=10,
                           env={**os.environ, 'TMPDIR':tmp})
            tests = ('test_idle.py', 'test_glass.py', 'test_blur.py', 'test_controls.py', 'test_open.py', 'test_icons.py')
            if (stage / STAGE).is_file():
                tests += ('test_vitals.py', 'test_workspaces.py', 'test_dock.py', 'test_joins.py')
            for test in tests:
                subprocess.run([sys.executable, BASE / test, stage], check=True, timeout=10,
                               env={**os.environ, 'TMPDIR':tmp})
            if LANES in paths:
                subprocess.run([sys.executable, BASE / 'test_icons.py', stage / LANES], check=True, timeout=10,
                               env={**os.environ, 'TMPDIR':tmp})
            if mode == 'check':
                sensors.sync(mode, atomic, bundle)
                print('Cambios compatibles sin instalar.')
                return
            if bundle:
                sensors.sync('check', atomic, bundle)
            install(paths, before, after, previous=previous, bundle=bundle)
            sensors.sync(mode, atomic, bundle)
            print('Ajustes de iRiS instalados.')


if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] not in ('check', 'apply', 'restore', 'status', 'guard', 'restore-sensors'):
        sys.exit('overlay.py {check|apply|restore|status|guard|restore-sensors}')
    sys.exit(run(sys.argv[1]))
