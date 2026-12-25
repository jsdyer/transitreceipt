"""Exercise source data, filtering, evidence downloads and mobile layout in CI."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode,urlsplit
import json,shutil,tempfile,threading
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
def menu(page,name):
    expand(page,'more-tools')
    page.click(f'[data-view={name}]')

def expand(page,*ids):
    for name in ids:
        if not page.locator('#'+name).evaluate('n=>n.open'):
            page.click('#'+name+'>summary')

def check_via(page,base,shots):
    start=json.loads((ROOT/'web/via/status.json').read_text())['history'][0]['sha256']
    page.goto(base+'via/?year=2026&vs=2025&q=3&edition='+start)
    page.wait_for_selector('#app:not([hidden])')
    assert page.inner_text('#passengers')=='1,303.3'
    assert '3.7%' in page.inner_text('#reading')
    assert '8 percentage points' in page.inner_text('#reading')
    assert '#page=4' in page.locator('#refs a').first.get_attribute('href')
    for width in [1280,720,390,320]:
        page.set_viewport_size({'width':width,'height':900})
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
        if width in [1280,390]:
            page.screenshot(path=str(shots/f'rail-{width}.png'),full_page=True)
    page.select_option('#scope','ytd')
    assert page.inner_text('#ontime')=='31%'
    page.click('#back')
    assert page.input_value('#q')=='2'
    page.click('#next')
    page.click('[data-year="2021"]')
    assert page.inner_text('#ontime')=='75%'
    page.select_option('#year','2018')
    page.select_option('#q','4')
    page.select_option('#scope','quarter')
    page.reload()
    page.wait_for_selector('#app:not([hidden])')
    assert page.inner_text('#ontime')=='—'
    assert page.input_value('#year')=='2018'
    with page.expect_download() as d:
        page.click('#csv')
    assert '#page=4' in d.value.path().read_text()


def check_facilities(page,base):
    from datetime import datetime,timezone,timedelta
    api='https://coolcode-mobility-api.jeffdyer.workers.dev/facilities?station=*'
    calls=[]
    def facilities(route):
        calls.append(route.request.url)
        headers={'Access-Control-Allow-Origin':'*'}
        if len(calls)==2:
            return route.fulfill(status=503,headers=headers,json={'error':{'code':'rejected'}})
        age=6 if len(calls)==3 else 0
        stamp=(datetime.now(timezone.utc)-timedelta(minutes=age)).isoformat().replace('+00:00','Z')
        route.fulfill(headers=headers,json={'name':'Hamburg Hbf','station':2514,'truncated':False,
            'fetchedAt':stamp,'results':[
                {'id':1,'type':'ESCALATOR','state':'ACTIVE','description':'Gleis 2'},
                {'id':2,'type':'ELEVATOR','state':'UNKNOWN'},
                {'id':3,'type':'ELEVATOR','state':'INACTIVE','description':'Gleis 3 <img>',
                 'reason':'UNDER_CONSTRUCTION','plannedReturn':'2021-10-01'}]})
    page.route(api,facilities)
    for width in [320,1280]:
        calls.clear()
        page.set_viewport_size({'width':width,'height':900})
        page.goto(base+'facilities/?station=2514')
        page.locator('#check:enabled').wait_for()
        assert page.locator('#station option').count()==12
        assert page.input_value('#station')=='2514' and not calls
        assert page.get_attribute('#plan','href')=='https://www.bahnhof.de/downloads/station-plans/2514.pdf'
        page.click('#check')
        page.locator('#report').wait_for()
        assert 'Berlin time' in page.inner_text('#clock')
        assert page.locator('#facilities li').count()==3
        assert 'Out of service' in page.locator('#facilities li').first.inner_text()
        assert 'Previous return estimate' in page.inner_text('#facilities')
        assert '<img>' in page.inner_text('#facilities') and not page.locator('#facilities img').count()
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.select_option('#kind','ELEVATOR')
        page.select_option('#state','UNKNOWN')
        assert '1 of 3' in page.inner_text('#shown')
        page.fill('#search','Gleis 3')
        assert 'No matches' in page.inner_text('#shown')
        page.click('#reset')
        assert '3 of 3' in page.inner_text('#shown')
        assert calls==['https://coolcode-mobility-api.jeffdyer.workers.dev/facilities?station=2514']
        page.click('#check')
        page.locator('#status.alert').wait_for()
        assert 'connection needs attention' in page.inner_text('#status')
        assert 'Earlier report' in page.inner_text('#status') and page.is_visible('#report')
        page.click('#check')
        page.locator('#check:enabled').wait_for()
        assert 'Over five minutes old' in page.inner_text('#status')
        page.select_option('#station','1071')
        assert not page.is_visible('#report') and not page.inner_text('#status')
        assert page.url.endswith('?station=1071') and len(calls)==3
    page.unroute(api,facilities)

def check_boards(page,base):
    from datetime import datetime,timezone
    now=datetime.now(timezone.utc).replace(microsecond=0)
    at=now.strftime('%Y-%m-%dT%H:%M:%SZ')
    epoch=int(now.timestamp())
    sample=dict(issuedAt=at,checkedAt=at,rows=[
        dict(line='M4',destination='Porte',scheduled=None,expected=epoch+30,realtime=True),
        dict(line='B',destination='Central',scheduled=epoch+960,expected=epoch+1020,realtime=True),
        dict(line='A',destination='Airport',scheduled=epoch+1900,expected=None,realtime=False)])
    entry=dict(checkedAt=at,lastSuccessAt=at,status='ok',sample=sample)
    pattern='**/data/world/boards.json'
    page.route(pattern,lambda route:route.fulfill(json=dict(paris=entry,sweden=dict(entry,status='quota'))))
    try:
        for width in [320,1280]:
            page.set_viewport_size({'width':width,'height':900})
            page.goto(base+'boards/?city=paris')
            page.locator('#board').wait_for()
            assert page.inner_text('#coverage')=='2 of 3'
            assert 'Estimate only' in page.inner_text('#rows')
            page.select_option('#kind','paired')
            assert page.locator('#rows li').count()==1 and 'later' in page.inner_text('#rows')
            page.click('#clear')
            page.click('#timeline button[data-slot="0"]')
            assert page.locator('#rows li').count()==1
            page.click('[data-city=sweden]')
            assert 'last successful' in page.inner_text('#status')
            page.fill('#query','airport')
            assert page.locator('#rows li').count()==1 and 'Schedule only' in page.inner_text('#rows')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.go_back()
            assert page.inner_text('#station')=='Châtelet'
    finally:
        page.unroute(pattern)

def check_swiss(page,base):
    from datetime import datetime,timezone,timedelta
    calls=[]
    endpoint='https://coolcode-mobility-api.jeffdyer.workers.dev/swiss'
    def serve(route):
        calls.append(route.request.url)
        headers={'Access-Control-Allow-Origin':'*'}
        if len(calls)==2:
            return route.fulfill(status=502,headers=headers,json=dict(error=dict(code='rejected')))
        now=datetime.now(timezone.utc)
        if len(calls)==3:
            now-=timedelta(seconds=35)
        at=now.isoformat(timespec='milliseconds').replace('+00:00','Z')
        return route.fulfill(headers=headers,json=dict(fetchedAt=at,truncated=False,results=[
            dict(issuedAt=at,updates=20,withStops=17,cancelled=1,edition='20261215')]))
    page.route(endpoint,serve)
    try:
        for width in [320,1280]:
            calls.clear()
            page.set_viewport_size({'width':width,'height':900})
            page.goto(base+'swiss/')
            page.locator('#check:enabled').wait_for()
            assert not calls
            page.click('#check')
            page.locator('#report').wait_for()
            assert page.inner_text('#updates')=='20' and '85%' in page.inner_text('#stops-share')
            page.select_option('#zone','UTC')
            assert calls==[endpoint]
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            for label in ['rejected','expired']:
                page.click('#check')
                page.locator('#status.warn').filter(has_text=label).wait_for()
                assert not page.is_visible('#report')
    finally:
        page.unroute(endpoint)


def check_signals(page,base):
    import re
    at='2026-12-19T12:00:00Z'
    good=dict(status='ok',checkedAt=at,lastSuccessAt=at,
              sample=dict(checkedAt=at,issuedAt=at,total=10,located=9,timed=8,recent=6))
    data=dict(auckland=good,saopaulo=good,montevideo=dict(good,sample=dict(good['sample'],issuedAt=None)),
              prague=dict(good,status='rejected',checkedAt='2026-12-19T13:00:00Z'),
              washington=dict(status='quota',checkedAt=at,lastSuccessAt=None,sample=None),
              sydney=dict(good,sample=dict(good['sample'],total=0,located=0,timed=0,recent=0)))
    page.goto(base)
    expand(page,'more-tools')
    page.click('a[href="./signals/"]')
    page.wait_for_selector('#cities [data-city=prague]')
    assert page.locator('#cities a').count()==6
    pattern='**/signals/?city=auckland'
    def sample(route):
        html=(ROOT/'dist/signals/index.html').read_text()
        html=re.sub(r'(<script id="signals-data" type="application/json">).*?(</script>)',
                    lambda m:m[1]+json.dumps(data)+m[2],html,flags=re.S)
        route.fulfill(status=200,content_type='text/html',body=html)
    page.route(pattern,sample)
    try:
        for width in [320,1280]:
            page.set_viewport_size({'width':width,'height':900})
            page.goto(base+'signals/?city=auckland')
            page.wait_for_selector('#cities [data-city=auckland]')
            assert '60%' in page.inner_text('#summary')
            page.select_option('#base','timed')
            assert '75%' in page.inner_text('#summary')
            page.click('#cities a[data-city=montevideo]')
            assert page.url.endswith('city=montevideo') and 'Montevideo' in page.inner_text('#city-name')
            assert 'No issue time' in page.inner_text('#issued') and '09:00:00' in page.inner_text('#collected')
            assert '08:55:00' in page.inner_text('#window') and '09:01:00' in page.inner_text('#window')
            assert '75%' in page.inner_text('#summary')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.click('#cities a[data-city=saopaulo]')
            assert 'São Paulo' in page.inner_text('#city-name')
            assert 'Feed issued' in page.inner_text('#issued')
            page.locator('#cities a[data-city=prague]').press('Enter')
            assert 'rejected' in page.inner_text('#status') and page.inner_text('#recent')=='6'
            assert page.url.endswith('city=prague')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.click('#cities a[data-city=washington]')
            assert not page.is_visible('#stages') and 'limit' in page.inner_text('#status')
            page.click('#cities a[data-city=sydney]')
            assert 'no position reports' in page.inner_text('#summary')
            page.go_back()
            assert 'limit' in page.inner_text('#status')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    finally:
        page.unroute(pattern,sample)


def check_sweden(page,base):
    from datetime import datetime
    at='2026-12-19T12:00:00Z'
    t=int(datetime.fromisoformat(at).timestamp())
    source=dict(status='ok',checkedAt=at,lastSuccessAt=at)
    rows=[dict(route='3',stop='Årsta',towards='Uppsala',scheduled=t+120,forecast=t+480,delay=360),
          dict(route='101',stop='Södra',towards='<img>',scheduled=t+100,forecast=t+30,delay=-70)]
    data=dict(checkedAt=at,sources=dict(static=source,realtime=source),issue=None,
              sample=dict(operator='ul',issuedAt=at,checkedAt=at,matched=2,updates=5,cancelled=1,rows=rows))
    pattern='**/data/world/sweden.json'
    page.route(pattern,lambda route:route.fulfill(json=data))
    try:
        for width in (320,1280):
            page.set_viewport_size({'width':width,'height':900})
            page.goto(base+'sweden/')
            page.locator('#trips li').first.wait_for()
            assert page.locator('#trips li').count()==2 and not page.locator('#trips img').count()
            assert '13:00:00' in page.inner_text('#window')
            assert '1m 10s earlier' in page.locator('#trips li').first.inner_text()
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.select_option('#sort','change')
            assert '6m later' in page.locator('#trips li').first.inner_text()
            page.click('#histogram [data-bin="0"]')
            assert 'No matches' in page.inner_text('#shown')
            page.click('#histogram [data-bin="1"]')
            assert page.locator('#trips li').count()==1
            page.fill('#search','arsta')
            assert 'Årsta' in page.inner_text('#trips')
            page.select_option('#route','101')
            assert 'No matches' in page.inner_text('#shown')
            page.click('#reset')
            assert page.locator('#trips li').count()==2
        later='2026-12-20T12:00:00Z'
        data['checkedAt']=later
        data['sources']['static']=dict(source,checkedAt=later,lastSuccessAt=later)
        data['sources']['realtime']=dict(source,checkedAt=later,status='rejected')
        page.reload()
        page.locator('#status.alert').wait_for()
        assert 'API access rejected' in page.inner_text('#status') and page.is_visible('#report')
        data['sample']=None
        page.reload()
        page.locator('#status.alert').wait_for()
        assert 'No verified sample' in page.inner_text('#status') and not page.is_visible('#report')
    finally:
        page.unroute(pattern)


def check_forecasts(page,base):
    from datetime import datetime,timezone,timedelta
    from zoneinfo import ZoneInfo
    import csv
    now=datetime.now(timezone.utc).replace(microsecond=0)
    def stamp(when):
        return when.strftime('%Y-%m-%dT%H:%M:%SZ')
    def fixture(city,minutes):
        capture=now-timedelta(minutes=minutes)
        at=stamp(capture)
        t=int(capture.timestamp())
        rows=[dict(route='20',stop='Café, SW 5th',towards='East <img>',scheduled=t+180,forecast=t+60),
              dict(route='3',stop='Alder',towards='Downtown',scheduled=t+240,forecast=t+240),
              dict(route='20',stop='Pioneer',towards='West',scheduled=t+270,forecast=t+720)]
        source=dict(status='ok',checkedAt=at,lastSuccessAt=at)
        return dict(city=city,checkedAt=at,sources={city:source},issue=None,
                    sample=dict(issuedAt=at,checkedAt=at,total=len(rows),rows=rows))
    data=fixture('portland',10)
    helsinki=fixture('helsinki',10)
    pattern='**/data/world/portland.json'
    finland='**/data/world/helsinki.json'
    page.route(pattern,lambda route:route.fulfill(json=data))
    page.route(finland,lambda route:route.fulfill(json=helsinki))
    rows=page.locator('#rows li')
    try:
        for width in (320,1280):
            page.set_viewport_size({'width':width,'height':900})
            page.goto(base+'forecasts/?city=portland')
            rows.first.wait_for()
            assert rows.count()==3 and not page.locator('#rows img').count()
            assert 'East <img>' in rows.first.inner_text() and rows.first.locator('.diff.early').count()==1
            assert page.locator('#bins b').all_text_contents()==['1','1','1']
            assert not page.is_visible('#notice.alert')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.select_option('#sort','gap')
            assert 'Pioneer' in rows.first.inner_text() and rows.first.locator('.diff.late').count()==1
            page.click('[data-side=same]')
            assert rows.count()==1 and 'Alder' in rows.first.inner_text()
            assert page.get_attribute('[data-side=same]','aria-pressed')=='true'
            page.click('[data-side=same]')
            assert rows.count()==3
            page.select_option('#route','20')
            assert page.locator('#bins b').all_text_contents()==['1','0','1']
            page.fill('#query','cafe')
            assert rows.count()==1 and 'Café' in rows.first.inner_text()
            with page.expect_download() as info:
                page.click('#csv')
            assert info.value.suggested_filename.endswith('.csv')
            with info.value.path().open(encoding='utf-8-sig',newline='') as file:
                records=list(csv.reader(file))
            assert len(records)==2
            saved=dict(zip(*records))
            assert saved['stop']=='Café, SW 5th' and saved['difference_seconds']=='-120'
            assert saved['sample_checked_utc']==data['checkedAt'] and 'TriMet' in saved['source']
            page.fill('#query','downtown')
            assert rows.count()==0 and page.is_disabled('#csv')
            page.click('#clear')
            assert rows.count()==3 and not page.input_value('#route') and not page.input_value('#query')
            page.click('[data-city=helsinki]')
            page.locator('[data-city=helsinki][aria-current]').wait_for()
            rows.first.wait_for()
            forecast=helsinki['sample']['rows'][0]['forecast']
            expected=datetime.fromtimestamp(forecast,ZoneInfo('Europe/Helsinki')).strftime('%H:%M:%S')
            assert expected in rows.first.locator('.time b').all_text_contents()
        data=fixture('portland',300)
        page.goto(base+'forecasts/?city=portland')
        page.locator('#notice.alert').wait_for()
        assert 'overdue' in page.inner_text('#notice') and rows.count()==3
        data['checkedAt']=stamp(now)
        data['sources']['portland'].update(checkedAt=stamp(now),status='rejected')
        page.reload()
        page.locator('#notice.alert').wait_for()
        assert 'rejected' in page.inner_text('#notice') and 'previous sample' in page.inner_text('#notice')
        assert rows.count()==3
        data['sample']=None
        page.reload()
        page.locator('#notice.alert').wait_for()
        assert 'reject' in page.inner_text('#notice').lower() and not page.is_visible('#board')
        data['sources']['portland'].update(status='ok',lastSuccessAt=stamp(now))
        data['issue']='quiet'
        page.reload()
        page.locator('#checks li').wait_for(state='attached')
        assert not page.is_visible('#board') and 'no eligible forecasts' in page.inner_text('#notice')
        assert 'Check passed' in page.locator('#checks li').text_content()
    finally:
        page.unroute(pattern)
        page.unroute(finland)


def check_networks(page,base):
    # Keep both a stale and a fresh fixture so this still runs during an outage.
    sample={'status':'ok','checkedAt':'2026-12-19T00:00:01Z','lastSuccessAt':'2026-12-19T00:00:01Z'}
    pairs=dict(sample,data=dict(positions={'reports':9,'issued':1797638382},updates={'reports':5,'issued':1797638387},
                                shared=2,gpsTrips=4,updateTrips=3))
    week=dict(sample,data=dict(monday='2026-11-09',days=[3,4,6,7,8,3,4],templates=10,
                               previous=dict(monday='2026-10-12',days=[4,3,2,1,6,0,0],templates=8)))
    sources=dict(go=pairs,ottawa=dict(pairs,status='rejected'),bay=week,gotland=dict(week,status='quota',data=None,lastSuccessAt=None))
    pattern='**/data/world/networks.json'
    page.route(pattern,lambda route:route.fulfill(json={'sources':sources}))
    try:
        for width in (320,1280):
            page.set_viewport_size({'width':width,'height':900})
            page.goto(base+'networks/')
            page.wait_for_selector('#reports')
            assert '50%' in page.inner_text('#overlap')
            page.select_option('#base','updates')
            assert '66.7%' in page.inner_text('#overlap')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.reload()
            page.wait_for_selector('#reports')
            assert page.input_value('#base')=='updates'
            page.click('#ottawa')
            page.wait_for_selector('#reports')
            assert 'API access rejected' in page.inner_text('#status')
            page.click('#bay')
            page.wait_for_selector('#week li')
            assert page.locator('#week li').count()==7
            assert '2 fewer' in page.inner_text('#difference')
            assert page.locator('#compare tr').count()==7
            assert '4 more' in page.inner_text('#change') and '%' not in page.inner_text('#change')
            page.select_option('#day','4')
            assert '2 more' in page.inner_text('#difference')
            assert '33.3%' in page.inner_text('#change')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.click('#gotland')
            page.wait_for_selector('#status.warn')
            assert 'API limit reached' in page.inner_text('#status')
            assert not page.is_visible('#schedule')
    finally:
        page.unroute(pattern)

def check_gaps(page,base):
    for width in (320,1280):
        page.set_viewport_size({'width':width,'height':900})
        page.goto(base+'gaps/')
        page.wait_for_selector('#timeline strong')
        assert page.locator('#timeline strong').all_text_contents()==['10 min','6 min 56 sec']
        assert '3 min 4 sec shorter' in page.inner_text('#difference')
        assert page.locator('#receipts a').count()==4
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        expand(page,'manifest')
        page.check('#unmatched')
        assert page.locator('#trips tr').count()==70
        page.locator('#trips button').first.click()
        assert 'No comparison' in page.inner_text('#timeline')
        page.select_option('#date','20261212')
        assert '57 were unmatched' in page.inner_text('#coverage')
        page.reload()
        page.wait_for_selector('#bus option',state='attached')
        assert page.input_value('#date')=='20261212'
        page.click('#example')
        assert page.input_value('#bus')=='4702825'
        page.click('#west')
        page.wait_for_selector('#codes li')
        assert '112,771' in page.inner_text('#count')
        page.select_option('#line',label='29 DUFFERIN')
        page.select_option('#month','2025-01')
        assert page.inner_text('#count')=='70 reports' and '37 with' in page.inner_text('#longer')
        page.reload()
        page.wait_for_selector('#codes li')
        assert page.inner_text('#count')=='70 reports'
        page.click('#reset')
        assert '112,771' in page.inner_text('#count')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')

def initial_requests(page):
    return {urlsplit(url).path.rsplit('/', 1)[-1] for url in page.evaluate(
        "performance.getEntriesByType('resource').map(r=>r.name)")}

def check_rider(page,base):
    page.goto(base+'?view=connection')
    page.wait_for_selector('#connection')
    assert not initial_requests(page).intersection({'performance.json','edmonton-months.json'})
    menu(page,'receipts')
    page.wait_for_selector('#headline strong')
    menu(page,'compare')
    page.wait_for_selector('#cp-cards article')
    assert page.evaluate("performance.getEntriesByType('resource').filter(e=>e.name.endsWith('/performance.json')).length")==1
    for width in (320,1280):
        page.set_viewport_size({'width':width,'height':850})
        page.goto(base)
        page.wait_for_selector('#headline')
        assert page.locator('#headline').bounding_box()['y']<680
        requests = initial_requests(page)
        assert 'performance.json' in requests
        assert not requests.intersection({'index.json','archive.json','index.json.gz','archive.json.gz',
                                          'browse.json','archive.mjs','board.mjs','edmonton-months.json'}), requests
        assert page.text_content('#bus-destination') == 'WINNIPEG'
        assert page.locator('#headline strong').count() == 1
        assert page.locator('.city-choice a:visible').count() == 5
        assert not page.is_visible('#archive-tools') and not page.is_visible('#world-tabs')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.select_option('#period','2026-10')
        assert '72.6%' in page.inner_text('#headline')
        assert '3,728,887' in page.inner_text('#coverage-note')
        assert '5 minutes late' in page.inner_text('#window-rule')
        assert '23.9%' in page.inner_text('#di-times')
        page.click('#di-times [data-metric=early]')
        page.select_option('#di-days','1')
        assert page.locator('#di-times [data-slot]').count()==5
        assert 'early' in page.inner_text('#di-times .di-detail')
        page.select_option('#di-sort','late')
        page.locator('#di-routes [data-route]').first.click()
        assert page.input_value('#line')
        page.select_option('#line','22')
        assert 'Route 22' in page.inner_text('#result-label')
        assert 'route=22' in page.url
        page.reload()
        page.wait_for_selector('#headline')
        assert page.input_value('#line')=='22'
        assert page.is_visible('#breakdown') and '76.5%' in page.inner_text('#headline')
        page.select_option('#versus','BLUE')
        page.select_option('#commute-days','0')
        page.select_option('#commute-time','1')
        assert 'against=BLUE' in page.url and 'days=0' in page.url and 'slot=1' in page.url
        with page.expect_download() as saved:
            page.click('#save-result')
        csv=saved.value.path().read_text()
        assert '"Route BLUE","Mon-Fri","06:00–09:59"' in csv and '"Route 22"' in csv
        page.reload()
        page.wait_for_selector('#side-results .pair-row')
        assert page.input_value('#versus')=='BLUE' and page.input_value('#commute-days')=='0'
        assert page.input_value('#commute-time')=='1'
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        expand(page,'more-tools')
        page.fill('#tool-filter','GPS')
        assert page.locator('#world-tabs a:visible').count()==1
        page.fill('#tool-filter','Montevideo')
        assert page.locator('#world-tabs a:visible').get_attribute('href')=='./signals/'
        page.press('#tool-filter','Escape')
        page.wait_for_selector('#tool-filter',state='hidden')
        menu(page,'compare')
        page.wait_for_selector('#cp-cards article')
        menu(page,'receipts')
        assert 'route=22' in page.url and page.input_value('#line')=='22'
        page.click('[data-place=edmonton]')
        page.wait_for_selector('#headline')
        requests = initial_requests(page)
        assert 'edmonton-months.json' in requests and 'performance.json' not in requests, requests
        page.select_option('#period','2026-10')
        assert '84.4%' in page.inner_text('#headline')
        assert not page.is_visible('#commute-days')
        page.select_option('#versus','2026-08')
        assert 'against=2026-08' in page.url and '84.4%' in page.inner_text('#side-results')
        assert page.text_content('#bus-destination') == 'EDMONTON'
        assert not page.is_visible('#window-rule')
        assert not page.is_visible('#line') and not page.is_visible('#breakdown')
        page.locator('#di-history [data-month="2026-09"]').first.click()
        assert page.input_value('#period')=='2026-09'
        assert page.locator('#di-years [data-month]').count()>1
        page.click('[data-place=laval]')
        page.wait_for_selector('#board-place')
        assert 'Laval' in page.inner_text('#question')
        assert page.text_content('#bus-destination') == 'LAVAL'
        assert 'Laval local time' in page.inner_text('#board-note')
        assert 'STL' in page.inner_text('#board-credit')
        assert page.is_visible('#sample-brief .gps-window')
        assert not page.is_visible('#archive-tools') and not page.is_visible('#open-alerts')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.get_by_role('button',name='#40151',exact=True).click()
        assert page.input_value('#bus-search')=='#40151'
        assert page.is_visible('#copy-service')
        page.fill('#bus-search','40151')
        page.locator('#bus-matches button').filter(has_text='151').first.click()
        page.wait_for_url('**/*agency=laval*line=151*stop=laval%3ACP40151*')
        assert 'Côte-Vertu' in page.inner_text('#board-place')
        before=page.inner_text('#sample-brief')
        page.select_option('#bus-day',index=0)
        assert before==page.inner_text('#sample-brief')
        assert 'laval' in page.get_attribute('#service-link','href')
        assert 'GTF_STL.zip' in page.get_attribute('#board-source a','href')
        page.locator('#sample-brief details:not(.gps-window) summary').click()
        assert page.locator('#sample-brief a[href$=".pb"]').count()==3
        page.fill('#bus-search','Montmorency')
        assert 'Montmorency' in page.inner_text('#bus-matches')
        page.press('#bus-search','Escape')
        page.select_option('#bus-route','70')
        page.wait_for_selector('#board-place:has-text("Route 70")')
        assert page.get_attribute('#agency-link','href')=='https://stlaval.ca/horaire/bus'
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        for agency in ('halifax','translink'):
            page.click(f'[data-place={agency}]')
            page.wait_for_selector('#agency-records h2')
            assert not page.is_visible('#local-answer')
            assert page.text_content('#bus-destination') == ('HALIFAX' if agency=='halifax' else 'VANCOUVER')
            assert page.is_visible('#board')
            if agency=='halifax':
                assert not page.locator('#agency-records a[href*="handydart-trips"]').count()
                assert '67%' in page.inner_text('#ar-title')
                assert page.input_value('#bus-route')=='1'
                assert '6107' in page.inner_text('#board-place')
                assert 'halifaxnext/?stop=6107&route=1&date='+page.input_value('#bus-day') in page.get_attribute('#route-companion','href')
                assert 'boarding stops' in page.inner_text('#network-size')
                counts=json.loads((ROOT/'dist/data/world/halifax/index.json').read_bytes())['coverage']
                trips='trip' if counts['eligible']==1 else 'trips'
                expected=f"Halifax GPS · {counts['eligible']:,} eligible {trips} · {counts['matched']:,} matched"
                assert expected==page.inner_text('#sample-brief .gps-window summary')
                page.click('#sample-brief .gps-window summary')
                assert '30 metres' in page.inner_text('#sample-brief .gps-window')
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.fill('#bus-search','Mumford')
                page.wait_for_selector('#bus-matches span:has-text("Mumford")')
                page.locator('#bus-matches button').first.click()
                page.wait_for_selector('#board-place:has-text("Mumford")')
                assert 'halifaxnext/' in page.get_attribute('#route-companion','href')
                page.select_option('#bus-route','2')
                page.wait_for_selector('#route-companion[href*="route=2&"]')
                page.wait_for_selector('#ar-title:has-text("76%")')
                # Historical estimate comparisons are available at the seven
                # archive stops. The wider timetable can open on any stop.
                page.fill('#bus-search','6107')
                page.locator('#bus-matches').get_by_text('2',exact=True).first.click()
            else:
                annual=page.inner_text('#ar-title')
                assert 'In 2025, 81.9% of scheduled departures were on time' in annual
                assert 'whole route' in page.inner_text('#agency-records')
                assert page.get_attribute('#agency-records .ar-byline a','href').endswith('tspr2025_bus_yearline.csv')
                assert page.inner_text('#schedule-title')=='Scheduled departures'
                assert page.get_attribute('#agency-link','href')=='https://www.translink.ca/schedules-and-maps/stop/50913/schedule'
                page.wait_for_selector('#sample-brief:has-text("#50913")')
                assert page.is_visible('#route-links a[href="#sample-brief"]')
                assert 'arrival estimates across the route' not in page.inner_text('#sample-brief')
                if (ROOT/'dist/data/world/positions/index.json').exists():
                    page.wait_for_selector('#gps-coverage summary')
                    assert page.is_visible('#sample-brief .gps-window')
                    assert 'GPS' in page.inner_text('#sample-brief')
                    expand(page,'gps-coverage')
                    assert 'scheduled stop visits' in page.inner_text('#gps-coverage')
                    assert page.locator('#gps-route option').count()>1
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    page.click('#gps-coverage>summary')
                    if page.is_visible('#gps-stop'):
                        page.select_option('#gps-stop',index=1)
                        page.wait_for_selector('.gps-row')
                        assert 'GPS near stop' in page.inner_text('.gps-row')
                        selected=page.inner_text('#sample-brief .overline')
                        assert page.inner_text('#agency-link').split('#')[1].split(' ')[0] in selected
                        page.reload()
                        page.wait_for_selector('#sample-brief .gps-row')
                        assert page.inner_text('#sample-brief .overline')==selected
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                        page.goto(base+'?agency=translink&line=99&stop=50913')
                        page.wait_for_selector('#gps-coverage summary')
                network=json.loads((ROOT/'web/data/world/network-samples.json').read_text())
                checked=sorted((d,rows['99']) for d,rows in network['days'].items() if '99' in rows)
                if checked:
                    page.wait_for_selector('#move-day')
                    assert page.is_visible('#route-links a[href="#moves"]')
                    recent,counts=checked[-1]
                    assert page.input_value('#move-day')==recent
                    assert page.inner_text('#moves .change-strip li:last-child b')==f'{counts[3]:,}'
                    if len(checked)>1:
                        page.select_option('#move-day',checked[0][0])
                        assert page.inner_text('#moves .change-strip li:last-child b')==f'{checked[0][1][3]:,}'
                        page.select_option('#move-day','all')
                        total=sum(sum(row[1:]) for _,row in checked)
                        assert f'{total:,} arrival estimates' in page.inner_text('#moves .sample-detail')
                page.fill('#bus-time','05:17')
                page.locator('#bus-time').press('Tab')
                original=page.input_value('#bus-way')
                other_index=1 if page.locator('#bus-way').evaluate('select=>select.selectedIndex')==0 else 0
                page.select_option('#bus-way',index=other_index)
                assert '/50913/' not in page.get_attribute('#agency-link','href')
                page.wait_for_selector('#ar-title')
                assert page.inner_text('#ar-title')==annual
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.select_option('#bus-way',original)
                page.wait_for_selector('#ar-title')
                assert page.input_value('#bus-route')=='99'
                assert page.locator('#bus-route option').count()>200
                assert page.inner_text('[data-place=translink]') == 'Vancouver'
                assert 'TransLink' in page.inner_text('#agency-records')
                page.wait_for_selector('#board-place:has-text("Commercial-Broadway")')
                assert 'Route and arrival data' in page.inner_text('#board-credit')
                page.fill('#bus-search','Metrotown')
                page.wait_for_selector('#bus-matches span:has-text("Metrotown")')
                page.fill('#bus-search','55210')
                page.click('#bus-matches button[aria-label^="Route N19 "]')
                page.wait_for_selector('#board-place:has-text("Surrey Central")')
                assert 'N19' in page.inner_text('#board-place')
                assert '/55210/schedule' in page.get_attribute('#agency-link','href')
                assert 'Route 99' not in page.inner_text('#sample-brief')
                page.wait_for_selector('#ar-title:has-text("No on-time rate")')
                assert not page.is_visible('#crowding')
                page.click('#serving button:has-text("501")')
                page.wait_for_selector('#board-place:has-text("Route 501")')
                assert 'Surrey Central' in page.inner_text('#board-place')
                page.fill('#bus-search','R1')
                page.press('#bus-search','Enter')
                page.wait_for_selector('#board-place:has-text("Route R1")')
                page.wait_for_selector('#crowding-result')
                # The busiest direction appears first and can change with the timetable.
                # Match R1 by destination, then check the board and chart in both directions.
                def toward(destination):
                    option = page.locator('#bus-direction option').filter(has_text=destination).first
                    page.select_option('#bus-direction', option.get_attribute('value'))
                toward('Guildford')
                page.wait_for_selector('#board-place:has-text("Newton Exchange")')
                page.wait_for_function("document.getElementById('crowding-direction')?.value === 'NORTH'")
                toward('Newton')
                page.wait_for_selector('#board-place:has-text("Guildford Exchange")')
                page.wait_for_function("document.getElementById('crowding-direction')?.value === 'SOUTH'")
                page.reload()
                page.wait_for_selector('#board-place:has-text("Guildford Exchange")')
                assert page.input_value('#bus-route')=='R1'
                page.wait_for_selector('#route-companion[href="https://coolcode.ca/translink/#R1"]')
                page.select_option('#bus-route','555')
                page.wait_for_selector('#ar-title:has-text("91.5%")')
                assert page.input_value('#bus-route')=='555'
                assert 'Bay 9' in page.inner_text('#board-place')
                assert '/61717/schedule' in page.get_attribute('#agency-link','href')
                page.wait_for_selector('#crowding-result:has-text("70.8")')
                page.select_option('#crowding-direction','EAST')
                assert '81.3' in page.inner_text('#crowding-result')
                assert page.locator('#crowding-bars li').count()>1
                expand(page,'agency-records details')
                report = page.locator('#agency-records').get_by_role('link', name='TransLink’s HandyDART trip records', exact=False)
                assert report.is_visible() and report.get_attribute('rel') == 'noreferrer'
                assert report.get_attribute('href') == ('https://www.translink.ca/-/media/translink/documents/'
                    'about-translink/freedom-of-information/handydart-trips-taxis-and-undelivered-trips.pdf')
                page.select_option('#ar-compare','501')
                assert 'Route 501' in page.inner_text('#ar-comparison')
                page.select_option('#bus-route','501')
                page.wait_for_selector('#board-place:has-text("Route 501")')
                assert page.locator('#bus-way option').count()>1
                page.select_option('#bus-way',index=1)
                page.select_option('#bus-route','555')
                page.wait_for_selector('#board-place:has-text("Bay 9")')
            if agency=='translink':
                page.wait_for_selector('#past-estimates')
                expand(page,'past-estimates')
            page.wait_for_selector('#moves .move-example a')
            page.locator('#moves .move-buttons button').last.click()
            assert 'receipt=' in page.locator('#moves .move-example a').get_attribute('href')
            page.fill('#bus-time','06:00')
            page.locator('#bus-time').press('Tab')
            page.wait_for_selector('#next-buses button')
            page.locator('#next-buses button').nth(1).click()
            assert 'after=' in page.locator('#service-link').get_attribute('href')
            expand(page,'all-times')
            assert page.locator('#day-times button').count()>0
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.locator('#day-times button').first.click()
            if agency=='translink':
                page.click('#test-walk')
                assert 'Route 555' in page.inner_text('#cx-source')
                menu(page,'receipts')
            assert not page.is_visible('#headline') and not page.is_visible('#browse')
            assert page.locator('#agency-link').get_attribute('href').startswith('https://')
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.click('#open-alerts')
        page.locator('#alert-list a').first.wait_for()
        assert not page.is_visible('#local-answer') and page.input_value('#bus-route')=='555'
        query='?agency=translink&entity=translink%3A11799&day=2026-12-10&receipt=2f7263b1b042324ea713&target=15496655%7C20261210%7C%7C11799%7C1#explorer'
        page.goto(base+query.split('&receipt=')[0]+'#explorer')
        page.wait_for_selector('#local-answer:has-text("One saved trip")')
        assert 'Bay 9' in page.inner_text('#local-answer')
        page.goto(base+query)
        page.wait_for_selector('#estimate-info')
        answer=page.inner_text('#local-answer')
        assert 'Actual arrival time unknown' in answer and 'Route 555' in answer
        assert '6:59 am' in answer and '21' not in answer
        assert '7 updates' in page.inner_text('#record-history')
        page.wait_for_selector('#ar-title:has-text("91.5%")')
        assert page.input_value('#bus-route')=='555'
        assert not page.is_visible('#estimate-copy') and not page.is_visible('#trip')
        expand(page,'estimate-info')
        text=page.inner_text('#estimate-copy')
        assert all(part in text for part in ('6:58:14 am','6:59:21 am','6:59:00 am','21 seconds later','TransLink'))
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        expand(page,'archive-tools','timing-detail')
        assert not page.is_visible('#cx-open') and not page.is_visible('#jump')
        assert not page.is_visible('#report-chart') and not page.locator('#timing .scale').count()
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.goto(base+query.replace('2f7263b1b042324ea713','unavailable'))
        page.wait_for_selector('#local-answer:has-text("unavailable")')
        assert not page.is_visible('#estimate-info')
        for key in ('receipt','target'):
            page.goto(base+'?agency=translink&'+key+'=incomplete#explorer')
            page.wait_for_selector('#local-answer:has-text("incomplete")')
            assert not page.is_visible('#estimate-info')

def check_finland(page):
    # Test both recorded and projected calls without any upstream network access.
    seen=[]
    def trains(route):
        seen.append(route.request.url)
        if route.request.url.endswith('/stations'):
            return route.fulfill(json=[dict(countryCode='FI',passengerTraffic=True,
                stationName=name,stationShortCode=code) for code,name in [('HKI','Helsinki'),('KÄP','Käpylä')]])
        assert route.request.headers['digitraffic-user'].startswith('CoolCode/')
        def stop(code,t,kind='actualTime'):
            return dict(stationShortCode=code,commercialStop=True,trainStopping=True,
                type='DEPARTURE' if code=='HKI' else 'ARRIVAL',
                scheduledTime='2026-06-01T10:'+t+':00Z',**{kind:'2026-06-01T10:'+t+':08Z'})
        return route.fulfill(json=[dict(trainNumber=n,trainCategory='Commuter',trainType='HL',
            timeTableRows=[stop('HKI','01'),stop('KÄP','12',kind)])
            for n,kind in enumerate(['actualTime','liveEstimateTime'],1)])
    api='https://rata.digitraffic.fi/**'
    page.route(api,trains)
    try:
        menu(page,'finland')
        page.wait_for_selector('#fi-board')
        page.select_option('#fi-event','DEPARTURE')
        page.wait_for_selector('#fi-card h3')
        assert '2 of 2' in page.inner_text('#fi-summary')
        page.fill('#fi-search','kapyla')
        assert page.input_value('#fi-station')=='KÄP'
        assert len(seen)==2
        page.click('#fi-load')
        page.wait_for_selector('#fi-date:has-text("Käpylä · Checked")')
        page.select_option('#fi-event','ARRIVAL')
        assert '1 of 1' in page.inner_text('#fi-summary')
        page.locator('#fi-list button').last.click()
        assert 'Estimate' in page.inner_text('#fi-card')
        assert 'K%C3%84P' in seen[-1]
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        menu(page,'routes')
        menu(page,'finland')
        assert page.input_value('#fi-station')=='KÄP'
        assert len(seen)==3
    finally:
        page.unroute(api,trains)

def check_charges(page,base):
    for width in (320,1200):
        page.set_viewport_size({'width':width,'height':900})
        page.goto(base)
        assert page.locator('.ticket-mark').evaluate('img => img.naturalWidth > 0')
        expand(page,'more-tools')
        page.click('a[href="./development-charges/"]')
        total=page.locator('#answer strong')
        assert total.inner_text()=='$191,800'
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        page.click('[data-pick=small]')
        assert total.inner_text()=='$0'
        page.click('[data-pick=larger]')
        assert total.inner_text()=='$177,400'
        if width==320: assert '$177,400' in page.inner_text('#jump')
        page.click('[data-pick=industry]')
        assert total.inner_text()=='$51,000'
        assert not page.is_visible('#size')
        page.fill('#area','1')
        page.goto(page.locator('#share').evaluate('a=>a.href'))
        assert total.inner_text()=='$0.34'
        page.fill('#area','-1')
        assert not page.is_visible('#share') and not total.count()

def check_prediction_errors(page,base):
    for width in (320,1240):
        page.set_viewport_size({'width':width,'height':850})
        page.goto(base+'?agency=halifax#archive')
        expand(page,'research')
        page.click('#error-example')
        page.wait_for_selector('#error-bars [aria-pressed=true]')
        assert '10 visits from 30' in page.inner_text('#error-sample')
        assert '266 without' in page.inner_text('#error-coverage')
        assert '−1.09 min' in page.inner_text('#error-range')
        assert 'Prediction 5' in page.inner_text('#error-wins')
        assert page.locator('#error-rows article').count()==3
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.locator('#error-rows button').first.click()
        assert page.input_value('#receipt')=='cb264db962f0b3b8ab44'
        assert page.input_value('#trip')=='4690430|20261204||6107|7'
        assert '4 min 42 sec earlier' in page.inner_text('#accuracy')
        page.click('[data-reference=timetable]')
        assert 'timetable' in page.inner_text('#error-count')
        assert page.locator('#error-rows article').count()==10
        page.select_option('#error-position','later')
        assert page.locator('#error-rows article').count()==7
        page.select_option('#error-slot','09:00')
        assert page.locator('#error-rows article').count()==1
        page.goto(page.locator('#error-share').evaluate('a=>a.href'))
        page.wait_for_selector('[data-reference=timetable][aria-pressed=true]')
        assert page.input_value('#error-slot')=='09:00'
        assert page.input_value('#error-position')=='later'
        page.select_option('#error-lead','900')
        assert 'No paired visits' in page.inner_text('#error-range')
        assert not page.is_visible('#error-bars')
        page.click('#error-reset')
        assert page.locator('#error-rows article').count()==10
        page.goto(base+'?agency=halifax&entity=halifax%3A8435&day=2026-12-05&lead=0#errors')
        page.locator('#error-bars button').last.press('Enter')
        page.wait_for_selector('#error-list[open]')
        assert 'at least 3 minutes later' in page.inner_text('#error-selected')
        assert page.locator('#error-rows article').count()==1
        assert '4691834' in page.inner_text('#error-rows')
        page.click('#error-rows button')
        assert '3 min 21 sec later' in page.inner_text('#accuracy')
        assert page.input_value('#receipt')=='a7df5c58cc679e289f7d'
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')

def main():
    slug=json.loads((ROOT/'tool.json').read_text())['id'];shots=ROOT/'browser-checks';shots.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        shutil.copytree(ROOT/'dist',Path(temp)/slug)
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=temp));threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as p:
                import os
                browser=p.chromium.launch(executable_path=os.environ.get("CHROME_BIN"));page=browser.new_page(viewport={'width':1280,'height':900});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                base=f'http://127.0.0.1:{server.server_port}/{slug}/'
                check_via(page,base,shots)
                check_facilities(page,base)
                check_boards(page,base)
                check_swiss(page,base)
                check_signals(page,base)
                check_networks(page,base)
                check_sweden(page,base)
                check_forecasts(page,base)
                check_gaps(page,base)
                check_rider(page,base)
                page.goto(base+'#day-title')
                page.wait_for_selector('#day-title')
                page.wait_for_selector('#result')
                expand(page,'raw-data','timing-detail','daily-report')
                page.locator('#rows tr').first.wait_for()
                assert page.locator('#chart button[aria-pressed=true]').count()==1
                assert page.locator('#minutes button[aria-pressed=true]').count()==1
                assert 'sighting' in page.inner_text('#answer').lower()
                assert not page.locator('#estimates').evaluate('el=>el.open')
                assert 'First saved sighting' in page.inner_text('#timing')
                assert page.locator('#timing li').count()==3
                assert page.locator('#accuracy a').count()==1
                assert page.locator('#visits button').count()>0
                page.select_option('#tolerance','0')
                assert 'Exact' in page.inner_text('#day-counts')
                page.select_option('#tolerance','3')
                assert '±3 min' in page.inner_text('#day-counts')
                page.locator('#visits button').first.click()
                assert 'First sighting' in page.inner_text('#answer')
                page.click('#cx-open')
                assert 'vehicle sighting' in page.inner_text('#cx-source')
                page.locator('#cx-examples button').first.click()
                assert '11 min extra waiting' in page.inner_text('#cx-result')
                page.click('#cx-cutoff')
                assert 'Made it exactly' in page.inner_text('#cx-result')
                page.fill('#cx-walk','9')
                assert 'longer than' in page.inner_text('#cx-result')
                menu(page,'receipts')
                assert page.locator('#stop-link').get_attribute('href').startswith('./stops/')
                page.select_option('#filter','pending');page.select_option('#filter','all')
                with page.expect_download() as info:page.click('#export')
                download=info.value;assert download.suggested_filename.endswith('.csv')
                entities=page.locator('#entity option').count()
                if entities>1:
                    page.select_option('#entity',index=1)
                    page.locator('#result').wait_for()
                    assert page.locator('#rows tr').count()>0
                page.click('[data-place=translink]')
                expand(page,'archive-tools')
                page.locator('#result').wait_for()
                assert 'Pacific time' in page.text_content('#scope')
                assert page.is_visible('#translink-notice')
                with page.expect_download() as info:page.click('#export')
                csv_text = info.value.path().read_text()
                assert 'source_notice' in csv_text.splitlines()[0]
                assert page.inner_text('#translink-notice span') in csv_text
                assert 'Carvolth' in page.inner_text('#plot-title')
                assert page.locator('#hour option').count()<=24
                if page.is_enabled('#older'):
                    old=page.input_value('#receipt')
                    page.click('#older')
                    page.locator('#result').wait_for()
                    assert page.input_value('#receipt')!=old
                saved=page.input_value('#receipt')
                page.click('#permalink')
                page.wait_for_selector('#estimate-info')
                assert page.input_value('#receipt')==saved
                page.set_viewport_size({'width':320,'height':720})
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                page.goto(base)
                page.wait_for_selector('#headline')
                page.set_viewport_size({'width':1280,'height':900})
                page.screenshot(path=str(shots/'desktop.png'),full_page=True)
                page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth');page.screenshot(path=str(shots/'mobile.png'),full_page=True)
                assert page.locator('#headline').bounding_box()['y'] < 844
                page.goto(base+'?agency=halifax#archive')
                expand(page,'research')
                example=page.locator('#open-example')
                page.locator('#receipt option').first.wait_for(state='attached')
                example.click()
                page.wait_for_function("document.activeElement.matches('#plot-title') && document.querySelector('#trip').value === document.querySelector('#open-example').dataset.target")
                assert page.locator('#receipt').input_value() == example.get_attribute('data-receipt')
                assert page.evaluate("document.querySelector('#trip').value") == example.get_attribute('data-target')
                # This archived terminal example has a GPS encounter on one trip
                # and no matching sighting on the other, despite two predictions.
                page.goto(f'http://127.0.0.1:{server.server_port}/{slug}/?agency=halifax&entity=halifax%3A7601&day=2026-12-06&receipt=dea86d8a5e2ec6c819c1&target=4696810%7C20261206%7C%7C7601%7C1#explorer')
                page.wait_for_selector('#local-answer:has-text("GPS put the bus near")')
                expand(page,'archive-tools','timing-detail','trip-alerts')
                page.wait_for_selector('#alerts:has-text("older receipt")')
                page.locator('#timing .seen .early').wait_for()
                assert 'older receipt' in page.inner_text('#alerts')
                assert '09:20:14' in page.inner_text('#plot-title')
                assert '6 min 12 sec before schedule' in page.inner_text('#timing .seen')
                assert '52 sec after schedule' in page.inner_text('#timing .estimate')
                assert '3316' in page.inner_text('#accuracy') and 'GPS' in page.inner_text('#accuracy')
                assert '7 min 4 sec earlier' in page.inner_text('#accuracy')
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                page.select_option('#trip',index=1)
                assert 'Actual arrival time unknown' in page.inner_text('#answer')
                assert not page.locator('#accuracy a, #timing .seen .scale').count()
                assert 'after schedule' not in page.inner_text('#timing .estimate')
                assert not page.locator('#timing .scale').count()
                check_charges(page,f'http://127.0.0.1:{server.server_port}/{slug}/')
                page.set_viewport_size({"width":320,"height":844})
                windows=json.loads((ROOT/'dist/data/alerts/index.json').read_text())
                for agency,entries in windows.items():
                    uid=entries[0]['id']
                    page.goto(f'http://127.0.0.1:{server.server_port}/{slug}/?agency={agency}&alert={uid}#service-history')
                    page.locator('#alert-list a').first.wait_for()
                    assert page.input_value('#alert-date')==uid
                    assert page.locator('#alert-list details').count()==entries[0]['count']
                    page.fill('#alert-search','deliberately absent notice 789271')
                    assert page.locator('#alert-list details').count()==0
                    page.fill('#alert-search','')
                    page.check('#alert-hits')
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
                    if page.locator('#alert-list details').count():
                        page.locator('#alert-list summary').first.click()
                        page.locator('#alert-list details a').first.click()
                        expand(page,'archive-tools','trip-alerts')
                        page.locator('#alerts details[open]').first.wait_for()
                    visits=json.loads((ROOT/'dist/data/alerts'/f'{uid}.json').read_text())['visits']
                    if visits:
                        params={key:visits[0][key] for key in ('entity','day','receipt','target')}
                        page.goto(f'http://127.0.0.1:{server.server_port}/{slug}/?'+urlencode(dict(agency=agency,**params))+'#explorer')
                        expand(page,'archive-tools','trip-alerts')
                        page.locator('#alerts a[href*="service-history"]').click()
                        page.locator('#alert-list a').first.wait_for()
                        assert page.input_value('#alert-date')==uid
                for width in (320, 1240):
                    page.set_viewport_size({'width':width,'height':850})
                    page.goto(f'http://127.0.0.1:{server.server_port}/{slug}/?view=routes&city=stm')
                    page.locator('#route-card h3').wait_for()
                    if page.locator('#route-kind option[value=occupancy]').count():
                        page.select_option('#route-kind','occupancy')
                        assert 'How busy were the buses?' in page.inner_text('#route-card')
                        page.select_option('#route-kind','standing')
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                        page.select_option('#route-kind','')
                    page.fill('#route-search','55')
                    menu(page,'networks')
                    page.wait_for_selector('#net-board')
                    page.fill('#net-search','Montreal')
                    assert page.locator('#net-list button').count()
                    menu(page,'england')
                    page.click('#uk-demo')
                    assert 'Ely' == page.input_value('#uk-b')
                    page.click('#uk-reset')
                    page.locator('#uk-card h3').wait_for()
                    menu(page,'routes')
                    assert page.input_value('#route-search')=='55'
                    page.locator('#cities button').last.click()
                    page.locator('#route-card h3').wait_for()
                    assert 'London' in page.inner_text('#route-card h3')
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    menu(page,'compare')
                    page.wait_for_selector('#cp-cards article')
                    assert page.locator('#cp-cards article').count()==2
                    assert 'Edmonton' in page.inner_text('#cp-cards')
                    assert 'Winnipeg' in page.inner_text('#cp-cards')
                    assert page.locator('#cp-times button').count()==5
                    if page.is_enabled('#cp-year'):
                        page.click('#cp-year')
                        assert int(page.input_value('#cp-base')[:4])+1==int(page.input_value('#cp-month')[:4])
                        assert page.input_value('#cp-base')[:4] in page.inner_text('#cp-prior')
                    page.select_option('#cp-route',index=1)
                    page.select_option('#cp-days','1')
                    page.select_option('#cp-highlight','early')
                    page.locator('#cp-times button').last.click()
                    assert '19:00' in page.inner_text('#cp-mix')
                    url=page.locator('#cp-share').get_attribute('href')
                    assert 'view=compare' in url and 'slot=4' in url
                    menu(page,'routes')
                    menu(page,'compare')
                    page.wait_for_selector('#cp-cards article')
                    assert page.input_value('#cp-highlight')=='early'
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    page.click('#cp-reset')
                    page.select_option('#cp-span','edmonton')
                    assert page.locator('#cp-trend .cp-line').count()>12
                    check_finland(page)
                check_prediction_errors(page,f'http://127.0.0.1:{server.server_port}/{slug}/')
                assert not errors,errors;browser.close()
        finally:server.shutdown()
if __name__=='__main__':main()
