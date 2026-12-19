"""One dated UL sample. Only public stop/route labels, counts and times are retained."""
import csv
import gzip
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import re
import time
import traceback
from urllib.parse import urlencode
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from networks import CLOCK, Failure, classify_text, download, require, stamp

FILE = Path(__file__).resolve().parents[1] / 'web/data/world/sweden.json'
LOCAL = ZoneInfo('Europe/Stockholm')
KEYS = {'static':'TRAFIKLAB_REGIONAL_STATIC_KEY', 'realtime':'TRAFIKLAB_REGIONAL_RT_KEY'}
PATHS = {'static':'gtfs/ul/ul.zip', 'realtime':'gtfs-rt/ul/TripUpdates.pb'}
STATES = {'ok', 'missing', 'quota', 'rejected', 'invalid', 'upstream'}


def service_zero(day):
    # GTFS measures elapsed time from local noon minus 12 hours, including DST days.
    return int(datetime(day.year, day.month, day.day, 12, tzinfo=LOCAL).timestamp()) - 43200


def seconds(value):
    require(re.fullmatch(r'[0-9]{1,2}:[0-5][0-9]:[0-5][0-9]',value))
    h, m, s = map(int, value.split(':'))
    require(h < 48)
    return h*3600 + m*60 + s


def table(z, name, required):
    files=[f for f in z.infolist() if f.filename.lower()==name+'.txt']
    require(len(files)==1 and 0<files[0].file_size<=650_000_000)
    with z.open(files[0]) as binary, io.TextIOWrapper(binary, encoding='utf-8-sig',newline='') as source:
        reader=csv.reader(source)
        fields=next(reader)
        require(len(set(fields))==len(fields) and set(required)<=set(fields))
        for row in reader:
            if not row:
                continue
            require(len(row)==len(fields))
            yield row,fields


def read(z,name,*fields):
    for row,names in table(z,name,fields):
        yield dict(zip(names,row))


def indexed(z,name,id_field,*fields):
    index={}
    for row in read(z,name,id_field,*fields):
        key=row[id_field]
        require(key and key not in index)
        index[key]=row
    require(index)
    return index


def timetable(raw, now):
    if not raw.startswith(b'PK'):
        raise Failure(classify_text(raw[:2048]))
    today=now.astimezone(LOCAL).date()
    days={d.strftime('%Y%m%d'):service_zero(d)
          for d in (today+timedelta(days=i) for i in (-1,0,1))}
    with ZipFile(io.BytesIO(raw)) as z:
        # Regional uses calendar_dates for actual service, unlike many GTFS publishers.
        active=defaultdict(set)
        for row in read(z,'calendar_dates','service_id','date','exception_type'):
            if row['date'] in days and row['exception_type']=='1':
                active[row['service_id']].add(row['date'])
        require(any(today.strftime('%Y%m%d') in a for a in active.values()))
        routes=indexed(z,'routes','route_id','route_short_name')
        stops=indexed(z,'stops','stop_id','stop_name')
        trips=indexed(z,'trips','trip_id','route_id','service_id')
        require(any(t['service_id'] in active for t in trips.values()))
        # Stop times can be millions of rows. Don't store a national timetable in RAM.
        next(table(z,'stop_times',('trip_id','stop_id','stop_sequence','departure_time')))
    return dict(raw=raw,days=days,active=active,routes=routes,stops=stops,trips=trips)


def updates(raw,now):
    from google.transit import gtfs_realtime_pb2 as gt
    if raw.lstrip().startswith((b'{',b'<',b'Invalid ',b'Unauthorized')):
        raise Failure(classify_text(raw[:2048]))
    feed=gt.FeedMessage()
    feed.ParseFromString(raw)
    require(feed.IsInitialized() and not feed.header.incrementality and feed.header.timestamp)
    if not -120<=now.timestamp()-feed.header.timestamp<=300:
        raise Failure('upstream')
    items=[e.trip_update for e in feed.entity if not e.is_deleted and e.HasField('trip_update')]
    require(items)
    return feed.header.timestamp, items


def stop_times(data, wanted):
    by_seq={}
    by_stop=defaultdict(list)
    with ZipFile(io.BytesIO(data['raw'])) as z:
        columns=None
        for values,names in table(z,'stop_times',('trip_id','stop_id','stop_sequence','departure_time')):
            if columns is None:
                columns=[names.index(k) for k in ('trip_id','stop_id','stop_sequence','departure_time')]
            tid=values[columns[0]]
            if tid not in wanted:
                continue
            _,sid,seq,depart=(values[i] for i in columns)
            require((tid,int(seq)) not in by_seq)
            row=dict(zip(names,values))
            by_seq[tid,int(seq)]=row
            by_stop[tid,sid].append(row)
    return by_seq,by_stop


def public_text(value):
    return (isinstance(value,str) and 0<len(value)<=180 and value.isprintable()
            and not re.search(r'https?://|\?key=',value,re.I))


def match(data,feed,checked,lookup=stop_times):
    issued,items=feed
    wanted={u.trip.trip_id for u in items if u.trip.schedule_relationship==0 and u.trip.trip_id}
    by_seq,by_stop=lookup(data,wanted)
    # Duplicate trip descriptors, even a cancellation alongside a scheduled report,
    # cannot be resolved by taking the last record in the feed.
    refs=Counter((u.trip.trip_id,u.trip.start_date) for u in items)
    candidates=defaultdict(list)
    for update in items:
        desc=update.trip
        tid=desc.trip_id
        trip=data['trips'].get(tid)
        if not trip or desc.schedule_relationship!=0 or refs[tid,desc.start_date]!=1:
            continue
        if update.timestamp and not -120<=issued-update.timestamp<=600:
            continue
        if desc.route_id and desc.route_id!=trip['route_id']:
            continue
        if desc.HasField('direction_id') and trip.get('direction_id') and str(desc.direction_id)!=trip['direction_id']:
            continue
        route=data['routes'].get(trip['route_id'])
        if not route:
            continue
        line=route['route_short_name'] or route.get('route_long_name','')
        active=data['active'].get(trip['service_id'],set())
        if desc.start_date:
            active=active & {desc.start_date}
        for point in update.stop_time_update:
            if point.schedule_relationship!=0 or not point.HasField('departure'):
                continue
            if point.HasField('stop_sequence'):
                call=by_seq.get((tid,point.stop_sequence))
            else:
                options=by_stop.get((tid,point.stop_id),[])
                call=options[0] if len(options)==1 else None
            if not call or (point.stop_id and point.stop_id!=call['stop_id']):
                continue
            if call.get('pickup_type')=='1' or not call['departure_time']:
                continue
            dep=point.departure
            if not dep.HasField('time') and not dep.HasField('delay'):
                continue
            secs=seconds(call['departure_time'])
            possible=[(day,data['days'][day]+secs) for day in active if abs(data['days'][day]+secs-issued)<=7200]
            if len(possible)!=1:
                continue
            day,scheduled=possible[0]
            forecast=dep.time if dep.HasField('time') else scheduled+dep.delay
            if not issued<=forecast<=issued+3600:
                continue
            stop=data['stops'].get(call['stop_id'],{}).get('stop_name','')
            towards=call.get('stop_headsign') or trip.get('trip_headsign') or route.get('route_long_name') or 'Direction unavailable'
            if not all(public_text(v) for v in (line,stop,towards)):
                continue
            candidates[tid,day].append(dict(route=line,stop=stop,towards=towards,scheduled=scheduled,
                                            forecast=forecast,delay=forecast-scheduled))
    rows=[min(group,key=lambda r:(r['forecast'],r['scheduled'],r['stop'])) for group in candidates.values()]
    rows.sort(key=lambda r:(r['forecast'],r['route'],r['stop'],r['towards']))
    if not rows:
        return None
    return dict(operator='ul',issuedAt=datetime.fromtimestamp(issued,timezone.utc).strftime(CLOCK),
                checkedAt=checked,matched=len(rows),updates=len(items),rows=rows,
                cancelled=sum(u.trip.schedule_relationship==u.trip.CANCELED for u in items))


def verify(doc):
    require(set(doc)=={'checkedAt','sources','sample','issue'} and set(doc['sources'])==set(KEYS))
    checked=stamp(doc['checkedAt'])
    require(doc['issue'] in (None,'unmatched','invalid'))
    for r in doc['sources'].values():
        require(set(r)=={'checkedAt','lastSuccessAt','status'} and r['status'] in STATES and r['checkedAt']==doc['checkedAt'])
        if r['lastSuccessAt'] is not None:
            require(stamp(r['lastSuccessAt'])<=checked)
        if r['status']=='ok':
            require(r['lastSuccessAt']==r['checkedAt'])
    good=all(r['status']=='ok' for r in doc['sources'].values()) and not doc['issue']
    s=doc['sample']
    if s is not None:
        require(set(s)=={'operator','issuedAt','checkedAt','updates','matched','cancelled','rows'} and s['operator']=='ul')
        captured=stamp(s['checkedAt'])
        require(captured<=checked and (captured==checked)==good)
        issued=stamp(s['issuedAt']).timestamp()
        require(-120<=captured.timestamp()-issued<=300)
        require(all(type(s[k])==int and s[k]>=0 for k in ('updates','matched','cancelled')))
        require(0<len(s['rows'])==s['matched']<=s['updates']-s['cancelled'])
        for r in s['rows']:
            require(set(r)=={'route','stop','towards','forecast','scheduled','delay'})
            require(all(public_text(r[k]) for k in ('route','stop','towards')))
            require(all(type(r[k])==int for k in ('forecast','scheduled','delay')))
            require(r['forecast']-r['scheduled']==r['delay'] and abs(r['scheduled']-issued)<=7200)
            require(issued<=r['forecast']<=issued+3600)
    else:
        require(not good)
    return checked


def health(doc):
    if doc:
        verify(doc)
    return [dict(key=key,**(doc['sources'][source] if doc else
            dict(status='pending',checkedAt=None,lastSuccessAt=None))) for source,key in KEYS.items()]


def collect(previous,now,keys,fetch=download):
    if previous:
        verify(previous)
    checked=now.strftime(CLOCK)
    sources={}
    values={}
    for source,key_name in KEYS.items():
        key=keys.get(key_name,'').strip()
        last=previous['sources'][source]['lastSuccessAt'] if previous else None
        try:
            if not key:
                raise Failure('missing')
            url='https://opendata.samtrafiken.se/'+PATHS[source]+'?'+urlencode({'key':key})
            limit=120_000_000 if source=='static' else 15_000_000
            # Trafiklab rejects identity-only clients (HTTP 406). ZIPs may still
            # arrive without transport compression. Limit the expanded size too.
            raw=fetch(url,{'Accept-Encoding':'gzip','Accept':'*/*'},limit,time.monotonic()+75)
            if raw.startswith(b'\x1f\x8b'):
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as zipped:
                    raw=zipped.read(limit+1)
                require(0<len(raw)<=limit)
            values[source]=(timetable if source=='static' else updates)(raw,now)
            last=checked
            state='ok'
        except Exception as err:
            state=str(err) if isinstance(err,Failure) and str(err) in STATES-{'ok'} else 'invalid'
            # Only local line numbers and a numeric HTTP status can leave the runner.
            trace='/'.join(str(f.lineno) for f in traceback.extract_tb(err.__traceback__) if f.filename==__file__)
            status=getattr(err,'code',None)
            if status==406:
                state='invalid'  # Representation rejected, not evidence of an outage.
            print('::error title=Trafiklab Regional::',source,state,trace,status if type(status)==int else '')
        sources[source]=dict(checkedAt=checked,lastSuccessAt=last,status=state)
    issue=None
    sample=None
    if len(values)==2:
        try:
            sample=match(values['static'],values['realtime'],checked)
            if not sample:
                issue='unmatched'
            else:
                require(all(key not in json.dumps(sample,ensure_ascii=False) for key in keys.values() if key))
        except Exception:
            issue='invalid'
            sample=None
        if issue:
            print('::error title=Trafiklab Regional::No publishable departure matches.',issue)
    doc=dict(checkedAt=checked,sources=sources,issue=issue,sample=sample or (previous or {}).get('sample'))
    verify(doc)
    return doc


def due(previous,now,event,force):
    if force:
        return True
    if event=='push':
        return not previous
    return now.hour>=12 and (not previous or stamp(previous['checkedAt']).date()<now.date())


def refresh():
    previous=json.loads(FILE.read_bytes()) if FILE.exists() else None
    now=datetime.now(timezone.utc)
    if not due(previous,now,os.getenv('GITHUB_EVENT_NAME'),os.getenv('RECHECK_SWEDEN')=='true'):
        print('Daily Regional sample already checked or not yet due.')
        return
    doc=collect(previous,now,{k:os.environ.get(k,'').strip() for k in KEYS.values()})
    FILE.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    failed=doc['issue'] or any(row['status']!='ok' for row in doc['sources'].values())
    if failed:
        if os.getenv('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'],'a') as f:
                print('failed=true',file=f)
        else:
            raise SystemExit(1)
    else:
        print('Regional matches',doc['sample']['matched'],'of',doc['sample']['updates'])


if __name__=='__main__':
    refresh()
