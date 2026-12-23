import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from world import add_sample, DATA, clean, dump, SENSITIVE
from publish_receipts import validate_world, WORLD


class ServiceTests(unittest.TestCase):
    def test_world_exports(self):
        for path in WORLD:
            source=DATA.parents[2]/path
            if path=='web/data/world/boards.json' and not source.exists():
                from boards import read
                with self.assertRaises(ValueError):
                    validate_world(path,read(source))
                continue
            if path=='web/data/world/signals.json':
                from signals import read
                if any(row['status']=='pending' for row in read(source).values()):
                    with self.assertRaises(ValueError):
                        validate_world(path,read(source))
                    continue
            if path=='web/data/world/networks.json' and not source.exists():
                # Only created after the first trusted collection.
                continue
            if path=='web/data/world/network-samples.json' and not source.exists():
                # No file until a real multi-sample collection. The build-only
                # placeholder must never pass collector publication checks.
                from network_samples import empty
                with self.assertRaises(ValueError):
                    validate_world(path,empty())
                continue
            obj=json.loads(source.read_text())
            validate_world(path,obj)
        status=json.loads((DATA/'status.json').read_text())
        for key,source in status['sources'].items():
            data=json.loads((DATA/(key+'.json')).read_text())
            self.assertEqual(source,{'count':len(data['rows']),'checked':data['checked']})

    def test_delayed_samples_expire_and_repeat_checks_replace(self):
        batch={'checked':'2026-12-12T05:00:00Z','rows':[{'route':'1','n':None}],'metric':'vehicles'}
        previous={'checked':'2026-12-12T04:00:00Z','samples':[['2026-12-01T05:00:00Z',{}],['2026-12-12T04:00:00Z',{'1':4}]]}
        edition=add_sample(batch,previous)
        self.assertEqual(edition['samples'],[previous['samples'][1],[batch['checked'],{'1':None}]])
        self.assertEqual(add_sample(batch,edition),edition)
        with self.assertRaises(ValueError):
            add_sample(dict(batch,rows=batch['rows']*2),previous)

    def test_secret_suppression(self):
        self.assertEqual(clean('Roadwork https://example.org/token?secret=foo'),'Roadwork')
        SENSITIVE.add('fake-credential')
        try:
            with self.assertRaises(ValueError):
                dump('never-write',{'label':'fake-credential'})
        finally:
            SENSITIVE.clear()
