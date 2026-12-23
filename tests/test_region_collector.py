"""Both agencies use the same polling round, but publish different evidence."""
import io
import os
import tempfile
from pathlib import Path
import sys
import unittest
from datetime import datetime,timezone
from unittest.mock import patch,MagicMock,call

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import collect
import common


class CollectorTests(unittest.TestCase):
    def test_larger_download_only_for_translink_static_zip(self):
        with (tempfile.TemporaryDirectory() as folder,
              patch.object(collect,'ROOT',Path(folder)),
              patch.object(collect,'download',side_effect=common.DownloadTooLarge('internal')) as get):
            for agency,cap in [('translink',64_000_000),('halifax',30_000_000)]:
                with self.assertRaisesRegex(collect.ScheduleUnavailable,f'{agency} timetable exceeds {cap:,}'):
                    collect.stop_metadata(agency,{'static':'fixture'})
                get.assert_called_with('fixture',limit=cap)
                self.assertFalse((Path(folder)/'.cache'/f'{agency}.zip').exists())

    def test_oversize_stops_after_one_bounded_read(self):
        with patch.object(common,'urlopen',return_value=io.BytesIO(b'12345')) as get:
            with self.assertRaisesRegex(common.DownloadTooLarge,'^Source exceeded download limit$'):
                common.download('https://example.invalid/',limit=4)
            get.assert_called_once()
        with patch.object(common,'urlopen',return_value=io.BytesIO(b'1234')):
            self.assertEqual(common.download('https://example.invalid/',limit=4),b'1234')

    def test_failed_download_preserves_stop_receipts_and_reports_failure(self):
        with (tempfile.TemporaryDirectory() as folder,
              patch.dict(os.environ,{'GITHUB_OUTPUT':str(Path(folder)/'out')}),
              patch.object(sys,'argv',['collect']),
              patch('laval.refresh'),
              patch.object(collect,'stop_metadata',side_effect=collect.ScheduleUnavailable('halifax timetable download failed')) as load,
              patch.object(collect,'save') as save,
              patch.object(collect,'status') as status,
              patch('sys.stdout',new_callable=io.StringIO) as log):
            collect.main()
            self.assertEqual((Path(folder)/'out').read_text(),'failed=true\n')
            self.assertIn('::error::halifax timetable',log.getvalue())
            save.assert_not_called()
            status.assert_not_called()
            load.side_effect=ValueError('invalid stops')
            with self.assertRaises(ValueError):
                collect.main()
            os.environ.pop('GITHUB_OUTPUT')
            load.side_effect=collect.ScheduleUnavailable('offline')
            with self.assertRaises(collect.ScheduleUnavailable):
                collect.main()

    def test_network_gps_and_halifax_sightings_stay_separate(self):
        raw = MagicMock()
        raw.entity = []
        now = datetime.now(timezone.utc).replace(microsecond=0)
        with (patch.dict(os.environ,{'TRANSLINK_API_KEY':'test-only'}),
              patch.object(sys,'argv',['collect','--samples','2','--interval','30']),
              patch.object(collect,'stop_metadata',return_value={}),
              patch.object(collect,'capture',return_value='unavailable'),
              patch.object(collect,'download',return_value=b'test') as get,
              patch.object(collect,'now',return_value=now),
              patch.object(collect,'feed',return_value=raw),
              patch.object(collect,'predictions',return_value={}) as forecasts,
              patch.object(collect,'encounters',return_value={}) as encounters,
              patch.object(collect,'NetworkWindow') as estimates,
              patch.object(collect,'PositionWindow') as gps,
              patch.object(collect,'HalifaxWindow') as regional,
              patch.object(collect,'save_positions') as store,
              patch.object(collect,'status') as status,
              patch.object(collect,'refresh_stop_schedule'),
              patch('laval.refresh') as laval_refresh,
              patch.object(collect.time,'sleep')):
            gps.return_value.rows.return_value=[{'route':'555'}]
            gps.return_value.coverage = dict(start=1,end=2,eligible=5,matched=3)
            collect.main()
        laval_refresh.assert_called_once()
        self.assertEqual(get.call_count,8)
        regional.return_value.save.assert_called_once_with()
        self.assertEqual(regional.return_value.add.call_args_list,
            [call(k,raw,b'test',now) for k in ['trips','vehicles']]*2)
        self.assertEqual(status.call_args.args[0][0]['gps'],gps.return_value.coverage)
        self.assertEqual(forecasts.call_count,2)
        for fn in (forecasts,encounters):
            self.assertEqual(fn.call_args_list,[call(raw,{},now,'America/Halifax')]*2)
        for win in (estimates,gps):
            self.assertEqual(win.return_value.add.call_args_list,[call(raw,now)]*2)
        store.assert_called_once_with([{'route':'555'}],now,collect.ROOT)
        self.assertEqual({x['name'] for x in status.call_args.args[0]}, {'TransLink · Metro Vancouver','Halifax'})
