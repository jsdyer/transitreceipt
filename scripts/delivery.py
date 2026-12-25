"""Keep full exports available while making smaller, optional downloads."""
from collections import defaultdict
import gzip
import json
import shutil


def compress(src):
    dest = src.with_suffix(src.suffix + '.gz')
    with src.open('rb') as source, dest.open('wb') as output:
        with gzip.GzipFile(filename='', mode='wb', fileobj=output,
                           compresslevel=6, mtime=0) as packed:
            shutil.copyfileobj(source, packed)
    return dest


def archive_options(data, manifest):
    """Capture UTC months once, preserving source notices and receipt links."""
    months = defaultdict(list)
    for item in manifest:
        months[item['captured_at'][:7]].append(item)
    folder = data / 'months'
    folder.mkdir(exist_ok=True)
    for month, rows in months.items():
        raw = (json.dumps(rows, ensure_ascii=False, separators=(',', ':'))+'\n').encode()
        (folder / f'{month}.json.gz').write_bytes(gzip.compress(raw, compresslevel=6, mtime=0))
    for name in ('index.json', 'archive.json'):
        compress(data / name)


def publish_options(stage):
    data = stage / 'data'
    # Edmonton publishes a monthly percentage. Preserve Winnipeg coverage for
    # the comparison links without loading its entire route-by-time matrix.
    source = data / 'world/performance.json'
    if source.exists():
        performance = json.loads(source.read_bytes())
        rows = []
        for row in performance['rows']:
            if row.get('edmonton') is None:
                continue
            item = {'month': row['month'], 'edmonton': row['edmonton']}
            if row.get('winnipeg'):
                item['winnipeg'] = {'days': row['winnipeg']['days']}
            rows.append(item)
        (data / 'world/edmonton-months.json').write_text(json.dumps(
            {'checked': performance['checked'], 'rows': rows}, separators=(',', ':'))+'\n')

    def size(name):
        return (data / name).stat().st_size

    def link(name, label):
        n = size(name)
        amount = f'{n / 1_000_000:.1f} MB' if n >= 1_000_000 else f'{(n+999)//1000} kB'
        return f'<a download href="./data/{name}">{label} ({amount})</a>'

    months = sorted((data / 'months').glob('*.json.gz'), reverse=True)
    links = ''.join('<li>'+link('months/'+p.name, p.name[:7])+'</li>' for p in months)
    exports = ('<p>'+link('archive.json.gz', 'Archive index · gzip')+' · '+
               link('archive.json', 'Plain JSON')+'</p>'
               '<details><summary>Download a month or the latest 14 days</summary>'
               '<p>Each UTC month lists receipt files and their sources. Extract the gzip file to read the JSON.</p>'
               '<ul>'+links+'</ul><p>Forecasts and observations for the last 14 days in the archive · '+
               link('index.json.gz', 'Gzip')+' · '+link('index.json', 'Plain JSON')+'</p></details>')

    files = ['archive.json', 'archive.json.gz', 'index.json', 'index.json.gz', 'browse.json',
             'world/performance.json', 'world/edmonton-months.json'] + ['months/'+p.name for p in months]
    lengths = {name: size(name) for name in files if (data / name).exists()}
    (data / 'sizes.json').write_text(json.dumps(lengths, sort_keys=True)+'\n')
    # Growth should be reviewed without holding up hourly source collection.
    for name, n in lengths.items():
        budget = {'browse.json': 300_000, 'world/performance.json': 500_000,
                  'world/edmonton-months.json': 50_000}.get(name, 10_000_000 if name.endswith('.gz') else 90_000_000)
        if n > budget:
            print(f'::warning::{name} grew to {n:,} bytes. Review the {budget:,} byte budget.')
    print('Publication bytes', {k:v for k,v in lengths.items() if '/' not in k or k.startswith('world/')})
    return exports
