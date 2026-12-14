"""Scheduled bus pickups at the sampled stops, using the collector's GTFS files."""
import csv
import io
import json
import re
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from common import ROOT, TRANSLINK_NOTICE, date, iso, now
from timetable import service_timestamp

NOTICES = {
    'halifax': 'Contains information licensed under the Open Government Licence — Halifax.',
    'translink': TRANSLINK_NOTICE,
}
PATH = Path('web/data/world/stop-schedule.json')


def headsign(route, raw, numbers):
    """Keep the destination and branch, omitting an already displayed route number."""
    label = ' '.join(raw.split())
    prefix, _, rest = label.partition(' ')
    if prefix == route:
        label = rest
    elif prefix in numbers:
        # Some 509 trips at Carvolth have a sign saying 562. Do not guess.
        return ''
    via, sep, destination = label.partition('/To ')
    if sep:
        label = f'{destination} via {via}'
    if label.isupper() and label not in {"UBC","SFU","YVR","BCIT"}:
        label = re.sub(r'\b(To|Via)\b', lambda m: m[0].lower(), label.title())
    return label


def pickups(z, table, selected):
    def rows(filename):
        with z.open(filename+'.txt') as stream:
            yield from csv.DictReader(io.TextIOWrapper(stream, encoding='utf-8-sig', newline=''))

    routes = {r['route_id']: r['route_short_name'].strip()
              for r in rows('routes') if r['route_type'] == '3' and r['route_short_name'].strip()}
    numbers = set(routes.values())
    labels = {t['trip_id']: t.get('trip_headsign', '')
              for t in rows('trips') if t['route_id'] in routes}
    candidates = []
    final = defaultdict(int)
    # GTFS does not require stop_times to be sorted. Some final rows say pickup
    # allowed even when there is no subsequent stop on the trip.
    for r in rows('stop_times'):
        trip, stop, seq = r['trip_id'], r['stop_id'], r['stop_sequence']
        final[trip] = max(final[trip], int(seq))
        if stop not in selected or trip not in labels or r.get('pickup_type', '') not in ('', '0'):
            continue
        # The collector rejects duplicate stop sequences and frequency service.
        if trip not in table.trips or not table.times.get((trip, stop, seq)):
            continue
        route_id, service = table.trips[trip]
        route = routes[route_id]
        destination = headsign(route, r.get('stop_headsign') or labels[trip], numbers)
        if not destination or not r['departure_time'].strip():
            continue
        h, m, s = map(int, r['departure_time'].strip().split(':'))
        if not 0 <= h < 100 or not 0 <= m < 60 or not 0 <= s < 60:
            raise ValueError('Invalid GTFS departure time')
        candidates.append((trip, int(seq), stop, service, (h*60 + m)*60 + s, route,
                           destination, int(r.get('timepoint') == '0')))
    for trip, seq, *call in candidates:
        if seq < final[trip]:
            yield call


def agency_board(agency, path, table, selected, checked):
    """Resolve exceptions and overnight service before grouping into local dates."""
    zone = ZoneInfo(table.zone)
    today = checked.astimezone(zone).date()
    days = [(today + timedelta(days=i)) for i in range(-7, 15)]
    days = [d for d in days if table.first <= d.strftime('%Y%m%d') <= table.last]
    if today not in days:
        raise ValueError('The static feed does not cover today')
    with zipfile.ZipFile(path) as z:
        with z.open('stops.txt') as f:
            codes = {r['stop_id']: r.get('stop_code', '').strip()
                     for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))}
        calls = list(pickups(z, table, selected))
    if not calls:
        raise ValueError('No boardable bus service')
    # A GTFS service day starts twelve elapsed hours before local noon. During
    # a DST change this need not coincide with the calendar's midnight.
    lookback = 1 + max(row[2] for row in calls) // 86400
    bases = defaultdict(list)
    services = {row[1] for row in calls}
    for offset in range(-lookback, (days[-1] - days[0]).days + 2):
        service_day = (days[0] + timedelta(days=offset)).strftime('%Y%m%d')
        midnight = service_timestamp(service_day, '00:00:00', table.zone)
        for service in services:
            if table.active(service, service_day):
                bases[service].append(midnight)
    selectable = [d.isoformat() for d in days]
    grouped = defaultdict(lambda: defaultdict(list))
    for stop, service, seconds, route, label, approximate in calls:
        for start in bases[service]:
            stamp = start + seconds
            day = datetime.fromtimestamp(stamp, zone).date().isoformat()
            if day in selectable:
                grouped[stop][day].append([stamp, route, label, approximate])
    stops = {
        agency+':'+stop: dict(name=selected[stop]['name'], code=codes[stop],
                             days={d: sorted(rows) for d, rows in dates.items()})
        for stop, dates in sorted(grouped.items())
    }
    return dict(timezone=table.zone, checked=iso(checked), source=table.source['url'],
                source_notice=NOTICES[agency], version=table.source['version'],
                sha256=table.source['sha256'], days=selectable, stops=stops)


def verify(data):
    """Validate public snapshots and return a timestamp for concurrent publication."""
    configs = json.loads((ROOT/'config.json').read_text())
    if not set(data) <= {'checked', *NOTICES} or not data.keys() & NOTICES.keys():
        raise ValueError('Unknown schedule source')
    timestamps = []
    for key, board in data.items():
        if key == 'checked':
            continue
        config = configs[key]
        if (set(board) != {'timezone','source','source_notice','version','checked','sha256','days','stops'}
                or board['source'] != config['static'] or board['source_notice'] != NOTICES[key]
                or board['timezone'] != config.get('display_timezone', config['timezone'])
                or not re.fullmatch('[0-9a-f]{64}', board['sha256']) or not board['stops']):
            raise ValueError('Missing schedule source, stops or attribution')
        zone = ZoneInfo(board['timezone'])
        checked = date(board['checked'])
        timestamps.append(checked)
        dates = board['days']
        if (not 1 <= len(dates) <= 22 or checked.astimezone(zone).date().isoformat() not in dates
                or any(datetime.fromisoformat(b) - datetime.fromisoformat(a) != timedelta(days=1)
                       for a, b in zip(dates, dates[1:]))):
            raise ValueError('Invalid schedule dates')
        for entity, stop in board['stops'].items():
            if (not entity.startswith(key+':') or set(stop) != {'code','name','days'}
                    or not stop['name'] or not stop['days']):
                raise ValueError('Invalid schedule stop')
            for day, rows in stop['days'].items():
                if day not in dates or not rows or rows != sorted(rows):
                    raise ValueError('Invalid or unordered schedule')
                for stamp, route, label, approximate in rows:
                    if (type(stamp) is not int or datetime.fromtimestamp(stamp, zone).date().isoformat() != day
                            or not isinstance(route, str) or not route or not isinstance(label, str) or not label
                            or type(approximate) is not int or approximate not in (0,1)):
                        raise ValueError('Invalid calendar departure')
    if iso(max(timestamps)) != data['checked']:
        raise ValueError('Inconsistent check date')
    return max(timestamps)


def refresh(configs, metadata, root=ROOT, checked=None):
    """Once per local date or new release, read the already downloaded static ZIP."""
    path = root/PATH
    data = json.loads(path.read_text()) if path.exists() else {}
    checked = checked or now()
    changed = False
    network = None
    for key, selected in metadata.items():
        table = configs[key]['table']
        zone = ZoneInfo(table.zone)
        previous = data.get(key)
        if (previous and previous['sha256'] == table.source['sha256'] and
                date(previous['checked']).astimezone(zone).date() == checked.astimezone(zone).date()):
            continue
        board = agency_board(key, root/'.cache'/(key+'.zip'), table, selected, checked)
        if key=='translink' and configs[key].get('network_bus'):
            from translink_network import pack
            network = pack(root/'.cache'/'translink.zip', table, board)
        data[key] = board
        changed = True
    if changed:
        data['checked'] = iso(checked)
        verify(data)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',',':'))+'\n')
        if network is not None:
            from translink_network import save
            save(network, root)
        tmp.replace(path)
