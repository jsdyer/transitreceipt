from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from google.transit import gtfs_realtime_pb2 as gt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import citybus
from networks import Failure, NoRedirect


NOW = datetime(2026, 12, 20, 4, tzinfo=timezone.utc)
SECRET = 'temporary-test-input'


def feed(version, offset=0):
    msg = gt.FeedMessage()
    msg.header.gtfs_realtime_version = version
    msg.header.timestamp = int(NOW.timestamp()) + offset
    for i, age in enumerate((12, 300, 301, None)):
        vehicle = msg.entity.add(id=str(i)).vehicle
        vehicle.vehicle.id = 'never-retain-this'
        vehicle.position.latitude = -36.85
        vehicle.position.longitude = 174.76
        if age is not None:
            vehicle.timestamp = msg.header.timestamp - age
    return msg.SerializeToString()


class TestOceanic(TestCase):
    def test_single_header_authenticated_feed_and_only_aggregates_saved(self):
        cases = [
            ('auckland', '2.0', 'https://api.at.govt.nz/realtime/legacy/vehiclelocations',
             {'ocp-apim-subscription-key': SECRET, 'accept': 'application/x-protobuf'}),
            ('sydney', '1.0', 'https://api.transport.nsw.gov.au/v1/gtfs/vehiclepos/buses',
             {'authorization': 'apikey ' + SECRET})
        ]
        for city, version, url, expected in cases:
            with self.subTest(city=city), patch('networks.build_opener') as opener:
                response = BytesIO(feed(version))
                response.status = 200
                opener.return_value.open.return_value = response
                result = citybus.fetch(city, SECRET, NOW)
                self.assertIsInstance(opener.call_args.args[0], NoRedirect)
                opener.return_value.open.assert_called_once()
                request = opener.return_value.open.call_args.args[0]
                self.assertEqual(request.full_url, url)
                headers = {k.lower(): v for k, v in request.header_items() if k.lower() != 'user-agent'}
                self.assertEqual(headers, {'accept-encoding': 'identity', **expected})
                self.assertEqual(result, dict(issuedAt='2026-12-20T04:00:00Z',
                                              total=4, located=4, timed=3, recent=2))

    def test_gateway_errors_distinguish_quota_from_access(self):
        for code, body, expected in ((400, 'Invalid API key', 'rejected'),
                                     (403, 'Quota exceeded', 'quota')):
            with self.subTest(code=code), patch('networks.build_opener') as opener:
                opener.return_value.open.side_effect = HTTPError('https://example.org/', code, SECRET,
                                                                 {}, BytesIO((body + SECRET).encode()))
                with self.assertRaises(Failure) as error:
                    citybus.fetch('sydney', SECRET, NOW)
                self.assertEqual(str(error.exception), expected)

    def test_malformed_or_cross_provider_requests_never_leave_the_runner(self):
        with patch('citybus.download') as lookup:
            for city, key in (('other', SECRET), ('sydney', 'apikey ' + SECRET),
                              ('auckland', SECRET + '\r\nOther: field'), ('sydney', '')):
                with self.assertRaises(Failure):
                    citybus.fetch(city, key, NOW)
            lookup.assert_not_called()

    def test_reject_old_feeds_and_suppress_untrusted_errors(self):
        with patch('citybus.download', return_value=feed('2.0', -1201)):
            with self.assertRaises(Failure):
                citybus.fetch('auckland', SECRET, NOW)
        with patch('citybus.download', side_effect=ValueError(SECRET)):
            with self.assertRaisesRegex(Failure, '^upstream$'):
                citybus.fetch('sydney', SECRET, NOW)
