import json
from html import unescape
from pathlib import Path
import re
import sys
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from feed_pages import BASE, TRANSLINK_NOTICE, stop_pages


class StopPages(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.stage = Path(temp.name)
        (self.stage / 'data').mkdir()

    def generate(self, agencies):
        (self.stage / 'data/browse.json').write_text(json.dumps({'agencies': agencies}))
        return stop_pages(self.stage)

    def page(self, slug=''):
        return (self.stage / 'stops' / slug / 'index.html').read_text()

    def test_dates_open_the_saved_estimate_without_publishing_timing_verdicts(self):
        # Same stop as the Carvolth example. Include both kinds of stable visit links.
        sample = {'receipt': '2f7263b1b042324ea713', 'target': '15496655|20261210||11799|1'}
        sample_day = {'day': '2026-12-10', 'count': 26, 'example': sample,
                      'summary': {'visits': 10, 'compared': 0}}
        comparison = {'receipt': 'saved', 'target': 'trip & stop'}
        other_day = {'day': '2026-11-30', 'count': 5, 'example': sample, 'comparison': comparison,
                     'summary': {'visits': 7, 'compared': 1, 'early': 0, 'late': 1, 'equal': 0}}
        stops = {
            'translink:11801': {'name': 'Carvolth Exchange @ Bay 11', 'days': [sample_day]},
            'translink:11799': {'name': 'Carvolth Exchange @ Bay 9',
                                'days': [other_day, {'day': '2026-12-11', 'count': 0}, sample_day]},
        }
        urls = self.generate({'translink': {'name': 'TransLink', 'stops': stops}})
        index, page = self.page(), self.page('translink-11799')
        self.assertLess(index.index('Bay 9'), index.index('Bay 11'))
        self.assertIn(BASE + 'stops/translink-11799/', urls)
        self.assertIn('href="' + BASE + 'stops/translink-11799/"', page)
        for text in (index, page):
            self.assertIn(TRANSLINK_NOTICE, text)
            self.assertIn('https://www.translink.ca/next-bus', text)
            for phrase in ('receipts', 'visits compared', 'sighting', 'later than timetable', 'No match'):
                self.assertNotIn(phrase, text)
        self.assertIn('can’t confirm when the bus actually arrived', page)
        self.assertIn('<details open><summary>December 2026', page)
        self.assertIn('<details><summary>November 2026', page)
        self.assertNotIn('2026-12-11', page)
        links = re.findall('href="([^"]+#explorer)"', page)
        self.assertEqual(len(links), 2)
        for href, expected, day in zip(links, [sample, comparison], ['2026-12-10', '2026-11-30']):
            query = dict(agency='translink', entity='translink:11799', day=day, **expected)
            self.assertEqual(parse_qs(urlsplit(unescape(href)).query), {k: [v] for k, v in query.items()})

    def test_halifax_keeps_plain_day_link_and_skips_empty_stops_in_directory(self):
        self.generate({'halifax': {'name': 'Halifax', 'stops': {
            'halifax:6107': {'name': 'A & B <Bay>', 'days': [{'day': '2026-12-04', 'count': 1}]},
            'halifax:6106': {'name': 'Empty stop', 'days': []},
        }}})
        page = self.page('halifax-6107')
        self.assertIn('A &amp; B &lt;Bay&gt;', page)
        self.assertIn('Halifax Transit schedules', page)
        self.assertIn('agency=halifax&amp;entity=halifax%3A6107&amp;day=2026-12-04#explorer', page)
        self.assertNotIn('Empty stop', self.page())
        self.assertIn('No arrival estimates', self.page('halifax-6106'))
        self.assertNotIn(TRANSLINK_NOTICE, page + self.page())
