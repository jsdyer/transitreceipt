"""Pair bus GPS observations with scheduled calls, never infer arrivals."""
from collections import defaultdict
import csv
from datetime import date
import hashlib
import io
import json
import math
import re
from zipfile import ZipFile

from network_samples import ROUTE
from stop_schedule import headsign
from timetable import service_timestamp
from translink_network import route_number, rows as records

RADIUS = 30
MAX_AGE = 120
MAX_GAP = 2 * 3600


def distance(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    q = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371000 * 2 * math.asin(min(1, math.sqrt(q)))


def _stops(z, code_pattern):
    stops = {}
    for r in records(z, 'stops'):
        stop, code = r['stop_id'], r['stop_code'].strip()
        lat, lon = float(r['stop_lat']), float(r['stop_lon'])
        if (stop in stops or r.get('location_type', '') not in ('', '0')
                or not re.fullmatch('[0-9]+', stop) or not re.fullmatch(code_pattern, code)
                or not (-90 <= lat <= 90 and -180 <= lon <= 180)):
            stops[stop] = None
        else:
            stops[stop] = code, (lat, lon)
    return stops


def _calls(z, wanted):
    """One pass over the large file. Keep only candidate calls and numeric sequence sets."""
    sequences = defaultdict(set)
    duplicates = set()
    matches = {}
    with z.open('stop_times.txt') as raw:
        reader = csv.reader(io.TextIOWrapper(raw, encoding='utf-8-sig', newline=''))
        header = next(reader)
        trip_column = header.index('trip_id')
        for values in reader:
            tid = values[trip_column]
            if tid not in wanted:
                continue
            r = dict(zip(header, values))
            seq = int(r['stop_sequence'])
            if seq in sequences[tid]:
                duplicates.add(tid)
            sequences[tid].add(seq)
            if seq in wanted[tid] and r.get('pickup_type', '') in ('', '0'):
                matches[tid, seq] = r
    # File order is often lexical (1, 10, 11, 2). The last stop isn't a pickup.
    for (tid, seq), r in matches.items():
        if tid not in duplicates and seq < max(sequences[tid]):
            yield (tid, seq), (r, seq == min(sequences[tid]))


class PositionWindow:
    """One collector run. Use only the stop explicitly reported for this trip and sequence."""

    def __init__(self, config, path, *, halifax=False):
        self.path = path
        self.table = config['table']
        self.routes = {rid: route_number(label) for rid, label in config['routes'].items()
                       if config['scope'].get(rid, {}).get('route_type') == '3'
                       and ROUTE.fullmatch(label.strip())}
        self.issued = 0
        self.points = {}
        with ZipFile(path) as z:
            self.stops = _stops(z, '[0-9]+' if halifax else '[0-9]{5}')
        self.halifax = halifax
        self.first = None
        self.coverage = None

    def add(self, message, captured):
        if message.header.timestamp <= self.issued:
            return
        self.issued = message.header.timestamp
        now = int(captured.timestamp())
        self.first = self.first or now
        self.last = now
        for entity in message.entity:
            if entity.is_deleted or not entity.HasField('vehicle'):
                continue
            v = entity.vehicle
            t = v.trip
            tid, day = t.trip_id, t.start_date
            if (not tid or t.schedule_relationship != 0 or t.start_time
                    or t.route_id not in self.routes or tid not in self.table.trips
                    or self.table.trips[tid][0] != t.route_id
                    or not re.fullmatch('[0-9]{8}', day)
                    or not v.current_stop_sequence or not v.stop_id
                    or not v.HasField('timestamp') or not 0 <= now-v.timestamp <= MAX_AGE
                    or not v.HasField('position') or not v.position.IsInitialized()):
                continue
            try:
                date.fromisoformat(day)
            except ValueError:
                continue
            direction = str(t.direction_id) if t.HasField('direction_id') else None
            key = tid, day, v.timestamp
            point = (v.current_stop_sequence, v.stop_id, direction,
                     v.position.latitude, v.position.longitude)
            # A repeated measurement cannot add evidence. Reject conflicting copies.
            self.points[key] = point if self.points.get(key, point) == point else None

    def rows(self):
        wanted = defaultdict(set)
        visits = []
        eligible, matched = set(), set()
        self.coverage = dict(start=self.first,end=self.last,eligible=0,matched=0) if self.first else None
        for (tid, day, seen), point in self.points.items():
            if point is None:
                continue
            seq, stop, direction, lat, lon = point
            if not self.stops.get(stop) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                continue
            code, coordinates = self.stops[stop]
            nearby = distance((lat, lon), coordinates) <= RADIUS
            wanted[tid].add(seq)
            visits.append((tid, day, seen, seq, stop, direction, code, nearby))
        if not visits:
            return []
        with self.path.open('rb') as source:
            if hashlib.file_digest(source, 'sha256').hexdigest() != self.table.source['sha256']:
                raise ValueError('GPS and static timetable versions differ')
        trips = {}
        with ZipFile(self.path) as z:
            for r in records(z, 'trips'):
                tid = r['trip_id']
                if tid in wanted:
                    trips[tid] = r if tid not in trips else None
            calls = dict(_calls(z, wanted))
        numbers = set(self.routes.values())
        results = {}
        for tid, day, seen, seq, stop, reported, code, nearby in visits:
            trip = trips.get(tid)
            if not trip or (tid, seq) not in calls or not self.table.active(trip['service_id'], day):
                continue
            call, origin = calls[tid, seq]
            direction = trip.get('direction_id')
            route = self.routes[trip['route_id']]
            sign = call.get('stop_headsign') or trip.get('trip_headsign')
            if (call['stop_id'] != stop or direction not in ('0', '1')
                    or reported not in (None, direction)
                    or (sign and not headsign(route, sign, numbers))
                    or call.get('timepoint', '') not in ('', '0', '1')):
                continue
            # A bus at its starting bay may be waiting. Compare only to the
            # timetable's departure there and keep it separate from arrivals.
            clock = call['departure_time' if origin else 'arrival_time']
            if not clock.strip():
                continue
            scheduled = service_timestamp(day, clock, self.table.zone)
            if abs(seen-scheduled) > MAX_GAP:
                continue
            # The denominator is the distinct dated trips with fresh GPS and
            # a real boarding call. Repeated polls and multiple stops count once.
            eligible.add((tid, day))
            if not nearby:
                continue
            matched.add((tid, day))
            identity = json.dumps([tid, day, seq, stop], separators=(',', ':')).encode()
            key = hashlib.sha256(identity).hexdigest()[:20]
            if key not in results or seen < results[key]['seen']:
                results[key] = dict(route=route, stop=stop, code=code, direction=direction,
                                    scheduled=scheduled, seen=seen, key=key,
                                    kind=2*int(origin) + int(call.get('timepoint') == '0'))
                if self.halifax:
                    results[key].update(trip=tid,day=day,seq=seq)
        self.coverage.update(eligible=len(eligible),matched=len(matched))
        return sorted(results.values(), key=lambda r: (r['seen'], r['key']))
