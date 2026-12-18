"""Laval's dated stop board and one matched sample from each of STL's three feeds."""
from collections import defaultdict
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import zipfile
from zoneinfo import ZoneInfo

from gps_coverage import verify as verify_coverage
from bus_positions import _calls, distance, MAX_AGE, MAX_GAP, RADIUS
from common import ROOT, UTC, date, digest, download, iso, now, validate
from timetable import Timetable, service_timestamp
from translink_network import arrange, calendar, rows, verify_network, write_network

PATH = Path('web/data/world/laval.json')
BASE = 'https://apps.stl.laval.qc.ca/googlefeedtempsreel/v2/'
CONFIG = dict(name='Société de transport de Laval', timezone='America/Montreal',
              static='https://www.stlaval.ca/datas/opendata/GTF_STL.zip',
              vehicles=BASE+'VehiculePositions.pb', trips=BASE+'TripUpdates.pb',
              alerts=BASE+'ServiceAlerts.pb')
NOTICE = ('Data from Société de transport de Laval (STL). This independent tool shows saved information. '
          'Service can change without notice.')
DIRECTIONS = {'E':'East', 'O':'West', 'N':'North', 'S':'South'}
KINDS = ('trips','vehicles','alerts')


def prefix(service):
    # STL combines an edition string and a three-letter day type (including
    # holiday-only exceptions). Require the same edition on routes and stops.
    if not re.fullmatch('[A-Z0-9]+[A-Z]{3}', service):
        raise ValueError('Unexpected STL service ID')
    return service[:-3]


def station(raw, season):
    if not raw.startswith(season) or not re.fullmatch('(?:CP)?[0-9]+', raw[len(season):]):
        raise ValueError('Unknown STL stop identity')
    return raw[len(season):]


def schedule(path, table, checked):
    today = checked.astimezone(ZoneInfo(table.zone)).date()
    days = [today+timedelta(days=i) for i in range(-7,15)]
    days = [d.isoformat() for d in days if table.first <= d.strftime('%Y%m%d') <= table.last]
    if today.isoformat() not in days:
        raise ValueError('STL timetable out of date')
    board = dict(days=days, timezone=table.zone, checked=iso(checked), source=CONFIG['static'],
                 version=table.source['version'], sha256=table.source['sha256'])
    bases, bounds = calendar(table, days)
    active = {s for s in bases if table.active(s,today.strftime("%Y%m%d"))}
    groups, labels = {}, defaultdict(set)
    stop_info, calls, trips = {}, defaultdict(list), {}
    with zipfile.ZipFile(path) as z:
        routes = {r['route_id']: r['route_short_name'] for r in rows(z,'routes')
                  if r['agency_id']=='STL' and r['route_type']=='3'}
        stops = {r['stop_id']: [r['stop_code'], r['stop_name']] for r in rows(z,'stops')
                 if r.get('location_type','') in ('','0')}
        for r in rows(z,'trips'):
            tid, rid, service = r['trip_id'], r['route_id'], r['service_id']
            if tid in groups:
                raise ValueError('Duplicate STL trip ID')
            groups[tid] = service
            if rid not in routes or tid not in table.trips or not bases.get(service):
                continue
            code, season, did = routes[rid], prefix(service), rid[-1]
            if rid != season+code+did or did not in DIRECTIONS:
                raise ValueError('Unexpected STL seasonal route ID')
            label = r['trip_headsign'].strip()
            labels[code].add(label)
            trips[tid] = code, service, did, DIRECTIONS[did], label
        for r in rows(z,'stop_times'):
            tid = r['trip_id']
            if tid not in groups:
                raise ValueError('STL stop time references an unknown trip')
            if tid not in trips:
                continue
            season = prefix(trips[tid][1])
            stop = station(r['stop_id'], season)
            info = stops[r['stop_id']]
            if stop in stop_info and stop_info[stop][0] != info[0]:
                raise ValueError('Ambiguous Laval stop')
            # A platform can be renamed between editions. Prefer today's name.
            if stop not in stop_info or trips[tid][1] in active:
                stop_info[stop] = info
            calls[tid].append((int(r['stop_sequence']),stop,r['departure_time'],r.get('timepoint')=='0',
                               r.get('stop_headsign',''),r.get('pickup_type','') in ('','0')))
    if set(calls) != set(trips) or any(len(values)<2 for values in calls.values()):
        raise ValueError('Incomplete STL trips')
    for visits in calls.values():
        if len({v[0] for v in visits})!=len(visits):
            raise ValueError('Duplicate STL stop sequence')
        if any(not v[2].strip() for v in visits):
            raise ValueError('Missing scheduled STL departure')
    titles = {code:' / '.join(sorted(signs)) for code,signs in labels.items()}
    return arrange(board,bases,bounds,stop_info,trips,calls,titles,NOTICE)


def trip_index(table):
    # Holiday trips can carry an independent edition key even when the route and
    # stop IDs keep the ordinary season. Derive both from the dated schedule.
    index = defaultdict(list)
    for tid,(rid,service) in table.trips.items():
        season = prefix(service)
        short = rid.removeprefix(season)
        match = re.fullmatch(r'[A-Z]+[0-9]{2}([0-9].*)',tid)
        if match and rid.startswith(season) and match[1].startswith(short):
            index[match[1],short].append((tid,season,service))
    return index


def resolve(table, descriptor, index):
    """A partial ID or a second possible seasonal match is never enough."""
    day = descriptor.start_date
    if (descriptor.schedule_relationship or descriptor.start_time or not descriptor.trip_id
            or not descriptor.route_id or not re.fullmatch(r'[0-9]{8}',day)
            or descriptor.HasField('direction_id')):
        return None
    try:
        datetime.strptime(day,'%Y%m%d')
    except ValueError:
        return None
    candidates = []
    for tid,season,service in index.get((descriptor.trip_id,descriptor.route_id),[]):
        if table.active(service,day):
            candidates.append((tid,season))
    return candidates[0] if len(candidates)==1 else None


def evidence(path,table,messages,checks,coverage=None):
    """Match individual future events and independent near-stop GPS measurements."""
    index = trip_index(table)
    points, wanted = {}, defaultdict(set)
    reported = matched = 0
    for kind in ('trips','vehicles'):
        captured = checks[kind].timestamp()
        field = 'trip_update' if kind=='trips' else 'vehicle'
        for entity in messages[kind].entity:
            if entity.is_deleted or not entity.HasField(field):
                raise ValueError('Unexpected STL entity')
            item = getattr(entity,field)
            match = resolve(table,item.trip,index)
            if kind=='trips' and item.trip.schedule_relationship==0 and item.stop_time_update:
                reported += 1
                matched += int(match is not None)
            if not match:
                continue
            tid, season = match
            day = item.trip.start_date
            def keep(seq,stop,event,value,coords=None):
                if not seq or not stop:
                    return
                key = tid,day,seq,kind
                record = season+stop,event,value,coords
                points[key] = record if points.get(key,record)==record else None
                wanted[tid].add(seq)
            if kind=='trips':
                if item.HasField('timestamp') and not 0<=captured-item.timestamp<=300:
                    continue
                for s in item.stop_time_update:
                    if s.schedule_relationship:
                        continue
                    event = 'departure' if s.departure.HasField('time') else 'arrival'
                    value = getattr(s,event).time
                    if 0<value-captured<=1800:
                        keep(s.stop_sequence,s.stop_id,event,value)
            elif (0<=captured-item.timestamp<=MAX_AGE and item.HasField('position')
                    and item.position.IsInitialized()):
                lat, lon = item.position.latitude, item.position.longitude
                if -90<=lat<=90 and -180<=lon<=180:
                    keep(item.current_stop_sequence,item.stop_id,'gps',item.timestamp,(lat,lon))
    if reported and not matched:
        raise ValueError('No STL trip updates match this timetable')
    with zipfile.ZipFile(path) as z:
        coords = {r['stop_id']:(float(r['stop_lat']),float(r['stop_lon'])) for r in rows(z,'stops')}
        calls = dict(_calls(z,wanted))
    results = defaultdict(list)
    eligible, nearby = set(), set()
    for (tid,day,seq,kind),point in points.items():
        if not point or (tid,seq) not in calls:
            continue
        stop,event,value,position = point
        call,origin = calls[tid,seq]
        if stop!=call['stop_id']:
            continue
        clock = 'arrival_time' if event=='arrival' or (position and not origin) else 'departure_time'
        scheduled = service_timestamp(day,call[clock],table.zone)
        if abs(scheduled-value)>MAX_GAP:
            continue
        if position:
            eligible.add((tid,day))
            if not distance(position,coords[stop])<=RADIUS:
                continue
            nearby.add((tid,day))
        rid, service = table.trips[tid]
        season = prefix(service)
        route = rid[len(season):]
        results[route[:-1]].append([route[-1],station(stop,season),scheduled,event,value,tid,day,seq])
    if coverage is not None:
        stamp = int(checks['vehicles'].timestamp())
        coverage.update(start=stamp,end=stamp,eligible=len(eligible),matched=len(nearby))
    return {line:sorted(items) for line,items in sorted(results.items())}


def verify(data):
    if set(data)-{'coverage'} != {'network','checked','sources','events','alerts'}:
        raise ValueError('Unexpected Laval snapshot')
    book = data['network']
    checked = date(data['checked'])
    edition = verify_network(book,CONFIG,NOTICE,DIRECTIONS)
    if not 0<=(checked-edition).total_seconds()<26*3600 or set(data['sources'])!=set(KINDS):
        raise ValueError('Invalid Laval sample date')
    for kind, source in data['sources'].items():
        if (set(source)!={'issued','captured','sha256','url'} or source['url']!=CONFIG[kind]
                or not re.fullmatch('[a-f0-9]{64}',source['sha256'])
                or not 0<=(checked-date(source['captured'])).total_seconds()<=300
                or not -60<=(date(source['captured'])-date(source['issued'])).total_seconds()<=300):
            raise ValueError('Invalid STL feed metadata')
    for line,events in data['events'].items():
        stops = {(did,stop) for did,_,_,rows in book['routes'][line][1] for stop,_ in rows}
        seen = set()
        for did,stop,planned,event,value,trip,day,seq in events:
            source = 'vehicles' if event=='gps' else 'trips'
            captured = date(data['sources'][source]['captured']).timestamp()
            key = trip,day,seq,source
            if (key in seen or (did,stop) not in stops or event not in ('departure','arrival','gps')
                    or not re.fullmatch('[A-Z0-9]+',trip) or not re.fullmatch('[0-9]{8}',day)
                    or any(type(v)!=int for v in (seq,value,planned)) or seq<1
                    or abs(planned-value)>MAX_GAP
                    or (not 0<=captured-value<=MAX_AGE if event=='gps' else not 0<value-captured<=1800)):
                raise ValueError('Invalid Laval evidence')
            seen.add(key)
    if 'coverage' in data:
        count = len({(r[5],r[6]) for group in data['events'].values() for r in group if r[3]=='gps'})
        stamp = int(date(data['sources']['vehicles']['captured']).timestamp())
        verify_coverage(data['coverage'], stamp, stamp, count)
    validate(dict(schema=1,kind='alerts',entity='laval',source_url=CONFIG['alerts'],
                  source_sha256=data['sources']['alerts']['sha256'],captured_at=data['checked'],
                  issued_at=data['sources']['alerts']['issued'],items=data['alerts']))
    return checked


def refresh(root=ROOT, decoder=None):
    from alerts import snapshot
    if decoder is None:
        from collect import feed as decoder
    path = root/PATH
    old = json.loads(path.read_bytes()) if path.exists() else None
    if old and (now()-date(old['checked'])).total_seconds()<60:
        return
    cache = root/'.cache/stl.zip'
    cache.parent.mkdir(parents=True,exist_ok=True)
    cache.write_bytes(download(CONFIG['static']))
    checked = now()
    table = Timetable(cache,CONFIG,set())
    zone = ZoneInfo(table.zone)
    previous = old and old['network']
    if (previous and previous['sha256']==table.source['sha256']
            and date(previous['checked']).astimezone(zone).date()==checked.astimezone(zone).date()):
        book = previous
    else:
        book = schedule(cache,table,checked)
        if previous and any(len(book[k])<len(previous[k])*0.7 for k in ('stops','routes')):
            raise ValueError('Incomplete STL timetable')
    sources, messages, checks = {}, {}, {}
    for kind in KINDS:
        raw = download(CONFIG[kind],limit=8_000_000,attempts=1)
        checks[kind] = now()
        message = decoder(raw,checks[kind])
        if not message.IsInitialized() or len({e.id for e in message.entity})!=len(message.entity):
            raise ValueError('Truncated Laval feed')
        messages[kind] = message
        sources[kind] = dict(url=CONFIG[kind],sha256=digest(raw),captured=iso(checks[kind]),
                             issued=iso(datetime.fromtimestamp(message.header.timestamp,UTC)))
        if kind=='alerts':
            alerts = snapshot('laval',CONFIG,raw,checks['alerts'])['items']
    coverage = {}
    events = evidence(cache,table,messages,checks,coverage)
    result = dict(coverage=coverage,network=book,checked=iso(checks['alerts']),sources=sources,events=events,alerts=alerts)
    verify(result)
    path.parent.mkdir(exist_ok=True,parents=True)
    tmp = path.with_suffix('.tmp')
    packed = json.dumps(result,ensure_ascii=False,separators=(',',':'))
    tmp.write_text(re.sub(r'(?<=\]\]),(?="[A-Z0-9]+":\[")', ',\n', packed)+'\n')
    tmp.replace(path)
    print('Laval:',len(book['routes']),'routes,',len(book['stops']),'stops,',
          sum(map(len,events.values())),'matched samples,',len(alerts),'alerts')


def split(stage):
    path = stage/'data/world/laval.json'
    data = json.loads(path.read_bytes())
    verify(data)
    book = data['network']
    (stage/'data/laval-status.json').write_text(json.dumps(dict(checked=data['checked']))+'\n')
    extra = {line:dict(checked=data['checked'],events=[]) for line in book['routes']}
    examples = {}
    for line,events in data['events'].items():
        extra[line]['events'] = events
        for did,stop,_,event,*rest in events:
            examples.setdefault('gps' if event=='gps' else 'estimate',[line,did,stop])
    available = {(line+did,stop) for line,(_,ways) in book['routes'].items()
                 for did,_,_,stops in ways for stop,_ in stops}
    captured = date(data['sources']['alerts']['captured']).timestamp()
    for alert in data['alerts']:
        if alert['periods'] and not any((not start or start<=captured) and (end is None or captured<end)
                                        for start,end in alert['periods']):
            continue
        for row in alert['selectors']:
            if set(row)=={'route_id','stop_id'} and (row['route_id'],row['stop_id']) in available:
                rid = row['route_id']
                examples.setdefault('alert',[rid[:-1],rid[-1],row['stop_id']])
    book.update(coverage=data.get('coverage'),agency='laval',snapshot=data['checked'],sources=data['sources'],alerts=data['alerts'],
                examples=examples)
    return write_network(path,book,'laval',extra)


if __name__=='__main__':
    refresh()
