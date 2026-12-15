"""Run the timer's actual script against an isolated HOME. Stub only remote, installer and IPC."""
from pathlib import Path
import shutil
import subprocess
import tempfile

from sensors import HASHES, digest

base = Path(__file__).resolve().parent
repo = base.parents[1]


def executable(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    assert path.resolve().is_relative_to(home.resolve()) and not path.is_symlink()
    path.write_text('#!/usr/bin/bash\nset -eu\n' + text)
    path.chmod(0o700)


with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    root = home/'.local/share/iris-lothe'
    runtime = home/'.config/quickshell/inir'
    plugin = home/'.local/share/inir/plugins/iris'
    (runtime/'modules').mkdir(parents=True)
    (runtime/'modules/iris').symlink_to(plugin)
    root.mkdir(parents=True)
    # The personal overlay is optional. Use the unmodified checkout only as a fixture.
    official = Path.home()/'.local/share/iris-lothe/official'
    have_sensors = all((official/name).is_file() and digest((official/name).read_bytes()) == original
                       for name, (original, _) in HASHES.items())
    if have_sensors:
        (runtime/'.inir-manifest').write_text(''.join(f'{name}:{pair[0]}\n' for name, pair in HASHES.items()))
        for name in HASHES:
            (runtime/name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(official/name, runtime/name)
        shutil.copytree(runtime/'services', home/'stock-services')
    else:
        print('SKIP sensor integration (no matching official checkout)')

    def check_sensors(patched):
        if have_sensors:
            for name, pair in HASHES.items():
                assert digest((runtime/name).read_bytes()) == pair[int(patched)], name

    for p in [*base.glob('*.patch'), base/'overlay.py', base/'sensors.py', base/'test_gallery.py', base/'test_idle.py', base/'test_glass.py',
              base/'test_blur.py', base/'test_controls.py', base/'test_open.py', base/'test_icons.py', base/'test_vitals.py',
              base/'test_workspaces.py', base/'test_dock.py', base/'test_joins.py']:
        shutil.copy(p, root)
    for name in ['edit/IrisThemeCard.qml', 'edit/IrisEditBar.qml', 'bar/IrisIsland.qml',
                 'components/IrisMorphSurface.qml', 'components/IrisPulse.qml', 'components/IrisVisualizer.qml',
                 'field/IrisField.qml', 'field/IrisGlassSource.qml', 'widgets/IrisWidgetFace.qml',
                 'control/IrisQuickPanel.qml', 'control/IrisControlGrid.qml', 'pieces/IrisPieces.qml',
                 'edit/IrisThemeStage.qml', 'components/IrisBubbleFace.qml', 'bar/island/IslandWorkspaces.qml', 'dock/IrisDock.qml', 'bar/IrisBar.qml', 'bar/island/IslandActivityPage.qml',
                 'components/IrisArtwork.qml', 'IrisConfigSchema.qml', 'settings/IrisOptions.qml', 'stage/IrisCardContent.qml',
              'stage/IrisStage.qml', 'bar/island/IslandDesktopPage.qml', 'widgets/IrisVitalsFace.qml', 'components/qmldir']:
        stock = subprocess.check_output(['/usr/bin/git', 'show', 'edfd44bcd7a6761308c28aaae3155e9fa5177c11:families/iris/'+name], cwd=repo)
        dest = home/'stock'/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(stock)
    shutil.copytree(home/'stock', plugin)
    rt = plugin.parents[1]/'runtime/current'
    rt.mkdir(parents=True)
    for part in ('lib', 'qml', 'plugins'):
        (rt/part).symlink_to(Path.home()/'.local/share/inir/runtime/current'/part)
    executable(home/'bin/git', '''
case "$1" in
    remote) echo https://github.com/snowarch/inir.git ;;
    branch) echo main ;;
    fetch|status|merge-base|merge) exit 0 ;;
    rev-parse) echo 1234567abcdef ;;
    apply) exec /usr/bin/git "$@" ;;
    *) exit 9 ;;
esac
''')
    # The workspace test uses the real offscreen renderer. Only stub desktop IPC.
    (rt/'renderer').symlink_to(Path.home()/'.local/share/inir/runtime/current/bin/qs')
    executable(rt/'bin/qs', '''
if [[ "$1" == --no-color ]]; then exec "$(dirname "$0")/../renderer" "$@"; fi
if [[ "$*" == *"lock status" ]]; then echo "$LOCK"; else echo "$*" >>"$HOME/ipc"; fi
''')
    executable(plugin.parents[1]/'cli/inir', '''
if [[ -f "$HOME/pending" ]]; then flag=true; else flag=false; fi
if [[ -f "$HOME/held" ]]; then
    echo '{"ok":true,"sources":[{"source":"https://inir.space/hub/index.json","count":2}],"items":[{"id":"storage","compatible":true,"update":true,"reachReview":{"reason":"unknown-baseline"}}]}'
    exit 0
fi
echo '{"ok":true,"sources":[{"source":"https://inir.space/hub/index.json","count":1}],"items":[{"id":"iris","compatible":true,"update":'\"$flag\"'}]}'
''')
    executable(root/'official/setup', r'''
if [[ -d "$HOME/stock-services" ]]; then
    diff -r "$HOME/stock-services" "$HOME/.config/quickshell/inir/services"
fi
if [[ -f "$HOME/simulate-failure" ]]; then
    touch "$HOME/failed-in-setup"
    exit 1
fi
echo "$*" >>"$HOME/installations"
cp -a "$HOME/stock/." "$HOME/.local/share/inir/plugins/iris/"
echo '{"installMode":"repo-copy","commit":"1234567"}' >"$HOME/.config/quickshell/inir/version.json"
rm -f "$HOME/pending"
''')
    def run(lock='unlocked', ok=True):
        env = dict(HOME=tmp, PATH=tmp+'/bin:/usr/bin', LOCK=lock, LANG='C.UTF-8')
        p = subprocess.run(['bash', base/'update'], cwd=home, env=env, timeout=25,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if (p.returncode == 0) != ok:
            raise RuntimeError(p.stdout)
    (runtime/'version.json').write_text('{"installMode":"repo-copy","commit":"0000000"}')
    (home/'pending').touch()
    run('locked')
    assert not (home/'installations').exists()
    run()
    run()
    assert (home/'installations').read_text().splitlines() == ['update -y --local --skip-deps']
    print('PASS lock / engine upgrade / repeat skips setup')
    check_sensors(True)
    if have_sensors:
        (home/'pending').touch()
        (home/'simulate-failure').touch()
        run(ok=False)
        assert (home/'failed-in-setup').exists()
        check_sensors(True)
        (home/'simulate-failure').unlink()
        print('PASS official services restored before setup and patched again on failure')
    (home/'pending').touch()
    run()
    assert (home/'installations').read_text().splitlines()[-1] == 'update -y --skip-deps'
    for f in (home/'stock').rglob('*.qml'):
        name = f.relative_to(home/'stock')
        assert (plugin/name).read_bytes() == (repo/'families/iris'/name).read_bytes()
    check_sensors(True)
    for name in ('components/IrisAgentMonitor.qml', 'components/IrisAgentSpark.qml',
             'components/IrisAgentPanel.qml', 'components/iris_agents.py',
             'components/IrisAgentsGlyph.qml', 'components/agent-claude.svg',
             'components/agent-codex.svg', 'components/agent-opencode.svg') + ("components/qmldir",):
        assert (plugin/name).read_bytes() == (repo/'families/iris'/name).read_bytes()
    print('PASS Hub upgrade / all patches reapplied')
    shutil.copytree(home/'stock', plugin, dirs_exist_ok=True)
    run()
    assert (plugin/'edit/IrisThemeCard.qml').read_bytes() == (repo/'families/iris/edit/IrisThemeCard.qml').read_bytes()
    assert len((home/'installations').read_text().splitlines()) == 2
    print('PASS independent Hub reinstall / patch without running setup')
    widget = home/'.config/inir/widgets/workspaces/WorkspaceLanes.qml'
    widget.parent.mkdir(parents=True)
    stock_widget = subprocess.check_output(['/usr/bin/git', 'show',
        'edfd44bcd7a6761308c28aaae3155e9fa5177c11:widgets/workspaces/WorkspaceLanes.qml'], cwd=repo)
    for _ in range(2):
        widget.write_bytes(stock_widget)
        before_reload = (home/'ipc').read_text()
        run()
        assert widget.read_bytes() == (repo/'widgets/workspaces/WorkspaceLanes.qml').read_bytes()
        assert (home/'ipc').read_text()[len(before_reload):].count('ipc call dev reload') == 1
        assert len((home/'installations').read_text().splitlines()) == 2
    print('PASS independent workspace widget install and replacement without engine setup')
    traffic = home/'.config/inir/widgets/net-traffic/Traffic.qml'
    traffic.parent.mkdir()
    network = subprocess.check_output(['/usr/bin/git', 'show',
        'edfd44bcd7a6761308c28aaae3155e9fa5177c11:widgets/net-traffic/Traffic.qml'], cwd=repo)
    for _ in range(2):
        traffic.write_bytes(network)
        before_reload = (home/'ipc').read_text()
        run()
        assert traffic.read_bytes() == (repo/'widgets/net-traffic/Traffic.qml').read_bytes()
        assert widget.read_bytes() == (repo/'widgets/workspaces/WorkspaceLanes.qml').read_bytes()
        assert (home/'ipc').read_text()[len(before_reload):].count('ipc call dev reload') == 1
        assert len((home/'installations').read_text().splitlines()) == 2
    print('PASS independent network replacement and reload without engine setup')
    # An unrelated review must not strand the official iRiS files without their local patches.
    (home/'held').touch()
    shutil.copytree(home/'stock', plugin, dirs_exist_ok=True)
    before_reload = (home/'ipc').read_text()
    run()
    new_ipc = (home/'ipc').read_text()[len(before_reload):].splitlines()
    assert len(new_ipc) == 1 and new_ipc[0].endswith('ipc call dev reload')
    for f in (home/'stock').rglob('*.qml'):
        name = f.relative_to(home/'stock')
        assert (plugin/name).read_bytes() == (repo/'families/iris'/name).read_bytes()
    assert len((home/'installations').read_text().splitlines()) == 2
    run()
    assert (home/'ipc').read_text()[len(before_reload):].splitlines() == new_ipc
    assert len((home/'installations').read_text().splitlines()) == 2
    (home/'held').unlink()
    print('PASS held widget does not prevent reapplying iRiS')
    (home/'pending').touch()
    if have_sensors:
        env = dict(HOME=tmp, PATH=tmp+'/bin:/usr/bin', LANG='C.UTF-8')
        def overlay(mode):
            subprocess.run(['python3', root/'overlay.py', mode], env=env, cwd=home, check=True)
        overlay('restore-sensors')
        check_sensors(False)
        manifest = runtime/'.inir-manifest'
        saved = manifest.read_text()
        manifest.write_text('# newer official release')
        overlay('apply')
        check_sensors(False)
        manifest.write_text(saved)
        local = runtime/'services/Privacy.qml'
        local.write_text('// user edit')
        overlay('apply')
        assert local.read_text() == '// user edit'
        gpu = 'services/ResourceUsage.qml'
        assert digest((runtime/gpu).read_bytes()) == HASHES[gpu][1]
        cava = 'services/deferred/CavaService.qml'
        assert digest((runtime/cava).read_bytes()) == HASHES[cava][1]
        overlay('restore-sensors')
        assert local.read_text() == '// user edit'
        shutil.copyfile(official/'services/Privacy.qml', local)
        check_sensors(False)
        overlay('apply')
        check_sensors(True)
        print('PASS manifest, local changes, independent sensor apply and restore')
    (home/'stock/bar/IrisIsland.qml').write_text('// incompatible version')
    run(ok=False)
    assert (plugin/'bar/IrisIsland.qml').read_text() == '// incompatible version'
    assert (plugin/'edit/IrisEditBar.qml').read_bytes() == (home/'stock/edit/IrisEditBar.qml').read_bytes()
    check_sensors(False)
    print('PASS incompatible upgrade leaves clean official release')
