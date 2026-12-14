"""Optional performance patches for known iNiR services, separate from the Hub."""
from datetime import datetime
from pathlib import Path
import hashlib
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
ROOT = Path.home() / '.config/quickshell/inir'
# Exact source and output. A new official implementation takes precedence.
HASHES = {
    'services/Privacy.qml': (
        '3a3ebdabc3c7eb199a2be7ac4f69cec1dd7344c4775b457cccfb4bc31ce96e79',
        '241cbb81c1854ca0036792f74e39c89e4763be731fd9caba08d2e71f86ae0794'),
    'services/ResourceUsage.qml': (
        '99faf02798a60b206414dc93891c5c4337fec95615109ddec88fd207fb9fb23f',
        '007ffa6933b58f56bd8803be16f58498474faf5c3980e0fc28831d71d53896de'),
    'services/deferred/CavaService.qml': (
        'e5b18e6a26ad57d194527d011dbe9187c06e758cde138df2f7e3a25320d953e4',
        '0add685567bb5990d6c7bf43cbe77d533deb8a36fa5309f2a4e89b5621cd40da'),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sync(mode, atomic):
    manifest = ROOT / '.inir-manifest'
    if not manifest.is_file():
        return 0
    lines = set(manifest.read_text().splitlines())
    changes = {}
    for name, (original, patched) in HASHES.items():
        path = ROOT / name
        if f'{name}:{original}' not in lines or path.resolve() != path or not path.is_file():
            continue
        before = path.read_bytes()
        current = digest(before)
        if current not in (original, patched):
            print('Se conserva la edición local de', name)
            continue
        target = original if mode == 'restore' else patched
        if current != target:
            changes[name] = (before, target)
    if not changes or mode == 'status':
        return 3 if changes else 0

    with tempfile.TemporaryDirectory() as folder:
        stage = Path(folder)
        cmd = ['git', 'apply', '--no-index']
        if mode == 'restore':
            cmd.append('--reverse')
        for name, (before, _) in changes.items():
            (stage / name).parent.mkdir(parents=True, exist_ok=True)
            (stage / name).write_bytes(before)
            cmd.append('--include=' + name)
        subprocess.run([*cmd, BASE / '150-sensors.patch', BASE / '160-cava.patch'], cwd=stage, check=True)
        after = {name: (stage / name).read_bytes() for name in changes}

    for name, (_, target) in changes.items():
        if digest(after[name]) != target:
            raise RuntimeError('No coincide el parche de ' + name)
    if mode == 'check':
        return 0
    now = datetime.now()
    backup = Path.home() / 'work/_backups' / now.strftime('%Y-%m/iris-lothe/sensors-%Y%m%d-%H%M%S-%f')
    backup.mkdir(parents=True, mode=0o700)
    done = []
    try:
        for name, (before, _) in changes.items():
            path = ROOT / name
            (backup / name).parent.mkdir(parents=True, exist_ok=True)
            (backup / name).write_bytes(before)
            if path.resolve() != path or path.read_bytes() != before:
                raise RuntimeError('Cambió el servicio ' + name)
            atomic(path, after[name])
            done.append(name)
            if path.read_bytes() != after[name]:
                raise RuntimeError('La copia difiere en ' + name)
    except BaseException:
        for name in reversed(done):
            path = ROOT / name
            if path.resolve() == path and path.read_bytes() == after[name]:
                atomic(path, changes[name][0])
        raise
    print('Copia anterior de los servicios en', backup)
    return 0
