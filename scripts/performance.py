"""Monthly Canadian bus departure comparisons. Only aggregates leave this job."""
import calendar
import csv
from datetime import date as day, timedelta
import io
import re
from tempfile import TemporaryFile
from urllib.request import Request, urlopen
import zipfile

from common import date, iso, now

EDMONTON = 'https://data.edmonton.ca/resource/sfwk-p9kr.json'
WINNIPEG = 'https://data.winnipeg.ca/resource/cymk-nyei.json'
BASE = 'https://wpgopendata.blob.core.windows.net/transit-on-time-archive/on_time_performance_'
MONTH = re.compile(r'20\d\d-(?:0[1-9]|1[0-2])')
# Local scheduled departure. Overnight, morning, midday, afternoon and evening.
BANDS = tuple(sum(h >= b for b in (6, 10, 15, 19)) for h in range(24))


def parse_edmonton(rows):
    result = {}
    for row in rows:
        month = row['period'][:7]
        if not MONTH.fullmatch(month) or month in result:
            raise ValueError('Invalid or duplicate Edmonton month')
        value = row.get('bus_on_time_performance')
        if value is None:
            continue
        rate = float(value)
        if not 0 <= rate <= 1:
            raise ValueError('Expected a proportion')
        result[month] = round(rate * 100, 4)
    return result


def archive_url(month):
    if not MONTH.fullmatch(month):
        raise ValueError('Invalid archive date')
    return BASE + month.replace('-', '_') + '.zip'


def classify(deviation):
    # Winnipeg measures scheduled minus observed. Positive means early.
    return 0 if deviation > 60 else 2 if deviation < -300 else 1


def aggregate(stream, month, expected):
    reader = csv.reader(stream)
    header = [s.strip().lower().replace(' ', '_') for s in next(reader)]
    route, name, stamp, gap = (header.index(k) for k in
                               ('route_number', 'route_name', 'scheduled_time', 'deviation'))
    year, number = map(int, month.split('-'))
    days = [[0, 0, 0] for _ in range(calendar.monthrange(year, number)[1])]
    slots = {}
    for d in range(len(days)):
        weekend = day(year, number, d+1).weekday() >= 5
        for h in range(24):
            slots[f'{month}-{d+1:02}T{h:02}'] = d, 3*(5*weekend+BANDS[h])
    routes = {}
    count = missing = 0
    for row in reader:
        count += 1
        clock = slots.get(row[stamp][:13])
        if clock is None or not row[gap]:
            missing += 1
            continue
        try:
            group = classify(int(row[gap]))
        except ValueError:
            missing += 1
            continue
        d, offset = clock
        code = row[route] or 'Unknown'
        if code not in routes:
            routes[code] = [row[name][:100], [0]*30]
        days[d][group] += 1
        routes[code][1][offset+group] += 1
    if abs(count-expected)>1 or not count or missing > count*.02:
        raise ValueError(f'Winnipeg row check failed ({count}/{expected}, {missing} missing)')
    return dict(rows=count, omitted=missing, days=days, routes=routes)


def read_zip(handle, month, expected):
    with zipfile.ZipFile(handle) as z:
        [member] = [info for info in z.infolist() if info.filename.lower().endswith('.csv')]
        if member.file_size > 2_500_000_000:
            raise ValueError('CSV too large')
        with z.open(member) as csvfile:
            return aggregate(io.TextIOWrapper(csvfile, encoding='utf-8-sig', errors='replace',
                                              newline=''), month, expected)


def fetch_month(month, entry):
    url = archive_url(month)
    if url != entry['url'] or entry['archive_type'] != 'Monthly':
        raise ValueError('Unexpected archive URL or edition')
    with TemporaryFile() as archive:
        with urlopen(Request(url, headers={'User-Agent':'CoolCode Transit Receipt (+https://coolcode.ca/transitreceipt/)'}), timeout=90) as source:
            while chunk := source.read(1024*1024):
                archive.write(chunk)
                if archive.tell()>375_000_000:
                    raise ValueError('ZIP too large')
        return read_zip(archive, month, int(entry['rows']))


def verify(data):
    if set(data) != {'rows','checked'} or not data['rows']:
        raise ValueError('Missing monthly bus data')
    checked = date(data['checked'])
    seen = set()
    for item in data['rows']:
        month = item['month']
        if not MONTH.fullmatch(month) or month in seen or set(item)-{'month','edmonton','winnipeg'}:
            raise ValueError('Invalid monthly row')
        seen.add(month)
        if 'edmonton' in item and not 0 <= item['edmonton'] <= 100:
            raise ValueError('Invalid Edmonton share')
        if 'winnipeg' not in item:
            continue
        w = item['winnipeg']
        if set(w) != {'rows','omitted','days','routes'} or len(w['days']) != calendar.monthrange(*map(int, month.split('-')))[1]:
            raise ValueError('Invalid Winnipeg month')
        total = [0]*3
        for code, (name, counts) in w['routes'].items():
            if not 0<len(code)<=20 or len(name)>100 or len(counts)!=30 or any(type(n)!=int or n<0 for n in counts):
                raise ValueError('Invalid Winnipeg route')
            for i in range(3):
                total[i] += sum(counts[i::3])
        if any(len(row)!=3 or any(type(n)!=int or n<0 for n in row) for row in w['days']):
            raise ValueError('Invalid Winnipeg daily counts')
        if total!=list(map(sum,zip(*w['days']))) or sum(total)<=0 or w['omitted']<0 or sum(total)+w['omitted']!=w['rows']:
            raise ValueError('Inconsistent Winnipeg counts')
    return checked


def combine(previous, officials, files, fetch=fetch_month):
    rows = {v['month']:dict(v) for v in previous.get('rows', [])}
    edmonton = parse_edmonton(officials)
    if not edmonton or not {k for k,v in rows.items() if 'edmonton' in v} <= set(edmonton):
        raise ValueError('Short Edmonton series')
    for month,rate in edmonton.items():
        rows.setdefault(month, {'month':month})['edmonton'] = rate
    links = {f['start_date'][:7]:f for f in files if f['archive_type']=='Monthly'}
    # Fill the newest available gap first, one source ZIP per check.
    pending = sorted((m for m in links if m in edmonton and 'winnipeg' not in rows[m]), reverse=True)
    if pending:
        month = pending[0]
        rows[month]['winnipeg'] = fetch(month,links[month])
    if not links or not any('winnipeg' in r for r in rows.values()):
        raise ValueError('No overlapping data')
    result = dict(checked=iso(now()),rows=[rows[k] for k in sorted(rows)])
    verify(result)
    return result


def refresh(previous, request):
    if previous:
        # Daily while building up history, then weekly once the older months are present.
        gap = any('winnipeg' not in r for r in previous['rows'][:-2])
        if now()-date(previous['checked']) < timedelta(days=1 if gap else 7):
            return None
    return combine(previous, request(EDMONTON), request(WINNIPEG))
