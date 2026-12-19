import io
import json
import os
import sys
import unittest
import zipfile
from datetime import datetime,date,timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import networks as n
from publish_receipts import validate_world


def schedule(extra='',trips='',reverse=False):
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as archive:
        archive.writestr('calendar.txt','service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\nwork,1,1,1,1,1,0,0,20261201,20261231\n')
        archive.writestr('calendar_dates.txt','service_id,date,exception_type\nwork,20261214,2\nspecial,20261219,1\n'+extra)
        rows=['work,a','work,b','special,c']
        archive.writestr('trips.txt','service_id,trip_id\n'+'\n'.join(rows[::-1] if reverse else rows)+'\n'+trips)
    return data.getvalue()


class NetworkTests(unittest.TestCase):
    monday=date(2026,12,14)
    now=datetime(2026,12,19,0,0,0,tzinfo=timezone.utc)
    def test_exceptions(self):
        for reverse in (True,False):
            self.assertEqual(n.week(schedule(reverse=reverse),self.monday)['days'],[0,2,2,2,2,1,0])
    def test_reject_duplicate_incomplete_and_wrong_edition(self):
        for data in (schedule('work,20261214,1\n'),schedule(trips='work,b\n'),schedule()[:-26]):
            with self.assertRaises((ValueError,zipfile.BadZipFile)):
                n.week(data,self.monday)
        with self.assertRaises(ValueError):
            n.week(schedule(),date(2020,1,6))
    def test_feed_overlap(self):
        def payload(trips):
            if trips:
                entities=[{'trip_update':{'trip':{'trip_id':i},'stop_time_update':[{}]}} for i in ['x','x','y']]
            else:
                entities=[{'vehicle':{'trip':{'trip_id':i},'position':{'latitude':44,'longitude':-79}}} for i in ['x','z','z']]
            return json.dumps({'header':{'timestamp':1700000000},'entity':entities}).encode()
        with patch('networks.download',side_effect=[payload(False),payload(True)]),patch('networks.time.time',return_value=1700000001):
            item=n.ontario('go','test-only',100)
            self.assertEqual((item['gpsTrips'],item['updateTrips'],item['shared']),(2,2,1))
            n.inspect('go',item)
            item['shared']=4
            with self.assertRaises(ValueError):
                n.inspect('go',item)
        with self.assertRaises(n.Failure):
            n.feed(payload(False),'vehicle',1700002000)
    def test_protobuf(self):
        from google.transit import gtfs_realtime_pb2 as gt
        data=gt.FeedMessage()
        data.header.timestamp=1700000000
        data.header.gtfs_realtime_version='2.0'
        item=data.entity.add()
        item.id='1'
        item.vehicle.trip.trip_id='112'
        item.vehicle.position.latitude=45
        item.vehicle.position.longitude=-76
        self.assertEqual(n.feed(data.SerializeToString(),'vehicle',1700000003)['ids'],{'112'})
    def test_auth_and_quota(self):
        for code in (401,403):
            self.assertEqual(n.http_state(code),'rejected')
        self.assertEqual(n.http_state(429),'quota')
        self.assertEqual(n.http_state(504),'upstream')
        self.assertEqual(n.classify_text(b'Invalid API key'),'rejected')
        for body in (b'Invalid API key',b'<html>Access denied</html>',b'{"error":"Invalid API key"}'):
            with self.assertRaisesRegex(n.Failure,'rejected'):
                n.feed(body,'vehicle',1700000000)
        self.assertEqual(n.classify_text(b'<html>Unavailable</html>'),'invalid')
    def test_keep_last_good_and_recover(self):
        with patch.dict(os.environ,{'SF511_API_KEY':'unit-secret'}):
            with patch('networks.timetable',return_value=n.week(schedule(),self.monday)):
                prior=n.collect('bay',{},self.now)
            for cause in (n.Failure('quota'),n.Failure('upstream'),n.Failure('rejected'),ValueError('unit-secret')):
                with patch('networks.timetable',side_effect=cause),patch('builtins.print') as log:
                    failed=n.collect('bay',prior,self.now,True)
                    self.assertEqual(failed['data'],prior['data'])
                    self.assertEqual(failed['status'],str(cause) if isinstance(cause,n.Failure) else 'invalid')
                    self.assertNotIn('unit-secret',str(log.call_args))
                    self.assertNotIn('unit-secret',json.dumps(failed))
            with patch('networks.timetable',return_value=n.week(schedule(),self.monday)):
                self.assertEqual(n.collect('bay',failed,self.now)['status'],'ok')
    def test_health_schema(self):
        with patch.dict(os.environ,{},clear=True),patch('builtins.print'):
            data={'checked':self.now.strftime(n.CLOCK),'sources':{s:n.collect(s,{},self.now) for s in n.KEYS}}
        self.assertEqual(validate_world('web/data/world/networks.json',data),self.now)
        self.assertEqual(len(n.health(data)),4)
        self.assertEqual(set(n.health(data)[0]),{'key','status','checkedAt','lastSuccessAt'})
        self.assertEqual(n.health(data)[0]['status'],'missing')
        self.assertEqual(n.health(None)[0]['status'],'pending')
        data['sources']['go']['url']='never'
        with self.assertRaises(ValueError):
            n.health(data)
    def test_spooled_regional_archive(self):
        raw=schedule()
        self.assertEqual(n.week(io.BytesIO(raw),self.monday),n.week(raw,self.monday))
        with self.assertRaisesRegex(n.Failure,'rejected'):
            n.week(io.BytesIO(b'Invalid API key'),self.monday)
        with patch('networks.build_opener') as opener:
            response=opener.return_value.open.return_value.__enter__.return_value
            response.status=200
            response.read.side_effect=[raw[:20],raw[20:],b'']
            with n.tempfile.TemporaryFile() as file:
                n.download('https://api.511.org/',{},len(raw),n.time.monotonic()+10,disk=file)
                self.assertEqual(file.read(),raw)
            response.read.side_effect=[raw,b'']
            with n.tempfile.TemporaryFile() as file, self.assertRaisesRegex(n.Failure,'invalid'):
                n.download('https://api.511.org/',{},len(raw)-1,n.time.monotonic()+10,disk=file)
            response.read.side_effect=[raw,b'']
            with n.tempfile.TemporaryFile() as file, self.assertRaisesRegex(n.Failure,'upstream'):
                n.download('https://api.511.org/',{},len(raw),n.time.monotonic()-5,disk=file)

    def test_only_missing_edition_falls_back(self):
        now=datetime(2027,2,1,tzinfo=timezone.utc)
        missing=n.Failure('upstream')
        missing.code=404
        november=io.BytesIO()
        with zipfile.ZipFile(november,'w') as archive:
            archive.writestr('calendar_dates.txt','service_id,date,exception_type\nbase,20261109,1\n')
            archive.writestr('trips.txt','service_id,trip_id\nbase,1\n')
        with patch('networks.download',side_effect=[missing,schedule(),november.getvalue()]) as fetch:
            result=n.timetable('bay','test-key',now,100)
            self.assertEqual(result['monday'],'2026-12-14')
            self.assertEqual(result['previous']['monday'],'2026-11-09')
            n.inspect('bay',result)
            with self.assertRaises(ValueError):
                n.inspect('bay',dict(result,previous=dict(result['previous'],monday='2026-12-14')))
            self.assertIn('historic=2027-01',fetch.call_args_list[0].args[0])
            self.assertIn('historic=2026-12',fetch.call_args_list[1].args[0])
        for failure in ('rejected','quota','upstream'):
            with patch('networks.download',side_effect=n.Failure(failure)) as fetch:
                with self.assertRaises(n.Failure):
                    n.timetable('bay','test-key',now,100)
                fetch.assert_called_once()
