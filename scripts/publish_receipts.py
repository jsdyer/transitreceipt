"""Push only validated public receipt changes. Keep a recovery patch on failure."""
import gzip
import json
from pathlib import Path
import re
import subprocess
import sys

from common import date, validate


WORLD = {'web/data/world/'+key+'.json' for key in
         ('stm','sto','nyc','london','operators','directory','england','status','qc-names')}
WORLD.add('web/data/feeds.json')
WORLD.add('web/data/world/networks.json')
WORLD.add('web/data/world/signals.json')
WORLD.add('web/data/world/boards.json')
CITIES = {'web/data/world/'+city+'.json':city for city in ('portland','helsinki','stockholm')}
WORLD.update(CITIES)
WORLD.add('web/data/world/sweden.json')
WORLD.add('web/data/world/performance.json')
WORLD.add('web/data/world/laval.json')
WORLD.add('web/data/world/halifax.json')
WORLD.update({'web/data/world/stop-schedule.json','web/data/world/translink-network.json',
              'web/data/world/network-samples.json','web/data/world/bus-positions.json'})


def validate_world(path, data):
    if path == 'web/data/world/boards.json':
        from boards import verify
        return verify(data)
    if path == 'web/data/world/signals.json':
        from signals import verify
        return verify(data)
    if path in CITIES:
        from forecasts import verify
        return verify(CITIES[path],data)
    if path == 'web/data/world/sweden.json':
        from sweden import verify
        return verify(data)
    if path == 'web/data/world/networks.json':
        from networks import verify
        return verify(data)
    if path == 'web/data/world/halifax.json':
        from halifax import verify
        return verify(data)
    if path == 'web/data/world/laval.json':
        from laval import verify
        return verify(data)
    if path == 'web/data/world/bus-positions.json':
        from position_history import verify
        return verify(data)
    if path == 'web/data/world/translink-network.json':
        from translink_network import verify
        return verify(data)
    if path == 'web/data/world/network-samples.json':
        from network_samples import verify
        return verify(data)
    if path == 'web/data/world/stop-schedule.json':
        from stop_schedule import verify
        return verify(data)
    if path == 'web/data/world/performance.json':
        from performance import verify
        return verify(data)
    if path == 'web/data/feeds.json':
        if set(data) != {'source','retrieved','records'} or len(data['records']) < 400:
            raise ValueError('Invalid feed directory')
        return date(data['retrieved']+'T00:00:00Z')
    if path.endswith('/qc-names.json'):
        if not set(data)&{'stm','sto'} or set(data)-{'checked','stm','sto'}:
            raise ValueError('Invalid timetable coverage')
        return date(data['checked'])
    if path.endswith('/status.json'):
        if set(data) != {'checked','sources'} or not data['sources']:
            raise ValueError('Invalid comparison status')
    elif not data.get('rows') or set(data)-{'checked','sourceTime','tripTime','available',
            'serviceDate','scheduleChecked','metric','rows','credit','viaTransitland','samples'}:
        raise ValueError('Unexpected snapshot data')
    return date(data['checked'])


def git(*args, check=True):
    return subprocess.run(['git', *args], check=check, stdout=subprocess.PIPE)


def validate_status(data):
    # Only the public, structured counters belong in the recovery file.
    if set(data) != {'checked_at', 'providers'}:
        raise ValueError('Unexpected status fields')
    date(data['checked_at'])
    counters = {'vehicle_reports', 'with_stop', 'monitored_stop', 'identifiable_fresh', 'encounters'}
    for row in data['providers']:
        if 'gps' in row:
            from gps_coverage import verify
            verify(row['gps'])
            if row['name'] != 'TransLink · Metro Vancouver' or row['gps']['end'] > date(data['checked_at']).timestamp():
                raise ValueError('Invalid provider GPS coverage')
        if (set(row) - {'name', 'status', 'sample','gps'} or
                row['status'] not in ('collected', 'awaiting API key') or
                set(row.get('sample', {})) - counters or
                any(type(v) is not int for v in row.get('sample', {}).values())):
            raise ValueError('Unexpected provider status')


def replay_receipts(base, original, latest, paths):
    """Only add missing receipts. Two collectors can legitimately update status."""
    if git('status', '--porcelain', '--untracked-files=no').stdout:
        raise RuntimeError('Uncommitted changes after validation. Keep the recovery patch.')
    incoming = set(git('diff', '--name-only', base, latest, '--', *paths).stdout.decode().splitlines())
    keep = []
    for path in paths:
        if path not in incoming:
            keep.append(path)
            continue
        if not git('diff', '--quiet', original, latest, '--', path, check=False).returncode:
            continue  # Already present with the same bytes and file mode.
        if path != 'collection-status.json' and path not in WORLD:
            raise RuntimeError('Different contents at an immutable archive path. Recover the patch manually.')
        if not git('ls-tree', latest, '--', path).stdout.startswith(b'100644 blob '):
            raise RuntimeError('Unexpected remote status file. Recover the patch manually.')
        local = json.loads(git('show', original + ':' + path).stdout)
        remote = json.loads(git('show', latest + ':' + path).stdout)
        if path in WORLD:
            if validate_world(path, local) > validate_world(path, remote):
                keep.append(path)
            continue
        validate_status(remote)
        local_time, remote_time = date(local['checked_at']), date(remote['checked_at'])
        if local_time == remote_time and local != remote:
            raise RuntimeError('Different status reports for the same instant. Recover the patch manually.')
        if local_time > remote_time:
            keep.append(path)

    # The original commit and binary backup still exist. Start from the latest
    # tree so that unrelated edits, other batches and newer status all survive.
    git('switch', '--detach', latest)
    if keep:
        git('restore', '--source=' + original, '--staged', '--worktree', '--', *keep)
        git('commit', '-m', 'data: retain new source receipts alongside concurrent updates')


def publish(backup, configure_auth=False):
    base = git('rev-parse', 'HEAD').stdout.decode().strip()
    if git('diff', '--cached', '--name-only').stdout:
        raise RuntimeError('Unexpected staged changes before receipt publication')
    git('add', '--', 'archive', 'collection-status.json', *sorted(p for p in WORLD if Path(p).exists()))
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
        elif path in WORLD and status in ('A','M'):
            validate_world(path, json.loads(payload))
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
    replay_receipts(base, original, latest, paths)
    # Never force. Another race here leaves the same patch for recovery.
    git('push', 'origin', 'HEAD:refs/heads/main')


if __name__ == '__main__':
    publish(Path(sys.argv[1]), '--github-auth' in sys.argv[2:])
