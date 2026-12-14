"""Count short-term changes in TransLink bus arrival estimates, without saving the feed."""
from collections import defaultdict
from datetime import date as day, timedelta
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from common import ROOT, TRANSLINK_NOTICE, date, iso
from forecast_changes import THRESHOLD

PATH = Path('web/data/world/network-samples.json')
DAYS = 14
CONFIG = json.loads((ROOT / 'config.json').read_bytes())['translink']
ZONE = ZoneInfo(CONFIG.get('display_timezone', CONFIG['timezone']))
ROUTE = re.compile(r'[A-Z]{0,2}[0-9]{1,4}[A-Z]?')


def empty():
    """Startup state for builds before the first collector with paired forecasts."""
    return dict(checked=None, source_notice=TRANSLINK_NOTICE, days={})


def verify(data):
    """Restrict the published file to daily route counts and a dated check."""
    if (not isinstance(data, dict) or set(data) != set(empty())
            or data['source_notice'] != TRANSLINK_NOTICE
            or not isinstance(data['checked'], str)
            or not isinstance(data['days'], dict) or not 1 <= len(data['days']) <= DAYS):
        raise ValueError('Invalid TransLink sample metadata')
    checked = date(data['checked'])
    latest = checked.astimezone(ZONE).date()
    if iso(checked) != data['checked'] or latest.isoformat() not in data['days']:
        raise ValueError('Missing latest sample date')
    for label, routes in data['days'].items():
        at = day.fromisoformat(label)
        if (at.isoformat() != label or not 0 <= (latest-at).days < DAYS
                or not isinstance(routes, dict) or not 1 <= len(routes) <= 1000):
            raise ValueError('Invalid sample day')
        for code, counts in routes.items():
            if (not ROUTE.fullmatch(code) or not isinstance(counts, list) or len(counts) != 4
                    or any(type(n) is not int or not 0 <= n <= 100_000_000 for n in counts)
                    or not 1 <= counts[0] <= sum(counts[1:])):
                raise ValueError('Invalid route sample counts')
    return checked


class Window:
    """One collector run. A stop visit contributes at most once in this window."""

    def __init__(self, config):
        self.routes = {}
        for key, label in config['routes'].items():
            if (config['scope'].get(key, {}).get('route_type') == '3'
                    and ROUTE.fullmatch(label.strip())):
                self.routes[key] = label.strip().lstrip('0') or '0'
        self.visits = {}
        self.issued = 0
        self.started = self.checked = None

    def add(self, message, captured):
        # collect.feed has already checked freshness and full-feed status. A
        # repeated feed or a reissued copy of one trip isn't a second update.
        if message.header.timestamp <= self.issued:
            return
        self.issued = message.header.timestamp
        self.started = self.started or captured
        self.checked = captured
        now = captured.timestamp()
        for entity in message.entity:
            if entity.is_deleted or not entity.HasField('trip_update'):
                continue
            update = entity.trip_update
            trip = update.trip
            code = self.routes.get(trip.route_id)
            if (not code or trip.schedule_relationship != 0 or not trip.trip_id
                    or not re.fullmatch('[0-9]{8}', trip.start_date)):
                continue
            try:
                day.fromisoformat(trip.start_date)
            except ValueError:
                continue
            stamp = update.timestamp if update.HasField('timestamp') else self.issued
            if not -60 <= now-stamp <= 300:
                continue
            identity = (trip.trip_id, trip.start_date, trip.start_time)
            for stop in update.stop_time_update:
                if (not stop.stop_id or not stop.stop_sequence or stop.schedule_relationship != 0
                        or not stop.arrival.HasField('time') or not 30 < stop.arrival.time-now <= 1800):
                    continue
                key = (*identity, stop.stop_sequence)
                eta = stop.arrival.time
                # Conflicting stops/routes or two estimates for the same instant
                # make this comparison ambiguous. Discard the visit for the run.
                prev = self.visits.get(key)
                if prev is None:
                    if key not in self.visits:
                        self.visits[key] = (code, stop.stop_id, stamp, eta, stamp, eta)
                elif (prev[0] != code or prev[1] != stop.stop_id
                        or (stamp == prev[4] and eta != prev[5])):
                    self.visits[key] = None
                elif stamp > prev[4]:
                    self.visits[key] = (*prev[:4], stamp, eta)

    def counts(self):
        # One daily record per route: sampling windows, earlier, within 2 min, later.
        result = defaultdict(lambda: [1, 0, 0, 0])
        for visit in self.visits.values():
            if not visit:
                continue
            code, _, start, first, end, last = visit
            if end > start:
                shift = last-first
                result[code][1 if shift <= -THRESHOLD else 3 if shift >= THRESHOLD else 2] += 1
        return dict(result)

    def save(self, root=ROOT):
        counts = self.counts()
        if not counts:
            return
        path = root / PATH
        data = empty()
        if path.exists():
            data = json.loads(path.read_bytes())
            if self.started <= verify(data):
                return  # Overlapping or replayed run.
        today = self.checked.astimezone(ZONE).date()
        first = (today-timedelta(days=DAYS-1)).isoformat()
        data['checked'] = iso(self.checked)
        data['days'] = {d:v for d,v in data['days'].items() if d >= first}
        routes = data['days'].setdefault(today.isoformat(), {})
        for code, values in counts.items():
            prior = routes.get(code, [0, 0, 0, 0])
            routes[code] = [a+b for a,b in zip(prior, values)]
        verify(data)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data, sort_keys=True, separators=(',', ':')) + '\n')
        tmp.replace(path)
