from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from forecasts import PRODUCTS, collect, due, health, verify
from publish_receipts import validate_world

AT = datetime(2026,12,19,12,30,tzinfo=timezone.utc)
TIME = '2026-12-19T12:30:00Z'
T = int(AT.timestamp())
ROW = dict(stop='Central',route='RT',towards='North',scheduled=T-10,forecast=T+12)
KEYS = {key:'synthetic-'+key for group in PRODUCTS.values() for key in group.values()}


def example(city='portland',row=None):
    return collect(city,None,AT,KEYS,lambda *_:({name:'ok' for name in PRODUCTS[city]},
                   dict(issuedAt=TIME,rows=[row or ROW],total=1)))


class ForecastTests(unittest.TestCase):
    def test_hourly_and_daily(self):
        for city in PRODUCTS:
            item=example(city)
            self.assertTrue(due(city,None,AT,'push'))
            self.assertFalse(due(city,item,AT+timedelta(hours=2),'push'))
            self.assertFalse(due(city,item,AT+timedelta(minutes=10),'schedule'))
            self.assertEqual(due(city,item,AT+timedelta(hours=1),'schedule'),city!='stockholm')
            self.assertTrue(due(city,item,AT+timedelta(days=1),'workflow_dispatch'))
            self.assertEqual(validate_world('web/data/world/'+city+'.json',item),AT)
        self.assertFalse(due('stockholm',example('stockholm'),AT+timedelta(hours=18),'schedule'))

    def test_independent_health(self):
        old=example('stockholm')
        after=collect('stockholm',old,AT+timedelta(hours=1),KEYS,
                      lambda *_:({'static':'ok','realtime':'rejected'},None))
        self.assertEqual(after['sample'],old['sample'])
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            self.assertTrue(all(r['status']=='pending' for r in health(folder)))
            for city in PRODUCTS:
                (folder/(city+'.json')).write_text(json.dumps(after if city=='stockholm' else example(city)))
            rows=health(folder)
        self.assertEqual({r['key'] for r in rows},set(KEYS))
        self.assertEqual(len(rows),4)
        self.assertEqual([r['status'] for r in rows],['ok','ok','ok','rejected'])
        self.assertEqual(rows[-1]['lastSuccessAt'],TIME)
        self.assertNotIn('synthetic-',json.dumps(rows))

    def test_outage_quiet_and_no_match_are_distinct(self):
        old=example()
        for status,sample,issue in [('ok',None,'unmatched'),('ok',dict(issuedAt=TIME,rows=[],total=0),'quiet'),
                                    ('upstream',None,None),('quota',None,None),('missing',None,None)]:
            result=collect('portland',old,AT+timedelta(seconds=30),KEYS,
                           lambda *_:({'portland':status},sample))
            self.assertEqual(result['issue'],issue)
            self.assertEqual(result['sample'],old['sample'])
            self.assertEqual(result['sources']['portland']['status'],status)

    def test_strict_output_and_last_good(self):
        old=example()
        for change in [dict(scheduled=False),dict(forecast=T-1),dict(forecast=T+3601),
                       dict(route='https://bad.example'),dict(stop=KEYS['TRIMET_APP_ID']),dict(extra='private')]:
            bad=example(row=dict(ROW,**change))
            self.assertIsNone(bad['sample'])
            self.assertEqual(bad['sources']['portland']['status'],'invalid')
        def fail(*_):
            raise ValueError('private provider material')
        result=collect('portland',old,AT+timedelta(hours=2),KEYS,fail)
        self.assertEqual(result['sample'],old['sample'])
        self.assertNotIn('private',json.dumps(result))
        with self.assertRaises(ValueError):
            verify('portland',dict(result,raw='secret'))
        with self.assertRaises(ValueError):
            verify('helsinki',result)
