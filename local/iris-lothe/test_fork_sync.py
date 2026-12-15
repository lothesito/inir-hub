"""Exercise the production synchronization path against disposable, local Git remotes."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import fork_sync as sync


class ForkSyncTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.dict(os.environ, {
            'HOME': str(self.root), 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null',
            'GIT_AUTHOR_NAME': 'Test', 'GIT_AUTHOR_EMAIL': 'test@example.invalid',
            'GIT_COMMITTER_NAME': 'Test', 'GIT_COMMITTER_EMAIL': 'test@example.invalid',
            'GIT_ALLOW_PROTOCOL': 'file',
        }))
        self.repos = {name: self.root / name for name in sync.REPOS}
        self.state = self.root / 'state'
        self.store = self.state / 'forks.json'
        self.enterContext(patch.multiple(sync, STATE=self.state, STORE=self.store,
                          SOURCES={n:(p.as_uri(), p.as_uri()) for n,p in self.repos.items()}))
        self.verify = self.enterContext(patch.object(sync, 'verify'))
        self.enterContext(patch.object(sync.sensors, 'HASHES', {'qml': ()}))
        self.enterContext(patch.multiple(sync.overlay, FILES=('sample',), ADDITIONS=(),
                                         WIDGET_PATCHES={}, NETWORK_JS='traffic.js'))
        for repo in self.repos.values():
            repo.mkdir()
            sync.git(repo, 'init', '-q', '-b', 'main')
            self.add(repo, 'qml', 'original')
            if repo == self.repos['inir-hub']:
                self.add(repo, 'families/iris/sample', 'sample')
                self.add(repo, 'widgets/traffic.js', 'traffic')
            sync.git(repo, 'switch', '-q', '-c', sync.BRANCH)
            self.add(repo, 'qml', 'personal')
            sync.git(repo, 'switch', '-q', 'main')

    def add(self, repo, name, value):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(value)
        sync.git(repo, 'add', name)
        sync.git(repo, 'commit', '-q', '-m', value)

    def run_sync(self):
        sync.sync(sync.git(self.repos['inir'], 'rev-parse', 'main'))

    def tips(self):
        return [sync.git(repo, 'rev-parse', sync.BRANCH) for repo in self.repos.values()]

    def test_merge_repeat_and_manual_fork_update(self):
        for repo in self.repos.values():
            self.add(repo, 'upstream', 'new')
        before = self.tips()
        self.run_sync()
        self.run_sync()
        self.verify.assert_called_once()
        saved = json.loads(self.store.read_bytes())
        for (name, repo), tip in zip(self.repos.items(), before):
            self.assertTrue(sync.ancestor(repo, tip, sync.BRANCH))
            self.assertTrue(sync.ancestor(repo, 'main', sync.BRANCH))
            self.assertEqual(sync.git(repo, 'show', sync.BRANCH + ':qml'), 'personal')
            self.assertEqual(sync.git(repo, 'rev-parse', 'main'), saved['revisions'][name]['base'])
        hub = self.repos['inir-hub']
        sync.git(hub, 'switch', '-q', sync.BRANCH)
        self.add(hub, 'fork', 'manual')
        self.run_sync()
        self.assertEqual(self.verify.call_count, 2)

    def test_recheck_cached_bytes(self):
        self.run_sync()
        key = json.loads(self.store.read_bytes())['hub']['sample'][1]
        (self.state / 'blobs' / key).write_bytes(b'invalid')
        with self.assertRaisesRegex(RuntimeError, 'Corrupt fork cache'):
            self.run_sync()

    def test_conflict_never_pushes_either_repository(self):
        before = self.tips()
        self.add(self.repos['inir'], 'safe', 'new')
        self.add(self.repos['inir-hub'], 'qml', 'conflict')
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_sync()
        self.assertEqual(self.tips(), before)
        self.assertFalse(self.store.exists())
        self.assertEqual(sync.git(self.state/'repos/inir-hub', 'status', '--porcelain'), '')

    def test_gate_failure_and_concurrent_work(self):
        self.run_sync()
        approved = self.store.read_bytes()
        before = self.tips()
        self.add(self.repos['inir'], 'safe', 'new')
        self.verify.side_effect = RuntimeError('rejected')
        with self.assertRaisesRegex(RuntimeError, 'rejected'):
            self.run_sync()
        (self.state/'repos/inir/unsaved').write_text('mine')
        with self.assertRaisesRegex(RuntimeError, 'Local edits'):
            self.run_sync()
        self.assertEqual(self.tips(), before)
        self.assertEqual(self.store.read_bytes(), approved)


if __name__ == '__main__':
    unittest.main()
