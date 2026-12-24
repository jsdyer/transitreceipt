from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from common import ROOT,date
from publish_receipts import validate_world
from timetable import Timetable
from translink_network import PATH,NOTICE,pack,save,split,verify


class NetworkScheduleTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        path=self.root/'feed.zip'
        config=json.loads((ROOT/'config.json').read_bytes())['translink']
        with ZipFile(path,'w') as z:
            z.writestr('feed_info.txt','feed_version,feed_start_date,feed_end_date\nfixture,20261209,20261218\n')
            z.writestr('calendar_dates.txt','service_id,date,exception_type\nnight,20261209,1\nday,20261210,1\n')
            z.writestr('routes.txt','route_id,route_short_name,route_long_name,route_type\n1,099,Broadway,3\n2,N19,Night,3\n3,TRAIN,SkyTrain,1\n')
            z.writestr('directions.txt','direction,direction_id,route_id\nWEST,0,1\nNORTH,1,2\n')
            z.writestr('trips.txt','route_id,trip_id,trip_headsign,direction_id,service_id\n1,a,99 UBC,0,day\n2,b,N19 Downtown,1,night\n3,c,Train,1,day\n1,d,N19 mismatched,1,day\n')
            z.writestr('stops.txt','stop_id,stop_code,stop_name\n11,50001,Main St\n12,50002,Main St\n13,50003,Terminus\n')
            z.writestr('stop_times.txt',
                       'trip_id,stop_sequence,stop_id,departure_time,timepoint,pickup_type\n'
                       'a,10,13,10:00:00,1,0\na,2,12,09:32:27,0,0\na,1,11,09:30:00,1,0\n'
                       'b,1,11,25:10:00,1,0\nb,2,12,25:14:00,0,1\nb,3,13,25:20:00,1,0\n'
                       'c,1,13,07:00:00,1,0\nc,2,12,08:00:00,1,0\n'
                       'd,1,13,09:00:00,1,0\nd,2,12,10:00:00,1,0\n')
        t=Timetable(path,config,set())
        self.board=dict(checked='2026-12-10T16:00:00Z',days=['2026-12-10','2026-12-11'],
                        source=t.source['url'],timezone=t.zone,sha256=t.source['sha256'],version=t.source['version'])
        self.book=pack(path,t,self.board)

    def test_pickups_and_calendar(self):
        book=self.book
        self.assertEqual(set(book['routes']),{'99','N19'})
        self.assertEqual(set(book['stops']),{'11','12'})
        self.assertEqual(book['routes']['99'][1][0][:3],['0','WEST','UBC'])
        self.assertEqual(book['routes']['99'][1][0][3][1],['12',{'day':[2*(9*3600+32*60+27)+1]}])
        self.assertEqual(book['routes']['N19'][1][0][3],[['11',{'night':[2*(25*3600+600)]}]])
        self.assertEqual(book['bases']['night'][0],book['bounds'][0]-86400)
        self.assertEqual(validate_world(str(PATH),book),date(book['checked']))

    def test_merged_schedule_without_feed_metadata(self):
        path = self.root / 'merged.zip'
        with ZipFile(self.root/'feed.zip') as original, ZipFile(path, 'w') as merged:
            for name in original.namelist():
                if name != 'feed_info.txt':
                    merged.writestr(name, original.read(name))
            merged.writestr('calendar.txt',
                            'service_id,start_date,end_date,monday,tuesday,wednesday,thursday,friday,saturday,sunday\n'
                            'day,20261210,20261211,1,1,1,1,1,1,1\n'
                            'winter,20261212,20270103,1,1,1,1,1,1,1\n')
        config = json.loads((ROOT/'config.json').read_bytes())['translink']
        table = Timetable(path, config, set())
        self.assertEqual((table.first, table.last), ('20261209', '20270103'))
        board = dict(self.board, sha256=table.source['sha256'], version=table.source['version'])
        book = pack(path, table, board)
        self.assertEqual(book['version'], 'unversioned')
        self.assertNotEqual(book['sha256'], self.book['sha256'])
        self.assertEqual(book['bases']['night'][0], book['bounds'][0] - 86400)
        self.assertEqual(validate_world(str(PATH), book), date(book['checked']))

    def test_validate_and_split(self):
        save(self.book,self.root)
        stage=self.root/'web'
        self.assertEqual(split(stage,self.board),(2,2))
        self.assertFalse((self.root/PATH).exists())
        directory=stage/'data/world/translink'
        index=json.loads((directory/'index.json').read_bytes())
        self.assertEqual(index['stops']['11'],['50001','Main St',['99','N19']])
        self.assertEqual(index['stops']['12'][2],['99'])
        self.assertEqual(json.loads((directory/'N19.json').read_bytes())['source_notice'],NOTICE)
        for field,bad in [('source_notice',''),('stops',{}),('routes',{}),('bounds',[1,2])]:
            with self.assertRaises(ValueError):
                verify(dict(self.book,**{field:bad}))
        partial=deepcopy(self.book)
        del partial['routes']['99']
        save(self.book,self.root)
        with self.assertRaises(ValueError):
            save(partial,self.root)
        with self.assertRaises(ValueError):
            split(stage,dict(self.board,sha256='x'))
        self.assertEqual(json.loads((self.root/PATH).read_bytes()),self.book)
