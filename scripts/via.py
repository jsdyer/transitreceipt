"""Preserve VIA's quarterly operating observations, including Q4 inside annual reports."""
from __future__ import annotations

import argparse
from datetime import datetime,timezone
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urljoin,urlsplit

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT/'web/via'
CONFIG = json.loads((ROOT/'via.json').read_bytes())
QUARTERS = {'first':1,'second':2,'third':3,'rail-annual':4}
PAGE_DATE = ['','march 31','june 30','september 30','december 31']

def encoded(value):
    return (json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode()

def digest(b):
    return hashlib.sha256(b).hexdigest()

class Directory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links={}

    def handle_starttag(self,tag,attrs):
        path=dict(attrs).get('href') or ''
        if tag!='a' or not path.lower().endswith('.pdf'):
            return
        url=urljoin(CONFIG['index'],path)
        parts=urlsplit(url)
        if parts.scheme!='https' or parts.netloc!='corpo.viarail.ca' or not parts.path.startswith('/sites/default/files/publications/'):
            return
        folder=parts.path.split('/')[-2]
        match=re.fullmatch(r'(first|second|third|rail-annual)(?:-quarter(?:ly)?)?-report(?:-(20\d\d))?',folder)
        if not match:
            if re.search('quarter|annual',folder):
                raise ValueError('Review unfamiliar VIA directory '+folder)
            return
        year=match[2] or CONFIG['undated_folder_years'].get(folder)
        if not year:
            raise ValueError('Review report year for '+folder)
        if int(year) < CONFIG['first_report_year']:
            return
        key=f'{year}Q{QUARTERS[match[1]]}'
        if self.links.setdefault(key,url)!=url:
            raise ValueError('Multiple editions in directory for '+key)

def reports(html):
    parser=Directory()
    parser.feed(html)
    if not parser.links:
        raise ValueError('No reports found')
    return parser.links

def numbers(line):
    # Both the older financial tables and later summaries show signed changes.
    # Only the actual counts in columns one, two, five and six are used.
    line=re.sub(r'\s+%', '%',line.replace(',',''))
    tokens=line.split()
    if not all(re.fullmatch(r'[-–—]|\(?-?\d+(?:\.\d+)?%?\)?',v) for v in tokens):
        raise ValueError('Unrecognized table value '+line)
    return tokens

def measure(tokens,index,field):
    val=tokens[index]
    if not re.fullmatch(r'\d+(?:\.\d+)?', val):
        raise ValueError('Missing measure or changed column layout')
    n=float(val)
    if field=='ontime':
        if not 0<=n<=100:raise ValueError('Bad punctuality')
    elif not 0<n<100000:raise ValueError('Check passenger units')
    return int(n) if n.is_integer() else n

def extract(key,text):
    year,q=int(key[:4]),int(key[-1])
    pages=text.split('\f')
    result=[]
    def add(y,quarter,field,n,page,scope='quarter'):
        result.append(dict(year=y,q=quarter,field=field,value=n,page=page,scope=scope))
        if quarter==1 and scope=='quarter':
            add(y,quarter,field,n,page,'ytd')
    def onpage(pattern, check=lambda s: True):
        matches=[]
        for i,page in enumerate(pages):
            for hit in re.finditer(pattern+r'\s+([^\n]+)',page,re.I):
                if check(' '.join(page.lower().split())):
                    matches.append((i+1,numbers(hit[1])))
        if len(matches)!=1:
            raise ValueError(f'{key} expected one table for {pattern}, found {len(matches)}')
        return matches[0]

    otp=r'on.time performance\s*\(%\)'
    pax=r'passengers\s*\(in thousands\)'
    def period(page):
        return (f'{year} {year-1}' in page and PAGE_DATE[q] in page and 'quarter' in page)
    def pair(field,page,values,offset=0):
        if len(values)!=(4 if q==1 else 8):
            raise ValueError(f'{key} invalid column count {field} {values}')
        add(year-offset,q,field,measure(values,offset,field),page)
        if q!=1:
            add(year-offset,q,field,measure(values,offset+4,field),page,'ytd')
    if year>=2020:
        # Q4 never comes from subtracting annual percentages.
        for field,pattern in [('passengers',pax),('ontime',otp)]:
            page,values=onpage(pattern,period)
            pair(field,page,values)
            if key=='2020Q4' and field=='ontime':
                add(2019,4,field,measure(values,1,field),page)
    elif q<4:
        def legacy(page):
            return bool(re.search(f'q{q}[- ]{year}',page))
        fields=[('ontime',otp)]
        if year==2019:
            fields.append(('passengers',pax))
        for field,pattern in fields:
            page,values=onpage(pattern,legacy)
            if len(values)!=(2 if q==1 else 4):
                raise ValueError(f'{key} invalid legacy columns')
            for offset in ([0,1] if year==2016 else [0]):
                add(year-offset,q,field,measure(values,offset,field),page)
                if q!=1:
                    add(year-offset,q,field,measure(values,offset+2,field),page,'ytd')
    else:
        # Early annual reports show annual (not Q4) on-time performance.
        page,values=onpage(otp,lambda p:f'{year} {year-1}' in p)
        if len(values)!=5:raise ValueError('Review legacy annual table')
        for offset in ([0,1] if year==2016 else [0]):
            add(year-offset,4,'ontime',measure(values,offset,'ontime'),page,'ytd')
        if year==2018:
            page,values=onpage(pax,lambda p:'2018 2017 2016 2015' in p)
            for offset in [2,3]:
                add(year-offset,4,'passengers',measure(values,offset,'passengers'),page,'ytd')
    if year==2018 or key=='2019Q4':
        page,values=onpage(r'total passengers',lambda p:period(p) and 'in thousands' in p)
        pair('passengers',page,values)
        if year==2018:
            pair('passengers',page,values,1)
    return result

def merge(sources):
    combined={}
    for key,report in sorted(sources.items()):
        for obs in report['observations']:
            year,q=obs['year'],obs['q']
            row=combined.setdefault((year,q),{'year':year,'q':q,'quarter':{},'ytd':{}})
            values=row[obs['scope']]
            if obs['field'] in values:raise ValueError(f'Duplicate for {year} Q{q}')
            values[obs['field']]=dict(n=obs['value'],source=key,page=obs['page'])
    rows=list(dict(sorted(combined.items())).values())
    prev={}
    for row in rows:
        q,y=row['q'],row['year']
        if y>=2020 and any(set(row[scope])!={'passengers','ontime'} for scope in ['quarter','ytd']):
            raise ValueError('Incomplete recent quarter')
        current=row['quarter'].get('passengers',{}).get('n')
        ytd=row['ytd'].get('passengers',{}).get('n')
        if current and ytd and ((y,q-1) in prev or q==1):
            if abs(prev.get((y,q-1),0)+current-ytd)>1.6:
                raise ValueError(f'Quarter and cumulative passenger totals diverge in {y} Q{q}')
        if ytd:prev[y,q]=ytd
    return rows

def get(url):
    return subprocess.check_output(['curl','--fail','--silent','--show-error','--location','--proto','=https',
                                    '--retry','2','--max-time','110','--max-filesize','65000000',url])

def read(status,out):
    if not status:return {}
    raw=(out/'archive'/(status['history'][-1]['sha256']+'.json')).read_bytes()
    if digest(raw)!=status['history'][-1]['sha256']:raise ValueError('Archive mismatch')
    return json.loads(raw)['sources']

def capture(directory,now,fetch=get,out=DEST,all_reports=False):
    status_path=out/'status.json'
    old=json.loads(status_path.read_bytes()) if status_path.exists() else {}
    sources=read(old,out)
    links=reports(directory)
    latest=sorted(links)[-CONFIG['recheck_reports']:]
    if old and max(links)<old['latest']:raise ValueError('Directory is behind the saved edition')
    for key,url in sorted(links.items(),reverse=True):
        previous=sources.get(key,{})
        if not all_reports and key not in latest and previous.get('url')==url and now.month not in CONFIG['full_recheck_months']:
            continue
        pdf=fetch(url)
        if not pdf.startswith(b'%PDF-'):raise ValueError(f'{key} is not a PDF')
        sha=digest(pdf)
        if sha==previous.get('sha256'):continue
        text=subprocess.run(['pdftotext','-layout','-','-'],input=pdf,capture_output=True,check=True,timeout=90).stdout.decode('utf-8')
        sources[key]=dict(url=url,sha256=sha,observations=extract(key,text))
        print('Parsed',key,flush=True)
    rows=merge(sources)
    if not rows or max(sources)<max(links):raise ValueError('Empty or out-of-date extract')
    for year in range(CONFIG['first_report_year'],int(max(sources)[:4])+1):
        for q in range(1,5):
            k=f'{year}Q{q}'
            if k<=max(sources) and k not in sources:raise ValueError(f'Missing report {k}')
    payload=encoded(dict(sources=sources,rows=rows,listed=sorted(links)))
    sha=digest(payload)
    stamp=now.isoformat(timespec='seconds')
    history=old.get('history',[])
    if not history or history[-1]['sha256']!=sha:
        history.append(dict(captured=stamp,sha256=sha,count=len(rows),latest=max(sources)))
    status=dict(checked_at=stamp,count=len(rows),latest=max(sources),history=history,reports=len(sources),index=CONFIG['index'])
    (out/'archive').mkdir(parents=True,exist_ok=True)
    target=out/'archive'/(sha+'.json')
    if target.exists() and digest(target.read_bytes())!=sha:raise ValueError('Corrupt prior archive')
    if not target.exists():target.write_bytes(payload)
    status_path.with_suffix('.tmp').write_bytes(encoded(status))
    status_path.with_suffix('.tmp').replace(status_path)
    print('Preserved',len(history),'edition(s),',len(rows),'periods through',max(sources))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all',action='store_true',help='Recheck all historical PDF files')
    args=parser.parse_args()
    capture(get(CONFIG['index']).decode(),datetime.now(timezone.utc),all_reports=args.all)
