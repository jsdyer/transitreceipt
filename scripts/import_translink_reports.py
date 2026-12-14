"""Refresh the two public TransLink bus reports from reviewed, local TSPR CSVs.

Download the annual bus indicators and seasonal peak load files from
https://www.translink.ca/tspr and update the CSV links in web/data/*.json for
a new edition. Run import_translink_reports.py ANNUAL.csv LOADS.csv --checked YYYY-MM-DD.
"""
import argparse
import csv
import json
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'web' / 'data'


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        yield from csv.DictReader(stream)


def value(raw, *, rate=False):
    if raw == 'NULL':
        return None
    n = Decimal(raw)
    if not n.is_finite() or n < 0 or (rate and n > 100):
        raise ValueError(f'Invalid TransLink measurement {raw!r}')
    return float(n.quantize(Decimal('0.1'), ROUND_HALF_UP) if rate else n)


def annual(path):
    raw = list(rows(path))
    years = sorted({int(row['CalendarYear']) for row in raw})
    rates, peaks, seen = {}, {}, set()
    for row in raw:
        key, year = row['Lineno_renamed'], int(row['CalendarYear'])
        if not key or (key,year) in seen:
            raise ValueError(f'Invalid or repeated annual row for {key} in {year}')
        seen.add((key,year))
        for result, column in [(rates,'On_Time_Performance_Percentage'),
                               (peaks,'Average_Peak_Passenger_Load')]:
            n = value(row[column], rate=result is rates)
            if n is not None:
                result.setdefault(key, [None]*len(years))[years.index(year)] = n
    def latest(table):
        return {k:series for k,series in table.items() if series[-1] is not None}
    return years, latest(rates), latest(peaks), {k for k,y in seen if y == years[-1]}


def seasonal(path, year):
    loads, capacity, seen, codes = {}, {}, set(), set()
    for row in rows(path):
        if int(row['SeasonYear']) != year:
            continue
        code, direction, day, season, hour = [row[key] for key in
            ('Lineno_renamed','direction_updated','DayType','Season','HourRange')]
        codes.add(code)
        identity = (code,direction,day,season,hour)
        if (not code or identity in seen or direction not in ('WEST','EAST','NORTH','SOUTH')
                or day not in ('MF','Sat','Sun/Hol') or season not in ('Fall','Summer')
                or hour not in ('4','6','9','15','18','21','24')):
            raise ValueError(f'Invalid or repeated seasonal row {identity}')
        seen.add(identity)
        for result, column in [(loads,'Average_Peak_Passenger_Load'),
                               (capacity,'Average_Peak_Load_Factor')]:
            n = value(row[column])  # Passenger loads can exceed the stated capacity.
            if n is not None:
                entry = result.setdefault(code, {}).setdefault(direction, {}).setdefault(day, {})
                entry.setdefault(season, {})[hour] = n
    return loads, capacity, codes


def format_report(data, level=0):
    """Keep one line per route, and preserve the existing Halifax layout."""
    indent = '  ' * level
    if not isinstance(data, dict):
        multiline = isinstance(data, list) and any(isinstance(v, (str,dict)) for v in data)
        return json.dumps(data, ensure_ascii=False, indent=2 if multiline else None).replace('\n', '\n'+indent)
    if set(data) <= {'WEST','EAST','NORTH','SOUTH'}:
        return json.dumps(data, separators=(',',':'))
    if set(data) == {'prior','rate','page'}:
        return json.dumps(data)
    lines = [f'{indent}  {json.dumps(k)}: {format_report(v, level+1)}' for k,v in data.items()]
    return '{\n' + ',\n'.join(lines) + '\n' + indent + '}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('annual', type=Path)
    parser.add_argument('seasonal', type=Path)
    parser.add_argument('--checked', type=date.fromisoformat, required=True)
    args = parser.parse_args()
    reports_path, loads_path = DATA/'agency-records.json', DATA/'crowding.json'
    reports = json.loads(reports_path.read_text())
    source = reports['translink']
    published = json.loads(loads_path.read_text())
    years, rates, peaks, annual_codes = annual(args.annual)
    year = years[-1]
    loads, capacity, seasonal_codes = seasonal(args.seasonal, year)
    if not rates or not loads or annual_codes != seasonal_codes:
        raise ValueError('Check the annual and seasonal CSV editions and missing routes')
    if not all(f'/tspr{year}_' in s['csv'] for s in (source,published)):
        raise ValueError('Update both report CSV links for the new edition')
    checked = args.checked.isoformat()
    source.update(years=years, routes=rates, checked=checked)
    # TransLink omits directional counts for paired routes. Keep the annual
    # averages for these services under their joint code, never each member.
    annual_only = {k:v for k,v in peaks.items() if k not in loads}
    published.update(year=year, checked=checked, routes=loads, capacity=capacity,
                     annual_csv=source['csv'], years=years, annual=annual_only)
    main_text, loads_text = format_report(reports), format_report(published)
    if json.loads(main_text) != reports or json.loads(loads_text) != published:
        raise ValueError('Report serialization failed')
    reports_path.write_text(main_text+'\n')
    loads_path.write_text(loads_text+'\n')
    print(f'{year}: {len(rates)} rates, {len(loads)} directional and {len(annual_only)} annual-only load reports')


if __name__ == '__main__':
    main()
