from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from tools import upstream_sync


class UpstreamSyncTests(unittest.TestCase):
    def git(self, repo, *args):
        result = subprocess.run(
            ['git', '-C', str(repo), *args], check=True,
            capture_output=True, text=True, encoding='utf-8')
        return result.stdout.strip()

    def commit(self, repo, filename, content):
        (repo / filename).write_text(content, encoding='utf-8')
        self.git(repo, 'add', filename)
        self.git(repo, 'commit', '-m', filename)
        return self.git(repo, 'rev-parse', 'HEAD')

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.upstream = self.root / 'upstream'
        self.upstream.mkdir()
        self.git(self.upstream, 'init', '--initial-branch=developing')
        self.git(self.upstream, 'config', 'user.name', 'Sync Test')
        self.git(self.upstream, 'config', 'user.email', 'sync@example.test')
        self.commit(self.upstream, 'base.txt', 'base\n')
        self.local = self.root / 'local'
        self.git(self.root, 'clone', str(self.upstream), str(self.local))
        self.git(self.local, 'config', 'user.name', 'Sync Test')
        self.git(self.local, 'config', 'user.email', 'sync@example.test')
        self.git(self.local, 'remote', 'rename', 'origin', 'upstream')
        self.git(self.local, 'switch', '-c', 'codex/own')
        self.commit(self.local, 'local.txt', 'own changes\n')
        patcher = mock.patch.object(upstream_sync, 'ROOT', self.local)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_check_fetches_new_branches_and_preserves_local_changes(self):
        self.git(self.upstream, 'switch', '-c', '2026')
        remote_commit = self.commit(self.upstream, 'remote.txt', 'remote\n')
        before = self.git(self.local, 'rev-parse', 'HEAD')
        (self.local / 'uncommitted.txt').write_text('keep', encoding='utf-8')
        result = upstream_sync.check_updates()
        future = next(row for row in result['upstream_branches'] if row['branch'] == '2026')
        self.assertEqual(future['pending'][0]['commit'], remote_commit)
        self.assertEqual(self.git(self.local, 'rev-parse', 'HEAD'), before)
        self.assertEqual((self.local / 'uncommitted.txt').read_text(), 'keep')

    def test_accept_selects_one_commit_and_skips_repeated_patch(self):
        first = self.commit(self.upstream, 'first.txt', 'first\n')
        second = self.commit(self.upstream, 'second.txt', 'second\n')
        result = upstream_sync.accept_commits([first, first])
        self.assertEqual(result['accepted'], [first])
        self.assertTrue((self.local / 'first.txt').exists())
        self.assertFalse((self.local / 'second.txt').exists())
        repeated = upstream_sync.accept_commits([first])
        self.assertEqual(repeated['already_present'], [first])
        self.assertEqual(repeated['accepted'], [])
        report = upstream_sync.check_updates(offline=True)
        pending = next(row['pending'] for row in report['upstream_branches']
                       if row['branch'] == 'developing')
        self.assertEqual([row['commit'] for row in pending], [second])

    def test_dirty_worktree_is_preserved(self):
        remote_commit = self.commit(self.upstream, 'remote.txt', 'remote\n')
        before = self.git(self.local, 'rev-parse', 'HEAD')
        (self.local / 'local.txt').write_text('uncommitted', encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, '工作区'):
            upstream_sync.accept_commits([remote_commit])
        self.assertEqual(self.git(self.local, 'rev-parse', 'HEAD'), before)
        self.assertEqual((self.local / 'local.txt').read_text(), 'uncommitted')

    def test_local_commit_is_rejected_as_upstream_input(self):
        local_head = self.git(self.local, 'rev-parse', 'HEAD')
        with self.assertRaisesRegex(RuntimeError, '不属于'):
            upstream_sync.accept_commits([local_head])
        self.assertEqual(self.git(self.local, 'rev-parse', 'HEAD'), local_head)

    def test_conflict_retains_recovery_sequence(self):
        self.commit(self.local, 'base.txt', 'local change\n')
        before = self.git(self.local, 'rev-parse', 'HEAD')
        remote_commit = self.commit(self.upstream, 'base.txt', 'upstream change\n')
        with self.assertRaisesRegex(RuntimeError, 'cherry-pick --continue'):
            upstream_sync.accept_commits([remote_commit])
        self.assertEqual(self.git(self.local, 'rev-parse', 'CHERRY_PICK_HEAD'), remote_commit)
        self.git(self.local, 'cherry-pick', '--abort')
        self.assertEqual(self.git(self.local, 'rev-parse', 'HEAD'), before)
        self.assertEqual((self.local / 'base.txt').read_text(), 'local change\n')

    def test_merge_commit_requires_mainline(self):
        self.git(self.upstream, 'switch', '-c', 'feature')
        self.commit(self.upstream, 'feature.txt', 'feature\n')
        self.git(self.upstream, 'switch', 'developing')
        self.commit(self.upstream, 'other.txt', 'other\n')
        self.git(self.upstream, 'merge', '--no-ff', 'feature', '-m', 'merge feature')
        merge_commit = self.git(self.upstream, 'rev-parse', 'HEAD')
        with self.assertRaisesRegex(RuntimeError, 'mainline'):
            upstream_sync.accept_commits([merge_commit])
        result = upstream_sync.accept_commits([merge_commit], mainline=1)
        self.assertEqual(result['accepted'], [merge_commit])
        self.assertTrue((self.local / 'feature.txt').exists())


if __name__ == '__main__':
    unittest.main()
