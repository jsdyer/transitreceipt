"""Offline fixtures for Québec schedules and route-level observations."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import qc


class QuebecTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 13, 3, 40, 20, tzinfo=timezone.utc)
        self.stamp = int(self.now.timestamp())
        self.day = self.now.astimezone(qc.EASTERN).date()

    def feed(self):
        msg = qc.gtfs.FeedMessage()
        msg.header.gtfs_realtime_version = '2.0'
        msg.header.timestamp = self.stamp
        return msg

    def table(self, calendar=True):
        with ZipFile(io.BytesIO(), 'w') as z:
            z.writestr('routes.txt', 'route_id,route_long_name,route_type\n1,Ligne,1\n2,Bus,3\n3,Express,3\n')
            z.writestr('stops.txt', 'stop_id,stop_name\n10,École\n11,Station\n')
            if calendar:
                z.writestr('calendar.txt',
                           'service_id,start_date,end_date,saturday,sunday,monday,tuesday,wednesday,thursday,friday\n'
                           'D,20261212,20261213,1,1,1,1,1,1,1\n')
            z.writestr('calendar_dates.txt', 'service_id,date,exception_type\nD,20261212,2\nS,20261212,1\n')
            z.writestr('trips.txt', 'route_id,service_id,trip_id\n1,D,R\n2,S,A\n2,S,B\n2,D,C\n3,D,D\n')
            z.writestr('stop_times.txt', 'stop_id,trip_id\n10,R\n10,A\n10,B\n11,B\n11,C\n10,D\n')
            return qc.catalogue(z, self.day)

    def test_service_days_and_dated_exceptions_with_and_without_weekly_calendar(self):
        table = self.table()
        self.assertEqual(table['routes'], {'2':'Bus','3':'Express'})
        self.assertEqual(table['stops']['2'], 2)
        self.assertEqual(table['days'], {'2026-12-12':{'2':2},'2026-12-13':{'2':1,'3':1}})
        self.assertEqual(self.table(False)['days'], {'2026-12-12':{'2':2}})
        sample = qc.summarize('sto', table, self.feed(), self.feed(), self.now, False)
        self.assertEqual(sample['serviceDate'], '2026-12-12')
        self.assertIn('Last update: 2026-12-13.', sample['credit'])
        self.assertEqual(sample['rows'][1]['week'][:3], [0,1,None])
        self.assertIsNone(sample['rows'][0]['n'])

    def test_bus_ids_deduplicated_and_private_and_stale_reports_omitted(self):
        feed = self.feed()
        for n in range(3):
            vehicle = feed.entity.add(id='anon'+str(n)).vehicle
            vehicle.trip.route_id = '2'
            vehicle.vehicle.id = 'registration'+str(n // 2)
            vehicle.timestamp = self.stamp if n < 2 else self.stamp - 901
        sample = qc.summarize('stm', self.table(), feed, None, self.now, True)
        self.assertEqual(sample['rows'][0]['n'], 1)
        self.assertNotIn('registration', json.dumps(sample))
        self.assertIn('Transitland',sample['credit'])
        self.assertFalse(qc.recent(feed, self.now + timedelta(minutes=20)))

    def test_occupancy_uses_latest_per_bus_and_absent_fields_never_count_as_empty(self):
        feed = self.feed()
        for i, (key, status, age) in enumerate([('A',5,0),('A',1,15),('B',0,3),('C',None,0),
                                                ('D',7,2),('E',4,920),('F',6,3)]):
            vehicle = feed.entity.add(id=str(i)).vehicle
            vehicle.trip.route_id = '2'
            vehicle.vehicle.id = 'private'+key
            vehicle.timestamp = self.stamp-age
            if status is not None:
                vehicle.occupancy_status = status
        result = qc.summarize('stm', self.table(), feed, self.feed(), self.now, False,
                              trips_via_transitland=True)
        self.assertEqual(result['rows'][0]['n'],5)
        self.assertEqual(result['rows'][0]['occupancy'],{'FULL':1,'EMPTY':1,'NOT_ACCEPTING_PASSENGERS':1})
        self.assertNotIn('private',json.dumps(result))
        self.assertIn('Vehicle reports direct from STM.',result['credit'])
        self.assertIn('Stop predictions via Transitland.',result['credit'])
        self.assertTrue(result['viaTransitland'])
        self.assertNotIn('occupancy',qc.summarize('sto', self.table(), feed, None, self.now, False)['rows'][0])

    def test_only_first_forecast_per_stop_in_next_hour(self):
        feed = self.feed()
        for i, sec in enumerate([240, 120, 60, 3600, -5, 90]):
            trip = feed.entity.add(id='entity'+str(i)).trip_update
            trip.trip.trip_id = 'trip'+str(i)
            trip.trip.route_id = '2'
            if sec == 60:
                trip.trip.schedule_relationship = 3
            stop = trip.stop_time_update.add(stop_id='10' if i < 3 else '11')
            if sec == 90:
                stop.schedule_relationship = 1
            stop.arrival.time = self.stamp + sec
        sample = qc.summarize('stm', self.table(), None, feed, self.now, False)
        self.assertEqual(sample['rows'][0]['arrivals'],
                         [{'stop':'10','name':'École','time':'2026-12-13T03:42:20Z','delay':None}])
        self.assertNotIn('trip1', json.dumps(sample))

    def test_private_key_signing_and_header_isolation(self):
        env = {'STM_API_KEY':'direct', 'STM_CLIENT_ID':'legacy', 'STM_CLIENT_SECRET':'unused',
               'TRANSITLAND_API_KEY':'land', 'STO_GTFS_RT_PUBLIC_KEY':'a'*32, 'STO_GTFS_RT_SECRET':'E'*64}
        with patch.dict(os.environ,env,clear=True):
            stm = qc.realtime_request('stm', 'positions', self.now)
            self.assertEqual(stm.get_header('Apikey'),'direct')
            self.assertNotIn('unused',repr(stm.header_items()))
            del os.environ['STM_API_KEY']
            self.assertEqual(qc.realtime_request('stm','trips',self.now).get_header('Apikey'),'legacy')
            partner = qc.realtime_request('stm_via_transitland','positions',self.now)
            self.assertEqual(partner.get_header('Apikey'),'land')
            self.assertEqual(urlparse(partner.full_url).hostname,'transit.land')
            sto = qc.realtime_request('sto','positions',self.now.astimezone(qc.EASTERN))
            query = parse_qs(urlparse(sto.full_url).query)
            self.assertEqual(query['hash'],[sha256(('E'*64+'20261213T0340Z').encode()).hexdigest().upper()])
            self.assertEqual(query['file'],['vehicule'])
            self.assertNotIn('E'*64,sto.full_url)
            with patch('qc.build_opener',side_effect=RuntimeError(sto.full_url)), redirect_stdout(io.StringIO()) as out:
                self.assertIsNone(qc.realtime('sto','positions'))
            self.assertNotIn('hash',out.getvalue())

    def test_cache_survives_failed_refresh(self):
        with TemporaryDirectory() as root:
            path = Path(root)/'cache.json'
            with patch('qc.schedule',return_value=self.table()) as fetch:
                original = qc.schedules(path,self.now)
                self.assertEqual(fetch.call_count,2)
                qc.schedules(path,self.now+timedelta(days=6))
                self.assertEqual(fetch.call_count,2)
                fetch.side_effect = ValueError('No file')
                self.assertEqual(qc.schedules(path,self.now+timedelta(days=7)),original)
                self.assertEqual(fetch.call_count,4)

    def test_direct_stm_and_cached_partner_use_separate_sources(self):
        current = self.feed()
        current.header.timestamp = int(datetime.now(timezone.utc).timestamp())
        def read(provider, kind):
            return None if provider == 'stm' else current
        tables = {'stm': self.table(), 'sto': self.table()}
        with patch('qc.schedules', return_value=tables), patch('qc.realtime', side_effect=read):
            result = qc.collect()
            self.assertTrue(result['stm']['viaTransitland'])
            self.assertTrue(result['stm']['available'])
            self.assertFalse(result['sto']['viaTransitland'])
        with patch('qc.schedules', return_value=tables), patch('qc.realtime', return_value=current) as fetch:
            result = qc.collect()
            self.assertFalse(result['stm']['viaTransitland'])
            self.assertFalse(any(call.args[0]=='stm_via_transitland' for call in fetch.call_args_list))
        def positions_failed(provider,kind):
            return None if (provider,kind)==('stm','positions') else current
        with patch('qc.schedules',return_value=tables), patch('qc.realtime',side_effect=positions_failed):
            credit=qc.collect()['stm']['credit']
            self.assertIn('Vehicle reports via Transitland.',credit)
            self.assertIn('Stop predictions direct from STM.',credit)

    def test_timetable_transport_does_not_forward_access_key_on_redirect(self):
        def fake(req, timeout):
            self.assertEqual(req.get_header('Apikey'), 'private')
            self.assertNotIn('Apikey', req.headers)
            self.assertNotIn('private', req.full_url)
            raise OSError
        with patch.dict(os.environ, {'TRANSITLAND_API_KEY': 'private'}), patch('qc.urlopen', side_effect=fake):
            with self.assertRaises(OSError):
                qc.public_file(qc.LAND_STATIC, 1000)
