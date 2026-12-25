import gzip
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build import ROOT, build, metadata


class HalifaxLinks(unittest.TestCase):
    def test_last_pickup_omits_ambiguous_times_and_keeps_branch(self):
        from build import halifax_links
        board = dict(sha256='edition', source_notice='Licence', stops={
            'halifax:77': dict(code='88', days={'2026-12-17':[
                [1,'1','North',0],[2,'1','West',0],[2,'1','East',0],
                [3,'1A','North',0],[4,'1A','South',1]]})})
        links = halifax_links(board)
        self.assertEqual(links['stops']['halifax:77']['days']['2026-12-17'],{'1A':[4,'South']})
        self.assertEqual(links['sha256'],'edition')


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        shutil.copytree(ROOT / "web", self.root / "web")
        shutil.copytree(ROOT / "timetables", self.root / "timetables")
        shutil.copytree(ROOT / "archive", self.root / "archive")
        shutil.copyfile(ROOT / "config.json", self.root / "config.json")
        shutil.copyfile(ROOT / "collection-status.json", self.root / "collection-status.json")
        shutil.copyfile(ROOT / "tool.json", self.root / "tool.json")
        shutil.copyfile(ROOT / "README.md", self.root / "README.md")

    def edit(self, **changes):
        tool = json.loads((self.root / "tool.json").read_text())
        tool.update(changes)
        (self.root / "tool.json").write_text(json.dumps(tool))

    def test_build_is_scoped_to_web_and_escapes_metadata(self):
        (self.root / "private.txt").write_text("must not publish")
        self.edit(title='<img src=x onerror="bad()">')
        build(self.root)
        page = (self.root / "dist/index.html").read_text()
        status = json.loads((self.root / "dist/data/status.json").read_text())
        dashboard = json.loads((self.root / "dist/data/index.json").read_text())
        catalog = json.loads((self.root / "dist/data/browse.json").read_text())
        data = self.root / "dist/data"
        sizes = json.loads((data / "sizes.json").read_text())
        for file, n in sizes.items():
            self.assertEqual(n, (data / file).stat().st_size)
        for name in ('archive.json', 'index.json'):
            self.assertIn('href="./data/'+name+'.gz"', page)
            self.assertEqual(gzip.decompress((data / (name+'.gz')).read_bytes()), (data / name).read_bytes())
        monthly = []
        for file in sorted((data / 'months').glob('*.json.gz')):
            self.assertIn('href="./data/months/'+file.name+'"', page)
            entries = json.loads(gzip.decompress(file.read_bytes()))
            self.assertTrue(all(r['captured_at'].startswith(file.name[:7]) for r in entries))
            monthly.extend(entries)
        self.assertEqual(monthly, json.loads((data / "archive.json").read_text()))
        perf = json.loads((data / "world/performance.json").read_text())
        ed = json.loads((data / "world/edmonton-months.json").read_text())
        self.assertEqual(ed['checked'], perf['checked'])
        self.assertEqual([(r['month'], r['edmonton'], r.get('winnipeg',{}).get('days')) for r in ed['rows']],
                         [(r['month'], r['edmonton'], r.get('winnipeg',{}).get('days'))
                          for r in perf['rows'] if r.get('edmonton') is not None])
        self.assertLess(sizes['world/edmonton-months.json'], sizes['world/performance.json'])
        sitemap = (self.root / "dist/sitemap.xml").read_text()
        for entity in ("halifax-6107", "translink-11810"):
            self.assertIn("/stops/"+entity+"/", sitemap)
            stop = (self.root / "dist/stops" / entity / "index.html").read_text()
            self.assertIn("arrival estimates", stop)
            self.assertIn("#explorer", stop)
        schedule = json.loads((self.root / "dist/data/schedule-status.json").read_bytes())
        self.assertEqual(schedule["oldest"], min(schedule["halifax"], schedule["translink"]))
        changes = json.loads((self.root / "dist/data/forecast-changes.json").read_bytes())
        self.assertEqual(changes["source_notice"], dashboard["source_notice"])
        self.assertIn("555", changes["agencies"]["translink"]["routes"])
        self.assertEqual(catalog["archive_began"], dashboard["archive_began"])
        agency = catalog["agencies"]["translink"]
        self.assertEqual(agency["timezone"], "Etc/GMT+7")
        notice = agency["source_notice"]
        self.assertIn("provided by permission of TransLink", notice)
        self.assertIn(notice, page)
        self.assertIn(notice, (self.root / "dist/stops/index.html").read_text())
        self.assertNotIn("source_notice", catalog["agencies"]["halifax"])
        self.assertEqual(notice, dashboard["source_notice"])
        day = next(day for stop in agency["stops"].values() for day in stop["days"] if day["example"])
        shard = json.loads((self.root / "dist/data" / day["file"]).read_text())
        self.assertEqual(day["count"], len(shard["receipts"]))
        self.assertEqual(notice, shard["source_notice"])
        receipt = shard["receipts"][0]["file"]
        original = json.loads(gzip.decompress((self.root / receipt).read_bytes()))
        download = json.loads(gzip.decompress((self.root / "dist" / receipt).read_bytes()))
        self.assertEqual(download, dict(original, source_notice=notice))
        self.assertEqual(day["matched"], sum(bool(r["hits"]) for r in shard["receipts"]))
        self.assertIn(day["example"]["receipt"], [r["id"] for r in shard["receipts"]])
        self.assertEqual(status, {key: dashboard[key] for key in ("archive_count", "last_capture", "collection")})
        self.assertIn('&lt;img', page)
        self.assertNotIn('<img src=x', page)
        self.assertIn('ticket.svg', page)
        self.assertIn('/development-charges/', sitemap)
        self.assertIn('/gaps/', sitemap)
        self.assertIn('/facilities/', sitemap)
        self.assertTrue((self.root / 'dist/facilities/index.html').is_file())
        self.assertIn('/forecasts/', sitemap)
        self.assertTrue((self.root / 'dist/forecasts/index.html').is_file())
        self.assertIn('/sweden/', sitemap)
        self.assertTrue((self.root / 'dist/sweden/index.html').is_file())
        names = [r['key'] for r in json.loads((self.root / 'dist/api-health.json').read_text())]
        self.assertEqual(len(names),len(set(names)))
        self.assertTrue({'TRIMET_APP_ID','DIGITRANSIT_SUBSCRIPTION_KEY',
                         'TRAFIKLAB_SWEDEN3_STATIC_KEY','TRAFIKLAB_SWEDEN3_RT_KEY'}<=set(names))
        self.assertTrue({'TRAFIKLAB_REGIONAL_STATIC_KEY','TRAFIKLAB_REGIONAL_RT_KEY',
                         'TRAFIKLAB_KODA_KEY','OC_TRANSPO_API_KEY','METROLINX_API_KEY','SF511_API_KEY'}<=set(names))
        self.assertTrue({'AT_NZ_API_KEY','GOLEMIO_API_TOKEN','WMATA_API_KEY','TFNSW_API_KEY'} <= set(names))
        self.assertTrue({'SPTRANS_API_TOKEN','TRAFIKLAB_REALTIME_API_KEY','IDFM_PRIM_API_KEY'}<=set(names))
        self.assertTrue({'MONTEVIDEO_TRANSPORT_CLIENT_ID','MONTEVIDEO_TRANSPORT_CLIENT_SECRET'}<=set(names))
        self.assertIn('/boards/',sitemap)
        self.assertIn('/swiss/',sitemap)
        self.assertIn('/signals/', sitemap)
        self.assertFalse((self.root / 'dist/data/world/signals.json').exists())
        self.assertIn('"auckland":', (self.root / 'dist/signals/index.html').read_text())
        self.assertIn('/networks/', sitemap)
        self.assertTrue((self.root / 'dist/networks/index.html').is_file())
        self.assertTrue((self.root / 'dist/development-charges/index.html').is_file())
        for key, linked in [('translink-11810', True), ('halifax-6107', False)]:
            stop = (self.root / 'dist/stops' / key / 'index.html').read_text()
            self.assertEqual('/development-charges/' in stop, linked)
            self.assertEqual(notice in stop, linked)
        self.assertNotIn('{{', page)
        self.assertIn('href="./style.css"', page)
        self.assertFalse((self.root / "dist/private.txt").exists())
        self.assertTrue((self.root / "dist/.nojekyll").exists())

    def test_reporting_is_scoped_to_initialized_coolcode_tools(self):
        for owner, slug, enabled in [
            ("jsdyer", "coolcode-tool-template", False),
            ("another-owner", "my-tool", False),
            ("jsdyer", "my-tool", True),
        ]:
            with self.subTest(owner=owner, slug=slug):
                self.edit(id=slug, url=f"/{slug}/", source=f"https://github.com/{owner}/{slug}")
                build(self.root)
                page = (self.root / "dist/index.html").read_text()
                self.assertEqual('/assets/tool-metrics.js' in page, enabled)
                self.assertEqual(f'https://coolcode.ca/report/?tool={slug}' in page, enabled)
                self.assertNotIn("{{", page)

    def test_url_matches_tool_id(self):
        self.edit(url="/different/")
        with self.assertRaises(ValueError): metadata(self.root)

    def test_requires_a_source_sentence_and_a_guide_note(self):
        (self.root / "README.md").write_text("# A tool")
        with self.assertRaisesRegex(ValueError, "README note"):
            metadata(self.root)
        self.edit(data_info={"mode": "local", "detail": ""})
        with self.assertRaisesRegex(ValueError, "homepage card"):
            metadata(self.root)

    def test_browser_access_is_explicit(self):
        self.edit(access="install")
        with self.assertRaisesRegex(ValueError, "immediately usable"):
            metadata(self.root)

    def test_failed_build_keeps_existing_output(self):
        build(self.root)
        existing = (self.root / "dist/index.html").read_bytes()
        self.edit(source="javascript:bad()")
        with self.assertRaises(ValueError): build(self.root)
        self.assertEqual((self.root / "dist/index.html").read_bytes(), existing)


if __name__ == "__main__": unittest.main()
