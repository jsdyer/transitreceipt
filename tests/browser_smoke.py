"""Exercise source data, filtering, evidence downloads and mobile layout in CI."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode
import json,shutil,tempfile,threading
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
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
        page.click('[data-view=finland]')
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
        page.click('[data-view=routes]')
        page.click('[data-view=finland]')
        assert page.input_value('#fi-station')=='KÄP'
        assert len(seen)==3
    finally:
        page.unroute(api,trains)

def check_charges(page,base):
    for width in (320,1200):
        page.set_viewport_size({'width':width,'height':900})
        page.goto(base)
        assert page.locator('.ticket-mark').evaluate('img => img.naturalWidth > 0')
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
        page.goto(base)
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
                page.goto(f'http://127.0.0.1:{server.server_port}/{slug}/');page.locator('#receipt option').first.wait_for(state='attached');page.locator('#rows tr').first.wait_for()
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
                page.click('[data-view=receipts]')
                assert page.locator('#stop-link').get_attribute('href').startswith('./stops/')
                page.select_option('#filter','pending');page.select_option('#filter','all')
                with page.expect_download() as info:page.click('#export')
                download=info.value;assert download.suggested_filename.endswith('.csv')
                entities=page.locator('#entity option').count()
                if entities>1:
                    page.select_option('#entity',index=1)
                    page.locator('#result').wait_for()
                    assert page.locator('#rows tr').count()>0
                page.click('#agencies button[value=translink]')
                page.locator('#result').wait_for()
                assert 'Pacific time' in page.inner_text('#scope')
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
                page.locator('#result').wait_for()
                assert page.input_value('#receipt')==saved
                page.set_viewport_size({'width':320,'height':720})
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                page.set_viewport_size({'width':1280,'height':900})
                page.screenshot(path=str(shots/'desktop.png'),full_page=True)
                page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth');page.screenshot(path=str(shots/'mobile.png'),full_page=True)
                page.goto(f'http://127.0.0.1:{server.server_port}/{slug}/')
                example=page.locator('#open-example')
                assert example.bounding_box()['y'] < 844
                page.locator('#receipt option').first.wait_for(state='attached')
                example.click()
                page.wait_for_function("document.activeElement.matches('#plot-title') && document.querySelector('#trip').value === document.querySelector('#open-example').dataset.target")
                assert page.locator('#receipt').input_value() == example.get_attribute('data-receipt')
                assert page.evaluate("document.querySelector('#trip').value") == example.get_attribute('data-target')
                # This archived terminal example has a GPS encounter on one trip
                # and no matching sighting on the other, despite two predictions.
                page.goto(f'http://127.0.0.1:{server.server_port}/{slug}/?agency=halifax&entity=halifax%3A7601&day=2026-12-06&receipt=dea86d8a5e2ec6c819c1&target=4696810%7C20261206%7C%7C7601%7C1#explorer')
                page.locator('#timing .seen .early').wait_for()
                assert 'older receipt' in page.inner_text('#alerts')
                assert '09:20:14' in page.inner_text('#plot-title')
                assert '6 min 12 sec before schedule' in page.inner_text('#timing .seen')
                assert '52 sec after schedule' in page.inner_text('#timing .estimate')
                assert '3316' in page.inner_text('#accuracy') and 'GPS' in page.inner_text('#accuracy')
                assert '7 min 4 sec earlier' in page.inner_text('#accuracy')
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                page.select_option('#trip',index=1)
                assert 'No matching sighting' in page.inner_text('#answer')
                assert not page.locator('#accuracy a, #timing .seen .scale').count()
                assert 'after schedule' in page.inner_text('#timing .estimate')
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
                        page.locator('#alerts details[open]').first.wait_for()
                    visits=json.loads((ROOT/'dist/data/alerts'/f'{uid}.json').read_text())['visits']
                    if visits:
                        params={key:visits[0][key] for key in ('entity','day','receipt','target')}
                        page.goto(f'http://127.0.0.1:{server.server_port}/{slug}/?'+urlencode(dict(agency=agency,**params))+'#explorer')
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
                    page.locator('[data-view=networks]').click()
                    page.wait_for_selector('#net-board')
                    page.fill('#net-search','Montreal')
                    assert page.locator('#net-list button').count()
                    page.click('[data-view=england]')
                    page.click('#uk-demo')
                    assert 'Ely' == page.input_value('#uk-b')
                    page.click('#uk-reset')
                    page.locator('#uk-card h3').wait_for()
                    page.click('[data-view=routes]')
                    assert page.input_value('#route-search')=='55'
                    page.locator('#cities button').last.click()
                    page.locator('#route-card h3').wait_for()
                    assert 'London' in page.inner_text('#route-card h3')
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    page.click('[data-view=compare]')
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
                    page.click('[data-view=routes]')
                    page.click('[data-view=compare]')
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
