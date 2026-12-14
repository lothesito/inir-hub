"""Replay only local iRiS UI edits on top of a complete, installed Hub release."""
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
    FILES += (STAGE, 'components/IrisBubbleFace.qml', 'bar/island/IslandWorkspaces.qml', 'dock/IrisDock.qml', 'bar/IrisBar.qml')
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


def snapshot(path):
    return {name: (path / name).read_bytes() for name in FILES}


def patch(stage):
    if (stage / STAGE).is_file():
        # The native lens already loads only its chosen effect. Keep that implementation.
        patches = ('177-gallery.patch', '40-idle.patch', '177-island.patch', '50-glass.patch',
                   '177-blur.patch', '70-controls.patch', '90-icons.patch', '100-vitals.patch',
                   '110-workspaces.patch', '120-dock.patch', '130-joins.patch')
    else:
        patches = ('10-geometry.patch', '20-cards.patch', '30-clock.patch', '40-idle.patch',
                   '50-glass.patch', '60-blur.patch', '70-controls.patch', '80-clock-open.patch',
                   '90-icons.patch')
    for file in patches:
        cmd = ['git', 'apply', '--no-index', '-p3']
        def fits(*options):
            return subprocess.run([*cmd, '--check', *options, BASE / file],
                                  cwd=stage, stderr=subprocess.PIPE).returncode == 0
        if fits('--reverse'):
            continue
        if file == '10-geometry.patch' and 'width: Math.max(0, sheetFlick.width - Math.round(10 * root.d))' in (
                stage / 'edit/IrisEditBar.qml').read_text():
            continue
        subprocess.run([*cmd, BASE / file], cwd=stage, check=True)


def install(source, target, before, after, restore=False, previous=None):
    stamp = date.today().strftime('%Y-%m')
    backup = HOME / 'work/_backups' / stamp / 'iris-lothe' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup.mkdir(parents=True, mode=0o700)
    for name in FILES:
        (backup / name).parent.mkdir(exist_ok=True)
        (backup / name).write_bytes((previous or before)[name])
    if RECORD.is_file():
        shutil.copy2(RECORD, backup / RECORD.name)
    if snapshot(target) != before or source.resolve() != PLUGIN:
        raise RuntimeError('La instalación cambió durante la comprobación. Se aplaza el ajuste.')
    done = []
    try:
        for name in (reversed(FILES) if restore else FILES):
            if before[name] != after[name]:
                atomic(target / name, after[name])
                done.append(name)
        if snapshot(target) != after:
            raise RuntimeError('No se pudo verificar la copia instalada.')
        if restore:
            RECORD.unlink(missing_ok=True)
        else:
            atomic(RECORD, json.dumps(dict(backup=str(backup), files={
                name: digest(after[name]) for name in FILES})).encode())
    except BaseException:
        for name in reversed(done):
            if (target / name).read_bytes() == after[name]:
                atomic(target / name, before[name])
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
        if LINK.resolve() != PLUGIN or PLUGIN.resolve() != PLUGIN:
            raise RuntimeError('iRiS usa otra instalación. Se conserva intacta.')
        if any((PLUGIN / name).resolve() != PLUGIN / name for name in FILES):
            raise RuntimeError('Los archivos de iRiS son enlaces. Se conservan intactos.')
        before = snapshot(PLUGIN)
        saved = json.loads(RECORD.read_text()) if RECORD.is_file() else {}
        if mode == 'status':
            return 0 if saved.get('files') == {k: digest(v) for k, v in before.items()} else 3
        if mode == 'restore':
            if not saved:
                return
            if {k: digest(v) for k, v in before.items()} != saved['files']:
                raise RuntimeError('El Hub o el usuario ya cambió los archivos. No se sobrescriben.')
            install(LINK, PLUGIN, before, snapshot(Path(saved['backup'])), restore=True)
            return
        with tempfile.TemporaryDirectory(dir=STATE) as tmp:
            stage = Path(tmp)
            # An upgrade can change an existing hunk. Replay from the originals only
            # when every previously patched file still matches our saved installation.
            previous = before.copy()
            old = saved.get('files', {})
            if old and set(old) <= set(FILES) and all(digest(before[k]) == v for k, v in old.items()):
                for key in old:
                    previous[key] = (Path(saved['backup']) / key).read_bytes()
            for name, data in previous.items():
                (stage / name).parent.mkdir(exist_ok=True)
                (stage / name).write_bytes(data)
            patch(stage)
            after = snapshot(stage)
            if before == after:
                print('iRiS ya contiene los ajustes.')
                return
            subprocess.run([sys.executable, BASE / 'test_gallery.py', stage / 'edit'], check=True, timeout=10,
                           env={**os.environ, 'TMPDIR':tmp})
            tests = ('test_idle.py', 'test_glass.py', 'test_blur.py', 'test_controls.py', 'test_open.py', 'test_icons.py')
            if (stage / STAGE).is_file():
                tests += ('test_vitals.py', 'test_workspaces.py', 'test_dock.py', 'test_joins.py')
            for test in tests:
                subprocess.run([sys.executable, BASE / test, stage], check=True, timeout=10,
                               env={**os.environ, 'TMPDIR':tmp})
            if mode == 'check':
                print('Cambios compatibles sin instalar.')
                return
            install(LINK, PLUGIN, before, after, previous=previous)
            print('Ajustes de iRiS instalados.')


if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] not in ('check', 'apply', 'restore', 'status'):
        sys.exit('overlay.py {check|apply|restore|status}')
    sys.exit(run(sys.argv[1]))
