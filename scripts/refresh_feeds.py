#!/usr/bin/env python3
"""Import Canadian feed metadata from MobilityData's public catalogue."""
import argparse
import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://files.mobilitydatabase.org/feeds_v2.csv'
SOURCE = 'https://github.com/MobilityData/mobility-database-catalogs'


def refresh(path=None):
    if path:
        raw = Path(path).read_bytes()
    else:
        request = urllib.request.Request(URL, headers={'User-Agent': 'CoolCode.ca Transit Receipt'})
        with urllib.request.urlopen(request, timeout=120) as response:
            raw = response.read()
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    required = {'id', 'data_type', 'provider', 'location.country_code', 'location.municipality', 'location.subdivision_name', 'status'}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError('MobilityData catalogue is missing required columns')
    records = []
    for row in reader:
        if row['location.country_code'] != 'CA' or not row['id'] or not row['provider']:
            continue
        records.append({'id': row['id'], 'type': row['data_type'], 'provider': row['provider'], 'municipality': row['location.municipality'], 'province': row['location.subdivision_name'], 'status': row['status'], 'features': row.get('features', ''), 'license': row.get('urls.license', '')})
    if len(records) < 400 or len({r['id'] for r in records}) != len(records):
        raise ValueError('Canadian feed catalogue is unexpectedly small or has duplicate IDs')
    target = ROOT / 'web/data/feeds.json'
    target.parent.mkdir(exist_ok=True, parents=True)
    payload = {'source': SOURCE, 'retrieved': datetime.now(timezone.utc).date().isoformat(), 'records': records}
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=target.parent, delete=False) as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(',', ':'))
        temporary = Path(handle.name)
    temporary.replace(target)
    print(f'Saved {len(records)} Canadian transit-feed catalogue entries')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--file', help='Use a downloaded MobilityData CSV')
    refresh(parser.parse_args().file)
