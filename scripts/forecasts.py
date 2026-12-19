"""Dated forecast comparisons. Only validated summaries and fixed diagnostics may leave CI."""
from datetime import datetime, timezone
from importlib import import_module
import json
import os
from pathlib import Path
import sys

from networks import CLOCK, require, stamp
from sweden import public_text

STORE = Path(__file__).resolve().parents[1] / 'web/data/world'
PRODUCTS = {
    'portland': {'portland':'TRIMET_APP_ID'},
    'helsinki': {'helsinki':'DIGITRANSIT_SUBSCRIPTION_KEY'},
    'stockholm': {'static':'TRAFIKLAB_SWEDEN3_STATIC_KEY','realtime':'TRAFIKLAB_SWEDEN3_RT_KEY'},
}
STATES = {'ok','missing','rejected','upstream','quota','invalid'}


def check_sample(sample):
    require(set(sample)=={'issuedAt','rows','total'})
    issued = stamp(sample['issuedAt']).timestamp()
    rows = sample['rows']
    require(isinstance(rows,list) and type(sample['total']) is int and
            0 <= sample['total'] <= 1_000_000 and len(rows)==min(sample['total'],100))
    for row in rows:
        require(set(row)=={'route','stop','towards','scheduled','forecast'})
        require(all(public_text(row[k]) for k in ('route','stop','towards')))
        require(all(type(row[k]) is int for k in ('scheduled','forecast')))
        require(issued <= row['forecast'] <= issued+3600 and abs(row['scheduled']-issued)<=7200)
    return issued


def verify(city, doc):
    require(set(doc)=={'city','checkedAt','sources','issue','sample'} and doc['city']==city)
    checked = stamp(doc['checkedAt'])
    sources = doc['sources']
    require(set(sources)==set(PRODUCTS[city]))
    for receipt in sources.values():
        require(set(receipt)=={'checkedAt','lastSuccessAt','status'} and receipt['status'] in STATES)
        require(receipt['checkedAt']==doc['checkedAt'])
        if receipt['lastSuccessAt'] is not None:
            require(stamp(receipt['lastSuccessAt'])<=checked)
        require((receipt['status']=='ok')==(receipt['lastSuccessAt']==doc['checkedAt']))
    require(doc['issue'] in (None,'unmatched','quiet'))
    good = all(r['status']=='ok' for r in sources.values())
    require(good or doc['issue'] is None)
    newest = good and not doc['issue']
    sample = doc['sample']
    if sample is None:
        require(not newest)
    else:
        require(set(sample)=={'issuedAt','checkedAt','total','rows'} and sample['rows'])
        issued = check_sample({k:v for k,v in sample.items() if k!='checkedAt'})
        captured = stamp(sample['checkedAt'])
        require(-120 <= captured.timestamp()-issued <= 300)
        require(captured<=checked and (captured==checked)==newest)
    return checked


def health(folder):
    receipts = []
    for city, keys in PRODUCTS.items():
        path = folder / (city+'.json')
        doc = json.loads(path.read_bytes()) if path.exists() else None
        if doc is not None:
            verify(city,doc)
        for name, key in keys.items():
            row = doc['sources'][name] if doc else dict(checkedAt=None,lastSuccessAt=None,status='pending')
            receipts.append(dict(key=key,**row))
    return receipts


def due(city, previous, now, event):
    if not previous:
        return True
    last = verify(city,previous)
    if event=='push' or now<=last:
        return False
    if city=='stockholm':
        return now.hour>=12 and last.date()<now.date()
    return (now-last).total_seconds()>=45*60


def collect(city, previous, now, keys, get):
    checked = now.strftime(CLOCK)
    if previous:
        require(verify(city,previous)<stamp(checked))
    expected = PRODUCTS[city]
    try:
        states, sample = get(now,keys)
        require(set(states)==set(expected) and all(s in STATES for s in states.values()))
        if sample is not None:
            require(all(s=='ok' for s in states.values()))
            require(-120<=stamp(checked).timestamp()-check_sample(sample)<=300)
            encoded=json.dumps(sample,ensure_ascii=False)
            require(not any(value in encoded for value in keys.values() if value))
    except Exception:
        # Parser exceptions can include credentials, query text and raw data.
        states={name:'invalid' if keys.get(key) else 'missing' for name,key in expected.items()}
        sample=None
    sources={}
    for name,state in states.items():
        last = previous['sources'][name]['lastSuccessAt'] if previous else None
        sources[name]=dict(status=state,checkedAt=checked,lastSuccessAt=checked if state=='ok' else last)
    issue = None
    if sample and sample['rows']:
        sample = dict(sample,checkedAt=checked)
    else:
        if all(value=='ok' for value in states.values()):
            issue = 'quiet' if sample is not None else 'unmatched'
        sample = previous['sample'] if previous else None
    doc = dict(city=city,checkedAt=checked,sources=sources,issue=issue,sample=sample)
    verify(city,doc)
    return doc


def refresh(target='due'):
    if target!='due' and target not in PRODUCTS:
        raise SystemExit('Choose a known forecast source.')
    failed = False
    for city,names in PRODUCTS.items():
        if target not in ('due',city):
            continue
        path = STORE / (city+'.json')
        previous = json.loads(path.read_bytes()) if path.exists() else None
        now = datetime.now(timezone.utc)
        if target=='due' and not due(city,previous,now,os.getenv('GITHUB_EVENT_NAME')):
            print(city,'not due')
            continue
        keys = {name:os.environ.get(name,'').strip() for name in names.values()}
        doc = collect(city,previous,now,keys,import_module(city).collect)
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
        temp.replace(path)
        statuses = {s:v['status'] for s,v in doc['sources'].items()}
        failed |= doc['issue']=='unmatched' or any(s!='ok' for s in statuses.values())
        print(city,statuses,doc['issue'] or ('matches '+str(doc['sample']['total']) if doc['sample'] and doc['sample']['checkedAt']==doc['checkedAt'] else 'no new sample'))
    if failed:
        if os.getenv('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'],'a') as output:
                print('failed=true',file=output)
        else:
            raise SystemExit(1)


if __name__=='__main__':
    refresh(sys.argv[1] if len(sys.argv)>1 else 'due')
