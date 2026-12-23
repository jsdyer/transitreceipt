from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from networks import Failure
import signals
from publish_receipts import validate_world

NOW = datetime(2026,12,20,4,tzinfo=timezone.utc)
ISO = NOW.strftime(signals.CLOCK)
MISSING = dict(status='pending',checkedAt=None,lastSuccessAt=None,sample=None)
COUNTS = dict(issuedAt=ISO, total=6,located=5,timed=4,recent=3)


def result(data=COUNTS):
    return signals.collect('prague','test-only',NOW,MISSING,lambda *_: data)


def all_cities():
    return {city:result(COUNTS|{'issuedAt':None} if city=='montevideo' else COUNTS)
            for city in signals.KEYS}


class SignalTests(unittest.TestCase):
    def test_full_receipt_and_publishing_whitelist(self):
        doc = all_cities()
        self.assertEqual(validate_world('web/data/world/signals.json', doc), NOW)
        self.assertEqual(doc['auckland']['status'], 'ok')
        for field in ['sample','status','checkedAt']:
            broken = json.loads(json.dumps(doc))
            del broken['sydney'][field]
            with self.assertRaises(ValueError):
                signals.verify(broken)
        doc['sydney']['sample']['raw'] = 'secret'
        with self.assertRaises(ValueError):
            signals.verify(doc)

    def test_embedded_totals_and_named_freshness_probe(self):
        with tempfile.TemporaryDirectory() as directory:
            stage=Path(directory)
            (stage/'data/world').mkdir(parents=True)
            (stage/'signals').mkdir()
            page=stage/'signals/index.html'
            page.write_text('<script id="signals-data" type="application/json">{}</script>')
            path=stage/'data/world/signals.json'
            data=all_cities()
            path.write_text(json.dumps(data))
            health=signals.embed(stage)
            self.assertEqual({row['key'] for row in health},{k for keys in signals.KEYS.values() for k in keys})
            self.assertEqual([r['status'] for r in health if r['key'].startswith('MONTEVIDEO_')],['ok','ok'])
            self.assertEqual(json.loads((stage/'data/signals-status.json').read_text()),dict(checkedAt=ISO))
            self.assertFalse(path.exists())
            self.assertIn('"recent": 3',page.read_text())

    def test_pending_missing_and_quiet_are_distinct(self):
        self.assertEqual(signals.collect('prague',None,NOW,MISSING,None)['status'],'missing')
        self.assertEqual(signals.collect('prague','a b',NOW,MISSING,None)['status'],'rejected')
        zero = result(dict.fromkeys(signals.STATS,0)|dict(issuedAt=ISO))
        self.assertEqual(zero['status'],'ok')
        self.assertEqual(zero['sample']['total'],0)

    def test_failure_keeps_earlier_sample_and_redacts_diagnostics(self):
        good = result()
        for error,state in [(Failure('rejected'),'rejected'),(Failure('quota'),'quota'),
                            (Failure('unsafe detail'),'invalid'),(RuntimeError('unsafe detail'),'invalid'),
                            (TimeoutError('unsafe detail'),'upstream')]:
            def fail(*args):
                raise error
            failed=signals.collect('sydney','test-only',NOW+timedelta(hours=1),good,fail)
            self.assertEqual(failed['status'],state)
            self.assertEqual(failed['sample'],good['sample'])
            self.assertNotEqual(failed['checkedAt'],failed['lastSuccessAt'])
            self.assertNotIn('unsafe',json.dumps(failed))
            self.assertNotIn('test-only',json.dumps(failed))
            signals.verify(all_cities()|dict(sydney=failed))

    def test_bad_timestamps_or_aggregates_cannot_be_published(self):
        for update in [dict(recent=5),dict(timed=True),dict(total=-1),dict(located=7),
                       dict(total=1.1),dict(issuedAt='2026-12-20T03:39:59Z'),
                       dict(issuedAt='2026-12-20T04:02:01Z'),dict(vehicle='untrusted'),
                       dict(issuedAt='private'),dict(checkedAt=ISO)]:
            self.assertEqual(result(COUNTS|update)['status'],'invalid')

    def test_do_not_spend_requests_for_routine_pushes(self):
        self.assertTrue(signals.due(MISSING,NOW,'push',False))
        later=NOW+timedelta(hours=1)
        self.assertFalse(signals.due(result(),later,'push',False))
        self.assertTrue(signals.due(result(),later,'schedule',False))
        self.assertFalse(signals.due(result(),NOW+timedelta(minutes=2),'schedule',False))
        self.assertTrue(signals.due(result(),later,'workflow_dispatch',True))
