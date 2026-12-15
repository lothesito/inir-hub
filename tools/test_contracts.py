import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import contracts as c


class Contracts(unittest.TestCase):
    def test_catalogue(self):
        self.assertEqual(list(c.audit(c.ROOT)), [])

    def test_item_mutations(self):
        cases = [
            ('widgets/net-traffic', 'hub', 'invented', 'no'),
            ('widgets/net-traffic', 'hub', 'preview', '../../preview.webp'),
            ('widgets/net-traffic', 'native', 'service', '../radio/RadioService.qml'),
            ('widgets/radio', 'native', 'service', 'Radio.qml'),
            ('widgets/net-traffic', 'hub', 'version', '2.0.0'),
            ('widgets/net-traffic', 'hub', 'changes', {'1.1.0': ['future']}),
            ('widgets/net-traffic', 'hub', 'changes', {'1.0.0': ['x' * 141]}),
            ('widgets/net-traffic', 'hub', 'changes', {'1.0.0': [' '] }),
            ('widgets/net-traffic', 'native', 'main', '../Traffic.qml'),
            ('widgets/net-traffic', 'native', 'iris', {'desktop': {'iris': 'missing.qml'}}),
            ('components/inknotes', 'native', 'parts', {}),
            ('designs/prism', 'hub', 'permissions', ['process']),
            ('designs/prism', 'native', 'parts', {'panel': 'parts/Preview.qml'}),
            ('themes/paper-lantern', 'native', 'm3onPrimary', '#8b5122'),
            ('themes/paper-lantern', 'native', 'm3primary', 'blue'),
            ('iris-themes/moss-garden', 'native', 'id', 'other'),
            ('webapps/excalidraw', 'native', 'url', 'http://example.org'),
            ('webapps/excalidraw', 'native', 'userscripts', ['unknown.js']),
            ('families/iris', 'hub', 'provides', 'modules/shared'),
        ]
        for folder, target, field, value in cases:
            with self.subTest(item=folder, field=field):
                item = c.ROOT / folder
                hub, native = c.manifests(item)
                self.assertEqual(list(c.check(item, hub, native)), [])
                (hub if target == 'hub' else native)[field] = value
                self.assertTrue(list(c.check(item, hub, native)))

    def test_widget_optional_desktop(self):
        hub, native = c.manifests(c.ROOT / 'widgets/net-traffic')
        with tempfile.TemporaryDirectory() as tmp:
            item = Path(tmp) / 'widgets' / 'small-clock'
            item.mkdir(parents=True)
            (item / hub['preview']).touch()
            (item / 'Compact.qml').touch()
            del native['main']
            native['iris'] = {'main': 'Compact.qml'}
            self.assertEqual(list(c.check(item, hub, native)), [])
            del native['iris']
            self.assertEqual(list(c.check(item, hub, native)), ['widget needs at least one face'])
            (item / 'SmallClock.qml').touch()
            self.assertEqual(list(c.check(item, hub, native)), [])
            native['main'] = 'Gone.qml'
            self.assertTrue(list(c.check(item, hub, native)))

    def test_release(self):
        old = {'version': '1.0.0'}
        new = {'version': '1.0.1', 'changes': {'1.0.1': ['Keep the working route']}}
        self.assertFalse(list(c.release(old, new)))
        for bad in [old, {'version': '1.0.1'}, {'version': '0.9.0'}, dict(new, changes={'1.0.0': ['old']})]:
            self.assertTrue(list(c.release(old, bad)))

    def test_static_helpers(self):
        bash = "#!/usr/bin/env bash\nset -euo pipefail\n"
        self.assertFalse(list(c.script_issues(bash, '.sh', True)))
        self.assertTrue(list(c.script_issues(bash, '.sh', False)))
        self.assertTrue(list(c.script_issues(bash + 'if then', '.sh', True)))
        self.assertTrue(list(c.script_issues('#!/usr/bin/env bash\nexit 0', '.sh', True)))
        self.assertTrue(list(c.script_issues('print(1)', '.py', True)))
        self.assertTrue(list(c.qml_issues('WlrLayershell.namespace: "quickshell:other"', 'clock')))
        self.assertFalse(list(c.qml_issues('WlrLayershell.namespace: "quickshell:clock-menu"', 'clock')))

    def test_script_aliases(self):
        self.assertFalse(list(c.python_issues('import subprocess as s\ns.run(["true"])')))
        for body in ('import subprocess as s\ns.run(cmd,shell=True)',
                     'from subprocess import Popen as launch\nlaunch(cmd, shell=True)',
                     'from urllib.request import urlopen\nurlopen(url)',
                     'import urllib.request\nurllib.request.urlopen(url, None, None)',
                     'import os\nos.system(cmd)'):
            self.assertTrue(list(c.python_issues(body)), body)

    def test_migration_cli_preserves_other_settings_and_reports_invalid_data(self):
        script = c.ROOT / 'components/media-corner/scripts/migrate_sources.py'
        with tempfile.TemporaryDirectory() as tmp:
            def migrate():
                return subprocess.run([sys.executable, '-B', '-S', script], cwd=tmp,
                                      env={'HOME': tmp, 'XDG_CONFIG_HOME': tmp},
                                      text=True, capture_output=True, timeout=5)

            folder = Path(tmp) / 'inir/plugins'
            folder.mkdir(parents=True)
            other = folder / 'other.json'
            other.write_text('{}')
            config = folder / 'media-corner.json'
            config.write_text('{"windowed":true,"sources":[]}')
            for status in ('migrated', 'current'):
                result = migrate()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, '')
                self.assertEqual(json.loads(result.stdout), {'status': status, 'count': 0})
                self.assertTrue(json.loads(config.read_text())['windowed'])
            config.write_text('[]')
            result = migrate()
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, '')
            self.assertIn('invalid options', result.stderr)
            self.assertEqual(config.read_text(), '[]')
            self.assertEqual(other.read_text(), '{}')
            self.assertTrue(all(p == other or p.name.startswith('media-corner.') for p in folder.iterdir()))

    def test_script_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'helper.py').touch()
            self.assertFalse(list(c.python_issues('import os, helper', folder)))
            self.assertTrue(list(c.python_issues('import os, third_party', folder)))
            self.assertTrue(list(c.python_issues('from third_party import call', folder)))

    def test_ipc(self):
        seen = set()

        def check(target):
            return list(c.ipc_issues('IpcHandler { target: "' + target + '" }', 'my-clock', seen))

        self.assertFalse(check('my-clock'))
        self.assertTrue(check('my-clock'))
        self.assertTrue(check('other'))
        self.assertFalse(check('myClockTime'))
        self.assertFalse(list(c.ipc_issues('// IpcHandler { target: "other" }', 'my-clock', seen)))

    def test_path_and_symlink(self):
        with tempfile.TemporaryDirectory() as scratch:
            item = Path(scratch) / 'item'
            item.mkdir()
            (item / 'ok').write_text('ok')
            (item / 'link').symlink_to(item / 'ok')
            self.assertTrue(c.local(item, 'ok'))
            for bad in ('link', '../item/ok', str(item / 'ok'), 'missing', ''):
                self.assertFalse(c.local(item, bad))

    def test_extension_boundaries(self):
        for body in ('Config.setNestedValue("iris.mode", true)', 'Config.options.foo = 1',
                     'Qt.createQmlObject(text, root)', 'command: ["qs", "ipc"]',
                     'command: ["sh", "-c", "cat " + root.path]',
                     'import qs.modules.iris.settings'):
            self.assertTrue(list(c.qml_issues(body)), body)
        for body in ('Config.options.foo === 1', '// Config.options.foo = 2',
                     'command: ["sh", "-c", "command -v app"]',
                     'command: ["inir", "iris", "open"]', 'import qs.modules.iris.components'):
            self.assertFalse(list(c.qml_issues(body)), body)

    def test_contrast_regression(self):
        _, theme = c.manifests(c.ROOT / 'themes/tidepool')
        self.assertFalse(list(c.palette(theme, theme)))
        darker = dict(theme, m3onTertiary=theme['m3tertiary'])
        self.assertTrue(list(c.palette(darker, theme)))

    def test_no_duplicate_agent_context(self):
        workflow = (c.ROOT / '.github/workflows/merge.yml').read_text()
        self.assertIn('cat hub/.github/review.md', workflow)
        self.assertIn('issues/$PR/comments', workflow)
        self.assertNotIn('CONTRIBUTING.md', workflow)
        self.assertNotIn('.claude/rules', workflow)
        self.assertNotIn('AGENTS.md', workflow)
        schema = json.loads((c.ROOT / '.github/review.schema.json').read_text())
        self.assertEqual(set(schema['required']), {'summary','verdict','footprint','findings','checked'})


if __name__ == '__main__':
    unittest.main()
