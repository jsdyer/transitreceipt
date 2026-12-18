"""Small rolling history of dated GPS-to-schedule matches. No coordinates or vehicle IDs."""
from collections import defaultdict
from datetime import datetime, timedelta
import json
from pathlib import Path
import re

from common import ROOT, TRANSLINK_NOTICE, date, iso
from network_samples import ROUTE, ZONE

PATH = Path('web/data/world/bus-positions.json')
DAYS = 7
MAX_ROWS = 500_000
FIELDS = ('route','stop','code','direction','scheduled','seen','kind','key')


def midnight(checked):
    start = checked.astimezone(ZONE).date() - timedelta(days=DAYS-1)
    return int(datetime.combine(start, datetime.min.time(), ZONE).timestamp())


def verify(data):
    if (not isinstance(data, dict) or set(data) != {'source_notice','checked','visits'}
            or data['source_notice'] != TRANSLINK_NOTICE or not isinstance(data['checked'], str)
            or not isinstance(data['visits'], list) or not 1 <= len(data['visits']) <= MAX_ROWS):
        raise ValueError('Invalid GPS board metadata')
    checked = date(data['checked'])
    if iso(checked) != data['checked']:
        raise ValueError('Invalid GPS board date')
    low, high = midnight(checked), int(checked.timestamp())
    seen_keys = set()
    for row in data['visits']:
        if not isinstance(row,list) or len(row)!=len(FIELDS):
            raise ValueError('Invalid GPS record')
        route, stop, code, direction, scheduled, seen, kind, key = row
        if (not all(isinstance(v,str) for v in [route,stop,code,direction,key])
                or not ROUTE.fullmatch(route) or not re.fullmatch('[0-9]{1,12}',stop)
                or not re.fullmatch('[0-9]{5}',code) or direction not in ('0','1')
                or not re.fullmatch('[0-9a-f]{20}',key) or key in seen_keys
                or type(kind)!=int or kind not in range(4)
                or type(scheduled)!=int or type(seen)!=int
                or not low <= seen <= high or abs(seen-scheduled)>7200):
            raise ValueError('Unverified GPS record')
        seen_keys.add(key)
    return checked


def save(rows, checked, root=ROOT):
    """Keep one earliest GPS report per GTFS visit, even across collector runs."""
    if not rows:
        return False
    path = root / PATH
    path.parent.mkdir(parents=True,exist_ok=True)
    new = dict(source_notice=TRANSLINK_NOTICE, checked=iso(checked),
               visits=[[row[k] for k in FIELDS] for row in rows])
    verify(new)
    merged = {}
    if path.exists():
        prior = json.loads(path.read_bytes())
        if verify(prior) >= checked:
            return False
        cutoff = midnight(checked)
        merged = {row[-1]:row for row in prior['visits'] if row[5]>=cutoff}
    for row in new['visits']:
        old = merged.get(row[-1])
        if old is None or row[5]<old[5]:
            merged[row[-1]] = row
    # Limit file growth even if the agency increases update frequency.
    new['visits'] = sorted(merged.values(),key=lambda r:(r[5],r[-1]))[-MAX_ROWS:]
    verify(new)
    temp = path.with_suffix('.tmp')
    # One visit per line keeps the Git delta small between hourly batches.
    raw = json.dumps(new, separators=(',',':')).replace('],[','],\n[')
    temp.write_text(raw+'\n')
    temp.replace(path)
    return True


def split(stage,coverage=None):
    """Fetch only the selected route in the browser. Never publish the deduplication key."""
    source = stage / PATH.relative_to('web')
    if not source.exists():
        return
    data = json.loads(source.read_bytes())
    verify(data)
    folder = source.parent / 'positions'
    folder.mkdir(exist_ok=True)
    by_route = defaultdict(list)
    for route,stop,code,direction,scheduled,seen,kind,_ in data['visits']:
        by_route[route].append([stop,code,direction,scheduled,seen,kind])
    meta = dict(checked=data['checked'],source_notice=TRANSLINK_NOTICE)
    def write(name,**values):
        (folder/(name+'.json')).write_text(json.dumps(dict(meta,**values),separators=(',',':'))+'\n')
    counts = {}
    for route, visits in by_route.items():
        visits.sort(key=lambda v:v[4],reverse=True)
        counts[route] = len(visits)
        write(route,route=route,visits=visits)
    if coverage is not None:
        from gps_coverage import verify as verify_coverage
        verify_coverage(coverage)
        meta['coverage'] = coverage
    write('index',routes=counts,stops=len({r[1] for r in data['visits']}),
          first=min(r[5] for r in data['visits']))
    source.unlink()
