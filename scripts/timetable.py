"""Join exact scheduled stop visits to dated GTFS service. Never infer a missing trip."""
import csv
import gzip
import hashlib
import io
import json
import zipfile
from datetime import datetime
from zoneinfo import ZoneInfo


def service_timestamp(day, clock, zone):
    # GTFS measures elapsed time from local noon minus 12 hours, even on DST days.
    hours, minutes, seconds = map(int, clock.strip().split(':'))
    if hours < 0 or not 0 <= minutes < 60 or not 0 <= seconds < 60:
        raise ValueError('Invalid GTFS clock')
    noon = datetime.strptime(day, '%Y%m%d').replace(hour=12, tzinfo=ZoneInfo(zone))
    return int(noon.timestamp()) + (hours-12)*3600 + minutes*60 + seconds


class Timetable:
    def __init__(self, path, config, stops):
        self.zone = config.get('display_timezone', config['timezone'])
        with zipfile.ZipFile(path) as z:
            def rows(name):
                if name+'.txt' in z.namelist():
                    with z.open(name+'.txt') as f:
                        yield from csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            info = next(rows('feed_info'), {})
            # Merged TransLink feeds can omit feed_info. The archive digest
            # still identifies the exact edition used for every comparison.
            self.source = dict(version=(info.get('feed_version') or '').strip() or 'unversioned', url=config['static'],
                               sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            self.calendar = {r['service_id']:r for r in rows('calendar')}
            self.exceptions = {(r['service_id'],r['date']):r['exception_type']=='1'
                               for r in rows('calendar_dates')}
            additions = [day for (_,day), active in self.exceptions.items() if active]
            self.first = info.get('feed_start_date') or min([r['start_date'] for r in self.calendar.values()] + additions)
            self.last = info.get('feed_end_date') or max([r['end_date'] for r in self.calendar.values()] + additions)
            for bound in (self.first, self.last):
                if datetime.strptime(bound,'%Y%m%d').strftime('%Y%m%d') != bound:
                    raise ValueError('Invalid GTFS date')
            if self.first > self.last:
                raise ValueError('Invalid GTFS date range')
            flexible = {r['trip_id'] for r in rows('frequencies')}
            self.trips = {r['trip_id']:(r['route_id'],r['service_id']) for r in rows('trips')
                          if r['trip_id'] not in flexible}
            self.times = {}
            if not stops:
                return  # Network-wide boards read stop_times in their own pass.
            for r in rows('stop_times'):
                if r['stop_id'] not in stops or not r['arrival_time'].strip():
                    continue
                key = (r['trip_id'], r['stop_id'], r['stop_sequence'])
                self.times[key] = (r['arrival_time'],r.get('timepoint')=='0') if key not in self.times else None

    def active(self, service, day):
        if not self.first <= day <= self.last:
            return False
        if (service,day) in self.exceptions:
            return self.exceptions[service,day]
        cal = self.calendar.get(service)
        weekday = datetime.strptime(day,'%Y%m%d').strftime('%A').lower()
        return bool(cal and cal['start_date'] <= day <= cal['end_date'] and cal[weekday]=='1')

    def match(self, point):
        trip, day, start, stop, sequence = point['target'].split('|')
        route, service = self.trips.get(trip, (None,None))
        clock = self.times.get((trip,stop,sequence))
        if point.get("nonstandard_service") or start or not clock or not route or point.get('route') != route or not self.active(service,day):
            return None
        return dict(value=service_timestamp(day,clock[0],self.zone), approximate=clock[1])


def backfill(root, agency, path, retrieved):
    """One dated retrospective comparison. Original receipts stay immutable."""
    config = json.loads((root/'config.json').read_text())[agency]
    points = {}
    through = ""
    for file in (root/'archive').glob('*/*.json.gz'):
        r = json.loads(gzip.decompress(file.read_bytes()))
        if r['entity'].startswith(agency+':') and r['kind']=='forecast':
            through = max(through,r['captured_at'])
            for p in r['items']:
                points[p['target'],p.get('route','')] = p
    table = Timetable(path, config, {key.split('|')[3] for key,_ in points})
    matches = {key+'|'+route:hit for (key,route),p in points.items() if (hit:=table.match(p))}
    payload = dict(through=through,source=dict(table.source, retrieved=retrieved), matches=matches)
    out = root/'timetables'
    out.mkdir(exist_ok=True)
    raw = json.dumps(payload,sort_keys=True,separators=(',',':')).encode()
    (out/(agency+'.json.gz')).write_bytes(gzip.compress(raw,mtime=0))
    print(agency,len(matches),len(points),table.source['version'])


if __name__ == '__main__':
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description='Prepare a reviewed, dated schedule reference for older receipts.')
    parser.add_argument('agency')
    parser.add_argument('zip',type=Path)
    parser.add_argument('retrieved',help='Date the static feed was downloaded, YYYY-MM-DD')
    args = parser.parse_args()
    backfill(Path(__file__).resolve().parents[1],args.agency,args.zip,args.retrieved)
