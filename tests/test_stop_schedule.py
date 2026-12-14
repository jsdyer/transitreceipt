import json
from datetime import datetime, timedelta
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from common import ROOT, TRANSLINK_NOTICE, date
from publish_receipts import validate_world
from stop_schedule import PATH, agency_board, headsign, refresh, verify
from timetable import Timetable


class ScheduleTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cache = self.root / '.cache'
        self.cache.mkdir()
        self.config = json.loads((ROOT / 'config.json').read_text())
        self.checked = date('2026-12-13T20:00:00Z')
        self.config['translink']['network_bus'] = False  # Local sample fixtures only
        self.stops = {'s': {'name':'Carvolth Exchange @ Bay 9'}, 'u': {'name':'Unloading Only'}}

    def fixture(self, key='translink', first='20261210', last='20261216',
                clock='06:59:00', exceptions='normal,20261212,2\nextra,20261212,1\n'):
        path = self.cache / (key + '.zip')
        with ZipFile(path, 'w') as z:
            z.writestr('feed_info.txt', 'feed_version,feed_start_date,feed_end_date\n'
                       f'test,{first},{last}\n')
            z.writestr('calendar.txt', 'service_id,monday,tuesday,wednesday,thursday,friday,'
                       f'saturday,sunday,start_date,end_date\nnormal,1,1,1,1,1,1,1,{first},{last}\n')
            z.writestr('calendar_dates.txt', 'service_id,date,exception_type\n' + exceptions)
            z.writestr('routes.txt', 'route_id,route_type,route_short_name\nbus,3,555\nrail,2,9\n')
            z.writestr('trips.txt', 'route_id,trip_id,service_id,trip_headsign\n'
                       'bus,a,normal,555 Port Mann Exp/To Lougheed Station\n'
                       'bus,b,extra,555 Special\nrail,c,normal,9 Airport\n'
                       'bus,d,normal,555 Frequency\n')
            z.writestr('stops.txt', 'stop_id,stop_code\ns,61717\nu,61718\n')
            z.writestr('frequencies.txt', 'trip_id\nd\n')
            z.writestr('stop_times.txt',
                       'trip_id,stop_id,stop_sequence,arrival_time,departure_time,stop_headsign,pickup_type,timepoint\n'
                       # Final stop with pickup_type=0. Stop rows deliberately out of order.
                       'a,u,7,15:30:00,15:30:00,,0,1\n'
                       f'a,s,1,06:58:00,{clock},,0,1\n'
                       'a,s,2,11:00:00,11:00:00,,1,1\n'
                       'a,s,3,11:15:00,11:15:00,,2,1\n'
                       'a,s,4,11:20:00,11:20:00,,3,1\n'
                       'a,s,5,12:00:00,12:00:00,555 University,0,0\n'
                       'b,s,1,25:00:00,25:00:00,,0,1\nb,u,2,25:20:00,25:20:00,,0,1\n'
                       'c,s,1,05:30:00,05:30:00,,0,1\nc,u,2,05:45:00,05:45:00,,0,1\n'
                       'd,s,1,05:40:00,05:40:00,,0,1\nd,u,2,05:55:00,05:55:00,,0,1\n')
        config = self.config[key]
        config['table'] = Timetable(path, config, self.stops)
        return path, config['table']

    def test_service_exceptions_local_day_and_boardable_departures(self):
        path, table = self.fixture()
        board = agency_board('translink', path, table, self.stops, self.checked)
        self.assertEqual(board['source_notice'], TRANSLINK_NOTICE)
        self.assertEqual(board['days'][0], '2026-12-10')
        self.assertEqual(board['days'][-1], '2026-12-16')
        self.assertEqual(set(board['stops']), {'translink:s'})
        stop = board['stops']['translink:s']
        self.assertEqual(stop['code'], '61717')
        # Cancelled regular calendar, exception-only trip at 25:00 lands tomorrow.
        self.assertNotIn('2026-12-12', stop['days'])
        rows = stop['days']['2026-12-13']
        self.assertEqual([r[1:] for r in rows], [
            ['555', 'Special', 0], ['555', 'Lougheed Station via Port Mann Exp', 0],
            ['555', 'University', 1]])
        self.assertEqual([datetime.fromtimestamp(r[0], ZoneInfo(board['timezone'])).strftime('%H:%M')
                          for r in rows], ['01:00','06:59','12:00'])
        self.assertEqual(len(stop['days']['2026-12-11']), 2)
        self.assertEqual(headsign('509','562 Langley Centre', {'509','562'}), '')

    def test_dst_service_origin_and_rolling_dates(self):
        path, table = self.fixture('halifax', '20260101', '20261231', '00:30:00', '')
        checked = date('2026-03-08T16:30:00Z')
        board = agency_board('halifax', path, table, self.stops, checked)
        self.assertEqual(len(board['days']), 22)
        self.assertEqual(board['days'][0], '2026-03-01')
        self.assertEqual(board['days'][-1], '2026-03-22')
        # On the spring changeover 00:30 GTFS falls at 23:30 on the previous local day.
        stamps = board['stops']['halifax:s']['days']['2026-03-07']
        self.assertEqual(len(stamps), 3)
        self.assertEqual(datetime.fromtimestamp(stamps[-1][0], ZoneInfo(board['timezone'])).isoformat(),
                         '2026-03-07T23:30:00-04:00')

    def test_validation_reuse_and_failed_refresh_preserve_the_previous_edition(self):
        self.fixture()
        metadata = {'translink': self.stops}
        refresh(self.config, metadata, self.root, self.checked)
        saved = (self.root / PATH).read_bytes()
        board = json.loads(saved)
        self.assertEqual(validate_world(str(PATH), board), self.checked)
        board['translink']['stops']['translink:s']['days']['2026-12-13'][0][0] -= 86400
        with self.assertRaises(ValueError):
            verify(board)
        refresh(self.config, metadata, self.root, self.checked + timedelta(hours=1))
        self.assertEqual((self.root / PATH).read_bytes(), saved)
        with self.assertRaises(ValueError):
            refresh(self.config, metadata, self.root, self.checked + timedelta(days=7))
        self.assertEqual((self.root / PATH).read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
