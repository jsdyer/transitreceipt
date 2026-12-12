"""Aggregate bus GTFS-RT by public route. Request credentials stay out of the public data."""
from collections import Counter, defaultdict
import csv
import io
import json
from pathlib import Path
from datetime import datetime, timezone, timedelta
from zipfile import ZipFile
from zoneinfo import ZoneInfo
from urllib.request import urlopen

from hashlib import sha256
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler, Request
import os
import re

from google.transit import gtfs_realtime_pb2 as gtfs

AGENT = 'CoolCode-Receipts/1.0 (+https://coolcode.ca/transitreceipt/)'
STM_ROOT = 'https://api.stm.info/pub/od/gtfs-rt/ic/v2/'
STO_ROOT = 'https://gtfs.sto.ca/download.php'


class NoRedirects(HTTPRedirectHandler):
    """A different host must never receive credentials."""
    def redirect_request(self, *args):
        return None


def realtime_request(city, kind, when):
    headers = {'User-Agent': AGENT, 'Cache-Control': 'no-cache'}
    if city == 'stm':
        endpoint = {'positions': 'vehiclePositions', 'trips': 'tripUpdates'}[kind]
        key = os.environ.get('STM_API_KEY', '').strip() or os.environ['STM_CLIENT_ID'].strip()
        if not key:
            raise ValueError('Missing STM ID')
        headers['apiKey'] = key
        url = STM_ROOT + endpoint
    elif city == 'stm_via_transitland':
        endpoint = {'positions': 'vehicle_positions.pb', 'trips': 'trip_updates.pb'}[kind]
        key = os.environ['TRANSITLAND_API_KEY'].strip()
        if not key:
            raise ValueError('Missing Transitland key')
        headers['apikey'] = key
        url = ('https://transit.land/api/v2/rest/feeds/f-f25d-socitdetransportdemontral~rt/'
               'download_latest_rt/' + endpoint)
    elif city == 'sto':
        key = os.environ['STO_GTFS_RT_PUBLIC_KEY'].strip().upper()
        secret = os.environ['STO_GTFS_RT_SECRET'].strip()
        if not re.fullmatch('[A-F0-9]{32}', key) or not re.fullmatch('[a-fA-F0-9]{64}', secret):
            raise ValueError('Check STO configuration')
        stamp = when.astimezone(timezone.utc).strftime('%Y%m%dT%H%MZ')
        signature = sha256((secret + stamp).encode()).hexdigest().upper()
        kind = {'positions': 'vehicule', 'trips': 'trip'}[kind]
        url = STO_ROOT + '?' + urlencode({'hash': signature, 'file': kind, 'key': key})
    else:
        raise ValueError('Unknown source')
    return Request(url, headers=headers)


def realtime(city, kind):
    try:
        req = realtime_request(city, kind, datetime.now(timezone.utc))
        with build_opener(NoRedirects()).open(req, timeout=25) as response:
            data = response.read(25_000_001)
        if len(data) > 25_000_000:
            raise ValueError('Unexpected size')
        feed = gtfs.FeedMessage.FromString(data)
        if not feed.IsInitialized() or not feed.header.timestamp or feed.header.incrementality:
            raise ValueError('Invalid feed')
        return feed
    except HTTPError as err:
        invalid = city == 'stm' and err.read(64).strip().lower() == b'invalid api key'
        print(city, kind, 'HTTP', int(err.code), 'key rejected' if invalid else '')
    except KeyError:
        print(city, kind, 'Configuration missing')
    except Exception:
        print(city, kind, 'Feed unavailable or invalid')
    return None


CACHE = Path(__file__).resolve().parents[1] / 'web/data/world/qc-names.json'
STM_STATIC = 'https://www.stm.info/sites/default/files/gtfs/gtfs_stm.zip'
LAND_STATIC = 'https://transit.land/api/v2/rest/feeds/f-f25d-socitdetransportdemontral/download_latest_feed_version'
STM_SOURCE = 'https://www.stm.info/a-propos/documents-donnees/donnees-ouvertes'
STO_STATIC = 'https://contenu.sto.ca/GTFS/GTFS.zip'
EASTERN = ZoneInfo('America/Toronto')
DAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')


def iso(when):
    return when.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def public_file(url, cap):
    req = Request(url, headers={'User-Agent': AGENT})
    if url == LAND_STATIC:
        # Never send Transitland's private header to the GTFS storage host.
        req.add_unredirected_header('apikey', os.environ['TRANSITLAND_API_KEY'].strip())
    with urlopen(req, timeout=48) as resp:
        if not resp.geturl().startswith('https://'):
            raise ValueError('Expected secure GTFS download')
        data = resp.read(cap+1)
    if not data or len(data) > cap:
        raise ValueError('Invalid GTFS download')
    return data


def schedule(city, start):
    urls = (STM_STATIC, STM_SOURCE, LAND_STATIC) if city == 'stm' else (STO_STATIC,)
    for source in urls:
        try:
            url = source
            if source == STM_SOURCE:
                page = public_file(STM_SOURCE, 2_000_000).decode()
                path = re.search(r'href="(/getContentAsset/[a-f0-9/-]+/GTFS_STM\.zip(?:\?language=fr)?)"', page, re.I)
                if not path:
                    continue
                url = 'https://www.stm.info' + path.group(1)
            with ZipFile(io.BytesIO(public_file(url, 150_000_000))) as z:
                data = catalogue(z, start)
            data['viaTransitland'] = source == LAND_STATIC
            return data
        except Exception:
            # Provider errors can include signed URLs. Report only a fixed label.
            print(city, 'Timetable source failed', urls.index(source) + 1)
    raise ValueError('No current schedule')


def catalogue(z, start):
    def reader(name, size=55_000_000):
        if z.getinfo(name+'.txt').file_size > size:
            raise ValueError('Unexpected GTFS file size')
        return io.TextIOWrapper(z.open(name+'.txt'), encoding='utf-8-sig', newline='')

    def table(name):
        with reader(name) as stream:
            yield from csv.DictReader(stream)

    # A service date is the agency's operating day, including trips after 24:00.
    dates = [start + timedelta(days=i) for i in range(15)]
    active = {day.strftime('%Y%m%d'): set() for day in dates}
    if 'calendar.txt' in z.namelist():
        for r in table('calendar'):
            for day, key in zip(dates, active):
                if r['start_date'] <= key <= r['end_date'] and r[DAYS[day.weekday()]] == '1':
                    active[key].add(r['service_id'])
    for r in table('calendar_dates'):
        services = active.get(r['date'])
        if services is not None:
            if r['exception_type'] == '1':
                services.add(r['service_id'])
            if r['exception_type'] == '2':
                services.discard(r['service_id'])

    routes = {r['route_id']: r['route_long_name'].strip() for r in table('routes')
              if r['route_type'] == '3' and r['route_id'].isdigit()}
    names = {r['stop_id']: r['stop_name'].strip() for r in table('stops')
             if r['stop_id'].isdigit()}
    trips, counts, stops = {}, defaultdict(Counter), defaultdict(set)
    for r in table('trips'):
        route = r['route_id']
        if route in routes:
            trips[r['trip_id']] = route
            counts[r['service_id']][route] += 1
    if not routes or not names or not counts:
        raise ValueError('Incomplete bus schedule')
    with reader('stop_times', 850_000_000) as f:
        times = csv.reader(f)
        fields = next(times)
        t, s = fields.index('trip_id'), fields.index('stop_id')
        for row in times:
            route = trips.get(row[t])
            if route:
                stops[route].add(row[s])
    daily = {}
    for key, services in active.items():
        total = Counter()
        for service in services:
            total.update(counts[service])
        if total:
            daily[datetime.strptime(key, '%Y%m%d').date().isoformat()] = dict(total)
    if not daily or not stops:
        raise ValueError('No current service dates')
    return {'checked': start.isoformat(), 'routes': routes, 'names': names,
            'days': daily, 'stops': {k: len(v) for k,v in stops.items()}}


def schedules(cache, now):
    day = now.astimezone(EASTERN).date()
    try:
        d = json.loads(cache.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        d = {}
    updated = False
    for city in ('stm','sto'):
        if d.get(city, {}).get('checked', '') > (day-timedelta(days=7)).isoformat():
            continue
        try:
            d[city] = schedule(city, day)
            updated = True
        except Exception:
            print(city, 'Timetable unavailable. Keeping previously checked schedule, if present.')
    if updated:
        d['checked'] = iso(now)
        cache.parent.mkdir(exist_ok=True, parents=True)
        cache.write_text(json.dumps(d, ensure_ascii=False, separators=(',',':'))+'\n', encoding='utf-8')
    return d


def recent(feed, now):
    # The paired hourly sample compares fresh reports, never a stale fallback.
    return feed is not None and -120 <= now.timestamp() - feed.header.timestamp <= 900


def summarize(city, table, positions, trips, now, via_transitland, *, trips_via_transitland=None):
    day = now.astimezone(EASTERN).date()
    def times(stamp):
        return iso(datetime.fromtimestamp(stamp, timezone.utc))
    # Keep vehicle IDs in memory only. Count the latest observation once per bus.
    seen = defaultdict(dict)
    arrivals = defaultdict(dict)
    if recent(positions, now):
        for entity in positions.entity:
            v = entity.vehicle
            if (entity.is_deleted or not entity.HasField('vehicle') or not v.trip.route_id.isdigit()
                    or (v.timestamp and abs(positions.header.timestamp-v.timestamp) > 900)):
                continue
            identifier = v.vehicle.id or entity.id
            if identifier:
                reports = seen[v.trip.route_id]
                stamp = v.timestamp or positions.header.timestamp
                if identifier not in reports or reports[identifier][0] <= stamp:
                    status = v.occupancy_status if v.HasField('occupancy_status') else None
                    reports[identifier] = (stamp, status)
    else:
        positions = None
    if recent(trips, now):
        stamp = trips.header.timestamp
        for entity in trips.entity:
            update = entity.trip_update
            route = update.trip.route_id
            if (entity.is_deleted or not route.isdigit()
                    or update.trip.schedule_relationship in (3, 7)):
                continue
            for stop in update.stop_time_update:
                code, event = stop.stop_id, stop.arrival
                if (not code.isdigit() or stop.schedule_relationship in (1, 2)
                        or not stamp <= event.time < stamp + 3600):
                    continue
                previous = arrivals[route].get(code)
                if previous is None or event.time < previous.time:
                    arrivals[route][code] = event
    else:
        trips = None
    days = [table.get('days', {}).get((day+timedelta(days=i)).isoformat()) for i in range(7)]
    rows = []
    for route in sorted(set(table.get('routes', {})) | set(seen) | set(arrivals), key=lambda k: (int(k), k)):
        known = route in table.get('routes', {})
        week = [d.get(route, 0) if d and known else None for d in days]
        listing = [
            {'stop': code, 'name': table.get('names', {}).get(code, ''), 'time': times(event.time),
             'delay': event.delay if event.HasField('delay') else None}
            for code, event in sorted(arrivals[route].items(), key=lambda r: (r[1].time, r[0]))
        ]
        rows.append({'route': route, 'name': table.get('routes', {}).get(route, ''),
                     'n': len(seen[route]) or None, 'scheduled': week[0], 'week': week,
                     'stops': table.get('stops', {}).get(route), 'arrivals': listing,
                     'predictions': len(listing)})
        if city == 'stm' and seen[route]:
            counts = Counter(gtfs.VehiclePosition.OccupancyStatus.Name(status)
                             for _, status in seen[route].values()
                             if status is not None and status != gtfs.VehiclePosition.NO_DATA_AVAILABLE)
            if counts:
                rows[-1]['occupancy'] = dict(counts)
    if not rows:
        return None
    source = positions or trips
    source_time = times(source.header.timestamp) if source else None
    if city == 'sto':
        edition = source_time[:10] if source_time else table['checked']
        credit = ("This service incorporates the open data provided by the Société de transport de "
                  "l'Outaouais (STO). The STO is not responsible for the accuracy of the information "
                  f"generated by this app. Last update: {edition}.")
    else:
        credit = "Bus data from Société de transport de Montréal (STM), CC BY 4.0. Aggregated by CoolCode."
        partner_trips = via_transitland if trips_via_transitland is None else trips_via_transitland
        for label, feed, partner in [('Vehicle reports', positions, via_transitland),
                                     ('Stop predictions', trips, partner_trips)]:
            if feed is not None:
                credit += f" {label} " + ("via Transitland." if partner else "direct from STM.")
        via_transitland = bool((positions is not None and via_transitland)
                               or (trips is not None and partner_trips))
        if table.get('viaTransitland'):
            credit += " Timetable via Transitland."
    return {'checked': iso(now), 'sourceTime': source_time, 'available': positions is not None,
            'tripTime': times(trips.header.timestamp) if trips else None,
            'serviceDate': day.isoformat(), 'scheduleChecked': table.get('checked'),
            'metric': 'vehicles', 'rows': rows, 'credit': credit,
            'viaTransitland': via_transitland or table.get('viaTransitland', False)}


def collect():
    tables = schedules(CACHE, datetime.now(timezone.utc))
    out = {}
    for city in ('stm', 'sto'):
        try:
            pos = realtime(city, 'positions')
            alt = city == 'stm' and not recent(pos, datetime.now(timezone.utc))
            if alt:
                pos = realtime('stm_via_transitland', 'positions')
            trips = realtime(city, 'trips')
            alt_trips = city == 'stm' and not recent(trips, datetime.now(timezone.utc))
            if alt_trips:
                trips = realtime('stm_via_transitland', 'trips')
            now = datetime.now(timezone.utc)
            data = summarize(city, tables.get(city, {}), pos, trips, now, alt,
                             trips_via_transitland=alt_trips)
            if data:
                out[city] = data
        except Exception:
            print(city, 'Cannot process this reading')
    return out
