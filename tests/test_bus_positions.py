"""GPS evidence is the first fresh, nearby measurement of an exact scheduled call."""
from datetime import timedelta
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from google.transit import gtfs_realtime_pb2 as gtfs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from bus_positions import PositionWindow
from common import date
from timetable import Timetable


class PositionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'gtfs.zip'
        self.now = date('2026-12-15T13:09:00Z')
        self.ts = int(self.now.timestamp())

    def window(self, extra_calls='', extra_trips='', extra_stops=''):
        with ZipFile(self.path, 'w') as z:
            z.writestr('calendar_dates.txt', 'service_id,date,exception_type\n'
                       'day,20261215,1\nday,20261214,2\nnight,20261214,1\n')
            z.writestr('trips.txt', 'trip_id,service_id,route_id,direction_id,trip_headsign\n'
                       'bus,day,001,1,99 UBC\nowl,night,002,0,N19 Downtown\n'
                       'train,day,003,0,Train\nflex,day,001,1,99 UBC\n' + extra_trips)
            z.writestr('frequencies.txt', 'trip_id,start_time,end_time,headway_secs\n'
                       'flex,06:00:00,07:00:00,300\n')
            z.writestr('stops.txt', 'stop_id,stop_code,stop_lat,stop_lon\n'
                       '11,50011,49.01,-123\n12,50012,49.02,-123\n'
                       '13,50013,49.03,-123\n14,50014,49.04,-123\n' + extra_stops)
            # Deliberately unordered, without a stop sequence 1.
            z.writestr('stop_times.txt', 'trip_id,stop_sequence,stop_id,arrival_time,departure_time,'
                       'timepoint,pickup_type\n'
                       'bus,10,14,06:12:00,06:12:30,1,0\n'
                       'bus,3,12,06:09:00,06:09:30,0,0\n'
                       'bus,2,11,06:03:00,06:05:00,1,0\n'
                       'bus,4,13,06:10:00,06:10:15,1,0\n'
                       'bus,5,13,06:11:00,06:11:15,1,1\n'
                       'owl,1,11,25:00:00,25:05:00,0,0\n'
                       'owl,2,12,25:09:00,25:10:00,1,0\n'
                       'owl,3,14,25:11:00,25:11:00,1,0\n' + extra_calls)
        cfg = dict(static='https://example.org/transit.zip', timezone='America/Vancouver',
                   display_timezone='Etc/GMT+7', routes={'001': '099', '002': 'N19', '003': '1'},
                   scope={r: {'route_type': t} for r, t in [('001', '3'), ('002', '3'), ('003', '2')]})
        cfg['table'] = Timetable(self.path, cfg, set())
        return PositionWindow(cfg, self.path)

    def sample(self, offset=0, age=10, seq=3, stop='12', lat=49.02):
        m = gtfs.FeedMessage()
        m.header.gtfs_realtime_version = '2.0'
        m.header.timestamp = self.ts + offset
        v = m.entity.add(id='private-entity').vehicle
        v.vehicle.id = 'private-vehicle'
        v.trip.trip_id = 'bus'
        v.trip.route_id = '001'
        v.trip.start_date = '20261215'
        v.current_stop_sequence = seq
        v.stop_id = stop
        v.position.latitude = lat
        v.position.longitude = -123
        v.timestamp = self.ts + offset - age
        return m, v

    def test_absent_speed_and_in_transit_status_do_not_hide_gps(self):
        w = self.window()
        for t in (0, 30, 60):
            m, v = self.sample(offset=t, lat=49.02025)  # approximately 28 m
            v.current_status = gtfs.VehiclePosition.IN_TRANSIT_TO
            self.assertFalse(v.position.HasField('speed'))
            w.add(m, self.now+timedelta(seconds=t))
        result = w.rows()
        self.assertEqual(len(result), 1)
        row = result[0]
        self.assertRegex(row['key'], '^[0-9a-f]{20}$')
        self.assertEqual(row, dict(key=row['key'], route='99', stop='12', code='50012',
                                   direction='1', scheduled=self.ts, seen=self.ts-10, kind=1))
        self.assertNotIn('private', json.dumps(result))
        other = self.window()
        other.add(m, self.now+timedelta(seconds=t))
        self.assertEqual(row['key'], other.rows()[0]['key'])

    def test_distant_eligible_trip_and_repeated_matched_trip_count_once(self):
        w = self.window()
        m, v = self.sample(lat=49.022)  # 222 m away, valid trip identity.
        w.add(m,self.now)
        self.assertEqual(w.rows(),[])
        self.assertEqual(w.coverage,dict(start=self.ts,end=self.ts,eligible=1,matched=0))
        for offset in (30,60):
            m, v = self.sample(offset=offset)
            w.add(m,self.now+timedelta(seconds=offset))
        self.assertEqual(len(w.rows()),1)
        self.assertEqual(w.coverage,dict(start=self.ts,end=self.ts+60,eligible=1,matched=1))
        w=self.window()
        m,v=self.sample(seq=4,stop='12') # Wrong stop for this sequence
        w.add(m,self.now)
        self.assertEqual(w.rows(),[])
        self.assertEqual(w.coverage['eligible'],0)

    def test_origin_uses_departure_and_intermediate_uses_arrival(self):
        w = self.window()
        for offset, seq, stop, lat in [(0, 2, '11', 49.01), (1, 4, '13', 49.03),
                                      (2, 5, '13', 49.03), (3, 10, '14', 49.04)]:
            m, v = self.sample(offset=offset, seq=seq, stop=stop, lat=lat)
            v.trip.direction_id = 1
            w.add(m, self.now+timedelta(seconds=offset))
        self.assertEqual([(r['kind'], r['scheduled']) for r in w.rows()],
                         [(2, self.ts-240), (0, self.ts+60)])

    def test_service_calendar_handles_midnight_and_exceptions(self):
        w = self.window()
        m, v = self.sample(offset=-5*3600, age=120)
        v.trip.trip_id, v.trip.route_id, v.trip.start_date = 'owl', '002', '20261214'
        v.current_stop_sequence = 2
        w.add(m, self.now-timedelta(hours=5))
        row, = w.rows()
        self.assertEqual((row['route'], row['scheduled'], row['seen'], row['kind']),
                         ('N19', self.ts-5*3600, self.ts-5*3600-120, 0))

    def test_never_replace_reported_stop_with_closest_or_use_stale_or_invalid_gps(self):
        for values in [dict(lat=49.0203), dict(lat=float('nan')), dict(lat=49.03),
                       dict(age=-1), dict(age=121), dict(seq=0), dict(seq=4),
                       dict(stop='13', lat=49.03), dict(stop=''), dict(offset=8000)]:
            with self.subTest(values=values):
                w = self.window()
                m, v = self.sample(**values)
                v.current_status = gtfs.VehiclePosition.STOPPED_AT
                v.position.speed = 0
                w.add(m, self.now+timedelta(seconds=values.get('offset', 0)))
                self.assertEqual(w.rows(), [])

    def test_reject_unmatched_trip_and_inactive_service(self):
        for key, value in [('start_date', ''), ('start_date', '20261214'), ('start_date', '20260230'),
                           ('direction_id', 0), ('schedule_relationship', 1), ('start_time', '06:00:00'),
                           ('route_id', '002'), ('trip_id', 'unknown'), ('trip_id', 'flex'),
                           ('trip_id', 'train')]:
            with self.subTest(key=key, value=value):
                w = self.window()
                m, v = self.sample()
                setattr(v.trip, key, value)
                if value == 'train':
                    v.trip.route_id = '003'
                w.add(m, self.now)
                self.assertEqual(w.rows(), [])

    def test_duplicate_static_or_conflicting_live_records(self):
        for edits in [dict(extra_calls='bus,3,12,06:08:30,06:09:00,1,0\n'),
                      dict(extra_stops='12,50012,49.02,-123\n'),
                      dict(extra_trips='bus,day,001,1,99 UBC\n')]:
            with self.subTest(edits=edits):
                w = self.window(**edits)
                w.add(self.sample()[0], self.now)
                self.assertEqual(w.rows(), [])
        w = self.window()
        w.add(self.sample()[0], self.now)
        # The same measurement was reissued in a new feed with inconsistent coordinates.
        w.add(self.sample(offset=30, age=40, lat=49.0201)[0], self.now+timedelta(seconds=30))
        self.assertEqual(w.rows(), [])
