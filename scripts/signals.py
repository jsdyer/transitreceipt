"""Check position feeds. Only dates, fixed states and computed counts survive."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from networks import CLOCK, Failure, require, stamp

FILE = Path(__file__).resolve().parents[1] / 'web/data/world/signals.json'
KEYS = {'auckland':('AT_NZ_API_KEY',), 'prague':('GOLEMIO_API_TOKEN',),
        'washington':('WMATA_API_KEY',), 'sydney':('TFNSW_API_KEY',),
        'saopaulo':('SPTRANS_API_TOKEN',),
        'montevideo':('MONTEVIDEO_TRANSPORT_CLIENT_ID', 'MONTEVIDEO_TRANSPORT_CLIENT_SECRET')}
ERRORS = ('upstream', 'missing', 'rejected', 'quota', 'invalid')
STATS = ('total', 'located', 'timed', 'recent')


def verify_sample(sample, checked):
    require(set(sample) == {'checkedAt', 'issuedAt', *STATS})
    require(stamp(sample['checkedAt']) == checked)
    if sample['issuedAt'] is not None:
        issued = stamp(sample['issuedAt'])
        require(-120 <= (checked-issued).total_seconds() <= 1200)
    counts = [sample[k] for k in STATS]
    require(all(type(x) is int and 0 <= x <= 1_000_000 for x in counts))
    require(counts == sorted(counts, reverse=True))


def verify(data):
    return verify_signals(data, KEYS)


def verify_signals(data, keys):
    checked = verify_rows(data, keys, verify_sample)
    for city, row in data.items():
        if row['sample'] is not None:
            require((row['sample']['issuedAt'] is None) == (city == 'montevideo'))
    return checked


def verify_rows(data, keys, validate):
    require(set(data) == set(keys))
    for row in data.values():
        require(set(row) == {'status', 'checkedAt', 'lastSuccessAt', 'sample'})
        require(row['status'] in ('ok', *ERRORS))
        checked = stamp(row['checkedAt'])
        require((row['status'] == 'ok') == (row['lastSuccessAt'] == row['checkedAt']))
        if row['sample'] is None:
            require(row['lastSuccessAt'] is None)
        else:
            last = stamp(row['lastSuccessAt'])
            require(last <= checked)
            validate(row['sample'], last)
    return max(stamp(row['checkedAt']) for row in data.values())


def read(path):
    if not path.exists():
        return {city:dict(status='pending', checkedAt=None, lastSuccessAt=None, sample=None)
                for city in KEYS}
    data = json.loads(path.read_bytes())
    missing = set(KEYS) - set(data)
    if missing in ({'montevideo'}, {'montevideo', 'saopaulo'}):
        # Only migrate the known earlier editions. Never publish invented data.
        verify_signals(data, set(KEYS)-missing)
        for city in sorted(missing):
            data[city]=dict(status='pending',checkedAt=None,lastSuccessAt=None,sample=None)
    else:
        verify(data)
    return data


def embed(stage):
    """No separate data endpoint. Bind the displayed totals and health to the same check."""
    path = stage / 'data/world/signals.json'
    data = read(path)
    path.unlink(missing_ok=True)
    # A named freshness probe avoids relying on the order of the shared health list.
    oldest = min((row['checkedAt'] for row in data.values() if row['checkedAt']), default=None)
    (stage / 'data/signals-status.json').write_text(json.dumps(dict(checkedAt=oldest))+'\n')
    page = stage / 'signals/index.html'
    content = page.read_text(encoding='utf-8')
    marker = '<script id="signals-data" type="application/json">{}</script>'
    require(content.count(marker) == 1)
    page.write_text(content.replace(marker, marker.replace('{}', json.dumps(data, allow_nan=False))),
                    encoding='utf-8')
    return [dict(key=key, **{k:data[city][k] for k in ('status','checkedAt','lastSuccessAt')})
            for city, names in KEYS.items() for key in names]


def collect(city, key, now, previous, fetch, validate=verify_sample):
    checked = now.strftime(CLOCK)
    try:
        credentials = key if isinstance(key, tuple) else (key,)
        if any(not k or not k.strip() for k in credentials):
            raise Failure('missing')
        if any(not k.isascii() or not k.isprintable() or any(c.isspace() for c in k)
               for k in credentials):
            raise Failure('rejected')
        result = fetch(city, key, now)
        require('checkedAt' not in result)
        sample = dict(checkedAt=checked, **result)
        validate(sample, stamp(checked))
        serialized = json.dumps(sample,ensure_ascii=False)
        require(all(k not in serialized for k in credentials))
        return dict(checkedAt=checked, lastSuccessAt=checked, status='ok', sample=sample)
    except Failure as error:
        state = error.args[0] if len(error.args) == 1 and error.args[0] in ERRORS else 'invalid'
    except OSError:
        state = 'upstream'
    except Exception:
        # A network exception or parse error may include user data, headers or a body.
        state = 'invalid'
    return dict(checkedAt=checked, lastSuccessAt=previous['lastSuccessAt'], status=state,
                sample=previous['sample'])


def due(previous, now, event, force):
    if not previous['checkedAt']:
        return True
    age = (now-stamp(previous['checkedAt'])).total_seconds()
    return age >= 1 and (force or (event != 'push' and age >= 45*60))


def main():
    import citybus, saopaulo, montevideo
    prior = read(FILE)
    force = os.getenv('RECHECK_SIGNALS') == 'true'
    event = os.getenv('GITHUB_EVENT_NAME')

    def check(city):
        now = datetime.now(timezone.utc)
        if not due(prior[city], now, event, force):
            return prior[city]
        fetch = {'saopaulo':saopaulo.fetch, 'montevideo':montevideo.fetch}.get(city, citybus.fetch)
        values = tuple(os.getenv(name) for name in KEYS[city])
        return collect(city, values[0] if len(values)==1 else values, now, prior[city], fetch)

    with ThreadPoolExecutor(max_workers=4) as pool:
        data = dict(zip(KEYS, pool.map(check, KEYS)))
    verify(data)
    if data != prior:
        FILE.write_text(json.dumps(data, indent=2)+'\n', encoding='utf-8')
    for city, row in data.items():
        print(city, row['status'], row['checkedAt'])
    failed = any(r['status'] != 'ok' for r in data.values())
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
            print('failed='+str(failed).lower(), file=out)
    elif failed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
