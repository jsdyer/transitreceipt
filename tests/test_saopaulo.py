"""Simulated Olho Vivo calls only. The test token and reports are synthetic."""
from datetime import datetime, timezone
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from networks import Failure, NoRedirect
import saopaulo as sp

NOW = datetime(2026, 12, 20, 3, 0, 29, tzinfo=timezone.utc)
TEST_KEY = 'test-only&+/?'


def report(prefix, time='2026-12-20T02:59:00Z', coordinates=(-23.5, -46.6)):
    return {'p':prefix, 'ta':time, 'py':coordinates[0], 'px':coordinates[1]}


def sample(*rows, hour='00:00'):
    return {'hr':hour, 'l':[{'qv':len(rows), 'vs':list(rows)}]}


def response(body):
    result = BytesIO(body)
    result.status = 200
    return result


class SaoPauloTests(unittest.TestCase):
    def test_one_session_only_and_data_minimization(self):
        def two_calls():
            return [response(b'true'), response(json.dumps(sample(report(23456))).encode())]
        with patch('saopaulo.build_opener') as build:
            build.return_value.open.side_effect = two_calls() + two_calls()
            result = sp.fetch('saopaulo', TEST_KEY, NOW)
            self.assertEqual(result, dict(issuedAt='2026-12-20T03:00:00Z', total=1, located=1,
                                          timed=1, recent=1))
            sp.fetch('saopaulo', TEST_KEY, NOW)
            first, second = build.call_args_list
            self.assertIsInstance(first.args[0], NoRedirect)
            self.assertIsInstance(first.args[1], HTTPCookieProcessor)
            self.assertIsNot(first.args[1].cookiejar, second.args[1].cookiejar)
            self.assertEqual(build.return_value.open.call_count, 4)
            login, positions = build.return_value.open.call_args_list[:2]
            self.assertEqual(login.args[0].get_method(), 'POST')
            self.assertEqual(login.args[0].full_url,
                             'https://api.olhovivo.sptrans.com.br/v2.1/Login/Autenticar?token=test-only%26%2B%2F%3F')
            self.assertEqual(positions.args[0].get_method(), 'GET')
            self.assertEqual(positions.args[0].full_url,'https://api.olhovivo.sptrans.com.br/v2.1/Posicao')
            self.assertLessEqual(positions.kwargs['timeout'], login.kwargs['timeout'])

    def test_auth_failures_stop_before_lookup(self):
        for reply, state in [(b'false','rejected'),(b'1','invalid'),(b'"true"','invalid'),
                             (b'not-json','invalid'),(b'{"error":"Too many requests"}','quota')]:
            with self.subTest(state=state), patch('saopaulo.build_opener') as build:
                build.return_value.open.return_value = response(reply)
                with self.assertRaisesRegex(Failure, '^'+state+'$'):
                    sp.fetch('saopaulo', TEST_KEY, NOW)
                self.assertEqual(build.return_value.open.call_count,1)
        with patch('saopaulo.build_opener') as build:
            with self.assertRaisesRegex(Failure, '^rejected$'):
                sp.fetch('saopaulo', 'bad\nkey', NOW)
            with self.assertRaisesRegex(Failure, '^invalid$'):
                sp.fetch('prague', TEST_KEY, NOW)
            build.assert_not_called()

    def test_slow_session_shares_one_deadline_without_repeating_login(self):
        for elapsed, allowed in ((54, True), (71, False)):
            with self.subTest(elapsed=elapsed), patch('saopaulo.build_opener') as build, patch('saopaulo.time') as clock:
                clock.monotonic.side_effect = [0, 0, 18, 18, elapsed]
                session = build.return_value
                session.open.side_effect = [response(b'true'), response(json.dumps(sample(report(1))).encode())]
                if allowed:
                    self.assertEqual(sp.fetch('saopaulo', TEST_KEY, NOW)['total'], 1)
                else:
                    with self.assertRaisesRegex(Failure, '^upstream$'):
                        sp.fetch('saopaulo', TEST_KEY, NOW)
                self.assertEqual(session.open.call_count, 2)
                self.assertEqual([c.kwargs['timeout'] for c in session.open.call_args_list], [70, 52])

    def test_network_errors_and_rejection_remain_redacted(self):
        for code, state in [(302,'upstream'), (401,'rejected'), (403,'rejected'), (429,'quota'), (503,'upstream')]:
            http = HTTPError('https://example.invalid/'+TEST_KEY, code, 'private', {}, BytesIO())
            with self.subTest(code=code), patch('saopaulo.build_opener') as build:
                build.return_value.open.side_effect = [response(b'true'), http]
                with self.assertRaisesRegex(Failure, '^'+state+'$'):
                    sp.fetch('saopaulo', TEST_KEY, NOW)
        with patch('saopaulo.build_opener') as build:
            build.return_value.open.side_effect = TimeoutError(TEST_KEY)
            with self.assertRaisesRegex(Failure, '^upstream$'):
                sp.fetch('saopaulo', TEST_KEY, NOW)

    def test_local_midnight_rollover_and_ambiguous_stale_day(self):
        before = sample(report(1,'2026-12-20T02:59:37Z'),hour='23:59')
        self.assertEqual(sp.positions(before,NOW)['issuedAt'], '2026-12-20T02:59:00Z')
        after = sample(report(1), hour='00:00')
        self.assertEqual(sp.positions(after,NOW.replace(hour=2,minute=59))['issuedAt'],
                         '2026-12-20T03:00:00Z')
        for bad in [sample(hour='23:40'), sample(hour='00:03'),
                    sample(report(1,'2026-12-19T03:00:00Z'))]:
            with self.assertRaisesRegex(Failure, '^upstream$'):
                sp.positions(bad, NOW)

    def test_measurement_boundaries_and_bad_coordinates(self):
        rows = [report(1,'2026-12-20T02:55:00Z'),report(2,'2026-12-20T02:54:59Z'),
                report(3,'2026-12-20T03:01:00Z'),report(4,'2026-12-20T03:01:01Z'),
                report(5,None), report(6,'broken'), report(7,'2026-12-19T23:59:13-03:00')]
        for pos in [(None,0),(True,23),(91,0),(0,0),(23,181),(21,float('nan'))]:
            rows.append(report(len(rows)+1, coordinates=pos))
        self.assertEqual(sp.positions(sample(*rows), NOW), dict(issuedAt='2026-12-20T03:00:00Z',
                                                                 total=13,located=7,timed=4,recent=3))

    def test_multiple_lines_distinct_prefixes_and_order_invariance(self):
        one = sample(report(1,'2026-12-20T02:30:00Z'),report(2))
        two = sample(report('00001'),report(3,coordinates=(0,0)))
        one['l'].extend(two['l'])
        result = sp.positions(one,NOW)
        self.assertEqual(result,dict(issuedAt='2026-12-20T03:00:00Z',total=3,located=2,timed=2,recent=2))
        one['l'].reverse()
        self.assertEqual(sp.positions(one,NOW),result)

    def test_partial_malformed_and_empty_results(self):
        self.assertEqual(sp.positions(dict(hr='00:00',l=[]), NOW)['total'],0)
        partial=sample(report(1))
        partial['l'][0]['qv']=2
        for bad in [partial,{},dict(hr='00:00',l={}),sample(hour='25:00'),sample(hour='bad'),
                    sample(report(False)),sample(report(None)),sample(report('x'))]:
            with self.assertRaisesRegex(Failure, '^invalid$'):
                sp.positions(bad, NOW)
        with patch('saopaulo.build_opener') as build, patch('saopaulo.MAX_BYTES', 16):
            build.return_value.open.side_effect=[response(b'true'),response(b' '*100)]
            with self.assertRaisesRegex(Failure, '^invalid$'):
                sp.fetch('saopaulo', TEST_KEY, NOW)
