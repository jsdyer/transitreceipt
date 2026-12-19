"""Hourly Ontario feed coverage and daily historical GTFS checks.

Only aggregate counts, dates and content digests survive the request. The runner
does not log request URLs, response bodies, feed text or exception messages.
"""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timedelta, date, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import time
import tempfile
import traceback
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
import zipfile

FILE = Path(__file__).resolve().parents[1] / 'web/data/world/networks.json'
KEYS = {'go':'METROLINX_API_KEY','ottawa':'OC_TRANSPO_API_KEY','bay':'SF511_API_KEY','gotland':'TRAFIKLAB_KODA_KEY'}
REALTIME = {'go','ottawa'}
STATES = {'pending','missing','rejected','quota','upstream','invalid','ok'}
CLOCK = '%Y-%m-%dT%H:%M:%SZ'


class Failure(Exception):
    pass


def require(condition):
    if not condition:
        raise ValueError('Invalid transit evidence')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        # Never forward an authorization header or keyed URL to a second host.
        return None


def http_state(code):
    if code in (401,403):
        return 'rejected'
    if code == 429:
        return 'quota'
    return 'upstream'


def classify_text(body):
    # Some APIs use 400 or a successful HTTP response for access failures.
    if re.search(rb'(rate limit|quota exceeded|too many requests)',body.lower()):
        return 'quota'
    if re.search(rb'(access denied|invalid (api |access )?key|unauthori[sz]ed|'
                 rb'(api|access|subscription) key.{0,60}(invalid|expired|not provided|supplied|not valid))',body.lower()):
        return 'rejected'
    return 'invalid'


def download(url, headers, limit, deadline, *, disk=None):
    try:
        req = Request(url,headers={'User-Agent':'CoolCode-TransitReceipt/1 (+https://coolcode.ca/transitreceipt/)', **headers})
        with build_opener(NoRedirect()).open(req, timeout=35) as response:
            if response.status != 200:
                raise Failure('upstream')
            target = disk if disk is not None else io.BytesIO()
            while chunk := response.read(1024 * 512):
                if target.tell() + len(chunk) > limit:
                    raise Failure('invalid')
                if time.monotonic() > deadline:
                    raise Failure('upstream')
                target.write(chunk)
            if not target.tell():
                raise Failure('invalid')
            target.seek(0)
            return target.getvalue() if disk is None else target
    except HTTPError as exc:
        # Fixed status only. The exception message may include the keyed URL.
        state = http_state(exc.code)
        if exc.code in (400, 403):
            classified = classify_text(exc.read(2048))
            if classified != 'invalid':
                state = classified
        error = Failure(state)
        error.code = int(exc.code)
        raise error from None
    except OSError:
        raise Failure('upstream') from None


def feed(raw,expected,now):
    """Accept GO's JSON representation and the standard binary GTFS-RT format."""
    if raw.lstrip().startswith((b'<',b'[',b'Invalid ',b'Unauthorized',b'Access ')):
        raise Failure(classify_text(raw[:2048]))
    if raw.lstrip().startswith(b'{'):
        obj = json.loads(raw)
        if 'header' not in obj:
            raise Failure(classify_text(raw[:2048]))
        stamp = int(obj['header']['timestamp'])
        entities = obj['entity']
        require(obj['header'].get('incrementality',0) in ('FULL_DATASET',0,'0'))
    else:
        from google.transit import gtfs_realtime_pb2
        from google.protobuf.json_format import MessageToDict
        obj = gtfs_realtime_pb2.FeedMessage()
        obj.ParseFromString(bytes(raw))
        require(obj.IsInitialized() and not obj.header.incrementality)
        stamp = obj.header.timestamp
        entities = [MessageToDict(e,preserving_proto_field_name=True) for e in obj.entity]
    if now - stamp > 1200 or stamp - now > 300:
        raise Failure('upstream')
    require(isinstance(entities,list))
    ids, valid = set(), 0
    for entity in entities:
        row = entity.get(expected) or entity.get('tripUpdate' if expected=='trip_update' else 'vehicle')
        if not row:
            continue
        if expected=='vehicle':
            pos = row.get('position') or {}
            # Exclude missing coordinates and zero-position defaults.
            if not (40 <= float(pos.get('latitude') or 0) <= 49 and -85 <= float(pos.get('longitude') or 0) <= -72):
                continue
        elif not row.get('stop_time_update',row.get('stopTimeUpdate')):
            continue
        valid += 1
        descriptor = row.get('trip') or {}
        tid = descriptor.get('trip_id',descriptor.get('tripId'))
        if tid:
            ids.add(str(tid))
    require(valid > 0)
    return {'issued':stamp,'reports':valid,'ids':ids,'sha256':hashlib.sha256(raw).hexdigest()}


def ontario(source,key,deadline):
    def part(trips):
        if source=='go':
            name = 'TripUpdates' if trips else 'VehiclePosition'
            url = 'https://api.openmetrolinx.com/OpenDataAPI/api/V1/Gtfs/Feed/'+name+'?'+urlencode({'key':key})
            headers = {'Accept':'application/x-protobuf'}
        else:
            name = 'tp/beta/v1/TripUpdates' if trips else 'vp/beta/v1/VehiclePositions'
            url = 'https://nextrip-public-api.azure-api.net/octranspo/gtfs-rt-'+name
            headers = {'Ocp-Apim-Subscription-Key':key}
        raw = download(url,headers,20_000_000,deadline)
        return feed(raw, 'trip_update' if trips else 'vehicle',time.time())
    vp,tu = part(False),part(True)
    if abs(vp['issued'] - tu['issued']) > 600:
        raise Failure('upstream')
    a,b = vp.pop('ids'),tu.pop('ids')
    return {'positions':vp,'updates':tu,'gpsTrips':len(a),'updateTrips':len(b),'shared':len(a & b)}


def calendar_rows(z):
    """Collect service ranges and date overrides. Detect conflicts independent of row order."""
    files = {}
    for info in z.infolist():
        name=info.filename.split('/')[-1].lower()
        if name not in ('calendar.txt','calendar_dates.txt','trips.txt') or info.filename.startswith('__MACOSX/'):
            continue
        require(name not in files and info.file_size <= 450_000_000)
        files[name]=info
    def rows(name):
        if name in files:
            with z.open(files[name]) as binary,io.TextIOWrapper(binary,encoding='utf-8-sig',newline='') as stream:
                yield from csv.DictReader(stream)
    return rows


def week(raw,monday):
    """Count active GTFS trip templates on seven service dates from one edition."""
    dates = [monday+timedelta(days=i) for i in range(7)]
    days = 'monday tuesday wednesday thursday friday saturday sunday'.split()
    memory=isinstance(raw,(bytes,bytearray))
    # The Bay Area regional archive is larger than the individual feeds.
    # Keep it on temporary disk, open just three members and remove it at close.
    if memory:
        fingerprint=hashlib.sha256(raw).hexdigest()
    else:
        raw.seek(0)
        if raw.read(2)!=b'PK':
            raw.seek(0)
            raise Failure(classify_text(raw.read(2048)))
        raw.seek(0)
        fingerprint=hashlib.file_digest(raw,'sha256').hexdigest()
    with zipfile.ZipFile(io.BytesIO(raw) if memory else raw) as z:
        rows = calendar_rows(z)
        active = defaultdict(set)
        for r in rows('calendar.txt'):
            sid = r['service_id']
            require(sid and sid not in active and all(r[day] in ('0','1') for day in days))
            begin,end = date.fromisoformat(r['start_date']),date.fromisoformat(r['end_date'])
            require(begin<=end)
            active[sid]={i for i,d in enumerate(dates) if begin<=d<=end and r[days[i]]=='1'}
        exceptions={}
        for r in rows('calendar_dates.txt'):
            d=date.fromisoformat(r['date'])
            if d not in dates:
                continue
            i,sid,kind=dates.index(d),r['service_id'],r['exception_type']
            require(sid and kind in ('1','2') and (sid,i) not in exceptions)
            exceptions[sid,i]=kind
            if kind=='1':
                active[sid].add(i)
            else:
                active[sid].discard(i)
        ids=set()
        counts=Counter()
        for r in rows('trips.txt'):
            sid,tid = r['service_id'],r['trip_id']
            require(sid and tid and tid not in ids)
            ids.add(tid)
            counts[sid]+=1
        totals=[sum(n for s,n in counts.items() if idx in active.get(s,())) for idx in range(7)]
        require(sum(totals)>0)
        return dict(monday=monday.isoformat(),days=totals,templates=len(ids),
                    sha256=fingerprint)


def timetable(source,key,now,deadline):
    # Use the second Monday of the previous complete month to avoid partial
    # current-month exports and most holiday-week or timetable boundaries.
    first=(now.date().replace(day=1)-timedelta(days=1)).replace(day=1)
    if source=='bay':
        weeks=[]
        for _ in range(3):
            monday=first+timedelta(days=7+(-first.weekday())%7)
            query=urlencode({'api_key':key,'operator_id':'RG','historic':first.strftime('%Y-%m')})
            try:
                with tempfile.TemporaryFile() as archive:
                    stream=download('https://api.511.org/transit/datafeeds?'+query,{},1_200_000_000,deadline,disk=archive)
                    weeks.append(week(stream,monday))
                if len(weeks)==2:
                    return dict(weeks[0],previous=weeks[1])
            except Failure as err:
                # At the change of month the new archive may not yet exist.
                # Permit one missing edition, never retry a rejected key.
                if getattr(err,'code',None)!=404:
                    raise
            first=(first-timedelta(days=1)).replace(day=1)
        raise Failure('upstream')
    monday=first+timedelta(days=7+(-first.weekday())%7)
    url='https://api.koda.trafiklab.se/KoDa/api/v2/gtfs-static/gotland?'+urlencode({'date':monday.isoformat(),'key':key})
    raw=download(url,{},240_000_000,deadline)
    if not raw.startswith(b'PK'):
        raise Failure(classify_text(raw[:2048]))
    return week(raw,monday)


def stamp(value):
    require(isinstance(value,str) and len(value)==20)
    return datetime.strptime(value,CLOCK).replace(tzinfo=timezone.utc)


def count(x):
    return type(x)==int and 0<=x<10**10


def digest(x):
    return isinstance(x,str) and re.fullmatch('[a-f0-9]{64}',x) is not None


def inspect(source,data):
    if source in REALTIME:
        require(set(data)=={'positions','updates','gpsTrips','updateTrips','shared'})
        for field in ('positions','updates'):
            part=data[field]
            require(set(part)=={'issued','reports','sha256'} and digest(part['sha256']))
            require(count(part['reports']) and part['reports'] and count(part['issued']) and part['issued'])
        require(all(count(data[k]) for k in ('gpsTrips','updateTrips','shared')))
        require(data['shared']<=data['gpsTrips']<=data['positions']['reports'])
        require(data['shared']<=data['updateTrips']<=data['updates']['reports'])
    else:
        if source=='bay' and 'previous' in data:
            data=dict(data)
            prior=data.pop('previous')
            inspect('schedule',prior)
            require(prior['monday'][:7]<data['monday'][:7])
        require(set(data)=={'monday','days','templates','sha256'} and digest(data['sha256']))
        require(len(data['monday'])==10 and date.fromisoformat(data['monday']).weekday()==0)
        require(count(data['templates']) and len(data['days'])==7 and sum(data['days'])>0)
        require(all(count(x) and x<=data['templates'] for x in data['days']))


def verify(doc):
    require(set(doc)=={'checked','sources'} and set(doc['sources'])==set(KEYS))
    checked=stamp(doc['checked'])
    for source,item in doc['sources'].items():
        require(set(item)=={'status','checkedAt','lastSuccessAt','data'})
        require(item['status'] in STATES and stamp(item['checkedAt'])<=checked)
        if item['data'] is not None:
            inspect(source,item['data'])
            require(stamp(item['lastSuccessAt'])<=stamp(item['checkedAt']))
        else:
            require(item['lastSuccessAt'] is None)
        if item['status']=='ok':
            require(item['data'] is not None and item['lastSuccessAt']==item['checkedAt'])
    return checked


def health(doc):
    if doc:
        verify(doc)
    return [dict(key=key,**{k:v for k,v in doc['sources'][source].items() if k!='data'}) if doc else
            dict(key=key,status='pending',checkedAt=None,lastSuccessAt=None) for source,key in KEYS.items()]


def collect(source,old,now,force=False):
    key=os.environ.get(KEYS[source],'').strip()
    if (key and not force and source not in REALTIME and old.get('status')=='ok'
            and old.get('checkedAt','')[:10]==now.date().isoformat()):
        return old
    checked=now.strftime(CLOCK)
    try:
        if not key:
            raise Failure('missing')
        deadline=time.monotonic()+(130 if source=='bay' else 75)
        if source in REALTIME:
            result=ontario(source,key,deadline)
        else:
            result=timetable(source,key,now,deadline)
        inspect(source,result)
        require(key not in json.dumps(result))
        print(source,'validated')
        return dict(status='ok',checkedAt=checked,lastSuccessAt=checked,data=result)
    except Exception as err:
        state=str(err) if isinstance(err,Failure) and str(err) in STATES-{'ok','pending'} else 'invalid'
        # Never print exception text, request data or paths. The last local
        # call sites distinguish an unreadable ZIP from a calendar mismatch.
        lines=[str(f.lineno) for f in traceback.extract_tb(err.__traceback__) if f.filename==__file__]
        detail='lines ' + '/'.join(lines[-3:])
        if isinstance(err,Failure) and type(getattr(err,'code',None)) is int:
            detail+=f' HTTP {err.code}'
        print(f'::error title=Transit source check::{source} · {state}. See Transit Receipt network checks ({detail}).')
    return dict(status=state,checkedAt=checked,lastSuccessAt=old.get('lastSuccessAt'),data=old.get('data'))


def refresh():
    now=datetime.now(timezone.utc)
    previous=json.loads(FILE.read_bytes()) if FILE.exists() else None
    if previous:
        verify(previous)
    def one(source):
        return collect(source,previous['sources'][source] if previous else {},now,
                       os.environ.get('RECHECK')=='true')
    with ThreadPoolExecutor(max_workers=4) as pool:
        result={'checked':now.strftime(CLOCK),'sources':dict(zip(KEYS,pool.map(one,KEYS)))}
    verify(result)
    FILE.write_text(json.dumps(result,separators=(',',':'))+'\n')


if __name__=='__main__':
    refresh()
