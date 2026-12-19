from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import portland as p


NOW = datetime(2026, 12, 19, 22, 30, tzinfo=timezone.utc)
MS = int(NOW.timestamp()) * 1000
TOKEN = 'private-test-marker'
KEYS = {p.KEY: TOKEN}


def forecast(**changes):
    row = dict(status='estimated', tripID='trip-a', locid=7747, route=8,
               fullSign='8 To NE Dekum', scheduled=MS+180000, estimated=MS+240000,
               vehicleID='never-published', blockID=272, departed=True)
    return {**row, **changes}


def payload(*arrivals, **changes):
    locations = [dict(id=int(code), desc='SW 6th & Alder' if code == '7747' else 'Other',
                      passengerCode='E') for code in p.STOPS]
    return json.dumps({'resultSet': {'queryTime': MS+504, 'location': locations,
                                    'arrival': arrivals, **changes}}).encode()


class PortlandTests(unittest.TestCase):
    def collect(self, raw):
        with patch.object(p, 'request_data', return_value=raw):
            return p.collect(NOW, KEYS)

    def test_https_one_request_no_position_redirects_or_credentials_in_output(self):
        response = MagicMock(status=200)
        response.read.return_value = payload(forecast())
        with patch.object(p, 'build_opener') as opener:
            execute = opener.return_value.open
            execute.return_value.__enter__.return_value = response
            self.assertEqual(p.collect(NOW, {}), ({'portland': 'missing'}, None))
            state, data = p.collect(NOW, KEYS)
            self.assertIsInstance(opener.call_args.args[0], p.NoRedirect)
            self.assertEqual(execute.call_count, 1)
            url = urlsplit(execute.call_args.args[0].full_url)
            self.assertEqual((url.scheme, url.hostname, url.path),
                             ('https', 'developer.trimet.org', '/ws/v2/arrivals'))
            query = parse_qs(url.query)
            self.assertEqual(query['appID'], [TOKEN])
            self.assertEqual(query['locIDs'], [','.join(p.STOPS)])
            self.assertEqual(query['showPosition'], ['false'])
            self.assertEqual(query['minutes'], ['60'])
        self.assertEqual(state, {'portland': 'ok'})
        self.assertEqual(data, dict(issuedAt='2026-12-19T22:30:00Z', total=1, rows=[dict(
            route='8', stop='SW 6th & Alder', towards='8 To NE Dekum',
            scheduled=MS//1000+180, forecast=MS//1000+240)]))

    def test_only_comparable_arrivals(self):
        rows = [forecast(tripID=status, status=status)
                for status in ('scheduled', 'delayed', 'canceled')]
        rows.extend(forecast(tripID=key, **{key: True}) for key in
                    ('dropOffOnly', 'streetCar', 'nextBusFeed', 'newTrip', 'trackingError'))
        rows.extend([forecast(tripID='past', estimated=MS-1000),
                     forecast(tripID='future', estimated=MS+3601000)])
        self.assertEqual(self.collect(payload(*rows)),
                         ({'portland': 'ok'}, dict(issuedAt='2026-12-19T22:30:00Z', total=0, rows=[])))
        on_time = forecast(estimated=MS+180000)
        self.assertEqual(self.collect(payload(on_time))[1]['total'], 1)

    def test_distinct_trips_and_nearest_first(self):
        later = forecast(locid='7586', estimated=MS+270000)
        earlier = forecast(fullSign=None, shortSign='8 To NE Dekum')
        sample = self.collect(payload(later, earlier, earlier, forecast(tripID=71, estimated=MS+3600000)))[1]
        self.assertEqual(sample['total'], 2)
        self.assertEqual(sample['rows'][0]['stop'], 'SW 6th & Alder')
        self.assertEqual(sample['rows'][1]['forecast'], MS//1000+3600)
        many = self.collect(payload(*(forecast(tripID=i) for i in range(101))))[1]
        self.assertEqual((many['total'], len(many['rows'])), (101, 100))

    def test_reported_milliseconds_and_non_boarding_stop(self):
        source = json.loads(payload(forecast(estimated=str(MS + 60000))))
        self.assertEqual(p.parse(json.dumps(source).encode(), NOW)['rows'][0]['forecast'], MS//1000+60)
        for stop in source['resultSet']['location']:
            if stop['id'] == 7747:
                stop['passengerCode'] = 'A'
        self.assertEqual(p.parse(json.dumps(source).encode(), NOW)['total'], 0)

    def test_age_schema_and_leaks_fail_closed(self):
        for stamp in (MS-301000, MS+121000):
            self.assertEqual(self.collect(payload(queryTime=stamp)), ({'portland': 'upstream'}, None))
        for raw in (b'<html>', b'{}', b'{"resultSet":{}}', payload(location=[]), payload(arrival=None),
                    payload(forecast(scheduled=None)), payload(forecast(status='unknown')),
                    payload(forecast(estimated=MS//1000)), payload(forecast(fullSign=TOKEN)),
                    payload(forecast(fullSign='https://example.org/private'))):
            self.assertEqual(self.collect(raw), ({'portland': 'invalid'}, None))

    def test_http_and_embedded_failures_never_echo_key(self):
        output = StringIO()
        with redirect_stderr(output), redirect_stdout(output):
            for message, expected in [('Invalid appID', 'rejected'),
                                      ('Request limit exceeded for appId', 'quota'),
                                      ('Service temporarily unavailable', 'upstream')]:
                raw = payload(errorMessage={'content': message+' '+TOKEN})
                self.assertEqual(self.collect(raw), ({'portland': expected}, None))
            for code, expected in [(400, 'rejected'), (401, 'rejected'), (403, 'rejected'),
                                   (429, 'quota'), (503, 'upstream'), (302, 'upstream')]:
                with patch.object(p, 'build_opener') as opener:
                    opener.return_value.open.side_effect = HTTPError(
                        TOKEN, code, TOKEN, {}, BytesIO(b'Invalid application ID'))
                    self.assertEqual(p.collect(NOW, KEYS), ({'portland': expected}, None))
            for exc, status in ((TimeoutError(TOKEN), 'upstream'), (ValueError(TOKEN), 'invalid')):
                with patch.object(p, 'request_data', side_effect=exc):
                    self.assertEqual(p.collect(NOW, KEYS), ({'portland': status}, None))
        self.assertEqual(output.getvalue(), '')
