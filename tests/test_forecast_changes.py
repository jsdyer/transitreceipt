from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from common import TRANSLINK_NOTICE
from forecast_changes import write_changes


class ForecastChangesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        (self.directory / 'days').mkdir()
        self.rows = defaultdict(list)
        # Ten minutes before local midnight at a TransLink stop.
        self.start = int(datetime(2026, 12, 10, 6, 50, tzinfo=timezone.utc).timestamp())

    def save(self, target, after, eta, route='555', entity='translink:11799', uid=None):
        at = datetime.fromtimestamp(self.start + after, timezone.utc)
        row = dict(id=uid or f'{target}-{after}', entity=entity, captured_at=at.isoformat(),
                   items=[dict(target=target, route='20667', public_route=route, value=self.start+eta)])
        self.rows[entity].append(row)
        return row

    def build(self):
        agencies = {}
        for entity, rows in self.rows.items():
            agency, _ = entity.split(':')
            zone = 'Etc/GMT+7' if agency == 'translink' else 'America/Halifax'
            info = agencies.setdefault(agency, dict(name=agency.title(), timezone=zone, stops={}))
            days = defaultdict(list)
            for row in rows:
                local = datetime.fromisoformat(row['captured_at']).astimezone(ZoneInfo(zone))
                days[local.date().isoformat()].append(row)
            stop = info['stops'][entity] = dict(name=f'Stop {entity}', days=[])
            for day, saved in sorted(days.items(), reverse=True):
                path = f'days/{entity.replace(":", "-")}-{day}.json'
                stop['days'].append(dict(day=day, file=path))
                (self.directory / path).write_text(json.dumps(dict(receipts=saved[::-1])))
        (self.directory / 'browse.json').write_text(json.dumps(dict(agencies=agencies)))
        write_changes(self.directory)
        return json.loads((self.directory / 'forecast-changes.json').read_bytes())

    def test_midnight_is_one_visit_and_link_points_to_last_capture(self):
        target = '741|20261209||11799|1'
        self.save(target, 0, 900)
        self.save(target, 60, 1020)
        self.save(target, 620, 1060, uid='last')
        data = self.build()
        self.assertEqual(data['source_notice'], TRANSLINK_NOTICE)
        city = data['agencies']['translink']
        route = city['routes']['555']
        self.assertEqual(set(city['routes']), {'555'})
        for group in (city, route, city['stops']['translink:11799'], route['stops']['translink:11799']):
            self.assertEqual((group['total'], group['earlier'], group['later']), (1, 0, 1))
            self.assertEqual((group['from'], group['to']), ('2026-12-09', '2026-12-10'))
            self.assertEqual(group['examples'], [dict(
                route='555', entity='translink:11799', target=target, receipt='last',
                day='2026-12-10', count=3, same=False,
                first=dict(at=self.start, eta=self.start+900),
                last=dict(at=self.start+620, eta=self.start+1060))])

    def test_changes_use_eta_in_seconds_not_countdown_or_largest_movement(self):
        for delta in (-120, -119, 0, 119, 120):
            self.save(str(delta), 0, 900)
            self.save(str(delta), 240, 900+delta)
        self.save('changed-back', 0, 900)
        self.save('changed-back', 120, 1250)
        self.save('changed-back', 360, 900)
        city = self.build()['agencies']['translink']
        self.assertEqual((city['total'], city['earlier'], city['later']), (6, 1, 1))
        self.assertEqual([e['target'] for e in city['examples']], ['120', '-120', '0'])
        self.assertTrue(city['examples'][-1]['same'])

    def test_exclude_single_checks_and_conflicts_do_not_overcount_copies(self):
        self.save('single', 0, 900)
        self.save('single', 0, 900, uid='copy')
        self.save('changed-route', 0, 900)
        self.save('changed-route', 60, 1050, route='501')
        self.save('bad', 0, 900)
        self.save('bad', 60, 1050)
        self.save('bad', 60, 1051, uid='different-estimate')
        self.save('reused-id', 0, 900, uid='reused')
        self.save('reused-id', 60, 900, uid='reused')
        self.save('expired', 0, 900)
        self.save('expired', 120, 120)
        self.save('expired', 240, 920)
        for sec in (0, 60):
            self.save('unlabelled', sec, 900, route=None)
            self.save('valid', sec, 900)
        self.save('valid', 60, 900, uid='copy-b')
        self.save('valid', 60, 900, uid='copy-a')
        city = self.build()['agencies']['translink']
        self.assertEqual(city['total'], 1)
        self.assertEqual(city['examples'][0]['target'], 'valid')
        self.assertEqual(city['examples'][0]['count'], 2)
        self.assertEqual(city['examples'][0]['receipt'], 'copy-a')

    def test_keep_stops_separate_and_use_halifax_route_number(self):
        for entity in ('halifax:6107', 'halifax:6106'):
            for sec in (0, 60):
                item = self.save('A', sec, 810, entity=entity, route=None)['items'][0]
                item['route'] = '9B'
        for sec in (0, 60):
            self.save('B', sec, 1020, route='10C', entity='halifax:6107')
        data = self.build()
        self.assertNotIn('source_notice', data)
        city = data['agencies']['halifax']
        self.assertEqual(city['total'], 3)
        self.assertEqual(city['stops']['halifax:6107']['total'], 2)
        self.assertEqual(city['routes']['9B']['total'], 2)
        self.assertEqual(city['routes']['9B']['stops']['halifax:6107']['total'], 1)

    def test_empty_stop_has_no_fictitious_date_or_examples(self):
        self.save('single', 0, 900)
        city = self.build()['agencies']['translink']
        for group in (city, city['stops']['translink:11799']):
            self.assertEqual(group['total'], 0)
            self.assertEqual(group['examples'], [])
            self.assertIsNone(group['from'])
            self.assertIsNone(group['to'])
