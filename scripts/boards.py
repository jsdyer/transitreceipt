"""Save bounded, dated departure evidence independently for each source."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from networks import require, stamp
from signals import collect, due, verify_rows
from sweden import public_text

KEYS = {'paris':'IDFM_PRIM_API_KEY', 'sweden':'TRAFIKLAB_REALTIME_API_KEY'}
FILE = Path(__file__).resolve().parents[1]/'web/data/world/boards.json'


def verify_board(sample, checked):
    require(set(sample) == {'checkedAt','issuedAt','rows'})
    require(stamp(sample['checkedAt']) == checked)
    issued = stamp(sample['issuedAt']).timestamp()
    require(-120 <= checked.timestamp()-issued <= 300)
    require(isinstance(sample['rows'],list) and len(sample['rows']) <= 80)
    previous = issued
    for row in sample['rows']:
        require(set(row) == {'line','destination','scheduled','expected','realtime'})
        require(public_text(row['line']) and public_text(row['destination']))
        require(row['realtime'] is (row['expected'] is not None))
        for name in ('scheduled','expected'):
            t = row[name]
            require(t is None or (type(t) is int and abs(t-issued)<=86400))
        moment = row['expected'] if row['realtime'] else row['scheduled']
        require(moment is not None and previous <= moment <= issued+3600)
        previous = moment


def verify(data):
    return verify_rows(data,KEYS,verify_board)


def read(path):
    if not path.exists():
        return {city:dict(status='pending',checkedAt=None,lastSuccessAt=None,sample=None)
                for city in KEYS}
    data=json.loads(path.read_bytes())
    verify(data)
    return data


def publish(stage):
    path=stage/'data/world/boards.json'
    data=read(path)
    if not path.exists():
        path.write_text(json.dumps(data)+'\n')
    return [dict(key=key,**{k:data[city][k] for k in ('status','checkedAt','lastSuccessAt')})
            for city,key in KEYS.items()]


def main():
    import paris, trafik
    prior=read(FILE)
    def check(city):
        now=datetime.now(timezone.utc)
        if not due(prior[city],now,os.getenv('GITHUB_EVENT_NAME'),os.getenv('RECHECK_BOARDS')=='true'):
            return prior[city]
        def fetch(_,key,now):
            return (paris if city=='paris' else trafik).fetch(key,now)
        return collect(city,os.getenv(KEYS[city]),now,prior[city],fetch,verify_board)
    with ThreadPoolExecutor(max_workers=2) as pool:
        data=dict(zip(KEYS,pool.map(check,KEYS)))
    verify(data)
    if data!=prior:
        FILE.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    for city,r in data.items():
        print(city,r['status'],r['checkedAt'])
    failed=any(r['status']!='ok' for r in data.values())
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a') as f:
            print('failed='+str(failed).lower(),file=f)
    elif failed:
        raise SystemExit(1)


if __name__=='__main__':
    main()
