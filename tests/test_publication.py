"""Exercise the actual push and recovery path against a temporary bare origin."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from common import save


def git(repo, *args):
    return subprocess.check_output(['git', *args], cwd=repo, stderr=subprocess.PIPE)


class PublicationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.origin = root / 'origin'
        self.local = root / 'collector'
        self.peer = root / 'editor'
        self.patch = root / 'recovery.patch'
        git(root, 'init', '--bare', '-b', 'main', str(self.origin))
        for repo in (self.local, self.peer):
            git(root, 'clone', str(self.origin), str(repo))
            git(repo, 'config', 'user.name', 'Receipt test')
            git(repo, 'config', 'user.email', 'receipt@example.invalid')
            if repo == self.local:
                self.status = repo / 'collection-status.json'
                self.status.write_text('{}')
                git(repo, 'add', '.')
                git(repo, 'commit', '-m', 'initial')
                git(repo, 'push', 'origin', 'HEAD:main')
        self.status.write_text(json.dumps({'checked_at':'2026-12-01T00:00:00Z','providers':[]}))
        self.receipt = save(dict(schema=1, kind='observation', entity='stop', captured_at='2026-12-01T00:00:00Z',
                                 source_sha256='a'*64, source_url='https://example.org/feed',
                                 items=[dict(target='trip', value=1)]), self.local)
        (self.local / 'private.log').write_text('never-upload-this')

    def edit(self, path, content):
        (self.peer / path).write_text(content)
        git(self.peer, 'add', path)
        git(self.peer, 'commit', '-m', 'concurrent change')
        git(self.peer, 'push', 'origin', 'HEAD:main')

    def publish(self):
        return subprocess.run([sys.executable, ROOT / 'scripts/publish_receipts.py', self.patch],
                              cwd=self.local, capture_output=True)

    def test_direct_and_idempotent(self):
        self.publish().check_returncode()
        first = git(self.origin, 'rev-parse', 'main')
        self.publish().check_returncode()
        self.assertEqual(first, git(self.origin, 'rev-parse', 'main'))
        self.assertNotIn(b'private.log', git(self.origin, 'ls-tree', '-r', 'main'))

    def test_rebase_preserves_concurrent_code_and_exact_receipt_bytes(self):
        self.edit('page.html', 'new design')
        self.publish().check_returncode()
        self.assertEqual(git(self.origin, 'show', 'main:page.html'), b'new design')
        self.assertEqual(git(self.origin, 'show', 'main:'+str(self.receipt.relative_to(self.local))), self.receipt.read_bytes())

    def test_conflict_keeps_remote_and_recoverable_public_patch(self):
        self.edit('collection-status.json', '{"newer":true}')
        self.assertNotEqual(self.publish().returncode, 0)
        self.assertEqual(git(self.origin, 'show', 'main:collection-status.json'), b'{"newer":true}')
        self.assertNotIn(b'never-upload-this', self.patch.read_bytes())
        git(self.peer, 'apply', '--include=archive/*', str(self.patch))
        self.assertEqual((self.peer/self.receipt.relative_to(self.local)).read_bytes(), self.receipt.read_bytes())

    def test_unexpected_archive_file_is_never_exported(self):
        (self.local/'archive/private.log').write_text('never-upload-this')
        self.assertNotEqual(self.publish().returncode, 0)
        self.assertFalse(self.patch.exists())

    def test_extra_status_fields_are_never_exported(self):
        self.status.write_text('{"token":"never-upload-this"}')
        self.assertNotEqual(self.publish().returncode, 0)
        self.assertFalse(self.patch.exists())
