"""Match SL TripUpdates to the national GTFS Sweden 3 archive (Samtrafiken, CC0)."""
import csv
import gzip
import io
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from tempfile import TemporaryFile
import time
import traceback
from urllib.parse import urlencode
from zipfile import ZipFile

from networks import CLOCK, Failure, classify_text, download, require
import sweden

KEYS = {'static': 'TRAFIKLAB_SWEDEN3_STATIC_KEY', 'realtime': 'TRAFIKLAB_SWEDEN3_RT_KEY'}
PATHS = {'static': 'gtfs-sweden/sweden.zip', 'realtime': 'gtfs-rt-sweden/sl/TripUpdatesSweden.pb'}
ARCHIVE_LIMIT = 1_500_000_000
FEED_LIMIT = 32_000_000
AGENCIES = {'ab storstockholms lokaltrafik', 'storstockholms lokaltrafik', 'sl', 'sl pendeltåg'}


def retrieve(kind, key, fetch, target, deadline):
    if not key:
        raise Failure('missing')
    limit = ARCHIVE_LIMIT if kind == 'static' else FEED_LIMIT
    url = 'https://opendata.samtrafiken.se/' + PATHS[kind] + '?' + urlencode({'key':key})
    headers = {'Accept-Encoding':'gzip', 'Accept':'*/*'}
    with TemporaryFile() as wire:
        fetch(url, headers, limit, deadline, disk=wire)
        wire.seek(0)
        packed = wire.read(2) == b'\x1f\x8b'
        wire.seek(0)
        if not packed:
            return target(wire)
        with gzip.GzipFile(fileobj=wire) as stream, TemporaryFile() as decoded:
            while block := stream.read(512 * 1024):
                require(decoded.tell() + len(block) <= limit)
                if time.monotonic() > deadline:
                    raise Failure('upstream')
                decoded.write(block)
            decoded.seek(0)
            return target(decoded)


def realtime(stream, now):
    from google.transit import gtfs_realtime_pb2 as gt
    raw = stream.read(FEED_LIMIT + 1)
    require(0 < len(raw) <= FEED_LIMIT)
    if raw.lstrip().startswith((b'{', b'<', b'Invalid ', b'Unauthorized')):
        raise Failure(classify_text(raw[:2048]))
    feed = gt.FeedMessage()
    feed.ParseFromString(raw)
    require(feed.IsInitialized() and not feed.header.incrementality and feed.header.timestamp)
    issued = feed.header.timestamp
    if not -120 <= now.timestamp() - issued <= 300:
        raise Failure('upstream')
    # An empty full snapshot is meaningful. An unrelated feed is an error.
    items = [x.trip_update for x in feed.entity if not x.is_deleted and x.HasField('trip_update')]
    require(not feed.entity or items)
    return issued, items


def stop_rows(archive):
    # The national file can be over 1 GB. Read it once, retaining only the
    # requested SL trips, and never inflate the much larger shapes file.
    files = [f for f in archive.infolist() if f.filename.lower() == 'stop_times.txt']
    require(len(files) == 1 and 0 < files[0].file_size <= 3_000_000_000)
    with archive.open(files[0]) as binary, io.TextIOWrapper(binary, encoding='utf-8-sig', newline='') as source:
        reader = csv.reader(source)
        names = next(reader)
        require(len(set(names)) == len(names)
                and {'trip_id','stop_id','stop_sequence','departure_time'} <= set(names))
        column = names.index('trip_id')
        for row in reader:
            if row:
                require(len(row) == len(names))
                yield row[column], names, row


def calls(data, wanted):
    by_seq, by_stop = {}, defaultdict(list)
    wanted = wanted.intersection(data['trips'])
    stops = set()
    for n, (tid, names, values) in enumerate(stop_rows(data['archive'])):
        if n % 50000 == 0 and time.monotonic() > data['deadline']:
            raise Failure('upstream')
        if tid not in wanted:
            continue
        row = dict(zip(names, values))
        sid = row['stop_id']
        seq = int(row['stop_sequence'])
        require(sid and seq >= 0 and (tid,seq) not in by_seq and len(by_seq) < 350000)
        by_seq[tid,seq] = row
        by_stop[tid,sid].append(row)
        stops.add(sid)
    for row in sweden.read(data['archive'], 'stops', 'stop_id', 'stop_name'):
        sid = row['stop_id']
        if sid in stops:
            require(sid not in data['stops'])
            data['stops'][sid] = row
    print('Stockholm SL active trips, calls and stops:', len(wanted), len(by_seq), len(data['stops']))
    return by_seq, by_stop


def timetable(stream, feed, now, deadline):
    head = stream.read(2048)
    if not head.startswith(b'PK'):
        raise Failure(classify_text(head))
    stream.seek(0)
    issued, items = feed if feed is not None else (int(now.timestamp()), [])
    today = datetime.fromtimestamp(issued,sweden.LOCAL).date()
    days = {d.strftime('%Y%m%d'):sweden.service_zero(d)
            for d in (today+timedelta(days=i) for i in (-1,0,1))}
    with ZipFile(stream) as archive:
        agency = sweden.indexed(archive,'agency','agency_id','agency_name','agency_timezone')
        sl = {aid for aid, a in agency.items() if a['agency_name'].strip().casefold() in AGENCIES
              and a['agency_timezone'] == 'Europe/Stockholm'}
        routes = sweden.indexed(archive,'routes','route_id','agency_id','route_short_name')
        routes = {rid:r for rid,r in routes.items() if r['agency_id'] in sl}
        require(routes)
        # Trafiklab's actual operating dates are specified in calendar_dates.
        active = defaultdict(set)
        seen = set()
        for r in sweden.read(archive, 'calendar_dates', 'service_id', 'date', 'exception_type'):
            sid, day = r['service_id'], r['date']
            if day in days:
                require((sid, day) not in seen and r['exception_type'] in ('1', '2'))
                seen.add((sid,day))
                if r['exception_type'] == '1':
                    active[sid].add(day)
        wanted = {u.trip.trip_id for u in items if u.trip.schedule_relationship == 0 and u.trip.trip_id}
        trips = {}
        current = today.strftime('%Y%m%d')
        has_service = False
        for row in sweden.read(archive, 'trips','trip_id','route_id','service_id'):
            if row['route_id'] not in routes:
                continue
            dates = active.get(row['service_id'])
            if not dates:
                continue
            if current in dates:
                has_service = True
            tid = row['trip_id']
            if tid in wanted:
                require(tid not in trips)
                trips[tid] = row
        require(has_service)
        # When the realtime source is unavailable, still verify the static files.
        require(next(stop_rows(archive), None) and next(sweden.read(archive, 'stops', 'stop_id','stop_name'), None))
        if feed is None:
            return None
        stamp = datetime.fromtimestamp(issued, timezone.utc).strftime(CLOCK)
        if not items or all(t.trip.schedule_relationship == t.trip.CANCELED for t in items):
            return dict(issuedAt=stamp, total=0, rows=[])
        print('Stockholm SL updates, referenced trips and active matches:', len(items), len(wanted), len(trips))
        if not trips:
            return None
        data = dict(archive=archive, deadline=deadline, days=days, active=active, trips=trips,
                    routes=routes, stops={})
        result = sweden.match(data,feed,now.strftime(CLOCK),lookup=calls)
        if result is None:
            return None
        rows = [{k:v for k,v in row.items() if k != 'delay'} for row in result['rows'][:100]]
        return dict(issuedAt=stamp, total=result['matched'], rows=rows)


def collect(now, keys, fetch=download):
    """Retrieve the timestamped feed first, then stream just the timetable tables needed."""
    states, feed, sample = {}, None, None
    end = time.monotonic() + 290
    for kind in ('realtime','static'):
        key = keys.get(KEYS[kind], '').strip()
        try:
            if kind == 'realtime':
                feed = retrieve(kind, key, fetch, lambda f: realtime(f,now), time.monotonic()+42)
            else:
                sample = retrieve(kind, key, fetch, lambda f: timetable(f,feed,now,end), end-70)
                if sample is not None:
                    safe = json.dumps(sample, ensure_ascii=False)
                    require(all(not keys.get(name) or keys[name].strip() not in safe for name in KEYS.values()))
                elif feed is not None:
                    print('::error title=Stockholm SL::No unambiguous departure matches.')
            states[kind] = 'ok'
        except Exception as exc:
            sample = None
            state = str(exc) if isinstance(exc,Failure) and str(exc) in sweden.STATES-{'ok'} else 'invalid'
            code = getattr(exc, 'code', None)
            states[kind] = 'invalid' if code == 406 else state
            lines = '/'.join(str(f.lineno) for f in traceback.extract_tb(exc.__traceback__) if f.filename == __file__)
            print('::error title=Stockholm SL::', kind, states[kind], lines, code if type(code) is int else '')
    return states, sample
