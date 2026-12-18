from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from google.transit import gtfs_realtime_pb2 as gtfs

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from common import ROOT, date
from laval import CONFIG, PATH, evidence, refresh, resolve, schedule, split, trip_index, verify
from publish_receipts import validate_world
from timetable import Timetable


class LavalTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.path=self.root/'feed.zip'
        self.now=date('2026-12-25T15:00:00Z')
        self.day='20261225'
        self.tid='NOEL26151N23'
        with ZipFile(self.path,'w') as z:
            z.writestr('feed_info.txt','feed_version,feed_start_date,feed_end_date\nfixture,20261201,20270103\n')
            z.writestr('calendar.txt','service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n'
                       'OCTO26SEM,1,1,1,1,1,0,0,20261201,20270103\n')
            z.writestr('calendar_dates.txt','service_id,date,exception_type\nOCTO26SEM,20261225,2\nOCTO26NOE,20261225,1\n')
            z.writestr('routes.txt','route_id,route_short_name,route_type,agency_id\nOCTO26151N,151,3,STL\n')
            z.writestr('trips.txt','route_id,trip_id,trip_headsign,service_id\n'
                       'OCTO26151N,OCTO26151N23,Sainte-Rose,OCTO26SEM\n'
                       'OCTO26151N,NOEL26151N23,Sainte-Rose,OCTO26NOE\n')
            z.writestr('stops.txt','stop_id,stop_code,stop_name,stop_lat,stop_lon\n'
                       'OCTO26CP40151,40151,Côte-Vertu,45.51,-73.68\n'
                       'OCTO2641222,41222,Cartier,45.61,-73.78\n'
                       'OCTO2641333,41333,Terminus,45.65,-73.81\n')
            z.writestr('stop_times.txt','trip_id,stop_sequence,stop_id,arrival_time,departure_time,pickup_type\n'+
                       ''.join((f'{tid},3,OCTO2641333,10:20:00,10:20:00,0\n'
                                f'{tid},1,OCTO26CP40151,10:00:00,10:01:00,0\n'
                                f'{tid},2,OCTO2641222,10:10:00,10:11:00,0\n')
                               for tid in (self.tid,'OCTO26151N23')))
        self.table=Timetable(self.path,CONFIG,set())
        self.messages={k:gtfs.FeedMessage() for k in ('trips','vehicles','alerts')}
        for msg in self.messages.values():
            msg.header.gtfs_realtime_version='1.0'
            msg.header.timestamp=int(self.now.timestamp())
        self.t=self.messages['trips'].entity.add(id='a').trip_update
        self.v=self.messages['vehicles'].entity.add(id='b').vehicle
        for item in (self.t,self.v):
            item.trip.trip_id='151N23'
            item.trip.start_date=self.day
            item.trip.route_id='151N'
            item.timestamp=int(self.now.timestamp())-5
        self.t.stop_time_update.add(stop_id='CP40151',stop_sequence=1).departure.time=int(self.now.timestamp())+65
        self.t.stop_time_update.add(stop_id='41222',stop_sequence=2).arrival.time=int(self.now.timestamp())+601
        self.t.stop_time_update.add(stop_id='41333',stop_sequence=3).arrival.time=int(self.now.timestamp())+1201
        self.v.stop_id='CP40151'
        self.v.current_stop_sequence=1
        self.v.position.latitude=45.51
        self.v.position.longitude=-73.68

    def sample(self):
        return evidence(self.path,self.table,self.messages,{k:self.now for k in self.messages}).get('151',[])

    def test_active_edition_and_exact_join(self):
        book=schedule(self.path,self.table,self.now)
        self.assertEqual(set(book['stops']),{'CP40151','41222'})
        self.assertEqual(book['bases']['OCTO26NOE'],[int(self.now.timestamp())-36000])
        self.assertNotIn(book['bases']['OCTO26NOE'][0],book['bases']['OCTO26SEM'])
        items=self.sample()
        self.assertEqual({r[3] for r in items},{'arrival','departure','gps'})
        self.assertEqual({r[5] for r in items},{self.tid})
        self.assertEqual({r[1] for r in items},{'CP40151','41222'})
        self.assertEqual(next(r for r in items if r[3]=='arrival')[2],int(self.now.timestamp())+600)
        self.assertEqual(next(r for r in items if r[3]=='gps')[2],int(self.now.timestamp())+60)
        self.t.trip.start_date='20261224'
        self.assertEqual(resolve(self.table,self.t.trip,trip_index(self.table)),('OCTO26151N23','OCTO26'))
        self.t.trip.start_date=self.day
        self.table.trips['JRAN27151N23']=self.table.trips[self.tid]
        self.assertIsNone(resolve(self.table,self.t.trip,trip_index(self.table)))
        with self.assertRaisesRegex(ValueError,'No STL trip updates match'):
            self.sample()

    def test_reject_wrong_stop_sequence_route_date_and_old_or_distant_gps(self):
        self.t.stop_time_update[0].stop_id='40151'
        self.t.stop_time_update[1].stop_sequence=1
        self.v.position.latitude=45.61
        self.assertEqual(self.sample(),[])
        self.v.position.latitude=45.51
        self.v.timestamp-=121
        self.assertEqual(self.sample(),[])
        self.v.timestamp+=121
        self.v.trip.start_date='20260230'
        self.assertEqual(self.sample(),[])
        self.v.trip.start_date=self.day
        self.v.trip.route_id='151S'
        self.assertEqual(self.sample(),[])

    def test_trip_coverage_filters_distance_after_checking_the_timetable(self):
        counts = {}
        for lat,eligible,matched in [(45.6,1,0),(45.51,1,1)]:
            self.v.position.latitude = lat
            evidence(self.path,self.table,self.messages,{k:self.now for k in self.messages},counts)
            self.assertEqual((counts['eligible'],counts['matched']),(eligible,matched))
        self.v.timestamp -= 121
        evidence(self.path,self.table,self.messages,{k:self.now for k in self.messages},counts)
        self.assertEqual(counts['eligible'],0)

    def test_incomplete_or_stale_refresh_keeps_prior_snapshot(self):
        def download(url,**options):
            if url==CONFIG['static']:
                return self.path.read_bytes()
            return next(message.SerializeToString() for k,message in self.messages.items() if CONFIG[k]==url)
        with patch('laval.download',side_effect=download),patch('laval.now',return_value=self.now):
            refresh(self.root)
        target=self.root/PATH
        raw=target.read_bytes()
        self.assertNotIn(b'latitude',raw)
        record=json.loads(raw)
        self.assertEqual(validate_world(str(PATH),record),self.now)
        bad=deepcopy(record)
        bad['events']['151'][0][1]='41333'
        with self.assertRaises(ValueError):
            verify(bad)
        with patch('laval.download',side_effect=download),patch('laval.now',return_value=date('2026-12-25T15:09:00Z')):
            with self.assertRaises(ValueError):
                refresh(self.root)
        self.assertEqual(target.read_bytes(),raw)
        self.assertEqual(split(self.root/'web'),(1,2))
        self.assertTrue((self.root/'web/data/world/laval/151.json').is_file())

    def test_saved_snapshot_has_attribution_and_all_endpoints(self):
        book=json.loads((ROOT/PATH).read_bytes())
        verify(book)
        self.assertIn('Société de transport de Laval',book['network']['source_notice'])
        self.assertTrue(book['sources']['vehicles']['url'].endswith('/VehiculePositions.pb'))
        self.assertEqual(set(book['sources']),{'alerts','vehicles','trips'})
