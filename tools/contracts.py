"""Offline checks for Hub packages. Run from any directory with Python 3."""
import ast
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
LISTING = json.loads((ROOT / 'schema/hub.schema.json').read_text())
FIELDS = LISTING['properties']
NOTES = FIELDS['changes']['additionalProperties']
NATIVE = {'components': 'plugin', 'designs': 'plugin', 'families': 'plugin',
          'themes': 'theme', 'iris-themes': 'theme', 'webapps': 'manifest', 'widgets': 'widget'}


def local(folder, path):
    if not isinstance(path, str) or not path or Path(path).is_absolute() or '..' in Path(path).parts:
        return False
    node = folder
    for part in Path(path).parts:
        node = node / part
        if node.is_symlink():
            return False
    return node.is_file()


def manifests(item):
    names = ('hub.json', NATIVE[item.parent.name] + '.json')
    if not all(local(item, n) for n in names):
        raise ValueError('missing or linked manifest')
    return tuple(json.loads((item / n).read_text()) for n in names)


def version(text):
    if not isinstance(text, str) or not re.fullmatch(FIELDS['version']['pattern'], text):
        raise ValueError(f'invalid version {text!r}')
    return tuple(map(int, text.split('.')))


def release(previous, hub):
    if version(hub['version']) <= version(previous['version']):
        yield 'increase the published version'
    if hub['version'] not in hub.get('changes', {}):
        yield 'missing release note for this version'


def luminance(hex_value):
    def linear(i):
        c = int(hex_value[i:i+2], 16) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return sum(weight * linear(i) for weight, i in zip((0.2126, 0.7152, 0.0722), (1, 3, 5)))


def contrast(a, b):
    lo, hi = sorted(map(luminance, (a, b)))
    return (hi + .05) / (lo + .05)


def palette(theme, original=None):
    template = json.loads((ROOT / 'templates/theme/theme.json').read_text())
    for role in template:
        if role.startswith('m3') and not re.fullmatch('#[a-fA-F0-9]{6}', theme.get(role, '')):
            yield f'missing or malformed colour {role}'
            return
    for key in template:
        if not key.startswith('m3on'):
            continue
        pair = 'm3' + key[4].lower() + key[5:]
        if pair not in template:
            continue
        score = contrast(theme[key], theme[pair])
        minimum = 3 if key.endswith('Variant') else 4.5
        if original and key in original and pair in original:
            minimum = min(minimum, contrast(original[key], original[pair]))
        if score < minimum:
            yield f'insufficient contrast {key} / {pair}'


def check(item, hub, native, original=None):
    kind, name = item.parent.name, item.name
    current = version(hub['version'])
    if set(LISTING['required']) - set(hub) or set(hub) - set(FIELDS):
        yield 'missing or unknown listing field'
    for tag, notes in hub.get('changes', {}).items():
        if (version(tag) > current or not isinstance(notes, list) or not NOTES['minItems'] <= len(notes) <= NOTES['maxItems']
                or not all(isinstance(n, str) and n.strip() and len(n) <= NOTES['items']['maxLength'] for n in notes)):
            yield f'invalid release notes for {tag}'
    if not re.fullmatch('[a-z0-9-]{3,48}', name) and kind != 'families':
        yield 'invalid item id'
    if (not FIELDS['summary']['minLength'] <= len(hub['summary']) <= FIELDS['summary']['maxLength']
            or len(hub.get('description', '')) > FIELDS['description']['maxLength']):
        yield 'invalid catalogue listing length'
    if 'preview' not in hub and NATIVE[kind] != 'theme':
        yield 'missing preview'
    if 'preview' in hub and not local(item, hub['preview']):
        yield 'missing or unsafe preview'
    elif 'preview' in hub and (item / hub['preview']).stat().st_size >= 700 * 1024:
        yield 'oversized preview'
    if NATIVE[kind] != 'theme' and native.get('version') != hub['version']:
        yield 'native version differs from hub.json'
    if kind in ('themes', 'iris-themes', 'designs') and hub.get('permissions'):
        yield 'visual packages cannot request permissions'
    if NATIVE[kind] == 'plugin':
        if hub.get('provides') != 'modules/' + name or native['kind'] != {
                'designs': 'design', 'components': 'component', 'families': 'family'}[kind]:
            yield 'wrong plugin binding'
        parts = native.get('parts', {})
        if kind == 'components' and not parts.get('panel') and not local(item, native.get('choices', {}).get('run')):
            yield 'missing panel or setup command'
        if kind == 'designs' and (set(parts) - {'preview','islandFace','insignia'}
                or native.get('families') != ['iris'] or hub.get('requires') != ['iris']):
            yield 'invalid design surface or dependency'
        for path in parts.values():
            if not local(item, path):
                yield f'missing or unsafe part {path}'
    elif kind == 'widgets':
        targets = []
        default = ''.join(part.capitalize() for part in name.split('-')) + '.qml'
        if 'main' in native:
            targets.append(native['main'])
        elif local(item, default):
            targets.append(default)
        if 'service' in native:
            service = native['service']
            if not local(item, service):
                yield 'missing or unsafe widget service'
            elif re.search(r'^\s*(?:(Timer|Process)\s*\{|.*\b(?:execDetached|XMLHttpRequest)\s*\()',
                           (item / service).read_text(), re.M):
                yield 'widget service starts hidden work'
        for family in ('iris','ii','waffle'):
            face = native.get(family, {})
            if not isinstance(face, dict):
                yield f'invalid widget face {family}'
                continue
            if 'main' in face:
                targets.append(face['main'])
            targets.extend(face.get('desktop', {}).values())
        if not targets:
            yield 'widget needs at least one face'
        for path in targets:
            if not local(item, path):
                yield f'missing or unsafe widget face {path}'
    elif kind == 'webapps':
        url = urlsplit(native['url'])
        if (native.get('id') != name or native.get('display') != 'tab' or url.scheme != 'https'
                or not url.hostname or url.username is not None):
            yield 'invalid web app'
        if 'iconPath' in native and not local(item, native['iconPath']):
            yield 'missing or unsafe icon'
        for script in native.get('userscripts', []):
            if 'inject' not in hub['permissions'] or not local(item, script):
                yield 'invalid userscript or missing inject permission'
    elif kind == 'iris-themes':
        if (native.get('iris') != 'theme' or native.get('version') != 1 or native.get('id') != name
                or not all(key.startswith('iris.') for key in native['values'])):
            yield 'invalid iRiS theme'
    elif kind == 'themes':
        yield from palette(native, original)


def python_issues(text, folder=None):
    tree = ast.parse(text)
    symbols = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                module = (node.module if isinstance(node, ast.ImportFrom) else alias.name) or ''
                base = module.partition('.')[0]
                if (base and not getattr(node, 'level', 0) and base not in sys.stdlib_module_names
                        and not (folder and (local(folder, base + '.py') or local(folder, base + '/__init__.py')))):
                    yield f'{node.lineno}: dependency outside Python and this item: {module}'
                if isinstance(node, ast.ImportFrom):
                    symbols[alias.asname or alias.name] = f'{node.module}.{alias.name}'
                else:
                    symbols[alias.asname or alias.name.split('.')[0]] = alias.name if alias.asname else alias.name.split('.')[0]
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        prefix, sep, suffix = ast.unparse(node.func).partition('.')
        name = symbols.get(prefix, prefix) + sep + suffix
        kwargs = {k.arg: k.value for k in node.keywords}
        if name == 'os.system' or (name.startswith('subprocess.') and 'shell' in kwargs
                and not (isinstance(kwargs['shell'], ast.Constant) and kwargs['shell'].value is False)):
            yield f'{node.lineno}: use an argv list'
        if name == 'urllib.request.urlopen':
            timeout = node.args[2] if len(node.args) > 2 else kwargs.get('timeout')
            if timeout is None or isinstance(timeout, ast.Constant) and timeout.value is None:
                yield f'{node.lineno}: set a request timeout'


def script_issues(text, suffix, executable, folder=None):
    interpreter = 'bash' if suffix == '.sh' else 'python3'
    if text.startswith('#!') and not executable:
        yield 'interpreter directive without executable permission'
    if executable and text.splitlines()[:1] != ['#!/usr/bin/env ' + interpreter]:
        yield 'wrong interpreter for executable script'
    if suffix == '.py':
        yield from python_issues(text, folder)
        return
    if executable and not re.search(r'^set -euo pipefail\b', text, re.M):
        yield 'missing strict bash options'
    syntax = subprocess.run(['bash', '--noprofile', '--norc', '-n'], input=text, text=True,
                            capture_output=True, env={'PATH':'/usr/bin:/bin'}, timeout=5)
    if syntax.returncode:
        yield syntax.stderr.strip()


def ipc_issues(text, item, targets):
    parts = item.split('-')
    camel = parts[0] + ''.join(part.capitalize() for part in parts[1:])
    # Check literal targets in the property section only. Runtime bindings need shell tests.
    handlers = re.compile(r"""^\s*IpcHandler\s*\{([^{}]*)""", re.M)
    for handler in handlers.finditer(re.sub(r'//[^\n]*', '', text)):
        literal = re.search(r"""\btarget\s*:\s*['"]([^'"]+)['"]""", handler[1])
        if not literal:
            continue
        target = literal[1]
        if not target.startswith((item, camel)):
            yield f'foreign IPC target {target}'
        if target in targets:
            yield f'duplicate IPC target {target}'
        targets.add(target)


def qml_issues(text, item=None):
    banned = re.compile(
        r'^\s*import\s+(?:Qt5Compat\.GraphicalEffects|qs\.modules\.iris\.(?:field|pieces|settings))\b'
        r'|\bConfig\s*\.\s*(?:setNestedValue\s*\(|options(?:\s*\.\s*\w+)+\s*=(?!=))'
        r'|\bQt\s*\.\s*createQmlObject\s*\('
        r"""|\b(?:command\s*:|(?:execDetached|exec)\s*\()\s*\[\s*['"](?:qs|quickshell)['"]""")
    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(('//', '*')):
            continue
        ns = re.match(r"""\s*WlrLayershell\.namespace:\s*['"]([^'"]+)['"]""", line)
        if item and ns and not (ns[1] == 'quickshell:' + item or ns[1].startswith('quickshell:' + item + '-')):
            yield f'{n}: layer namespace belongs to another item'
        shell = re.search(r"""\[\s*["'](?:ba)?sh["']\s*,\s*["']-c["']\s*,\s*(.*)""", line)
        if shell and re.match(r"""(?:"[^"]*"|'[^']*')\s*\+""", shell[1]):
            yield f'{n}: use positional arguments instead of joining shell commands'
        if banned.search(line.partition('//')[0]):
            yield f'{n}: private API, global write, dynamic QML or shell binary'


def audit(root, base=None):
    previous = dict(changed_items(base, root)) if base else {}
    names = set()
    targets = set()
    for lane in NATIVE:
        if (root / lane).is_symlink():
            yield f'{lane}: linked package directory'
            continue
        for item in sorted((root / lane).glob('*')):
            if item.name.startswith('.') or item.name == '__pycache__':
                continue
            label = item.relative_to(root)
            if item.is_symlink() or item.name in names or item.name in {'common', 'shared', 'background'}:
                yield f'{label}: linked, reserved or duplicate item'
                continue
            if not item.is_dir():
                continue
            names.add(item.name)
            try:
                hub, native = manifests(item)
                original = None
                if lane == 'themes':
                    # Existing palettes must never lose contrast. New roles start at the full threshold.
                    ref = base or 'HEAD'
                    data = subprocess.run(['git','show',f'{ref}:{label}/theme.json'], cwd=root, capture_output=True)
                    if data.returncode == 0:
                        original = json.loads(data.stdout)
                for issue in check(item, hub, native, original):
                    yield f'{label}: {issue}'
                if previous and label.as_posix() in previous:
                    for issue in release(previous[label.as_posix()], hub):
                        yield f'{label}: {issue}'
                locales = item / 'translations'
                if lane != 'families' and locales.is_dir():
                    if not local(item, 'translations/en_US.json'):
                        yield f'{label}: missing source locale'
                    else:
                        keys = set(json.loads((locales / 'en_US.json').read_text()))
                        for locale in locales.glob('*.json'):
                            if not local(item, 'translations/' + locale.name) or set(json.loads(locale.read_text())) != keys:
                                yield f'{label}: locale key mismatch in {locale.name}'
                if lane in ('widgets', 'components', 'designs'):
                    for source in item.rglob('*.qml'):
                        if not local(item, str(source.relative_to(item))):
                            yield f'{label}: linked QML file'
                            continue
                        text = source.read_text()
                        for issue in ipc_issues(text, item.name, targets):
                            yield f'{source.relative_to(root)}: {issue}'
                        for issue in qml_issues(text, item.name):
                            yield f'{source.relative_to(root)}:{issue}'
                if lane == 'designs' and any(f.suffix in {'.frag','.vert','.qsb','.glsl'} for f in item.rglob('*')):
                    yield f'{label}: custom shader in design'
                if lane in ('widgets', 'components', 'webapps'):
                    for script in item.rglob('*'):
                        if script.suffix not in {'.py', '.sh'}:
                            continue
                        if not local(item, str(script.relative_to(item))):
                            yield f'{label}: linked script'
                            continue
                        executable = bool(script.stat().st_mode & 0o111)
                        for issue in script_issues(script.read_text(), script.suffix, executable, script.parent):
                            yield f'{script.relative_to(root)}:{issue}'
            except (ValueError, KeyError, TypeError, AttributeError, SyntaxError, OSError, subprocess.TimeoutExpired) as error:
                yield f'{label}: {error}'


def changed_items(base, root=ROOT):
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=root)
    changes = git('diff', '--no-renames', '--name-only', '-z', base, 'HEAD').decode().split('\0')
    touched = {'/'.join(path.split('/')[:2]) for path in changes if path.count('/') >= 2}
    for key in {p.rsplit('/', 1)[0] for p in git('ls-tree', '-r', '--name-only', '-z', base).decode().split('\0')
                if p.count('/') == 2 and p.endswith('/hub.json') and p.partition('/')[0] in NATIVE}:
        if key in touched:
            yield key, json.loads(git('show', base + ':' + key + '/hub.json'))


if __name__ == '__main__':
    failures = list(audit(ROOT, sys.argv[1] if len(sys.argv) == 2 else None))
    for message in failures:
        print(message, file=sys.stderr)
    sys.exit(bool(failures))
