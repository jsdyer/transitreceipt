import gzip
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from import_gaps import EDITION, ROOT, match


class GapTests(unittest.TestCase):
    def test_published_evidence_rejoins_the_immutable_receipts(self):
        data = json.loads((ROOT/'web/gaps/halifax.json').read_bytes())
        planned = {r['target']: r['planned'] for r in data['rows']}
        self.assertEqual(len(planned), 637)
        self.assertEqual(data['source']['sha256'], EDITION)
        files = {row[k] for row in data['rows'] for k in ('forecast', 'observation') if k in row}
        receipts = [(name, json.loads(gzip.decompress((ROOT/name).read_bytes()))) for name in sorted(files)]
        rows, _ = match(planned, receipts)
        self.assertEqual(rows, data['rows'])
        for window, polls in data['polls'].items():
            self.assertTrue(window and polls)
            self.assertEqual(polls, sorted(set(polls)))

    def test_reject_wrong_edition_direction_and_stale_or_premature_observations(self):
        key = '1|20261209||7285|20'
        point = dict(target=key, route='3', direction_id='1',
                     schedule=dict(value=100, source=dict(sha256=EDITION), approximate=False))
        def seen(item=point, value=120, window='same'):
            forecast = dict(kind='forecast', alerts='same', captured_at='1970-01-01T00:01:00Z', items=[item])
            obs = dict(kind='observation', alerts=window, captured_at='1970-01-01T00:03:10Z',
                       items=[dict(target=key, route='3', method='GPS encounter', value=value)])
            rows, _ = match({key:100}, [('a', forecast), ('b', obs), ('c', obs)])
            return rows[0].get('observation')
        self.assertEqual(seen(), 'b')
        self.assertIsNone(seen(dict(point, direction_id='0')))
        self.assertIsNone(seen(dict(point, schedule=dict(point['schedule'], source={'sha256':'wrong'}))))
        self.assertIsNone(seen(value=60))
        self.assertIsNone(seen(value=69))
        self.assertIsNone(seen(window='other'))
