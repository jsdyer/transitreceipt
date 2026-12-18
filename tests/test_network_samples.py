"""Exercise aggregation on synthetic feeds that include stops outside Carvolth."""
from datetime import timedelta
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from google.transit import gtfs_realtime_pb2 as gtfs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import collect
from common import TRANSLINK_NOTICE, date
from network_samples import PATH, Window, empty, verify


class NetworkTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = {
            'routes': {'1001': '099', '1002': 'R5', '1003': 'EXPO'},
            'scope': {'1001': {'route_type': '3'}, '1002': {'route_type': '3'}, '1003': {'route_type': '1'}},
        }
        self.now = date('2026-12-10T14:00:00Z')
        self.ts = int(self.now.timestamp())

    def message(self, offset=0):
        feed = gtfs.FeedMessage()
        feed.header.gtfs_realtime_version = '2.0'
        feed.header.timestamp = self.ts+offset
        return feed

    def point(self, message, target=600, trip='private-trip', route='1001', seq=2, stop='outside'):
        entity = message.entity.add(id=str(len(message.entity)))
        update = entity.trip_update
        update.vehicle.id = 'private-vehicle'
        update.trip.trip_id = trip
        update.trip.route_id = route
        update.trip.start_date = '20261210'
        s = update.stop_time_update.add(stop_id=stop, stop_sequence=seq)
        s.arrival.time = self.ts + target
        return update

    def sample(self, start, offset=60):
        window = Window(self.source)
        for t in [start, start+offset]:
            feed = self.message(t)
            self.point(feed, target=start+600)
            window.add(feed, self.now+timedelta(seconds=t))
        return window

    def test_per_stop_per_run_first_to_last_and_two_minute_boundary(self):
        window = Window(self.source)
        for i, t in enumerate([0, 60, 120]):
            feed = self.message(t)
            for seq, shift in enumerate([-120, -119, 0, 119, 120], 1):
                self.point(feed, seq=seq, target=[600, 1300, 600+shift][i])
            self.point(feed, route='1002', trip='express')
            self.point(feed, route='1003', trip='rail')
            self.point(feed, route='missing', trip='unknown')
            if i == 0:
                self.point(feed, trip='single')
            window.add(feed, self.now+timedelta(seconds=t))
        self.assertEqual(window.counts(), {'99': [1, 1, 3, 1], 'R5': [1, 0, 1, 0]})
        window.save(self.root)
        raw = (self.root / PATH).read_text()
        self.assertNotIn('private', raw)
        self.assertNotIn('outside', raw)
        data = json.loads(raw)
        self.assertEqual(data['source_notice'], TRANSLINK_NOTICE)
        self.assertEqual(data['days'], {'2026-12-10': window.counts()})
        self.assertEqual(verify(data), self.now+timedelta(seconds=120))

    def test_repeated_headers_and_trip_timestamps_do_not_count_twice(self):
        w = Window(self.source)
        for i in [0, 60]:
            feed = self.message()
            self.point(feed)
            w.add(feed, self.now+timedelta(seconds=i))
        self.assertFalse(w.counts())
        w = Window(self.source)
        for i in [0, 60]:
            feed = self.message(i)
            self.point(feed).timestamp = self.ts
            w.add(feed, self.now+timedelta(seconds=i))
        self.assertFalse(w.counts())
        w.save(self.root)
        self.assertFalse((self.root / PATH).exists())

    def test_missing_inconsistent_or_ineligible_updates_are_excluded(self):
        w = Window(self.source)
        for i in [0, 60]:
            feed = self.message(i)
            self.point(feed, trip='repeated', stop='end' if i else 'start')
            self.point(feed, trip='routed', route='1001' if i else '1002')
            self.point(feed, trip='conflict')
            self.point(feed, target=601, trip='conflict')
            self.point(feed, trip='empty-date').trip.ClearField('start_date')
            self.point(feed, trip='invalid-date').trip.start_date = '20261345'
            self.point(feed, trip='missing-seq', seq=0)
            self.point(feed, trip='missing-stop', stop='')
            self.point(feed, trip='delayed').stop_time_update[0].arrival.ClearField('time')
            self.point(feed, trip='skip').stop_time_update[0].schedule_relationship = 1
            self.point(feed, trip='cancelled').trip.schedule_relationship = 3
            self.point(feed, trip='stale').timestamp = self.ts-301
            self.point(feed, trip='future').timestamp = self.ts+200
            self.point(feed, trip='too_far', target=1900)
            self.point(feed, trip='too_near', target=90)
            self.point(feed, trip='deleted')
            feed.entity[-1].is_deleted = True
            self.point(feed, trip='another_day').trip.start_date = '20261209' if i else '20261210'
            w.add(feed, self.now+timedelta(seconds=i))
        self.assertFalse(w.counts())

    def test_calendar_retention_replay_and_overlap(self):
        path = self.root / PATH
        for offset in [0, 0, 59, 600]:
            self.sample(offset).save(self.root)
        self.assertEqual(json.loads(path.read_bytes())['days'], {'2026-12-10': {'99':[2, 0, 2, 0]}})
        self.sample(13*86400).save(self.root)
        self.assertEqual(len(json.loads(path.read_bytes())['days']), 2)
        self.sample(14*86400).save(self.root)
        self.assertEqual(set(json.loads(path.read_bytes())['days']), {'2026-12-23', '2026-12-24'})
        raw = path.read_bytes()
        self.sample(0).save(self.root)
        self.assertEqual(path.read_bytes(), raw)

    def test_metadata_and_counter_constraints(self):
        self.sample(0).save(self.root)
        good = json.loads((self.root / PATH).read_bytes())
        for invalid in (empty(), dict(good, url='unapproved'), dict(good, source_notice=''),
                        dict(good, days={'2026-01-01': {'99':[1, 0, 0, 1]}})):
            with self.assertRaises(ValueError):
                verify(invalid)
        for invalid in ({'99':[2, 0, 1, 0]}, {'99':[1, -1, 2, 0]}, {'99':[True, 1, 0, 0]},
                        {'secret-url':[1, 2, 3, 4]}, {'99':[1, 0, 1, 0, 1]}):
            with self.assertRaises(ValueError):
                verify(dict(good, days={'2026-12-10': invalid}))

    def test_collector_reuses_requests_and_preserves_stop_scope(self):
        config = dict(self.source, name='TransLink', timezone='America/Vancouver', trips='trip-feed',
                      vehicles='vehicle-feed')
        (self.root / 'config.json').write_text(json.dumps({'translink':config}))
        packets, times = [], []
        for delay in (0, 60):
            feed = self.message(delay)
            self.point(feed, target=600+delay*2)
            packets.extend([feed.SerializeToString(), self.message(delay).SerializeToString()])
            times.extend([self.now+timedelta(seconds=delay)]*2)
        with patch.object(collect, 'ROOT', self.root), patch.object(collect, 'capture'), \
             patch.object(collect, 'PositionWindow') as positions, \
             patch.object(collect, 'stop_metadata', return_value={'carvolth':{}}), \
             patch.object(collect, 'download', side_effect=packets) as download, \
             patch.object(collect, 'now', side_effect=times), patch.object(collect.time, 'sleep'), \
             patch.object(collect, 'save') as archive, patch.object(collect, 'status'), \
             patch.object(collect, 'refresh_stop_schedule') as refresh, \
             patch('laval.refresh') as laval_refresh, \
             patch.object(sys, 'argv', ['collect.py', '--samples', '2']):
            positions.return_value.rows.return_value = []
            collect.main()
        laval_refresh.assert_called_once_with(decoder=collect.feed)
        self.assertEqual(positions.return_value.add.call_count, 2)
        self.assertEqual(download.call_count, 4)
        archive.assert_not_called()
        refresh.assert_called_once()
        self.assertEqual(json.loads((self.root / PATH).read_bytes())['days'],
                         {'2026-12-10': {'99': [1, 0, 0, 1]}})
