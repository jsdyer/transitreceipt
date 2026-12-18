"""Build two independent, reviewed historical editions from local source files."""
import argparse
import csv
import gzip
import io
import json
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from common import ROOT, date, digest, validate
from timetable import Timetable, service_timestamp

DAYS = [f'202612{day:02d}' for day in range(9, 18)]
ROUTE, DIRECTION, STOP = '3', '1', '7285'
EDITION = '410466dc3b002cc46e173ed5d365543564c8575605dc39b586ec80e71a244c09'


def calls(path):
    table = Timetable(path, json.loads((ROOT/'config.json').read_text())['halifax'], set())
    if table.source['sha256'] != EDITION:
        raise ValueError('Different Halifax edition. Review service dates and archived schedule hashes first.')
    with zipfile.ZipFile(path) as feed:
        def records(name):
            with feed.open(name+'.txt') as raw:
                yield from csv.DictReader(io.TextIOWrapper(raw, encoding='utf-8-sig'))

        trips = {r['trip_id']: r for r in records('trips')
                 if r['route_id'] == ROUTE and r['direction_id'] == DIRECTION}
        planned = {}
        for r in records('stop_times'):
            trip = r['trip_id']
            if trip not in trips or r['stop_id'] != STOP or r['pickup_type'] == '1':
                continue
            if (trip not in table.trips or r['timepoint'] != '1' or r['pickup_type'] != '0'
                    or trips[trip]['trip_headsign'] != '3 BURNSIDE VIA BRIDGE TERMINAL'):
                raise ValueError('Review the boarding pattern before comparing adjacent calls')
            for day in DAYS:
                if table.active(trips[trip]['service_id'], day):
                    key = '|'.join((trip, day, '', STOP, r['stop_sequence']))
                    if key in planned:
                        raise ValueError('Ambiguous scheduled trip')
                    planned[key] = service_timestamp(day, r['arrival_time'], table.zone)
    return table.source, planned


def receipts():
    # UTC files include the previous local evening and the next morning.
    for path in sorted((ROOT/'archive/2026-12').glob('*.json.gz')):
        if not DAYS[0] <= path.name[:8] <= '20261218':
            continue
        receipt = json.loads(gzip.decompress(path.read_bytes()))
        if receipt['entity'] != 'halifax:'+STOP or receipt.get('measurement') != 'stop-encounter':
            continue
        yield path.relative_to(ROOT).as_posix(), validate(receipt)


def match(planned, records):
    """Keep the first eligible encounter per exact trip, never a repeated estimate."""
    forecasts, observations = {}, defaultdict(list)
    polls = defaultdict(set)
    for path, receipt in records:
        window = receipt.get('alerts')
        if not window or window == 'unavailable':
            continue
        captured = int(date(receipt['captured_at']).timestamp())
        if receipt['kind'] == 'forecast':
            polls[window].add(captured)
        for item in receipt['items']:
            key = item['target']
            if key not in planned or item.get('route') != ROUTE or item.get('direction_id', DIRECTION) != DIRECTION:
                continue
            if receipt['kind'] == 'forecast':
                schedule = item.get('schedule') or {}
                if (schedule.get('source', {}).get('sha256') == EDITION
                        and schedule.get('value') == planned[key] and schedule.get('approximate') is False):
                    forecasts.setdefault((key, window), (captured, path))
            elif (item.get('method') in ('Reported at stop', 'GPS encounter')
                  and 0 <= captured - item['value'] <= 120):
                observations[key].append((item['value'], captured, window, item['method'], path))

    rows = {key: dict(target=key, planned=stamp) for key, stamp in planned.items()}
    for (key, window), (start, path) in forecasts.items():
        rows[key].setdefault('forecast', path)
    used = set()
    for key, readings in observations.items():
        for seen, captured, window, method, path in sorted(readings):
            first = forecasts.get((key, window))
            if first and first[0] < seen:
                rows[key].update(forecast=first[1], seen=seen, captured=captured, window=window,
                                 method=method, observation=path)
                used.add(window)
                break
    return sorted(rows.values(), key=lambda row: row['planned']), {w: sorted(polls[w]) for w in sorted(used)}


def halifax(path):
    source, planned = calls(path)
    rows, polls = match(planned, receipts())
    if len(rows) != 637 or not polls:
        raise ValueError('Unexpected coverage for this edition')
    return dict(source=source, stop=STOP, route=ROUTE, direction=DIRECTION, rows=rows, polls=polls)


def toronto(log, codes):
    labels = {}
    with codes.open(encoding='utf-8-sig', newline='') as file:
        for row in csv.DictReader(file):
            if row['CODE'] in labels:
                raise ValueError('Duplicate TTC code')
            # The downloaded description file double-encoded its en dashes.
            labels[row['CODE']] = row['DESCRIPTION'].replace('â\x80\x93', '–')
    grouped = defaultdict(lambda: [0, 0, 0])
    dates, ids = set(), set()
    with log.open(encoding='utf-8-sig', newline='') as file:
        for row in csv.DictReader(file):
            day = datetime.fromisoformat(row['Date']).date().isoformat()
            delay = int(row['Min Delay'])
            if delay < 0 or not row['Code'] or not row['_id'] or row['_id'] in ids:
                raise ValueError('Invalid TTC record')
            ids.add(row['_id'])
            dates.add(day)
            bucket = grouped[day[:7], row['Line'], row['Code']]
            bucket[0] += 1
            bucket[1] += delay > 0
            bucket[2] += delay >= 15
    if len(ids) != 112771 or len(dates) != 669 or min(dates) != '2025-01-01' or max(dates) != '2026-10-31':
        raise ValueError('Review date coverage and source counts before updating the TTC edition')
    lines = sorted({line for _, line, _ in grouped})
    index = {line: i for i, line in enumerate(lines)}
    months = defaultdict(list)
    for (month, line, code), counts in sorted(grouped.items()):
        months[month].append([index[line], code, *counts])
    return dict(first=min(dates), last=max(dates), count=len(ids), codes=labels, lines=lines, months=months,
                logSha256=digest(log.read_bytes()), codesSha256=digest(codes.read_bytes()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gtfs', type=Path)
    parser.add_argument('ttc_log', type=Path)
    parser.add_argument('ttc_codes', type=Path)
    args = parser.parse_args()
    results = {'halifax': halifax(args.gtfs), 'toronto': toronto(args.ttc_log, args.ttc_codes)}
    for name, data in results.items():
        output = ROOT/'web/gaps'/(name+'.json')
        temp = output.with_suffix('.tmp')
        temp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':'))+'\n', encoding='utf8')
        temp.replace(output)
