"""Build derived transit comparisons. Do not persist API responses, keys or signed URLs."""
import csv
import io
import json
import os
import re
import tempfile
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError
from common import ROOT, UTC, date, iso, now

DATA = ROOT / 'web/data/world'
SENSITIVE = set()


class SameEndpoint(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # A redirect must never forward authorization.


def key(name):
    value = os.environ[name].strip()
    if not value:
        raise ValueError('Missing configuration')
    SENSITIVE.add(value)
    return value


def request(url, query=None, headers=None, body=None, raw=False):
    req = Request(url + ('?' + urlencode(query) if query else ''),
                  headers={'User-Agent': 'CoolCode.ca Transit Receipt/1.0 (+https://coolcode.ca/transitreceipt/)',
                           **(headers or {})}, data=json.dumps(body).encode() if body else None)
    for attempt in range(3):
        try:
            with build_opener(SameEndpoint).open(req, timeout=32) as response:
                data = response.read(35_000_001)
            if len(data) > 35_000_000:
                raise ValueError('Oversized response')
            return data if raw else json.loads(data)
        except HTTPError as exc:
            if exc.code < 500 or attempt == 2:
                raise
        except OSError:
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


def clean(value, length=240):
    text = ' '.join(str(value or '').split())
    return re.sub(r'https?://\S+', '', text)[:length].strip()


def dump(name, obj):
    data = json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    if any(v in data for v in SENSITIVE) or re.search(r'(?i)(?:[?&](api_?key|token|key)=|Bearer [A-Za-z0-9_.-]{16})', data):
        raise ValueError('Unexpected credential marker')
    with tempfile.NamedTemporaryFile('w', dir=DATA, delete=False, encoding='utf-8') as f:
        f.write(data+'\n')
    os.replace(f.name, DATA / (name+'.json'))


def previous(name):
    path = DATA / (name+'.json')
    return json.loads(path.read_bytes()) if path.exists() else {}


def nyc():
    from google.transit import gtfs_realtime_pb2 as rt
    msg = rt.FeedMessage()
    msg.ParseFromString(request('https://gtfsrt.prod.obanyc.com/vehiclePositions',
                                 {'key': key('MTA_BUS_TIME_API_KEY')}, raw=True))
    stamp = datetime.fromtimestamp(msg.header.timestamp, UTC)
    if not -120 <= (now()-stamp).total_seconds() <= 600:
        raise ValueError('Old feed')
    counts = defaultdict(Counter)
    seen = set()
    for entity in msg.entity:
        v = entity.vehicle
        code = clean(v.trip.route_id, 70)
        ident = v.vehicle.id or entity.id
        if not code or not ident or ident in seen or (v.timestamp and abs(v.timestamp-msg.header.timestamp) > 600):
            continue
        seen.add(ident)
        counts[code][v.trip.direction_id if v.trip.HasField('direction_id') else -1] += 1
    return dict(checked=iso(now()), sourceTime=iso(stamp), metric='vehicles', rows=[
        dict(route=k, name=k.split('_')[-1], n=sum(c.values()), directions=[c[0],c[1],c[-1]])
        for k,c in sorted(counts.items())])


def london():
    data = request('https://api.tfl.gov.uk/Line/Mode/tube,overground,dlr,elizabeth-line,tram,bus/Status',
                   {'app_key': key('TFL_API_KEY')})
    if len(data) < 450:
        raise ValueError('Incomplete line status')
    rows = []
    for line in data:
        status = line['lineStatuses']
        labels = sorted({clean(s['statusSeverityDescription']) for s in status})
        reasons = sorted({clean(s.get('reason'), 700) for s in status if s.get('reason')})
        rows.append(dict(route=clean(line['id']), name=clean(line['name']), mode=clean(line['modeName']),
                         n=sum(s.get('statusSeverityDescription') != 'Good Service' for s in status),
                         state=' · '.join(labels) or 'No status', reasons=reasons))
    return dict(checked=iso(now()), metric='notices', rows=rows)


def add_sample(batch, old):
    rows = batch['rows']
    if not rows or len({r['route'] for r in rows}) != len(rows):
        raise ValueError('Missing or duplicate routes')
    if any(not r['route'] or (r['n'] is not None and (type(r['n']) is not int or r['n'] < 0)) for r in rows):
        raise ValueError('Invalid count')
    stamp = date(batch['checked'])
    if old and stamp < date(old['checked']):
        raise ValueError('Out of order')
    samples = [s for s in old.get('samples', []) if stamp-timedelta(days=7) <= date(s[0]) < stamp]
    counts = {r['route']: r['n'] for r in rows}
    # Save a sparse map of non-good statuses, with separate IDs to distinguish missing lines.
    if batch['metric']=='notices':
        sample = [batch['checked'], {r['route']:r['state'] for r in rows if r['state'] != 'Good Service'}, list(counts)]
    else:
        sample = [batch['checked'], counts]
    return {**batch, 'samples':samples + [sample]}


def england():
    items = {}
    offset = 0
    while True:
        d = request('https://data.bus-data.dft.gov.uk/api/v1/dataset/',
                    {'api_key':key('BODS_API_KEY'), 'status':'published', 'limit':100, 'offset':offset})
        records = d['results']
        if not records:
            raise ValueError('Pagination stopped')
        for r in records:
            ident = int(r['id'])
            def labels(field):
                values = r.get(field) or []
                if isinstance(values,str):
                    values = values.split(',')
                return sorted({clean(x.get('name') or x.get('atcoCode') if isinstance(x,dict) else x,100)
                               for x in values} - {''})
            items[ident] = dict(id=ident, name=clean(r['name']), operator=clean(r['operatorName']),
                                lines=labels('lines'), areas=labels('adminAreas'), towns=labels('localities'),
                                updated=clean(r['modified'],10), starts=clean(r.get('firstStartDate'),10),
                                ends=clean(r.get('lastEndDate'),10))
        offset += len(records)
        if offset >= d['count']:
            break
        if len(items) < offset-10:
            raise ValueError('Paging repeated')
    if len(items) < max(400,d['count']-10):
        raise ValueError('Incomplete timetable list')
    return dict(checked=iso(now()), rows=list(items.values()))


def operators():
    # Only country aggregates leave this job. One operator may serve several countries.
    ids, cursor, seen = set(), None, set()
    summary = defaultdict(Counter)
    while True:
        q = {'limit':1000}
        if cursor is not None:
            q['after'] = cursor
        d = request('https://transit.land/api/v2/rest/operators', q, {'apikey':key('TRANSITLAND_API_KEY')})
        for op in d['operators']:
            if op['id'] in ids:
                continue
            ids.add(op['id'])
            by_place = defaultdict(set)
            for a in op.get('agencies') or []:
                for p in a.get('places') or []:
                    if p.get('adm0_name'):
                        by_place[clean(p['adm0_name'])].update(a.get('route_types_basic') or [])
            for region, modes in by_place.items():
                summary[region].update(dict(operators=1,bus=int(3 in modes),rail=int(bool(modes & {0,1,2})),
                                            ferry=int(4 in modes)))
        cursor = (d.get('meta') or {}).get('after')
        if not cursor or not d['operators']:
            break
        if cursor in seen:
            raise ValueError('Repeating operator page')
        seen.add(cursor)
    if len(summary) < 20:
        raise ValueError('Incomplete operator summary')
    return dict(checked=iso(now()), rows=dict(sorted(summary.items())))


def directory():
    import refresh_feeds
    token = request('https://api.mobilitydatabase.org/v1/tokens',
                    headers={'Content-Type':'application/json'},body={'refresh_token':key('MOBILITY_DATABASE_REFRESH_TOKEN')})['access_token']
    SENSITIVE.add(token)
    all_feeds = {}
    offset = 0
    while True:
        page = request('https://api.mobilitydatabase.org/v1/feeds',{'limit':500,'offset':offset},
                       {'Authorization':'Bearer '+token})
        if not page:
            break
        last = len(all_feeds)
        for f in page:
            all_feeds[f['id']] = f
        if last == len(all_feeds):
            raise ValueError('Repeating feed page')
        offset += len(page)
        if len(page)<500:
            break
    content = request(refresh_feeds.URL,raw=True)
    locations = {r['id']:r for r in csv.DictReader(io.StringIO(content.decode('utf-8-sig')))}
    rows = []
    for code,f in sorted(all_feeds.items()):
        loc = locations.get(code,{})
        if not f.get('provider') or not re.fullmatch(r'[\w.~-]+',code):
            continue
        # The map shows the centre of each publisher's extent only.
        try:
            coords = [round(sum(float(loc['location.bounding_box.'+p+'_'+axis]) for p in ('minimum','maximum'))/2,3)
                      for axis in ('latitude','longitude')]
            if abs(coords[0])>90 or abs(coords[1])>180:
                coords = None
        except (TypeError, ValueError, KeyError):
            coords = None
        rows.append(dict(id=code, provider=clean(f['provider']), type=clean(f['data_type']),
                         name=clean(f.get('feed_name')), status=clean(f.get('status')),
                         country=clean(loc.get('location.country_code')), region=clean(loc.get('location.subdivision_name')),
                         city=clean(loc.get('location.municipality')), coords=coords, official=f.get('official') is True,
                         seasonal=f.get('seasonal') is True, features=clean(loc.get('features'),500),
                         kinds=clean(loc.get('entity_type'))))
    if len(rows)<4000 or sum(bool(r['country']) for r in rows)<len(rows)*0.75:
        raise ValueError('Incomplete directory')
    with tempfile.NamedTemporaryFile() as f:
        f.write(content)
        f.flush()
        refresh_feeds.refresh(f.name)
    return dict(checked=iso(now()), rows=rows)


def qc():
    from qc import collect
    return collect()


def run():
    DATA.mkdir(parents=True,exist_ok=True)
    reports = {}
    jobs = {'nyc':nyc,'london':london,'qc':qc,'directory':directory,'operators':operators,'england':england}
    def collect(name):
        if name in ('directory','operators','england'):
            old = previous(name)
            if old and now()-date(old['checked'])<timedelta(days=7):
                return {}
        result = jobs[name]()
        return result if name=='qc' else {name:result}
    with ThreadPoolExecutor(6) as pool:
        work = {k:pool.submit(collect,k) for k in jobs}
        for name,future in work.items():
            try:
                for ident,data in future.result().items():
                    if ident not in ('nyc','london','stm','sto','directory','operators','england'):
                        raise ValueError('Unexpected source')
                    if ident in ('nyc','london','stm','sto'):
                        data = add_sample(data,previous(ident))
                    dump(ident,data)
                    reports[ident]=data['checked']
                    print('Collected',ident,len(data['rows']),flush=True)
            except Exception as exc:
                # Never echo request URLs, headers, response bodies or exception messages.
                print('::warning::Skipped', name, type(exc).__name__, getattr(exc,'code',0), flush=True)
    # These two municipal series have their own clock and failure boundary.
    try:
        from performance import refresh
        comparison = refresh(previous('performance'), request)
        if comparison:
            dump('performance', comparison)
            print('Updated bus performance',len(comparison['rows']),flush=True)
    except Exception as exc:
        print('::warning::Keeping earlier bus performance',type(exc).__name__,flush=True)
    sources={}
    for k in ('nyc','london','stm','sto','directory','operators','england'):
        d=previous(k)
        if d:
            sources[k] = {'checked':d['checked'],'count':len(d['rows'])}
    if any(k in reports for k in ('nyc','london','stm','sto')):
        dump('status',{'checked':max(reports[k] for k in reports if k in ('nyc','london','stm','sto')), 'sources':sources})
    else:
        print('::warning::No fresh route samples. Previous readings retained.')


if __name__ == '__main__':
    run()
