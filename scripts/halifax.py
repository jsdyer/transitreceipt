"""A route-sized Halifax timetable and the latest collector window, separate from the long archive."""
from collections import defaultdict
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from bus_positions import PositionWindow, _calls, MAX_GAP, MAX_AGE
from common import ROOT, date, digest, iso
from gps_coverage import verify as verify_coverage
from stop_schedule import NOTICES
from timetable import service_timestamp
from translink_network import pack, rows, verify_network, write_network

CONFIG = json.loads((ROOT/'config.json').read_bytes())['halifax']
NOTICE = NOTICES['halifax']
PATH = Path('web/data/world/halifax.json')


def timetable(path, table, checked):
    today = checked.astimezone(ZoneInfo(table.zone)).date()
    days = [today+timedelta(days=k) for k in range(-7, 15)]
    days = [d.isoformat() for d in days if table.first <= d.strftime('%Y%m%d') <= table.last]
    if today.isoformat() not in days:
        raise ValueError('Halifax timetable out of date')
    board = dict(days=days, timezone=table.zone, checked=iso(checked), source=CONFIG['static'],
                 version=table.source['version'], sha256=table.source['sha256'])
    return pack(path, table, board, config=CONFIG, notice=NOTICE)


class Window:
    """Reuse the two feeds already collected each minute. Keep no per-vehicle identifiers."""

    def __init__(self, config, path):
        self.path = path
        self.table = config['table']
        self.gps = PositionWindow(config, path, halifax=True)
        self.sources = {'trips': [], 'vehicles': []}
        self.updates = {}
        self.saved = {}

    def add(self, kind, message, raw, captured):
        captures = self.sources[kind]
        issued, stamp = message.header.timestamp, int(captured.timestamp())
        if captures and issued <= captures[-1][1]:
            return
        # Halifax can repeat an entity ID on an undated copy. Reject missing
        # trip fields below and check conflicting reports by dated stop visit.
        if not message.IsInitialized():
            raise ValueError('Incomplete Halifax sample')
        captures.append([stamp, issued, digest(raw)])
        if kind == 'vehicles':
            self.gps.add(message, captured)
            for key in self.gps.points:
                self.saved.setdefault(key, stamp)
            return
        current = {}
        for entity in message.entity:
            if entity.is_deleted or not entity.HasField('trip_update'):
                continue
            update = entity.trip_update
            trip = update.trip
            tid, day = trip.trip_id, trip.start_date
            if (not tid or trip.schedule_relationship or trip.start_time
                    or trip.route_id not in self.gps.routes or tid not in self.table.trips
                    or self.table.trips[tid][0] != trip.route_id
                    or not re.fullmatch('[0-9]{8}', day)
                    or update.HasField('timestamp') and not 0 <= stamp-update.timestamp <= 300):
                continue
            try:
                if not self.table.active(self.table.trips[tid][1], day):
                    continue
            except ValueError:
                continue
            direction = str(trip.direction_id) if trip.HasField('direction_id') else None
            for stop in update.stop_time_update:
                if (stop.schedule_relationship or not stop.stop_id or not stop.stop_sequence
                        or not stop.arrival.HasField('time') or not 30 < stop.arrival.time-stamp <= 1800):
                    continue
                key = tid, day, stop.stop_sequence
                report = stop.stop_id, direction, stop.arrival.time, stamp
                current[key] = report if current.get(key, report) == report else None
        for key, report in current.items():
            if report:
                self.updates.setdefault(key, report)

    def evidence(self, book):
        # An eligible visit must be selectable in this edition and direction.
        offered = {(code, did, stop) for code, (_, ways) in book['routes'].items()
                   for did, _, _, stops in ways for stop, _ in stops}
        data = defaultdict(list)
        wanted = defaultdict(set)
        for tid, _, seq in self.updates:
            wanted[tid].add(seq)
        with ZipFile(self.path) as z:
            directions = {}
            for trip in rows(z,'trips'):
                tid = trip['trip_id']
                if tid in wanted:
                    directions[tid] = trip['direction_id'] if tid not in directions else None
            calls = dict(_calls(z, wanted))
        for (tid, day, seq), (stop, reported, estimate, saved) in self.updates.items():
            line = self.gps.routes[self.table.trips[tid][0]]
            did = directions.get(tid)
            if ((line, did, stop) not in offered or reported not in (None, did)
                    or (tid, seq) not in calls):
                continue
            call, _ = calls[tid, seq]
            if call['stop_id'] != stop or not call['arrival_time'].strip():
                continue
            planned = service_timestamp(day, call['arrival_time'], self.table.zone)
            if abs(planned-estimate) <= MAX_GAP:
                data[line].append([did, stop, planned, 'arrival', estimate, tid, day, seq, saved,
                                   int(call.get('timepoint') == '0')])
        for row in self.gps.rows():
            line, did, stop = row['route'], row['direction'], row['stop']
            if (line, did, stop) not in offered:
                raise ValueError('Halifax GPS record has no matching stop on this board')
            saved = self.saved[row['trip'], row['day'], row['seen']]
            data[line].append([did, stop, row['scheduled'], 'origin' if row['kind'] >= 2 else 'gps',
                               row['seen'], row['trip'], row['day'], row['seq'], saved, row['kind'] % 2])
        return {line: sorted(events) for line, events in sorted(data.items())}

    def save(self, root=ROOT):
        if not all(self.sources.values()) or digest(self.path.read_bytes()) != self.table.source['sha256']:
            raise ValueError('Missing Halifax evidence or static edition mismatch')
        checked = datetime.fromtimestamp(max(s[-1][0] for s in self.sources.values()), ZoneInfo('UTC'))
        path = root/PATH
        old = json.loads(path.read_bytes()) if path.exists() else None
        if old and date(old['checked']) >= checked:
            return
        book = old and old['network']
        zone = ZoneInfo(self.table.zone)
        if (not book or book['sha256'] != self.table.source['sha256']
                or date(book['checked']).astimezone(zone).date() != checked.astimezone(zone).date()):
            next_book = timetable(self.path, self.table, checked)
            if book and any(len(next_book[k]) < .7*len(book[k]) for k in ('stops','routes')):
                raise ValueError('Incomplete Halifax network')
            book = next_book
        events = self.evidence(book)
        if self.updates and not any(e[3] == 'arrival' for group in events.values() for e in group):
            raise ValueError('No Halifax forecasts could be matched to this edition')
        data = dict(network=book, checked=iso(checked), sources=self.sources,
                    coverage=self.gps.coverage, events=events)
        verify(data)
        path.parent.mkdir(exist_ok=True, parents=True)
        temp = path.with_suffix('.tmp')
        raw = json.dumps(data, ensure_ascii=False, separators=(',',':'))
        temp.write_text(re.sub(r'(?<=\]\]),(?="[A-Z0-9]+":\[")', ',\n', raw)+'\n')
        temp.replace(path)
        print('Halifax:',len(book['routes']),'routes,',len(book['stops']),'boarding stops,',
              sum(map(len,events.values())),'dated events. GPS trips:', self.gps.coverage)


def verify(data):
    if set(data) != {'network','checked','sources','coverage','events'}:
        raise ValueError('Unexpected Halifax sample fields')
    book, sources = data['network'], data['sources']
    checked = date(data['checked'])
    issued = verify_network(book,CONFIG,NOTICE,('0','1'))
    if not 0 <= (checked-issued).total_seconds() < 26*3600 or set(sources) != {'trips','vehicles'}:
        raise ValueError('Invalid Halifax sample date')
    seconds = int(checked.timestamp())
    captures = {}
    for kind, history in sources.items():
        if not 1 <= len(history) <= 15:
            raise ValueError('Invalid Halifax sample count')
        last = 0
        captures[kind] = set()
        for stamp, start, sha in history:
            if (type(stamp) is not int or type(start) is not int or start <= last
                    or not -60 <= stamp-start <= 300 or not 0 <= seconds-stamp <= 86400
                    or not re.fullmatch('[a-f0-9]{64}', sha)):
                raise ValueError('Invalid Halifax source metadata')
            captures[kind].add(stamp)
            last = start
    if seconds != max(max(s) for s in captures.values()):
        raise ValueError('Halifax capture date mismatch')
    gps, seen = set(), set()
    for line, events in data['events'].items():
        stops = {(did,stop) for did,_,_,entries in book['routes'][line][1] for stop,_ in entries}
        for did, stop, planned, event, stamp, trip, day, seq, saved, approx in events:
            forecast = event == 'arrival'
            key = trip, day, seq, forecast
            if (key in seen or (did,stop) not in stops or event not in ('arrival','gps','origin')
                    or not re.fullmatch('[A-Za-z0-9_-]+',trip) or not re.fullmatch('[0-9]{8}',day)
                    or any(type(v) is not int for v in (seq,planned,stamp,saved,approx)) or seq<1
                    or abs(planned-stamp) > MAX_GAP or approx not in (0,1)
                    or saved not in captures['trips' if forecast else 'vehicles']
                    or (not 30 < stamp-saved <= 1800 if forecast else not 0 <= saved-stamp <= MAX_AGE)):
                raise ValueError('Invalid Halifax evidence')
            seen.add(key)
            if not forecast:
                gps.add((trip,day))
    verify_coverage(data['coverage'], min(captures['vehicles']), max(captures['vehicles']), len(gps))
    return checked


def split(stage):
    path = stage/PATH.relative_to('web')
    data = json.loads(path.read_bytes())
    verify(data)
    book = data['network']
    extra, examples = {}, {}
    for line in book['routes']:
        events = data['events'].get(line, [])
        extra[line] = dict(checked=data['checked'], events=events)
        for did, stop, _, event, *_ in events:
            examples.setdefault('estimate' if event == 'arrival' else 'gps',[line,did,stop])
    book.update(agency='halifax', snapshot=data['checked'], examples=examples,
                sources={kind:CONFIG[kind] for kind in data['sources']}, coverage=data['coverage'])
    return write_network(path, book, 'halifax', extra)
