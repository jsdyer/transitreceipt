from copy import deepcopy
from datetime import datetime,timedelta,timezone
import io
import gzip
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from google.transit import gtfs_realtime_pb2 as gt
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import sweden as s
from publish_receipts import validate_world

NOW=datetime(2026,12,19,12,0,tzinfo=timezone.utc)
KEYS={k:'fixture-only-private' for k in s.KEYS.values()}


def schedule(depart='13:10:00',service='20261219',stop='Uppsala',other=''):
    blob=io.BytesIO()
    with ZipFile(blob,'w') as z:
        z.writestr('calendar_dates.txt','service_id,date,exception_type\nwork,'+service+',1\nother,20261219,1\n')
        z.writestr('routes.txt','route_id,route_short_name\nr,9\n')
        z.writestr('stops.txt','stop_id,stop_name\np,'+stop+'\nq,Next stop\n')
        z.writestr('trips.txt','service_id,route_id,trip_id,trip_headsign\nwork,r,t,Station\n')
        z.writestr('stop_times.txt','trip_id,stop_sequence,stop_id,departure_time\nt,1,p,'+depart+'\nt,2,q,13:20:00\n'+other)
    return blob.getvalue()


def feed(now=NOW):
    doc=gt.FeedMessage()
    doc.header.gtfs_realtime_version='2.0'
    doc.header.timestamp=int(now.timestamp())
    u=doc.entity.add(id='1').trip_update
    u.trip.trip_id='t'
    u.trip.route_id='r'
    u.trip.start_date='20261219'
    p=u.stop_time_update.add(stop_id='p',stop_sequence=1)
    p.departure.delay=120
    cancel=doc.entity.add(id='2').trip_update.trip
    cancel.trip_id='x'
    cancel.schedule_relationship=cancel.CANCELED
    return doc


class TestRegional(unittest.TestCase):
    def setUp(self):
        logs=patch("builtins.print")
        logs.start()
        self.addCleanup(logs.stop)

    def collect(self,schedule_bytes=None,updates=None,now=NOW,previous=None,keys=KEYS):
        def fetch(url,*_):
            if '/gtfs/' in url:
                return schedule_bytes or schedule()
            return (updates or feed(now)).SerializeToString()
        return s.collect(previous,now,keys,fetch)

    def test_explicit_stop_level_forecasts_and_one_match_per_trip(self):
        data=feed()
        data.entity[0].trip_update.stop_time_update.add(stop_id='q',stop_sequence=2).departure.delay=30
        doc=self.collect(updates=data)
        self.assertEqual(validate_world('web/data/world/sweden.json',doc),NOW)
        sample=doc['sample']
        self.assertEqual((sample['matched'],sample['updates'],sample['cancelled']),(1,2,1))
        self.assertEqual(sample['rows'][0],dict(route='9',towards='Station',stop='Uppsala',
              scheduled=int(NOW.timestamp())+600,forecast=int(NOW.timestamp())+720,delay=120))
        self.assertTrue(all(r['status']=='ok' for r in s.health(doc)))
        self.assertEqual(len(s.health(None)),2)
        for k in ('delay','scheduled','forecast'):
            bad=deepcopy(doc)
            bad['sample']['rows'][0][k]+=1
            with self.assertRaises(ValueError):
                s.verify(bad)
        data.entity[0].trip_update.stop_time_update[0].departure.time=int(NOW.timestamp())+580
        self.assertEqual(self.collect(updates=data)['sample']['rows'][0]['delay'],-20)

    def test_skip_mismatches_and_no_default_interpolation(self):
        for field,value in [('stop_id','q'),('stop_sequence',3),('schedule_relationship',1)]:
            data=feed()
            setattr(data.entity[0].trip_update.stop_time_update[0],field,value)
            self.assertEqual(self.collect(updates=data)['issue'],'unmatched')
        for field,value in [('route_id','bad'),('start_date','20261218'),('trip_id','missing')]:
            data=feed()
            setattr(data.entity[0].trip_update.trip,field,value)
            self.assertEqual(self.collect(updates=data)['issue'],'unmatched')
        data=feed()
        u=data.entity[0].trip_update
        u.delay=15
        u.stop_time_update[0].ClearField('departure')
        self.assertEqual(self.collect(updates=data)['issue'],'unmatched')
        u.stop_time_update[0].departure.delay=0
        u.stop_time_update[0].ClearField('stop_sequence')
        self.assertEqual(self.collect(updates=data)['sample']['matched'],1)
        self.assertEqual(self.collect(schedule(other='t,3,p,13:21:00\n'),data)['issue'],'unmatched')
        data.entity.add(id='3').trip_update.CopyFrom(u)
        self.assertEqual(self.collect(updates=data)['issue'],'unmatched')
        self.assertEqual(self.collect(schedule('15:15:00'))['issue'],'unmatched')

    def test_midnight_and_previous_service_date(self):
        now=datetime(2026,12,19,23,0,tzinfo=timezone.utc)
        doc=self.collect(schedule('24:10:00',service='20261219'),now=now)
        # The static archive must cover the date of capture, too.
        self.assertEqual(doc['sources']['static']['status'],'invalid')
        raw=schedule('24:10:00')
        buffer=io.BytesIO()
        with ZipFile(io.BytesIO(raw)) as source,ZipFile(buffer,'w') as z:
            for name in source.namelist():
                z.writestr(name,source.read(name)+(b'work,20261220,1\n' if name=='calendar_dates.txt' else b''))
        doc=self.collect(buffer.getvalue(),now=now)
        self.assertEqual(doc['sample']['rows'][0]['scheduled'],int(now.timestamp())+600)
        self.assertEqual(s.service_zero(datetime(2026,3,29).date()),int(datetime(2026,3,28,22,tzinfo=timezone.utc).timestamp()))

    def test_independent_receipts_redaction_and_retention(self):
        first=self.collect()
        later=NOW+timedelta(days=1)
        with patch('builtins.print') as log:
            missing=self.collect(now=later,previous=first,keys={s.KEYS['realtime']:KEYS[s.KEYS['realtime']]})
            self.assertEqual([r['status'] for r in s.health(missing)],['missing','ok'])
            self.assertEqual(missing['sample'],first['sample'])
            self.assertEqual(missing['sources']['static']['lastSuccessAt'],first['checkedAt'])
            failure=s.collect(first,later,KEYS,lambda *args:(_ for _ in ()).throw(s.Failure('rejected')))
            self.assertEqual([r['status'] for r in s.health(failure)],['rejected','rejected'])
            self.assertEqual(failure['sample'],first['sample'])
            self.assertEqual(self.collect(updates=feed(NOW-timedelta(minutes=10)))['sources']['realtime']['status'],'upstream')
            self.assertEqual(self.collect(schedule(stop=KEYS[s.KEYS['static']]))['issue'],'invalid')
            self.assertNotIn('fixture-only-private',str(log.call_args_list)+json.dumps(first))

    def test_gzip_negotiation_and_plain_zip(self):
        def mixed(url,headers,*_):
            self.assertEqual(headers['Accept-Encoding'],'gzip')
            return schedule() if '/gtfs/' in url else gzip.compress(feed().SerializeToString())
        result=s.collect(None,NOW,KEYS,mixed)
        self.assertEqual(result['sample']['matched'],1)
        self.assertEqual(self.collect(gzip.compress(schedule()))['sample']['matched'],1)
        broken=self.collect(b'\x1f\x8btruncated')
        self.assertEqual(broken['sources']['static']['status'],'invalid')
        self.assertEqual(broken['sources']['realtime']['status'],'ok')

    def test_not_acceptable_is_not_a_key_or_outage_diagnosis(self):
        err=s.Failure('upstream')
        err.code=406
        with patch('networks.download',side_effect=err) as fetch:
            result=s.collect(None,NOW,KEYS,fetch)
        self.assertEqual([x['status'] for x in s.health(result)],['invalid','invalid'])

    def test_daily_gate_and_explicit_refresh(self):
        first=self.collect()
        self.assertFalse(s.due(first,NOW,'push',False))
        self.assertFalse(s.due(first,NOW,'schedule',False))
        self.assertTrue(s.due(first,NOW,'workflow_dispatch',True))
        self.assertFalse(s.due(first,NOW+timedelta(hours=23),'schedule',False))
        self.assertTrue(s.due(first,NOW+timedelta(hours=24),'schedule',False))
