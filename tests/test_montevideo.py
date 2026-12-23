"""Offline checks for the municipal OAuth pair and bus-report privacy boundary."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from networks import Failure, NoRedirect
import montevideo as mvd
import signals

NOW = datetime(2026, 12, 23, 3, 0, tzinfo=timezone.utc)
PAIR = ('test-only-ID', 'test-only+&=%')
AUTH = {'access_token':'synthetic-only', 'token_type':'Bearer'}
EMPTY = dict(status='pending', checkedAt=None, lastSuccessAt=None, sample=None)


def row(at='2026-12-23T02:59:00.00Z', point=None):
    return {'busId':'synthetic-vehicle', 'timestamp':at, 'line':'synthetic-route',
            'location':{'type':'Point','coordinates':point if point is not None else [-56.2, -34.9]}}


def response(obj):
    body = BytesIO(json.dumps(obj).encode())
    body.status = 200
    return body


class MontevideoTests(unittest.TestCase):
    def test_two_requests_kept_separate_and_only_counts_survive(self):
        with patch('montevideo.build_opener') as build:
            build.return_value.open.side_effect = [response(AUTH), response([row()])]
            sample = mvd.fetch('montevideo', PAIR, NOW)
            self.assertEqual(sample, dict(issuedAt=None, total=1, located=1, timed=1, recent=1))
            self.assertIsInstance(build.call_args.args[0], NoRedirect)
            login, buses = [call.args[0] for call in build.return_value.open.call_args_list]
            self.assertEqual(login.full_url, mvd.TOKEN)
            self.assertIsNone(login.get_header('Authorization'))
            self.assertEqual(parse_qs(login.data.decode()), dict(client_id=[PAIR[0]], client_secret=[PAIR[1]],
                                                                 grant_type=['client_credentials']))
            self.assertIsNone(buses.data)
            self.assertEqual(buses.full_url, mvd.BUSES)
            self.assertEqual(buses.get_header('Authorization'), 'Bearer synthetic-only')

    def test_missing_or_malformed_pair_never_contacts_provider(self):
        with patch('montevideo.build_opener') as build:
            for pair, state in [((None,PAIR[1]),'missing'), ((PAIR[0],''),'missing'),
                                ((PAIR[0],'malformed\n'),'rejected')]:
                result = signals.collect('montevideo', pair, NOW, EMPTY, mvd.fetch)
                self.assertEqual(result['status'], state)
            build.assert_not_called()

    def test_failure_preserves_counts_and_redacts_errors(self):
        good = signals.collect('montevideo', PAIR, NOW.replace(hour=2), EMPTY,
                               lambda *_: mvd.positions([row()], NOW))
        for code, state in [(302,'upstream'), (400,'rejected'), (401,'rejected'),
                            (403,'rejected'), (429,'quota'), (502,'upstream')]:
            failure = HTTPError('https://example.invalid/',code,'synthetic-only',{},
                                BytesIO(b'{"error":"invalid_client"}'))
            with self.subTest(code=code), patch('montevideo.build_opener') as build:
                build.return_value.open.side_effect = [failure] if code == 400 else [response(AUTH),failure]
                failed = signals.collect('montevideo', PAIR, NOW, good, mvd.fetch)
                self.assertEqual(failed['status'], state)
                self.assertEqual(failed['sample'], good['sample'])
                self.assertEqual(failed['lastSuccessAt'], good['checkedAt'])
                self.assertNotIn('synthetic', json.dumps(failed))

    def test_unknown_login_shapes_stop_before_buses(self):
        for payload in ({}, [], {'access_token':'bad\nheader'},dict(AUTH,token_type='other')):
            with patch('montevideo.build_opener') as build:
                build.return_value.open.return_value = response(payload)
                with self.assertRaisesRegex(Failure, '^invalid$'):
                    mvd.fetch('montevideo', PAIR, NOW)
                self.assertEqual(build.return_value.open.call_count,1)

    def test_reference_time_coordinates_and_boundaries(self):
        rows = [row('2026-12-23T02:55:00Z'),row('2026-12-23T02:54:59.999Z'),
                row('2026-12-23T03:01:00Z'),row('2026-12-23T03:01:00.001Z'),
                row('2026-12-22T23:58:00-03:00'),row(None),row('bad')]
        for point in ([0,0],[True,0],[-181,0],[0,91],[],[float('nan'),-34.9]):
            rows.append(row(point=point))
        self.assertEqual(mvd.positions(rows, NOW),dict(issuedAt=None,total=13,located=7,timed=4,recent=3))
        self.assertEqual(mvd.positions([], NOW),dict(issuedAt=None,total=0,located=0,timed=0,recent=0))
        self.assertEqual(mvd.positions([row('2026-12-23T02:40:00Z')],NOW)['recent'],0)
        with self.assertRaisesRegex(Failure, '^upstream$'):
            mvd.positions([row('2026-12-23T02:39:59Z')],NOW)
        for bad in ({},[{'message':'error'}],[row(),None],[row('bad')], [row(point=[0,0])]):
            with self.assertRaisesRegex(Failure, '^invalid$'):
                mvd.positions(bad,NOW)

    def test_previous_edition_checks_only_montevideo_on_push_and_flags_denial(self):
        at = '2026-12-22T04:00:00Z'
        saved = {city:dict(status='ok',checkedAt=at,lastSuccessAt=at,
                           sample=dict(checkedAt=at,issuedAt=at,total=5,located=4,timed=3,recent=2))
                 for city in signals.KEYS if city != 'montevideo'}
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            data = temp / 'signals.json'
            data.write_text(json.dumps(saved))
            env = dict(zip(signals.KEYS['montevideo'], PAIR))
            env.update(GITHUB_EVENT_NAME='push', GITHUB_OUTPUT=str(temp / 'output'))
            with patch.dict('os.environ',env,clear=True), patch('signals.FILE',data), \
                    patch('montevideo.fetch',side_effect=Failure('rejected')) as fetch, \
                    patch('citybus.fetch') as city, patch('saopaulo.fetch') as sp, redirect_stdout(StringIO()) as log:
                signals.main()
                fetch.assert_called_once()
                city.assert_not_called()
                sp.assert_not_called()
                self.assertIn('montevideo rejected', log.getvalue())
                self.assertNotIn('test-only', log.getvalue())
            new = signals.read(data)
            self.assertEqual((temp / 'output').read_text().strip(), 'failed=true')
            self.assertEqual(new.pop('montevideo')['status'],'rejected')
            self.assertEqual(new,saved)
            with self.assertRaises(ValueError):
                signals.verify(saved | {'montevideo':saved['prague']})
