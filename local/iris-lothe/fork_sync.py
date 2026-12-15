"""Prepare both personal branches under update.lock. Only tested revisions reach the overlay."""
import fcntl
import json
import os
from pathlib import Path
import subprocess as sp
import sys

import overlay
import sensors

BRANCH = 'iris-lothe'
REPOS = ('inir', 'inir-hub')
STATE = overlay.STATE
STORE = STATE / 'forks.json'
SOURCES = {name: (f'https://github.com/snowarch/{name}.git',
                  f'https://github.com/lothesito/{name}.git') for name in REPOS}


def git(repo, *args):
    return sp.check_output(['git', *args], cwd=repo, timeout=120).decode().strip()


def ancestor(repo, older, newer):
    return sp.run(['git', 'merge-base', '--is-ancestor', older, newer],
                  cwd=repo, timeout=20, check=False).returncode == 0


def prepare(repo, name, last):
    upstream, personal = SOURCES[name]
    repo.mkdir(parents=True, exist_ok=True)
    if not (repo / '.git').is_dir():
        if any(repo.iterdir()):
            raise RuntimeError(f'{repo} is not an empty cache')
        git(repo, 'init', '-q')
    if git(repo, 'status', '--porcelain', '--ignored'):
        raise RuntimeError(f'Local edits in {repo}')
    for url, ref, local in [(personal, BRANCH, 'personal'), (upstream, 'main', 'official')]:
        dest = f'refs/remotes/{local}/{ref}'
        exists = sp.run(['git', 'show-ref', '--verify', '--quiet', dest], cwd=repo).returncode == 0
        depth = [] if exists else ['--depth=80']
        git(repo, 'fetch', '--quiet', '--no-tags', '--no-recurse-submodules',
            *depth, url, f'refs/heads/{ref}:{dest}')
    tip = git(repo, 'rev-parse', 'personal/' + BRANCH)
    base = git(repo, 'rev-parse', 'official/main')
    if last and not (ancestor(repo, last['base'], base) and ancestor(repo, last['head'], tip)):
        raise RuntimeError(f'History changed for {name}')
    git(repo, 'switch', '--quiet', '--detach', tip)
    if not ancestor(repo, base, tip):
        try:
            git(repo, 'merge', '--no-edit', '--no-ff',
                '-m', f'merge: sync snowarch/{name} main into {BRANCH}', base)
        except sp.CalledProcessError as exc:
            print(exc.output.decode(errors='replace'), file=sys.stderr)
            if (repo / '.git/MERGE_HEAD').exists():
                git(repo, 'merge', '--abort')
            raise
    return tip, dict(base=base, head=git(repo, 'rev-parse', 'HEAD'))


def verify(engine, hub):
    # Candidate QML, JS and Python see a disposable home and no network or user credentials.
    runtime = Path.home() / '.local/share/inir'
    isolated = '/tmp/user/.local/share/inir'
    args = ['bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--clearenv',
            '--setenv', 'LANG', 'C.UTF-8', '--setenv', 'PATH', '/usr/bin', '--setenv', 'HOME', '/tmp/user',
            '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64', '--symlink', 'usr/bin', '/bin',
            '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev']
    for src, dst in [('/usr','/usr'), ('/etc/fonts','/etc/fonts'), ('/var/cache/fontconfig','/var/cache/fontconfig'),
                     (runtime/'runtime/current', isolated+'/runtime/current'), (runtime/'cli/inir', isolated+'/cli/inir'),
                     (engine,'/engine'), (hub,'/hub')]:
        args.extend(['--ro-bind', Path(src).resolve(), dst])
    sp.run([*args, '--chdir', '/hub', 'bash', '-eu', '-c', """
        python3 -B tools/test_contracts.py
        node --test tools/test_traffic.mjs
        cd local/iris-lothe
        python3 -B test_agents.py
        python3 -B test_fork_sync.py
        python3 -B test_sensors.py /engine
        python3 -B test_cava.py /engine
        python3 -B test_gallery.py /hub/families/iris/edit
        for test in idle glass blur controls open icons vitals workspaces dock joins; do
            python3 -B "test_$test.py" /hub/families/iris
        done
        python3 -B test_icons.py /hub/widgets/workspaces/WorkspaceLanes.qml
    """], check=True, timeout=160)


def snapshot(repos, revisions, old):
    # Keep the old service pairs for restore-sensors until the official installer catches up.
    files = STATE / 'blobs'
    files.mkdir(exist_ok=True)
    result = dict(revisions=revisions, services=old.get('services', {}), hub={})

    def blob(repo, rev, path, missing=False):
        entry = git(repo, 'ls-tree', rev, '--', path)
        if missing:
            if entry:
                raise RuntimeError(f'New upstream file conflicts with {path}')
            return overlay.digest(b'')
        if not entry.startswith(('100644 blob ', '100755 blob ')):
            raise RuntimeError(f'Expected a regular file at {path}')
        data = sp.check_output(['git', 'show', rev + ':' + path], cwd=repo, timeout=15)
        key = overlay.digest(data)
        if not (files / key).exists():
            overlay.atomic(files / key, data)
        sensors.read_blob(files, key)
        return key

    for name, repo in repos.items():
        engine = name == 'inir'
        paths = {n:n for n in sensors.HASHES} if engine else {
            **{n:'families/iris/' + n for n in overlay.FILES + overlay.ADDITIONS},
            **{n:'widgets/' + n for n in (*overlay.WIDGET_PATCHES, overlay.NETWORK_JS)}}
        for key, path in paths.items():
            source = blob(repo, revisions[name]['base'], path, key in overlay.ADDITIONS)
            target = blob(repo, revisions[name]['head'], path)
            if engine:
                history = result['services'].setdefault(key, {}).setdefault(source, [])
                history[:] = [target, *(h for h in history if h != target)]
            else:
                result['hub'][key] = [source, target]
    return result


def sync(target):
    old = json.loads(STORE.read_bytes()) if STORE.is_file() else {}
    repos = {name:STATE / 'repos' / name for name in REPOS}
    tips, versions = {}, {}
    for name, repo in repos.items():
        tips[name], versions[name] = prepare(repo, name, old.get('revisions', {}).get(name))
    if versions['inir']['base'] != target:
        raise RuntimeError('Engine moved during check. Retry with a fresh official checkout.')
    if old.get('revisions') == versions:
        for _, target in old['hub'].values():
            sensors.read_blob(STATE / 'blobs', target)
        for pairs in old['services'].values():
            for source, targets in pairs.items():
                for key in (source, targets[0]):
                    sensors.read_blob(STATE / 'blobs', key)
        print('Both personal branches already verified.')
        return
    verify(repos['inir'], repos['inir-hub'])
    result = snapshot(repos, versions, old)
    # A local commit created during the tests must not replace the tested candidate.
    for name, repo in repos.items():
        if git(repo, 'rev-parse', 'HEAD') != versions[name]['head'] or git(repo, 'status', '--porcelain', '--ignored'):
            raise RuntimeError(f'Candidate changed during verification: {name}')
    for name, repo in repos.items():
        url = SOURCES[name][1]
        head = versions[name]['head']
        if tips[name] != head:
            git(repo, 'push', url, f'{head}:refs/heads/{BRANCH}')
        if git(repo, 'ls-remote', '--exit-code', url, 'refs/heads/' + BRANCH).split()[0] != head:
            raise RuntimeError(f'Concurrent update for {name}')
    with (STATE / 'lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        overlay.atomic(STORE, json.dumps(result, sort_keys=True).encode())
    print('Verified forks:', versions)


if __name__ == '__main__':
    os.umask(0o077)
    os.environ['GIT_TERMINAL_PROMPT'] = '0'
    sync(sys.argv[1])
