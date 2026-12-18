"""Use a Halifax service crossing midnight and conflicting copies of a dated update."""
from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from google.transit import gtfs_realtime_pb2 as gtfs

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from common import date
from halifax import Window, CONFIG, PATH, verify, split
from publish_receipts import validate_world, validate_status
from timetable import Timetable


class HalifaxTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.path=self.root/'halifax.zip'
        self.checked=date('2026-12-18T04:00:00Z')
        self.t=int(self.checked.timestamp())
        with ZipFile(self.path,'w') as z:
            z.writestr('feed_info.txt','feed_version,feed_start_date,feed_end_date\nTest,20261201,20261231\n')
            z.writestr('calendar.txt','service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'
                       'night,1,1,1,1,1,1,1,20261201,20261231\n')
            z.writestr('routes.txt','route_id,route_short_name,route_long_name,route_type\n1,1,Spring Garden,3\n')
            z.writestr('trips.txt','route_id,service_id,trip_id,direction_id,trip_headsign\n1,night,Q1,0,Mumford\n')
            z.writestr('stops.txt','stop_id,stop_code,stop_name,stop_lat,stop_lon\n'
                       '1111,1111,First,44.00,-63.00\n2222,2222,Next,44.01,-63.01\n3333,3333,Last,44.03,-63.03\n')
            z.writestr('stop_times.txt','trip_id,stop_sequence,stop_id,arrival_time,departure_time,timepoint\n'
                       'Q1,3,3333,24:20:00,24:20:00,1\nQ1,1,1111,23:58:00,23:59:00,1\n'
                       'Q1,2,2222,24:03:00,24:03:00,0\n')
        self.cfg=dict(CONFIG,table=Timetable(self.path,CONFIG,set()),routes={'1':'1'},scope={'1':{'route_type':'3'}})
        self.trips,self.gps=gtfs.FeedMessage(),gtfs.FeedMessage()
        for m in (self.trips,self.gps):
            m.header.gtfs_realtime_version='2.0'
            m.header.timestamp=self.t
        self.u=self.trips.entity.add(id='1').trip_update
        self.v=self.gps.entity.add(id='2').vehicle
        for report in (self.v,self.u):
            report.trip.trip_id='Q1'
            report.trip.start_date='20261217'
            report.trip.route_id='1'
            report.trip.direction_id=0
            report.timestamp=self.t-15
        self.u.stop_time_update.add(stop_id='2222',stop_sequence=2).arrival.time=self.t+220
        self.u.stop_time_update.add(stop_id='3333',stop_sequence=3).arrival.time=self.t+1200
        self.v.vehicle.id='private-bus'
        self.v.stop_id='1111'
        self.v.current_stop_sequence=1
        self.v.position.latitude=44
        self.v.position.longitude=-63

    def capture(self):
        w=Window(self.cfg,self.path)
        for step in (0,30):
            for kind,m in [('trips',self.trips),('vehicles',self.gps)]:
                m.header.timestamp=self.t+step
                w.add(kind,m,m.SerializeToString(),self.checked+timedelta(seconds=step))
        w.save(self.root)
        return json.loads((self.root/PATH).read_bytes())

    def test_exact_join_service_day_and_dedup(self):
        self.trips.entity.add().CopyFrom(self.trips.entity[0])
        self.trips.entity[1].trip_update.trip.ClearField('start_date')
        data=self.capture()
        self.assertEqual(validate_world(str(PATH),data),self.checked+timedelta(seconds=30))
        self.assertEqual(data['coverage'],dict(start=self.t,end=self.t+30,eligible=1,matched=1))
        self.assertEqual(data['events']['1'],[
            ['0','1111',self.t-60,'origin',self.t-15,'Q1','20261217',1,self.t,0],
            ['0','2222',self.t+180,'arrival',self.t+220,'Q1','20261217',2,self.t,1]])
        self.assertNotIn('private-bus',json.dumps(data))
        self.assertNotIn('latitude',json.dumps(data))
        for bad in ('coverage','source','distance'):
            edited=deepcopy(data)
            if bad=='coverage': edited['coverage']['matched']=0
            if bad=='source': edited['sources']['trips'][0][1]-=301
            if bad=='distance': edited['events']['1'][0][2]+=86400
            with self.assertRaises(ValueError):verify(edited)
        split(self.root/'web')
        index=json.loads((self.root/'web/data/world/halifax/index.json').read_bytes())
        self.assertEqual(index['examples']['estimate'],['1','0','2222'])
        self.assertEqual(index['examples']['gps'],['1','0','1111'])

    def test_no_guessing_conflicting_dates_or_sequences(self):
        self.v.trip.start_date='20261218'  # A 24:xx clock falls a day outside the allowed range.
        del self.u.stop_time_update[1]  # Keep just the conflicting boarding call.
        self.trips.entity.add().CopyFrom(self.trips.entity[0])
        self.trips.entity[1].trip_update.stop_time_update[0].arrival.time+=100
        data=self.capture()
        self.assertEqual(data['coverage']['eligible'],0)
        self.assertEqual(data['events'],{})

    def test_retains_valid_sample_when_static_stop_order_conflicts(self):
        self.capture()
        old=(self.root/PATH).read_bytes()
        self.u.stop_time_update[0].stop_id='3333'
        self.checked+=timedelta(seconds=30)
        with self.assertRaises(ValueError):
            self.capture()
        self.assertEqual((self.root/PATH).read_bytes(),old)

    def test_provider_counts_checked_before_publication(self):
        gps=dict(start=self.t,end=self.t,eligible=3,matched=2)
        status=dict(checked_at='2026-12-18T04:00:00Z',
                    providers=[dict(name='TransLink · Metro Vancouver',status='collected',gps=gps)])
        validate_status(status)
        for change in [dict(eligible=1),dict(matched=-1),dict(start=self.t+1),dict(end=self.t+1),dict(vehicle='discard')]:
            status['providers'][0]['gps']=dict(gps,**change)
            with self.assertRaises(ValueError):
                validate_status(status)
