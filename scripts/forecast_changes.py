"""Compare the first and last recorded forecasts, never infer actual arrivals."""

from collections import defaultdict
from datetime import datetime
import json
from typing import NamedTuple
from zoneinfo import ZoneInfo

from common import attribution


THRESHOLD = 120  # seconds, inclusive in either direction


class Update(NamedTuple):
    at: int
    eta: int
    route: str
    day: str
    receipt: str


def _visits(directory, agency, entity, stop, zone):
    """Group a single stop across local midnight. The target includes service date and sequence."""
    by_target = defaultdict(dict)
    rejected = set()
    for shard in stop['days']:
        day = shard['day']
        records = json.loads((directory / shard['file']).read_bytes())['receipts']
        for row in records:
            if row['entity'] != entity:
                continue
            captured = datetime.fromisoformat(row['captured_at'].replace('Z', '+00:00'))
            if captured.tzinfo is None or captured.astimezone(zone).date().isoformat() != day:
                continue
            at = int(captured.timestamp())
            for item in row['items']:
                target = item.get('target')
                if not isinstance(target, str) or not target:
                    continue
                # TransLink's raw ID is not the route number shown to riders.
                route = item.get('public_route') or (item.get('route') if agency != 'translink' else None)
                eta = item.get('value')
                if (not isinstance(route, str) or not route.strip() or not row.get('id')
                        or type(eta) is not int or not 0 < eta - at <= 1800):
                    rejected.add(target)
                    continue
                update = Update(at, eta, route.strip(), day, row['id'])
                times = by_target[target]
                other = times.get(at)
                if other is not None:
                    if other.eta != eta or other.route != update.route:
                        rejected.add(target)
                    # Two copies of the same check count only once. Pick a stable link.
                    if other.receipt <= update.receipt:
                        continue
                times[at] = update

    for target, checks in by_target.items():
        if target in rejected or len(checks) < 2:
            continue
        if len({u.route for u in checks.values()}) != 1:
            continue
        if len({u.receipt for u in checks.values()}) != len(checks):
            continue
        yield target, sorted(checks.values())


class _Summary:
    """Bound the number of example links independently of the archive size."""
    def __init__(self):
        self.total = self.earlier = self.later = 0
        self.start = self.end = None
        self.examples = {}

    def add(self, entity, target, updates):
        first, last = updates[0], updates[-1]
        delta = last.eta - first.eta
        self.total += 1
        self.earlier += delta <= -THRESHOLD
        self.later += delta >= THRESHOLD
        self.start = min(self.start or first.day, first.day)
        self.end = max(self.end or last.day, last.day)

        kind = 'later' if delta >= THRESHOLD else 'earlier' if delta <= -THRESHOLD else 'similar'
        same = all(u.eta == first.eta for u in updates)
        # Prefer examples that can be replayed on one archive page, with a
        # short gap between each check and both forecasts still in the future.
        continuous = (len(updates) >= 4 and first.eta > last.at
                      and all(b.at - a.at <= 120 for a, b in zip(updates, updates[1:])))
        score = (same, first.day == last.day, continuous, last.at, last.receipt, target)
        if kind in self.examples and self.examples[kind][0] >= score:
            return
        self.examples[kind] = (score, dict(
            entity=entity, route=first.route, day=last.day, receipt=last.receipt,
            target=target, count=len(updates), same=same,
            first=dict(at=first.at, eta=first.eta), last=dict(at=last.at, eta=last.eta)))

    def output(self):
        examples = [self.examples[key][1] for key in ('later', 'earlier', 'similar')
                    if key in self.examples]
        return {'total': self.total, 'earlier': self.earlier, 'later': self.later,
                'from': self.start, 'to': self.end, 'examples': examples}


def write_changes(directory):
    """Read browse.json and its stop-day shards after build_data.browse()."""
    catalog = json.loads((directory / 'browse.json').read_bytes())
    result = {'agencies': {}}
    for agency, data in catalog['agencies'].items():
        result.update(attribution(agency))
        zone = ZoneInfo(data['timezone'])
        city = _Summary()
        routes = defaultdict(_Summary)
        by_route = defaultdict(dict)
        stops = {}
        for entity, stop in data['stops'].items():
            station = _Summary()
            local = defaultdict(_Summary)
            for target, updates in _visits(directory, agency, entity, stop, zone):
                route = updates[0].route
                for group in (city, station, routes[route], local[route]):
                    group.add(entity, target, updates)
            stops[entity] = dict(name=stop['name'], **station.output())
            for route, summary in local.items():
                by_route[route][entity] = dict(name=stop['name'], **summary.output())
        result['agencies'][agency] = dict(
            name=data['name'], timezone=data['timezone'], **city.output(), stops=stops,
            routes={route: dict(**summary.output(), stops=by_route[route])
                    for route, summary in sorted(routes.items())})
    (directory / 'forecast-changes.json').write_text(
        json.dumps(result, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
