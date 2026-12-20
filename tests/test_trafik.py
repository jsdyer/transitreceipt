"""Synthetic Timetables examples, with no external traffic."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import trafik
from networks import Failure

NOW = datetime(2026,7,1,8,0,tzinfo=timezone.utc)
AT = int(NOW.timestamp())


def departure(**edits):
    return dict(scheduled='2026-07-01T10:05:00',realtime='2026-07-01T10:05:00',
                is_realtime=False,canceled=False,route=dict(name='Regional',designation='12',
                direction='Malmö',destination=dict(name='Malmö central'))) | edits


def feed(*rows):
    return dict(timestamp='2026-07-01T10:00:00',query=dict(query='740000002'),departures=rows)


class TimetableTests(unittest.TestCase):
    def checked(self, payload):
        with patch.object(trafik,'download',return_value=json.dumps(payload).encode()) as download:
            result=trafik.fetch('sample-credential',NOW)
            download.assert_called_once()
            self.assertEqual(download.call_args.args[0],
                             'https://realtime-api.trafiklab.se/v1/departures/740000002?key=sample-credential')
            return result

    def test_repeated_scheduled_time_does_not_imply_a_prediction(self):
        report=self.checked(feed(departure(), departure(canceled=True),
                                 departure(is_realtime=True,realtime='2026-07-01T10:04:30'),
                                 departure(scheduled='2026-07-01T11:00:01')))
        self.assertEqual(report['issuedAt'],'2026-07-01T08:00:00Z')
        self.assertEqual(report['rows'],[
            dict(line='12',destination='Malmö',scheduled=AT+300,expected=AT+270,realtime=True),
            dict(line='12',destination='Malmö',scheduled=AT+300,expected=None,realtime=False)])

    def test_empty_and_true_zero_delay(self):
        self.assertEqual(self.checked(feed())['rows'],[])
        self.assertEqual(len(self.checked(feed(*[departure() for _ in range(96)]))['rows']),80)
        row=self.checked(feed(departure(is_realtime=True)))['rows'][0]
        self.assertEqual(row['expected'],row['scheduled'])

    def test_dst_gaps_and_repeated_hours(self):
        with self.assertRaises(ValueError):
            trafik.local_time('2026-03-29T02:05:00',0)
        for hour in (0,1):
            stamp=int(datetime(2026,10,25,hour,5,tzinfo=timezone.utc).timestamp())
            self.assertEqual(trafik.local_time('2026-10-25T02:05:00',stamp),stamp)

    def test_delayed_departure_in_repeated_fall_hour(self):
        now=datetime(2026,10,25,1,2,tzinfo=timezone.utc)
        data=feed(departure(is_realtime=True, scheduled='2026-10-25T02:52:00',
                            realtime='2026-10-25T02:12:00',delay=1200))
        data['timestamp']='2026-10-25T02:02:00'
        with patch.object(trafik,'download',return_value=json.dumps(data).encode()):
            row=trafik.fetch('sample-credential',now)['rows'][0]
        self.assertEqual(row['expected']-row['scheduled'],1200)

    def test_discard_bad_data_and_credential_echo(self):
        for data in (feed(departure(route={'name':'sample-credential','direction':'Public'})),
                     feed()|dict(query={'query':'123'}), feed(departure(is_realtime='NO')),
                     feed(departure(canceled=None)), feed()|dict(departures=None)):
            with self.assertRaisesRegex(Failure,'^invalid$'):
                self.checked(data)
        with self.assertRaisesRegex(Failure,'^upstream$'):
            self.checked(feed()|dict(timestamp='2026-07-01T09:00:00'))

    def test_safe_errors(self):
        with self.assertRaisesRegex(Failure,'^rejected$'):
            self.checked({'message':'Invalid API key'})
        for error,state in [(Failure('quota'),'quota'),(TimeoutError('secret'),'upstream'),
                            (RuntimeError('secret'),'invalid')]:
            with patch.object(trafik,'download',side_effect=error):
                with self.assertRaisesRegex(Failure,'^'+state+'$') as caught:
                    trafik.fetch('sample-credential',NOW)
                self.assertIsNone(caught.exception.__context__)
