import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from build_data import browse


class HistoryTests(unittest.TestCase):
    def test_archive_keeps_empty_windows_and_links_a_later_sighting(self):
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp)
            (output/'alerts').mkdir()
            agency={'demo':dict(name='Demo',timezone='UTC')}
            saved='2026-12-08T12:00:00Z'
            import datetime
            at=int(datetime.datetime.fromisoformat(saved).timestamp())
            point=dict(target='trip|20261208||5|1',route='7',value=at+60)
            rows=[dict(id='a',entity='demo',kind='alerts',captured_at=saved,items=[]),
                  dict(id='b',entity='demo:5',kind='forecast',label='Demo · Main',file='b.gz',source_url='https://example.org',
                       captured_at=saved,alerts='a',items=[point]),
                  dict(id='c',entity='demo:5',kind='observation',file='c.gz',items=[dict(point,value=at+80)])]
            browse(rows,agency,output,{},output/'timetables')
            self.assertEqual(json.loads((output/'alerts/index.json').read_text())['demo'][0]['count'],0)
            visit=json.loads((output/'alerts/a.json').read_text())['visits'][0]
            self.assertEqual((visit['receipt'],visit['seen'],visit['at'],visit['day']),('b',True,at+80,'2026-12-08'))
            self.assertEqual(json.loads((output/'days/demo-5-2026-12-08.json').read_text())['receipts'][0]['alerts'],'a')
