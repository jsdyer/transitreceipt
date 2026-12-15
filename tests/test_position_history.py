"""Exercise the private-to-public boundary for the rolling TransLink board."""
from datetime import timedelta
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from common import TRANSLINK_NOTICE, date, iso
import position_history as history
from publish_receipts import WORLD, validate_world


class PositionHistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / history.PATH
        self.now = date('2026-12-15T13:02:38Z')
        self.ts = int(self.now.timestamp())

    def visit(self, digit='a', **overrides):
        row = dict(route='99', stop='11606', code='50913', direction='0',
                   scheduled=self.ts-90, seen=self.ts-30, kind=0, key=digit*20)
        return dict(row, **overrides)

    def read(self):
        return json.loads(self.path.read_bytes())

    def test_earliest_report_wins_and_replays_do_not_rewrite_the_file(self):
        self.assertFalse(history.save([], self.now, self.root))
        self.assertFalse(self.path.exists())
        self.assertTrue(history.save([self.visit()], self.now, self.root))
        earlier = self.visit(seen=self.ts-65)
        other = self.visit('b', seen=self.ts-15)
        checked = self.now + timedelta(minutes=1)
        self.assertTrue(history.save([earlier, other], checked, self.root))
        self.assertTrue(history.save([self.visit()], checked+timedelta(minutes=1), self.root))
        self.assertEqual([r[5] for r in self.read()['visits']], [self.ts-65, self.ts-15])
        before = self.path.read_bytes()
        for check in (checked, checked+timedelta(minutes=1)):
            self.assertFalse(history.save([self.visit('c')], check, self.root))
            self.assertEqual(self.path.read_bytes(), before)

    def test_retains_seven_vancouver_calendar_days_including_midnight(self):
        # 07:00 UTC is local midnight. At 06:59:59 UTC, it is still December 14.
        boundary = int(date('2026-12-09T07:00:00Z').timestamp())
        old = self.visit(seen=boundary-1, scheduled=boundary)
        edge = self.visit('b', seen=boundary, scheduled=boundary)
        history.save([old, edge], date('2026-12-15T06:59:59Z'), self.root)
        self.assertEqual(len(self.read()['visits']), 2)
        history.save([self.visit('c')], self.now, self.root)
        self.assertEqual([r[5] for r in self.read()['visits']], [boundary, self.ts-30])

    def test_size_limit_keeps_newest_visits_after_deduplication(self):
        with patch.object(history, 'MAX_ROWS', 2):
            history.save([self.visit(), self.visit('b', seen=self.ts-10)], self.now, self.root)
            history.save([self.visit('c', seen=self.ts)], self.now+timedelta(seconds=1), self.root)
            self.assertEqual([r[-1] for r in self.read()['visits']], ['b'*20, 'c'*20])

    def test_rejects_invalid_identifiers_times_and_flags_without_replacing_good_data(self):
        history.save([self.visit()], self.now, self.root)
        before = self.path.read_bytes()
        for invalid in (dict(route='../99'), dict(stop=''), dict(code='1234'),
                        dict(direction='2'), dict(key='vehicle-id'), dict(kind=4),
                        dict(kind=True), dict(scheduled=float(self.ts)), dict(seen=True),
                        dict(seen=self.ts+2), dict(scheduled=self.ts-30-7201),
                        dict(seen=self.ts-7*86400, scheduled=self.ts-7*86400)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                history.save([self.visit('b', **invalid)], self.now+timedelta(seconds=1), self.root)
            self.assertEqual(self.path.read_bytes(), before)

    def test_publication_rejects_private_fields_bad_dates_duplicates_and_missing_notice(self):
        path = history.PATH.as_posix()
        self.assertIn(path, WORLD)
        history.save([self.visit()], self.now, self.root)
        data = self.read()
        self.assertEqual(validate_world(path, data), self.now)
        rows = data['visits']
        for invalid in (dict(data, source_notice=''), dict(data, checked='invalid'),
                        dict(data, checked=self.now.isoformat()), dict(data, visits=[]),
                        dict(data, visits=rows+rows), dict(data, latitude=49.2),
                        dict(data, visits=[rows[0]+['private-vehicle']])):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_world(path, invalid)

    def test_split_only_publishes_stop_times_and_flags_with_source_credit(self):
        stage = self.root / 'web'
        folder = self.path.parent / 'positions'
        history.split(stage)
        self.assertFalse(folder.exists())
        history.save([self.visit(latitude=49.24111, longitude=-122.55555, vehicle='private-id'),
                      self.visit('b', seen=self.ts-10, kind=1),
                      self.visit('c', route='555', stop='11799', code='61717',
                                 direction='1', kind=2)], self.now, self.root)
        self.assertEqual(self.read()['source_notice'], TRANSLINK_NOTICE)
        self.assertNotIn('private-id', self.path.read_text())
        self.assertNotIn('49.24111', self.path.read_text())
        history.split(stage)
        self.assertFalse(self.path.exists())
        self.assertEqual({p.name for p in folder.iterdir()}, {'index.json', '99.json', '555.json'})
        meta = dict(source_notice=TRANSLINK_NOTICE, checked=iso(self.now))
        self.assertEqual(json.loads((folder/'index.json').read_bytes()),
                         dict(meta, routes={'99': 2, '555': 1}, stops=2, first=self.ts-30))
        self.assertEqual(json.loads((folder/'99.json').read_bytes()), dict(meta, route='99', visits=[
            ['11606', '50913', '0', self.ts-90, self.ts-10, 1],
            ['11606', '50913', '0', self.ts-90, self.ts-30, 0],
        ]))
        self.assertEqual(json.loads((folder/'555.json').read_bytes()), dict(meta, route='555', visits=[
            ['11799', '61717', '1', self.ts-90, self.ts-30, 2],
        ]))
