"""Synthetic PRIM Stop Monitoring responses, without live credentials."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import paris
from networks import Failure

NOW = datetime(2026,12,20,9,tzinfo=timezone.utc)
AT = int(NOW.timestamp())


def visit(**fields):
    return dict(MonitoringRef={'value':'STIF:StopPoint:Q:463158:'},
                MonitoredVehicleJourney=dict(LineRef={'value':'STIF:Line::C01374:'},
                DestinationName=[dict(value='Porte de Clignancourt')], MonitoredCall=fields))


def payload(*visits,**other):
    delivery=dict(ResponseTimestamp='2026-12-20T09:00:00Z',Status='true', MonitoredStopVisit=visits)
    return dict(Siri=dict(ServiceDelivery=dict(StopMonitoringDelivery=[delivery|other])))


class ChateletTests(unittest.TestCase):
    def checked(self, data):
        with patch.object(paris,'download',return_value=json.dumps(data).encode()) as download:
            result=paris.fetch('sample-credential',NOW)
            download.assert_called_once()
            url,headers=download.call_args.args[:2]
            self.assertEqual(headers['apikey'],'sample-credential')
            self.assertNotIn('sample-credential',url)
            self.assertTrue(url.endswith('stop-monitoring?MonitoringRef=STIF:StopPoint:Q:463158:'))
            return result

    def test_schedule_unknown_and_expected_only(self):
        result=self.checked(payload(visit(ExpectedDepartureTime='2026-12-20T09:00:40.876Z',
                                          DepartureStatus='onTime')))
        self.assertEqual(result,dict(issuedAt='2026-12-20T09:00:00Z',rows=[
            dict(line='M4',destination='Porte de Clignancourt',scheduled=None,
                 expected=AT+40,realtime=True)]))

    def test_timetable_only_and_shift(self):
        result=self.checked(payload(visit(AimedDepartureTime='2026-12-20T10:09:00+01:00'),
                                    visit(DepartureStatus='cancelled'),
                                    visit(ExpectedArrivalTime='2026-12-20T09:15:00Z'),
                                    visit(ExpectedDepartureTime='2026-12-20T10:00:01Z'),
                                    visit(AimedDepartureTime='2026-12-20T09:05:00Z',
                                          ExpectedDepartureTime='2026-12-20T09:06:00Z')))
        a,b=result['rows']
        self.assertEqual(a['expected']-a['scheduled'],60)
        self.assertEqual(b['scheduled'],AT+540)
        self.assertFalse(b['realtime'])
        self.assertEqual(self.checked(payload())['rows'],[])

    def test_invalid_or_wrong_stop(self):
        for data in (payload(visit()),payload(visit(ExpectedDepartureTime='2026-12-20T09:01:00')),
                     payload(visit()|{'MonitoringRef':{'value':'other'}}),
                     payload(visit(DestinationDisplay=[dict(value='sample-credential')],
                                   ExpectedDepartureTime='2026-12-20T09:06:00Z'))):
            with self.assertRaisesRegex(Failure,'^invalid$'):
                self.checked(data)

    def test_errors(self):
        for data in (payload(Status=False),payload(ResponseTimestamp='2026-12-20T08:50:00Z')):
            with self.assertRaisesRegex(Failure,'^upstream$'):
                self.checked(data)
        with patch.object(paris,'download',side_effect=Failure('rejected')):
            with self.assertRaisesRegex(Failure,'^rejected$') as caught:
                paris.fetch('sample-credential',NOW)
            self.assertIsNone(caught.exception.__context__)
        with self.assertRaisesRegex(Failure,'^quota$'):
            self.checked(dict(error='quota exceeded'))
