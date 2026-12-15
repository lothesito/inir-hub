"""No network or live writes. Simulate an official replacement, conflict and undo."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

base = Path(__file__).resolve().parent
src = base.parents[1]
names = ('edit/IrisEditBar.qml', 'edit/IrisThemeCard.qml', 'bar/IrisIsland.qml',
         'components/IrisMorphSurface.qml', 'components/IrisPulse.qml', 'components/IrisVisualizer.qml',
         'field/IrisField.qml', 'field/IrisGlassSource.qml', 'widgets/IrisWidgetFace.qml',
         'control/IrisQuickPanel.qml', 'control/IrisControlGrid.qml', 'pieces/IrisPieces.qml')
with tempfile.TemporaryDirectory() as root:
    home = Path(root)
    plugin = home / '.local/share/inir/plugins/iris'
    link = home / '.config/quickshell/inir/modules/iris'
    link.parent.mkdir(parents=True)
    link.symlink_to(plugin)
    plugin.mkdir(parents=True)
    (plugin.parents[1] / 'runtime').symlink_to(Path.home()/'.local/share/inir/runtime')
    env = dict(os.environ, HOME=root)

    def run(mode, ok=True):
        res = subprocess.run([sys.executable, base / 'overlay.py', mode], cwd=home, env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if (res.returncode == 0) != ok:
            raise RuntimeError(res.stdout)
        return res.stdout

    def snapshot():
        return {name: (plugin/name).read_bytes() for name in names}

    def deploy(files):
        for name, data in files.items():
            (plugin/name).parent.mkdir(exist_ok=True)
            (plugin/name).write_bytes(data)

    stock = {name: subprocess.check_output(['git', 'show', '71212dbceded6525e54ba1fe66fede80228823a8:families/iris/'+name], cwd=src) for name in names}
    expected = {name: subprocess.check_output(['git', 'show',
        '975b481a291757957a12e49aad618ce948f326d7:families/iris/'+name], cwd=src) for name in names}
    deploy(stock)
    # The catalog miss fix also applies to the older family, whose other glyphs differ.
    subprocess.run(['git', 'apply', '-p3', '--no-index', base/'90-icons.patch'], cwd=plugin, check=True)
    expected['pieces/IrisPieces.qml'] = (plugin/'pieces/IrisPieces.qml').read_bytes()
    deploy(stock)
    run('check')
    assert snapshot() == stock
    run('apply')
    assert snapshot() == expected
    run('apply')
    assert snapshot() == expected
    run('restore')
    assert snapshot() == stock
    print('PASS check / apply / repeat / restore')
    subprocess.run(['git', 'apply', '-p3', '--no-index', base/'10-geometry.patch'], cwd=plugin, check=True)
    updated = snapshot()
    updated[names[0]] += b'\n// New upstream functionality\n'
    deploy(updated)
    run('apply')
    assert snapshot()[names[0]] == expected[names[0]] + b'\n// New upstream functionality\n'
    run('restore')
    assert snapshot() == updated
    print('PASS upstream fix / unrelated change / restore new release')
    conflict = stock.copy()
    conflict[names[1]] = conflict[names[1]].replace(b'decodeSize: Qt.size(', b'decodeSize: other(')
    deploy(conflict)
    assert 'patch' in run('apply', False)
    assert snapshot() == conflict
    print('PASS conflict leaves every original intact')
    deploy(stock)
    run('apply')
    (plugin/names[2]).write_bytes(b'changed by someone else')
    current = snapshot()
    run('restore', False)
    assert snapshot() == current
    print('PASS no overwrite of edits on restore')

    # Undo the full history after upgrading a previous installation in place.
    import hashlib
    import json
    initial = ('10-geometry.patch', '20-cards.patch', '30-clock.patch')
    idle = (*initial, '40-idle.patch')
    prior = home/'prior-glass.patch'
    prior.write_bytes(subprocess.check_output(
        ['git', 'show', '036c0e502fa547ae876aceec1c4064f8d98c86ba:local/iris-lothe/50-glass.patch'], cwd=src))
    glass = (*idle, prior)
    controls = (*idle, '50-glass.patch', '60-blur.patch', '70-controls.patch')
    previous_icons = home/'previous-icons.patch'
    previous_icons.write_bytes(subprocess.check_output(
        ['git', 'show', '975b481a291757957a12e49aad618ce948f326d7:local/iris-lothe/90-icons.patch'], cwd=src))
    for old_files, patches in ((names[:3], initial), (names[:6], idle), (names[:8], glass),
                               (names[:9], (*glass, '60-blur.patch')),
                               (names[:9], (*idle, '50-glass.patch', '60-blur.patch')),
                               (names[:11], controls), (names[:11], (*controls, '80-clock-open.patch')),
                               (names, (*controls, '80-clock-open.patch', previous_icons))):
        deploy(stock)
        for patch in patches:
            subprocess.run(['git', 'apply', '-p3', '--no-index', base/patch], cwd=plugin, check=True)
        backup = home/'saved'
        for name in old_files:
            (backup/name).parent.mkdir(parents=True, exist_ok=True)
            (backup/name).write_bytes(stock[name])
        record = home/'.local/state/iris-lothe/current.json'
        record.write_text(json.dumps(dict(backup=str(backup), files={
            name: hashlib.sha256((plugin/name).read_bytes()).hexdigest() for name in old_files})))
        run('apply')
        assert snapshot() == expected
        run('status')
        run('restore')
        assert snapshot() == stock
        print('PASS upgrade and restore from', len(old_files), 'files')

    # Replace all files as the Hub does, leaving a stale record from the old layout.
    deploy(stock)
    run('apply')
    names += ('edit/IrisThemeStage.qml', 'components/IrisBubbleFace.qml', 'bar/island/IslandWorkspaces.qml', 'dock/IrisDock.qml', 'bar/IrisBar.qml', 'bar/island/IslandActivityPage.qml',
              'components/IrisArtwork.qml', 'IrisConfigSchema.qml', 'settings/IrisOptions.qml', 'stage/IrisCardContent.qml',
              'stage/IrisStage.qml', 'bar/island/IslandDesktopPage.qml', 'widgets/IrisVitalsFace.qml', 'components/qmldir')
    stock = {name: subprocess.check_output(['git', 'show',
        'edfd44bcd7a6761308c28aaae3155e9fa5177c11:families/iris/'+name], cwd=src) for name in names}
    expected = {name: (src / 'families/iris' / name).read_bytes() for name in names}
    deploy(stock)
    run('check')
    assert snapshot() == stock
    run('apply')
    assert snapshot() == expected
    run('status')
    run('apply')
    run('restore')
    assert snapshot() == stock
    print('PASS 2.33.170 to 2.33.177 / repeat / restore exact new originals')

    extras = ('components/IrisAgentMonitor.qml', 'components/IrisAgentSpark.qml',
             'components/IrisAgentPanel.qml', 'components/iris_agents.py',
             'components/IrisAgentsGlyph.qml', 'components/agent-claude.svg',
             'components/agent-codex.svg', 'components/agent-opencode.svg')
    assert all(not (plugin/n).exists() for n in extras)
    for conflict in (b"", b"// belongs to the user"):
        (plugin/extras[0]).write_bytes(conflict)
        run("apply", False)
        assert snapshot() == stock and (plugin/extras[0]).read_bytes() == conflict
        (plugin/extras[0]).unlink()
    run("apply")
    assert all((plugin/n).read_bytes() == (src/"families/iris"/n).read_bytes() for n in extras)
    deploy(stock)
    run("apply")
    run("restore")
    assert snapshot() == stock and all(not (plugin/n).exists() for n in extras)
    print("PASS agent files / collision / reinstall / restore")
    # Upgrade the earlier CPU dial without mistaking it for the Hub original.
    dial = 'components/IrisBubbleFace.qml'
    previous_dial = subprocess.check_output(['git', 'show',
        '5b3f5772b7ab6f486b4e03ccd9c96458cf1ed183:families/iris/' + dial], cwd=src)
    (backup / dial).parent.mkdir(parents=True, exist_ok=True)
    (backup / dial).write_bytes(stock[dial])
    deploy({dial: previous_dial})
    record.write_text(json.dumps(dict(backup=str(backup), files={
        dial: hashlib.sha256(previous_dial).hexdigest()})))
    run('apply')
    assert snapshot() == expected and previous_dial != expected[dial]
    run('restore')
    assert snapshot() == stock
    print('PASS subpixel CPU dial upgrade and restore')

    # Upgrading any prior 2.33.177 overlay must keep the originals of newly tracked files too.
    for previous in (names[:count] for count in (*range(13, 20), len(names) - 4, len(names) - 2, len(names) - 1)):
        deploy({name: expected[name] for name in previous})
        for name in previous:
            (backup/name).parent.mkdir(parents=True, exist_ok=True)
            (backup/name).write_bytes(stock[name])
        record.write_text(json.dumps(dict(backup=str(backup), files={
            name: hashlib.sha256(expected[name]).hexdigest() for name in previous})))
        run('apply')
        assert snapshot() == expected
        run('status')
        run('restore')
        assert snapshot() == stock
        print('PASS upgrade from', len(previous), 'files on 2.33.177 / restore exact originals')

    incompatible = dict(stock, **{'widgets/IrisVitalsFace.qml': b'// incompatible background'})
    deploy(incompatible)
    run('apply', False)
    assert snapshot() == incompatible
    deploy(stock)
    print('PASS incompatible desktop trend leaves the whole family unchanged')

    # An incompatible clock page must not leave only the standalone card patched.
    hidden_page = 'bar/island/IslandDesktopPage.qml'
    incompatible = dict(stock, **{hidden_page: b'// incompatible clock release'})
    deploy(incompatible)
    run('apply', False)
    assert snapshot() == incompatible
    deploy(stock)
    print('PASS hidden vitals conflict leaves the whole family unchanged')

    # This widget has a separate release cycle. Neither package can become the
    # other's rollback source when the Hub replaces only one of the two.
    widget = home/'.config/inir/widgets/workspaces/WorkspaceLanes.qml'
    widget.parent.mkdir(parents=True)
    original = subprocess.check_output(['git', 'show', 'edfd44bcd7a6761308c28aaae3155e9fa5177c11:widgets/workspaces/WorkspaceLanes.qml'], cwd=src)
    patched = (src/'widgets/workspaces/WorkspaceLanes.qml').read_bytes()
    run('apply')
    assert not widget.exists()
    widget.write_bytes(original)
    run('status', False)
    run('apply')
    assert widget.read_bytes() == patched and snapshot() == expected
    run('status')
    widget.write_bytes(original + b'\n// new widget release\n')
    run('restore', False)
    run('apply')
    assert widget.read_bytes() == patched + b'\n// new widget release\n'
    run('restore')
    assert snapshot() == stock and widget.read_bytes() == original + b'\n// new widget release\n'
    run('apply')
    deploy(stock)
    run('apply')
    run('restore')
    assert snapshot() == stock and widget.read_bytes() == original + b'\n// new widget release\n'
    print('PASS optional widget / independent replacements / exact originals for both')
    traffic = home/'.config/inir/widgets/net-traffic/Traffic.qml'
    traffic.parent.mkdir()
    network = subprocess.check_output(['git', 'show',
        'edfd44bcd7a6761308c28aaae3155e9fa5177c11:widgets/net-traffic/Traffic.qml'], cwd=src)
    current = (src/'widgets/net-traffic/Traffic.qml').read_bytes()
    traffic.write_bytes(network)
    run('apply')
    assert traffic.read_bytes() == current
    traffic.write_bytes(network + b'\n// new network release\n')
    run('apply')
    assert traffic.read_bytes() == current + b'\n// new network release\n'
    widget.write_bytes(original)
    run('apply')
    run('restore')
    assert widget.read_bytes() == original and snapshot() == stock
    assert traffic.read_bytes() == network + b'\n// new network release\n'
    traffic.write_bytes(b'// incompatible network release')
    run('apply', False)
    assert traffic.read_bytes() == b'// incompatible network release' and snapshot() == stock
    assert widget.read_bytes() == original
    traffic.unlink()
    print('PASS independent network and workspace updates, restore and conflict')
    widget.write_bytes(b'// incompatible upstream version')
    run('apply', False)
    assert snapshot() == stock and widget.read_bytes() == b'// incompatible upstream version'
    widget.unlink()
    widget.symlink_to(plugin/names[0])
    run('apply', False)
    assert snapshot() == stock
    print('PASS incompatible widget / symlink leaves both packages untouched')
