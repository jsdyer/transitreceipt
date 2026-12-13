import copy
import io
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import performance
from common import iso,now
from publish_receipts import validate_world

class Timetables(unittest.TestCase):
    def sample(self):
        source=io.StringIO("""Scheduled Time,Deviation,Route Number,Route Name
2026-10-01T05:59:00,61,09,Downtown
2026-10-01T06:00:00,60,09,Downtown
2026-10-01T10:00:00,-300,09,Downtown
2026-10-03T15:00:00,-301,B,Night""")
        return performance.aggregate(source,'2026-10',4)

    def test_local_departure_slots_and_sign(self):
        w=self.sample()
        self.assertEqual(w['days'][0],[1,2,0])
        self.assertEqual(w['days'][2],[0,0,1])
        self.assertEqual(w['routes']['09'][1][:9],[1,0,0,0,1,0,0,1,0])
        self.assertEqual(w['routes']['B'][1][26],1)
        self.assertEqual(performance.parse_edmonton([{'period':'2026-10-01','bus_on_time_performance':'.84'}]),{'2026-10':84})

    def test_failed_quality_checks_reject_replacement(self):
        bad=io.StringIO('scheduled_time,deviation,route_number,route_name\n2026-10-01T18:14:25,,A,Route')
        with self.assertRaises(ValueError):
            performance.aggregate(bad,'2026-10',1)
        with self.assertRaises(ValueError):
            performance.fetch_month('2026-10',dict(url='https://invalid.example/',archive_type='Monthly'))

    def test_backfill_preserves_history_and_reconciles_counts(self):
        available=[dict(period=m,bus_on_time_performance='.8') for m in ('2026-09','2026-10','2026-11')]
        files=[dict(start_date=m,archive_type='Monthly') for m in ('2026-09','2026-10')]
        sample=self.sample()
        result=performance.combine({},available,files,lambda m,f:sample)
        self.assertIn('winnipeg',result['rows'][1])
        self.assertNotIn('winnipeg',result['rows'][2])
        validate_world('web/data/world/performance.json', result)
        request=Mock()
        self.assertIsNone(performance.refresh(result,request))
        request.assert_not_called()
        result['checked']=iso(now()-timedelta(days=2))
        earlier=copy.deepcopy(sample)
        earlier['days'].pop()
        merged=performance.combine(result,available,files,lambda m,f:earlier)
        self.assertEqual(merged['rows'][1],result['rows'][1])
        self.assertIn('winnipeg',merged['rows'][0])
        earlier['days'][0][0] += 1
        with self.assertRaises(ValueError):
            performance.verify(merged)
