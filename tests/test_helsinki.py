from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import helsinki as h

# 00:30 on the following Helsinki calendar day, still Saturday's transit service.
NOW = datetime(2026, 12, 19, 22, 30, tzinfo=timezone.utc)
BASE = int(datetime(2026, 12, 18, 22, tzinfo=timezone.utc).timestamp())
KEY = 'synthetic-credential'
KEYS = {h.KEY: KEY}


def event(trip='123', offset=600, delay=60, **fields):
    scheduled = int(NOW.timestamp()) - BASE + offset
    record = dict(serviceDay=BASE, scheduledDeparture=scheduled, departureDelay=delay,
                  realtimeDeparture=scheduled+delay, realtime=True, realtimeState='UPDATED',
                  pickupType='SCHEDULED', headsign='Käpylä', stop={'gtfsId': 'HSL:1001'},
                  trip={'gtfsId': 'HSL:'+trip, 'route': {'shortName': '64'}})
    return {**record, **fields}


def payload(*rows):
    return {'data': {
        'railwaySquare': {'gtfsId': 'HSL:1000003', 'name': 'Rautatientori',
                          'stoptimesWithoutPatterns': list(rows)},
        'elielSquare': {'gtfsId': 'HSL:1000002', 'name': 'Elielinaukio',
                        'stoptimesWithoutPatterns': []}
    }}


def fixture(doc, now=NOW):
    return h.collect(now, KEYS, lambda *_: json.dumps(doc).encode())


class HelsinkiTests(unittest.TestCase):
    def test_service_midnight_early_and_equal(self):
        states, sample = fixture(payload(event('late'), event('early',delay=-60), event('same',delay=0)))
        self.assertEqual(states, {'helsinki': 'ok'})
        self.assertEqual(sample['issuedAt'], '2026-12-19T22:30:00Z')
        self.assertEqual(sample['total'], 3)
        self.assertEqual([r['forecast']-r['scheduled'] for r in sample['rows']], [-60, 0, 60])
        expected = int(NOW.timestamp()) + 600
        self.assertEqual(sample['rows'][0], dict(route='64', stop='Rautatientori', towards='Käpylä',
                                                scheduled=expected, forecast=expected-60))

    def test_dst_service_day_and_heads_sign_fallback(self):
        # Helsinki springs forward on March 29. Local noon minus 12 hours
        # gives 21:00 UTC the night before, one hour before local midnight.
        now = datetime(2026, 3, 29, 10, tzinfo=timezone.utc)
        base = int(datetime(2026, 3, 28, 21, tzinfo=timezone.utc).timestamp())
        row = event(headsign=None, serviceDay=base, scheduledDeparture=46840, realtimeDeparture=46900)
        row['trip']['tripHeadsign'] = 'Itäkeskus'
        sample = fixture(payload(row), now)[1]
        self.assertEqual(sample['rows'][0]['forecast'], int(now.timestamp()) + 100)
        self.assertEqual(sample['rows'][0]['towards'], 'Itäkeskus')
        self.assertEqual(fixture(payload(event(serviceDay=BASE+1)))[0], {'helsinki':'invalid'})

    def test_previous_hour_next_hour_and_service_gap(self):
        doc = payload(event('old', -120), event('later', 3700),
                      event('added', realtimeState='ADDED'), event('cancel', realtimeState='CANCELED'),
                      event('plain', realtime=False), event('planned', realtimeState='SCHEDULED'),
                      event('drop', pickupType='NONE'))
        states, sample = fixture(doc)
        self.assertEqual(states['helsinki'], 'ok')
        self.assertEqual(sample['rows'], [])
        self.assertEqual(fixture(payload())[1]['total'], 0)

    def test_one_upcoming_boarding_per_service_trip(self):
        doc = payload(event(), event())
        doc['data']['elielSquare']['stoptimesWithoutPatterns'] = [
            event(offset=150, stop={'gtfsId': 'HSL:2001'})]
        sample = fixture(doc)[1]
        self.assertEqual(sample['total'], 1)
        self.assertEqual(sample['rows'][0]['stop'], 'Elielinaukio')
        self.assertEqual(fixture(payload(event(), event(delay=120))), ({'helsinki': 'invalid'}, None))

    def test_limit_and_sort(self):
        doc = payload(*(event(str(i), i) for i in range(60)))
        doc['data']['elielSquare']['stoptimesWithoutPatterns'] = [
            event(str(i), i) for i in range(60, 120)]
        sample = fixture(doc)[1]
        self.assertEqual((len(sample['rows']), sample['total']), (100,120))
        self.assertEqual(sample['rows'][-1]['forecast'], int(NOW.timestamp()) + 99 + 60)

    def test_fail_closed_on_mixed_or_unsafe_data(self):
        wrong = payload(event())
        wrong['data']['elielSquare']['gtfsId'] = 'WRONG'
        for doc in [wrong, {}, payload(event(headsign=KEY)), payload(event(realtimeDeparture=1)),
                    payload(event(headsign='https://bad.example/')), payload(event(serviceDay=True)),
                    payload(event(departureDelay='60')), payload(event(realtime='yes'))]:
            with self.subTest(doc=doc):
                self.assertEqual(fixture(doc), ({'helsinki': 'invalid'}, None))
        for body in [b'<html>', b'x'*(h.LIMIT+1)]:
            self.assertEqual(h.collect(NOW, KEYS, lambda *_: body), ({'helsinki':'invalid'}, None))

    def test_stale_time(self):
        self.assertEqual(fixture(payload(event(serviceDay=BASE-86400))), ({'helsinki':'upstream'}, None))
        response = io.BytesIO(json.dumps(payload(event())).encode())
        response.headers = {'Date': format_datetime(NOW - timedelta(seconds=360))}
        response.status = 200
        with patch.object(h, 'build_opener') as op:
            op.return_value.open.return_value = response
            self.assertEqual(h.collect(NOW, KEYS), ({'helsinki': 'upstream'}, None))

    def test_graphql_partial_and_http_errors_do_not_leak(self):
        with patch('builtins.print') as logged:
            for code, expected in [('UNAUTHENTICATED','rejected'),('FORBIDDEN','rejected'),
                                   ('RATE_LIMITED','quota'),('INTERNAL_SERVER_ERROR','upstream'),
                                   ('GRAPHQL_VALIDATION_FAILED','invalid')]:
                doc = dict(payload(event()), errors=[{'message':KEY,'extensions':{'code':code}}])
                self.assertEqual(fixture(doc), ({'helsinki': expected}, None))
            for code, expected in [(400,'invalid'),(401,'rejected'),(403,'rejected'),(429,'quota'),(503,'upstream')]:
                with patch.object(h, 'build_opener') as op:
                    op.return_value.open.side_effect = HTTPError(h.ENDPOINT,code,KEY,{},io.BytesIO(KEY.encode()))
                    self.assertEqual(h.collect(NOW, KEYS), ({'helsinki':expected},None))
            logged.assert_not_called()

    def test_header_only_no_redirect(self):
        response = io.BytesIO(json.dumps(payload(event())).encode())
        response.headers = {}
        response.status = 200
        with patch.object(h, 'build_opener') as op:
            self.assertEqual(h.collect(NOW, {}), ({'helsinki':'missing'},None))
            op.assert_not_called()
            op.return_value.open.return_value = response
            self.assertEqual(h.collect(NOW, KEYS)[0], {'helsinki':'ok'})
            self.assertIsInstance(op.call_args.args[0], h.NoRedirect)
            call = op.return_value.open.call_args.args[0]
            self.assertEqual(call.get_method(), 'POST')
            self.assertEqual(call.full_url, 'https://api.digitransit.fi/routing/v2/hsl/gtfs/v1')
            self.assertEqual(call.get_header('Digitransit-subscription-key'), KEY)
            self.assertNotIn(KEY.encode(), call.data)
            self.assertEqual(json.loads(call.data)['query'].count('station(id:'), 2)
