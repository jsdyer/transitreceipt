import gzip
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from google.transit import gtfs_realtime_pb2 as gtfs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import citybus as city
from networks import Failure


NOW = datetime(2026, 12, 20, 1, tzinfo=timezone.utc)
EPOCH = int(NOW.timestamp())


def feed(version='2.0', lag=0):
    result = gtfs.FeedMessage()
    result.header.gtfs_realtime_version = version
    result.header.timestamp = EPOCH - lag
    return result


def report(message, age=0, coordinates=(50.0, 14.4)):
    row = message.entity.add()
    row.id = 'discard-id-' + str(len(message.entity))
    row.vehicle.vehicle.id = 'discard-vehicle'
    row.vehicle.trip.trip_id = 'discard-trip'
    if coordinates is not None:
        row.vehicle.position.latitude, row.vehicle.position.longitude = coordinates
    if age is not None:
        row.vehicle.timestamp = message.header.timestamp - age
    return row


class CityPositionChecks(unittest.TestCase):
    def test_one_fixed_request_no_retained_rows(self):
        for city_id, domain, path, header in (
            ('prague', 'api.golemio.cz', '/v2/vehiclepositions/gtfsrt/vehicle_positions.pb', 'X-Access-Token'),
            ('washington', 'api.wmata.com', '/gtfs/bus-gtfsrt-vehiclepositions.pb', 'api_key'),
        ):
            m = feed(lag=720)
            for age in (-61, -60, 0, 300, 301, None, m.header.timestamp):
                report(m, age)
            for pos in (None, (0, 0), (91, 12), (50, -190), (float('nan'), 14)):
                report(m, coordinates=pos)
            with self.subTest(city=city_id), patch('citybus.download', return_value=m.SerializeToString()) as get:
                result = city.fetch(city_id, 'test-key', NOW)
                self.assertEqual(result, dict(issuedAt='2026-12-20T00:48:00Z',
                                              total=12, located=7, timed=4, recent=3))
                get.assert_called_once()
                url, headers, limit, _ = get.call_args.args
                self.assertEqual(url, 'https://' + domain + path)
                self.assertEqual(headers, {header: 'test-key', 'Accept-Encoding': 'identity'})
                self.assertLessEqual(limit, 16 * 1024 * 1024)

    def test_quiet_feed_and_age_limits(self):
        for version, lag in (('1.0', -120), ('2.0', 1200)):
            self.assertEqual(city.positions(feed(version, lag).SerializeToString(), NOW)['total'], 0)
        for lag in (-121, 1201):
            with self.assertRaisesRegex(Failure, '^upstream$'):
                city.positions(feed(lag=lag).SerializeToString(), NOW)

    def test_reject_wrong_feed_without_turning_failure_into_empty_sample(self):
        incremental, deleted, other, duplicate, undated = [feed() for _ in range(5)]
        incremental.header.incrementality = gtfs.FeedHeader.DIFFERENTIAL
        report(deleted).is_deleted = True
        other.entity.add(id='1').trip_update.trip.trip_id = 'trip'
        first = report(duplicate)
        report(duplicate).id = first.id
        undated.header.ClearField('timestamp')
        for bad in (incremental, deleted, other, duplicate, undated, feed('0.1')):
            with self.assertRaisesRegex(Failure, '^invalid$'):
                city.positions(bad.SerializeToString(), NOW)

    def test_gzip_limit_and_error_envelopes(self):
        binary = feed().SerializeToString()
        self.assertEqual(city.positions(binary, NOW), city.positions(gzip.compress(binary), NOW))
        with patch('citybus.MAX_BYTES', 128):
            for blob in (b'', b'\x1f\x8b', gzip.compress(b'x' * 1024), b'x' * 129, b'<html></html>'):
                with self.assertRaisesRegex(Failure, '^invalid$'):
                    city.positions(blob, NOW)
        for data, state in ((b'{"message":"Invalid subscription key"}', 'rejected'),
                            (b'{"error":"invalid_token"}', 'rejected'),
                            (b'{"error":"Unauthorized"}', 'rejected'),
                            (b'{"message":"Too many requests"}', 'quota')):
            with self.assertRaisesRegex(Failure, '^' + state + '$'):
                city.positions(data, NOW)

    def test_http_failures_emit_only_a_safe_status(self):
        for code, state in ((401, 'rejected'), (403, 'rejected'), (429, 'quota'), (502, 'upstream')):
            error = HTTPError('https://example.invalid/', code, 'do not expose', {}, None)
            with patch('networks.build_opener') as opener, self.assertRaisesRegex(Failure, '^' + state + '$'):
                opener.return_value.open.side_effect = error
                city.fetch('prague', 'test-only', NOW)
        with patch('citybus.download') as get, self.assertRaisesRegex(Failure, '^rejected$'):
            city.fetch('washington', 'invalid\nheader', NOW)
        get.assert_not_called()
