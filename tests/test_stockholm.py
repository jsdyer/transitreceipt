from contextlib import redirect_stdout
from datetime import datetime, timezone
import gzip
import io
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from google.transit import gtfs_realtime_pb2 as gt

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stockholm as s


NOW = datetime(2026,12,19,12,tzinfo=timezone.utc)
KEYS = {name:'test-private-'+kind for kind,name in s.KEYS.items()}
SUCCESS = {'static':'ok','realtime':'ok'}


def archive(count=1, stop='Frihamnen', depart='13:10:00', extra=''):
    out = io.BytesIO()
    with ZipFile(out,'w') as z:
        z.writestr('agency.txt','agency_id,agency_name,agency_timezone\n1,AB Storstockholms Lokaltrafik,Europe/Stockholm\n2,UL,Europe/Stockholm\n')
        z.writestr('routes.txt','route_id,agency_id,route_short_name\nr,1,1\nul,2,9\n')
        z.writestr('calendar_dates.txt','service_id,date,exception_type\nw,20261219,1\nw,20261220,1\nx,20261219,2\n')
        z.writestr('trips.txt','route_id,service_id,trip_id,direction_id\n' +
                   ''.join(f'r,w,t{i},1\n' for i in range(count))+'ul,w,foreign,1\nr,x,inactive,1\n')
        z.writestr('stops.txt','stop_id,stop_name\np,'+stop+'\nq,Next stop\n')
        z.writestr('stop_times.txt','trip_id,departure_time,stop_id,stop_sequence,stop_headsign,pickup_type\n' +
                   ''.join(f't{i},{depart},p,1,Stora Essingen,3\nt{i},13:20:00,q,2,Town,0\n' for i in range(count))+
                   'foreign,13:00:00,q,1,Town,0\ninactive,13:00:00,q,1,Town,0\n'+extra)
    return out.getvalue()


def feed(count=1, at=NOW):
    result = gt.FeedMessage()
    result.header.gtfs_realtime_version = '2.0'
    result.header.timestamp = int(at.timestamp())
    for i in range(count):
        trip = result.entity.add(id=str(i)).trip_update
        trip.trip.trip_id = 't'+str(i)
        trip.trip.start_date = '20261219'
        trip.trip.direction_id = 1
        trip.stop_time_update.add(stop_sequence=1,stop_id='p').departure.delay = 60 + i
    return result


class TestSweden3(TestCase):
    def collect(self, static=None, rt=None, keys=KEYS, packed=False, at=NOW):
        self.logs = io.StringIO()
        self.calls = []
        def fetch(url, headers, limit, deadline, *, disk):
            kind = 'static' if '/gtfs-sweden/' in url else 'realtime'
            self.calls.append(kind)
            self.assertIn('https://opendata.samtrafiken.se/'+s.PATHS[kind]+'?key=', url)
            self.assertEqual(headers['Accept-Encoding'],'gzip')
            if kind=='static':
                raw = archive() if static is None else static
            else:
                raw = (feed(at=at) if rt is None else rt).SerializeToString()
            if isinstance(raw, Exception):
                raise raw
            disk.write(gzip.compress(raw) if packed else raw)
            disk.seek(0)
            return disk
        with redirect_stdout(self.logs):
            return s.collect(at,keys,fetch)

    def test_live_route_and_one_observation_per_trip(self):
        data = feed()
        data.entity[0].trip_update.stop_time_update.add(stop_sequence=2,stop_id='q').departure.delay = 5
        states, sample = self.collect(rt=data,packed=True)
        self.assertEqual(self.calls,['realtime','static'])
        self.assertEqual(states,SUCCESS)
        self.assertEqual(sample,dict(issuedAt='2026-12-19T12:00:00Z', total=1, rows=[
            dict(route='1', stop='Frihamnen', towards='Stora Essingen',
                 scheduled=int(NOW.timestamp())+600, forecast=int(NOW.timestamp())+660)]))
        self.assertNotIn('test-private',self.logs.getvalue())

    def test_never_publish_unmatched_or_inactive_or_foreign_trips(self):
        for field, value in [('trip_id','foreign'),('trip_id','inactive'),('start_date','20261218'),
                             ('direction_id',0),('route_id','ul')]:
            data = feed()
            setattr(data.entity[0].trip_update.trip,field,value)
            self.assertEqual(self.collect(rt=data),(SUCCESS,None))
        data = feed()
        data.entity[0].trip_update.stop_time_update[0].stop_id = 'q'
        self.assertEqual(self.collect(rt=data),(SUCCESS,None))
        data = feed()
        data.entity[0].trip_update.stop_time_update[0].ClearField('stop_sequence')
        self.assertEqual(self.collect(rt=data, static=archive(extra='t0,13:22:00,p,3,Town,0\n')),(SUCCESS,None))
        self.assertEqual(self.collect(static=archive(stop='https://example.org')),(SUCCESS,None))

    def test_full_snapshot_empty_is_distinct_from_stale(self):
        self.assertEqual(self.collect(rt=feed(0))[1]['total'],0)
        data = feed()
        data.entity[0].trip_update.trip.schedule_relationship = gt.TripDescriptor.CANCELED
        self.assertEqual(self.collect(rt=data)[1]['rows'],[])
        data.header.timestamp -= 301
        self.assertEqual(self.collect(rt=data),({'static':'ok','realtime':'upstream'},None))
        data.header.timestamp += 422
        self.assertEqual(self.collect(rt=data),({'static':'ok','realtime':'upstream'},None))

    def test_previous_service_day_over_midnight(self):
        at = datetime(2026,12,19,23,tzinfo=timezone.utc)
        status,sample = self.collect(static=archive(depart='24:10:00'),at=at)
        self.assertEqual(status,SUCCESS)
        self.assertEqual(sample['rows'][0]['scheduled'],int(at.timestamp())+600)

    def test_cap_only_after_matching(self):
        status,sample = self.collect(static=archive(105),rt=feed(105))
        self.assertEqual(status,SUCCESS)
        self.assertEqual((sample['total'],len(sample['rows'])),(105,100))
        self.assertEqual(sample['rows'][-1]['forecast'],int(NOW.timestamp())+759)

    def test_independent_credential_and_parser_failures(self):
        status,sample = self.collect(keys={s.KEYS['realtime']:KEYS[s.KEYS['realtime']]})
        self.assertEqual(status,{'static':'missing','realtime':'ok'})
        self.assertIsNone(sample)
        self.assertEqual(self.calls,['realtime'])
        self.assertEqual(self.collect(static=s.Failure('rejected'))[0]['static'],'rejected')
        self.assertEqual(self.collect(static=b'quota exceeded')[0]['static'],'quota')
        self.assertEqual(self.collect(static=archive(stop=KEYS[s.KEYS['static']])),
                         ({'static':'invalid','realtime':'ok'},None))
        self.assertNotIn('test-private',self.logs.getvalue())
        with patch.object(s,'ARCHIVE_LIMIT',100):
            self.assertEqual(self.collect(packed=True)[0]['static'],'invalid')
