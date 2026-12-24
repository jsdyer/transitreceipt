import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import via


class ViaTest(unittest.TestCase):
    def test_directory(self):
        sample='<a href="/sites/default/files/publications/third-quarter-report-2027/Q3.PDF">Q3</a>'
        self.assertEqual(list(via.reports(sample)),['2027Q3'])
        with self.assertRaises(ValueError):
            via.reports(sample.replace('/sites/','https://example.org/sites/'))
        with self.assertRaises(ValueError):
            via.reports(sample+sample.replace('Q3.PDF','different.pdf'))

    def test_different_columns_for_quarter_and_year(self):
        text="""Quarter ended September 30 2027 2026
Passengers (in thousands) 1,212.3 1,303.3 (91.0) (7.0%) 3,000.0 3,339.8 (339.8) (10.2%)
On-time performance (%) 30 25 – 5 32 31 – 1"""
        records=via.extract('2027Q3',text)
        self.assertEqual([r['value'] for r in records],[1212.3,3000,30,32])
        for bad in (text.replace('2027','2028'),text.replace('30 25','1000 25'),text.replace('30 25','30'),text+text):
            with self.assertRaises(ValueError):via.extract('2027Q3',bad)

    def test_all_editions_keep_original_sources_and_pages(self):
        status=json.loads((via.DEST/'status.json').read_bytes())
        for h in status['history']:
            raw=(via.DEST/'archive'/(h['sha256']+'.json')).read_bytes()
            self.assertEqual(via.digest(raw),h['sha256'])
            bundle=json.loads(raw)
            self.assertEqual(via.merge(bundle['sources']),bundle['rows'])
            self.assertEqual(len(bundle['rows']),h['count'])
            for key,report in bundle['sources'].items():
                self.assertTrue(report['url'].startswith('https://corpo.viarail.ca/'))
                self.assertTrue(all(obs['page']>0 for obs in report['observations']))
        self.assertEqual(len(via.read(status,via.DEST)),status['reports'])

    def test_archived_baseline(self):
        initial=json.loads((via.DEST/'status.json').read_bytes())['history'][0]
        sources=via.read({'history':[initial]},via.DEST)
        reports={(r['year'],r['q']):r for r in via.merge(sources)}
        latest=reports[(2026,3)]
        self.assertEqual(latest['quarter']['ontime']['n'],25)
        self.assertEqual(latest['ytd']['ontime']['n'],31)
        self.assertEqual(latest['quarter']['passengers']['n'],1303.3)
        self.assertEqual(reports[(2025,4)]['quarter']['ontime']['n'],42)
        self.assertNotIn('ontime',reports[(2018,4)]['quarter'])
        self.assertEqual(reports[(2019,4)]['quarter']['ontime']['source'],'2020Q4')

    def test_inconsistent_passenger_column_rejected(self):
        status=json.loads((via.DEST/'status.json').read_bytes())
        sources=via.read(status,via.DEST)
        for obs in sources['2026Q3']['observations']:
            if obs['field']=='passengers' and obs['scope']=='ytd':obs['value']=1303.3
        with self.assertRaisesRegex(ValueError,'diverge'):via.merge(sources)

    def test_repeat_and_failed_capture_keep_original(self):
        from datetime import datetime, timezone
        from tempfile import TemporaryDirectory
        import shutil
        now=datetime(2026,12,25,tzinfo=timezone.utc)
        with TemporaryDirectory() as folder:
            out=Path(folder)
            initial=json.loads((via.DEST/'status.json').read_bytes())['history'][0]
            status=dict(history=[initial],latest=initial['latest'])
            (out/'status.json').write_bytes(via.encoded(status))
            (out/'archive').mkdir()
            shutil.copy(via.DEST/'archive'/(initial['sha256']+'.json'),out/'archive')
            original=via.read(status,out)
            directory=''.join(f'<a href="{s["url"]}">report</a>' for s in original.values())
            # A directory check with unchanged PDF hashes keeps one saved edition.
            from unittest.mock import patch
            pdfs={s['url']:s['sha256'] for s in original.values()}
            digest=via.digest
            def sample_hash(raw):
                return pdfs[raw[5:].decode()] if raw.startswith(b'%PDF-') else digest(raw)
            with patch.object(via,'digest',sample_hash):
                via.capture(directory,now,lambda url:b'%PDF-'+url.encode(),out)
            current=(out/'status.json').read_bytes()
            self.assertEqual(json.loads(current)['history'],status['history'])
            with self.assertRaisesRegex(ValueError,'not a PDF'):
                via.capture(directory,now,lambda url:b'Access denied',out)
            self.assertEqual((out/'status.json').read_bytes(),current)
