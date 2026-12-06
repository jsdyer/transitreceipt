"""Push only validated public receipt changes. Keep a recovery patch on failure."""
import gzip
import json
from pathlib import Path
import re
import subprocess
import sys

from common import date, validate


def git(*args, check=True):
    return subprocess.run(['git', *args], check=check, stdout=subprocess.PIPE)


def validate_status(data):
    # Only the public, structured counters belong in the recovery file.
    if set(data) != {'checked_at', 'providers'}:
        raise ValueError('Unexpected status fields')
    date(data['checked_at'])
    counters = {'vehicle_reports', 'with_stop', 'monitored_stop', 'identifiable_fresh', 'encounters'}
    for row in data['providers']:
        if (set(row) - {'name', 'status', 'sample'} or
                row['status'] not in ('collected', 'awaiting API key') or
                set(row.get('sample', {})) - counters or
                any(type(v) is not int for v in row.get('sample', {}).values())):
            raise ValueError('Unexpected provider status')


def publish(backup, configure_auth=False):
    base = git('rev-parse', 'HEAD').stdout.decode().strip()
    if git('diff', '--cached', '--name-only').stdout:
        raise RuntimeError('Unexpected staged changes before receipt publication')
    git('add', '--', 'archive', 'collection-status.json')
    changes = git('diff', '--cached', '--name-status', '--no-renames').stdout.decode().splitlines()
    if not changes:
        return
    paths = []
    for change in changes:
        status, path = change.split('\t')
        if Path(path).is_symlink():
            raise ValueError('Unexpected link in public data')
        payload = git('show', ':' + path).stdout
        if path == 'collection-status.json' and status in ('A', 'M'):
            validate_status(json.loads(payload))
        elif status == 'A' and re.fullmatch(r'archive/\d{4}-\d{2}/\d{8}T\d{6}Z-[0-9a-f]{20}\.json\.gz', path):
            validate(json.loads(gzip.decompress(payload)))
        else:
            raise ValueError('Expected only new immutable receipts and collection status')
        paths.append(path)

    # No checkout, Git config, credentials, raw feeds or logs in the artifact.
    backup.write_bytes(git('diff', '--cached', '--binary', '--no-ext-diff', '--no-textconv').stdout)
    if configure_auth:
        subprocess.run(['gh', 'auth', 'setup-git'], check=True)
    git('commit', '-m', 'data: retain new source receipts')
    original = git('rev-parse', 'HEAD').stdout.decode().strip()
    if not git('push', 'origin', 'HEAD:refs/heads/main', check=False).returncode:
        return

    git('fetch', '--no-tags', 'origin', 'refs/heads/main')
    latest = git('rev-parse', 'FETCH_HEAD').stdout.decode().strip()
    git('merge-base', '--is-ancestor', base, latest)
    if not git('merge-base', '--is-ancestor', original, latest, check=False).returncode:
        return  # The server received the first push before the connection failed.
    if git('diff', '--name-only', base, latest, '--', *paths).stdout:
        raise RuntimeError('Concurrent edits to collected data. Recover the saved patch manually.')
    if git('rebase', '--onto', latest, base, check=False).returncode:
        git('rebase', '--abort', check=False)
        raise RuntimeError('Receipt rebase conflicted. Recover the saved patch manually.')
    # Never force. Another race here leaves the same patch for recovery.
    git('push', 'origin', 'HEAD:refs/heads/main')


if __name__ == '__main__':
    publish(Path(sys.argv[1]), '--github-auth' in sys.argv[2:])
