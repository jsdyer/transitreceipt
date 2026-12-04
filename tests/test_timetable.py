import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from timetable import Timetable, service_timestamp
from build_data import daily_summary


class TimetableTests(unittest.TestCase):
    def test_gtfs_midnight_and_spring_clock(self):
        stamp = service_timestamp('20260308','25:15:00','America/Halifax')
        self.assertEqual(datetime.fromtimestamp(stamp,timezone.utc).isoformat(),'2026-03-09T04:15:00+00:00')

    def test_exceptions_and_exact_visit(self):
        t = Timetable.__new__(Timetable)
        t.zone = 'UTC'
        t.first, t.last = '20261201', '20261231'
        t.calendar = {}
        t.exceptions = {('S','20261204'):True, ('S','20261205'):False}
        t.trips = {'bus':('1','S')}
        t.times = {('bus','stop','2'):('13:51:00',True)}
        p = dict(target='bus|20261204||stop|2',route='1')
        self.assertTrue(t.match(p)['approximate'])
        for target in ['bus|20261205||stop|2','bus|20261204||stop|3','bus|20261204|11:00:00|stop|2']:
            self.assertIsNone(t.match(dict(p,target=target)))
        self.assertIsNone(t.match(dict(p,route='2')))
        self.assertIsNone(t.match(dict(p,nonstandard_service=True)))

    def test_repeated_predictions_and_unknown_outcomes(self):
        row = dict(entity='a',captured_at='1970-01-01T00:00:00Z',items=[
            dict(target='x',schedule=dict(value=300)),dict(target='y',schedule=dict(value=300))])
        seen = {'a|x':dict(value=240)}
        self.assertEqual(daily_summary([row,row],seen),dict(visits=2,compared=1,early=1,late=0,equal=0,median=-60))
        changed = dict(row,items=[dict(target='x',schedule=dict(value=120))])
        self.assertEqual(daily_summary([row,changed],seen)['compared'],0)
