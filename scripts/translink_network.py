"""Pack the bus network by timetable pattern, then serve one route per request."""
import csv
import io
import json
import re
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from common import ROOT, date
from stop_schedule import headsign
from timetable import service_timestamp

PATH = Path('web/data/world/translink-network.json')
NOTICE = ('Route and arrival data used in this product or service is provided by permission of TransLink. '
          'TransLink assumes no responsibility for the accuracy or currency of the Data used in this product or service.')


def route_number(raw):
    value = raw.strip()
    return str(int(value)) if value.isdecimal() else value


def calendar(table, days):
    """A service ID can be exception-only. Include trips crossing local midnight."""
    first, last = (datetime.fromisoformat(d).date() for d in (days[0], days[-1]))
    start = datetime.combine(first, datetime.min.time(), ZoneInfo(table.zone))
    end = datetime.combine(last + timedelta(days=1), datetime.min.time(), ZoneInfo(table.zone))
    services = {s for _,s in table.trips.values()}
    bases = defaultdict(list)
    for offset in range(-4, (last-first).days+2):
        day = (first+timedelta(days=offset)).strftime('%Y%m%d')
        base = service_timestamp(day, '00:00:00', table.zone)
        for service in services:
            if table.active(service, day):
                bases[service].append(base)
    return dict(bases), [int(start.timestamp()), int(end.timestamp())]


def rows(feed, name):
    with feed.open(name+'.txt') as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, encoding='utf-8-sig', newline=''))


def pack(path, table, board, *, config=None, notice=NOTICE):
    if table.source['sha256'] != board['sha256']:
        raise ValueError('Schedule versions differ')
    bases, (low,high) = calendar(table,board['days'])
    with zipfile.ZipFile(path) as z:
        lines = {r['route_id']:(route_number(r['route_short_name']),r['route_long_name'].strip())
                 for r in rows(z,'routes') if r['route_type']=='3' and r['route_short_name'].strip()}
        stops = {r['stop_id']:[r['stop_code'].strip(),r['stop_name'].strip()] for r in rows(z,'stops')
                 if r.get('location_type','') in ('','0')}
        compass = {(r['route_id'],r['direction_id']):r['direction'].strip().upper()
                   for r in rows(z,'directions')} if 'directions.txt' in z.namelist() else {}
        numbers = {code for code,_ in lines.values()}
        if len(numbers)!=len(lines):
            raise ValueError('Ambiguous route numbers')
        trips = {}
        for r in rows(z,'trips'):
            tid,rid,sid = r['trip_id'],r['route_id'],r['service_id']
            if rid not in lines or tid not in table.trips or not bases.get(sid):
                continue
            code = lines[rid][0]
            direction = r['direction_id']
            trips[tid] = (code,sid,direction,compass.get((rid,direction),''),r['trip_headsign'])
        # Stop sequences can be sorted as strings. Resolve the final stop before
        # discarding drop-offs. Release each trip after grouping to limit memory.
        calls = defaultdict(list)
        for r in rows(z,'stop_times'):
            tid = r['trip_id']
            if tid not in trips:
                continue
            calls[tid].append((int(r['stop_sequence']),r['stop_id'],r['departure_time'].strip(),
                               r.get('timepoint')=='0',r.get('stop_headsign',''),
                               r.get('pickup_type','') in ('0','')))
    network = arrange(board,bases,(low,high),stops,trips,calls,dict(lines.values()),notice)
    if config is None:
        verify(network)
    else:
        verify_network(network,config,notice,('0','1'))
    return network


def arrange(board,bases,bounds,stops,trips,calls,lines,notice):
    """Pack bus schedules using public route labels and agency-specific direction keys."""
    low,high = bounds
    numbers = set(lines)
    groups = defaultdict(lambda:defaultdict(lambda:defaultdict(lambda:defaultdict(list))))
    counts = defaultdict(int)
    position = {}
    used = set()
    while calls:
        tid, visits = calls.popitem()
        code,sid,did,bearing,sign = trips[tid]
        visits.sort()
        if len({v[0] for v in visits}) != len(visits):
            continue
        for i,(_,stop,clock,approx,override,pickup) in enumerate(visits[:-1]):
            if not pickup or not clock or stop not in stops:
                continue
            label = headsign(code, override.strip() or sign, numbers)
            if not label:
                continue
            h,m,s = map(int,clock.split(':'))
            if not 0<=h<100 or not 0<=m<60 or not 0<=s<60:
                raise ValueError('Invalid network departure')
            seconds = (h*60+m)*60+s
            active = sum(low<=b+seconds<high for b in bases[sid])
            if not active:
                continue
            way = (did,bearing,label)
            # One low bit distinguishes estimated intermediate times.
            groups[code][way][stop][sid].append(seconds*2+int(approx))
            used.add(stop)
            counts[code,way] += active
            tag = (code,way,stop)
            position[tag] = min(position.get(tag,(1000000,0)),(-len(visits),i))
    def directions(code):
        for way in sorted(groups[code],key=lambda w:(-counts[code,w],w)):
            by_stop = groups[code][way]
            ordered = sorted(by_stop,key=lambda s:(position[code,way,s],s))
            yield [*way,[[s,{k:sorted(times) for k,times in sorted(by_stop[s].items())}] for s in ordered]]
    network = {k:board[k] for k in ('source','timezone','version','sha256','days','checked')}
    network.update(source_notice=notice, bounds=[low,high], bases=dict(sorted(bases.items())),
                   stops={k:stops[k] for k in sorted(used)},
                   routes={code:[title,list(directions(code))] for code,title in sorted(lines.items()) if code in groups})
    return network


def verify(network):
    config = json.loads((ROOT/'config.json').read_bytes())['translink']
    return verify_network(network,config,NOTICE,('0','1'))


def verify_network(network,config,notice,directions):
    if (set(network) != {'source','timezone','version','sha256','days','checked','source_notice','bounds','bases','stops','routes'}
            or network['source'] != config['static'] or network['source_notice'] != notice
            or network['timezone'] != config.get('display_timezone',config['timezone'])
            or not re.fullmatch('[a-f0-9]{64}', network['sha256']) or not network['version']):
        raise ValueError('Network source mismatch')
    checked = date(network['checked'])
    days = network['days']
    zone = ZoneInfo(network['timezone'])
    lo,hi = network['bounds']
    first = datetime.fromtimestamp(lo,zone).date()
    end = datetime.combine(first+timedelta(days=len(days)),datetime.min.time(),zone)
    if (not 1<=len(days)<=22 or checked.astimezone(zone).date().isoformat() not in days
        or days != [(first+timedelta(days=k)).isoformat() for k in range(len(days))]
        or hi != int(end.timestamp()) or datetime.fromtimestamp(lo,zone).strftime('%H%M%S')!='000000'):
        raise ValueError('Invalid timetable window')
    stops,bases = network['stops'],network['bases']
    if not stops or not network['routes'] or not bases:
        raise ValueError('Empty bus network')
    for key,(code,name) in stops.items():
        if not key or not name.strip() or not code.strip():
            raise ValueError('Missing stop information')
    for service,values in bases.items():
        if not service or not values or values!=sorted(set(values)) or any(
                type(t)!=int or not lo-5*86400<=t<=hi+86400 for t in values):
            raise ValueError('Invalid service calendar')
    seen=set()
    for code,(title,ways) in network['routes'].items():
        if not re.fullmatch('[A-Z0-9]+',code) or not isinstance(title,str) or not ways:
            raise ValueError('Invalid bus line')
        for did,bearing,label,rows in ways:
            if did not in directions or not label.strip() or not rows or not isinstance(bearing,str):
                raise ValueError('Invalid direction')
            for stop,services in rows:
                seen.add(stop)
                if not services:
                    raise ValueError('Missing service')
                for service,times in services.items():
                    if (service not in bases or not times or times!=sorted(times)
                            or any(type(t)!=int or not 0<=t<720000 for t in times)):
                        raise ValueError('Invalid departure')
    if seen!=set(stops):
        raise ValueError('Mismatched pickup stops')
    return checked


def save(network, root=ROOT):
    path = root/PATH
    if path.exists():
        old = json.loads(path.read_bytes())
        if any(len(network[k])<len(old[k])*0.7 for k in ('routes','stops')):
            raise ValueError('Incomplete bus network, retaining previous timetable')
    path.parent.mkdir(exist_ok=True,parents=True)
    temp = path.with_suffix('.tmp')
    # Keep lines stable by route to make routine daily calendar changes small.
    raw = json.dumps(network,ensure_ascii=False,separators=(',',':'))
    temp.write_text(re.sub(r'(?<=\]\]),(?="[A-Z0-9]+":\[")', ',\n', raw)+'\n')
    temp.replace(path)


def split(stage, board):
    """Publish a stop finder and independent route files. Never load all times on a phone."""
    path = stage/'data/world/translink-network.json'
    network = json.loads(path.read_bytes())
    verify(network)
    if any(board[k]!=network[k] for k in ('sha256','days','checked')):
        raise ValueError('Network and sample schedules must belong to the same edition')
    return write_network(path,network,'translink')


def write_network(path,network,agency,extra=None):
    out = path.parent/agency
    out.mkdir(exist_ok=True)
    lines = network.pop('routes')
    stop_routes = defaultdict(set)
    network['routes'] = {}
    def write(name,data):
        (out/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n')
    for code,(name,ways) in lines.items():
        network['routes'][code]=name
        for _,_,_,rows in ways:
            for stop,_ in rows:
                stop_routes[stop].add(code)
        write(code,dict(route=code,sha256=network['sha256'],ways=ways,source_notice=network['source_notice'],
                        **(extra.get(code,{}) if extra else {})))
    for stop, info in network['stops'].items():
        info.append(sorted(stop_routes[stop]))
    write('index',network)
    path.unlink()
    return len(lines),len(network['stops'])
