#!/usr/bin/env python3
"""Sample GTFS estimates and later labelled stop encounters; never invent arrivals."""
import argparse,csv,io,json,os,time,zipfile
from datetime import datetime,timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
from google.transit import gtfs_realtime_pb2 as gtfs
from timetable import Timetable
from stop_schedule import refresh as refresh_stop_schedule
from alerts import capture
from network_samples import Window as NetworkWindow
from common import ROOT,download,now,iso,date,digest,record,save,status,DownloadTooLarge

from bus_positions import PositionWindow, distance
from position_history import save as save_positions
from halifax import Window as HalifaxWindow

# TransLink's December 2026 static feed grew to 39,960,560 bytes.
STATIC_LIMITS = {'translink': 64_000_000}

class ScheduleUnavailable(RuntimeError):
    """A static feed failed before sampling began. No partial receipts to publish."""

def stop_metadata(agency,config):
    cache=ROOT/'.cache'/f'{agency}.zip';cache.parent.mkdir(exist_ok=True)
    if not cache.exists() or time.time()-cache.stat().st_mtime>7*86400:
        limit = STATIC_LIMITS.get(agency, 30_000_000)
        try:
            raw = download(config['static'], limit=limit)
        except DownloadTooLarge:
            raise ScheduleUnavailable(f'{agency} timetable exceeds {limit:,} bytes') from None
        except RuntimeError:
            raise ScheduleUnavailable(f'{agency} timetable download failed') from None
        cache.write_bytes(raw)
    with zipfile.ZipFile(cache) as z:
        routes = list(csv.DictReader(io.TextIOWrapper(z.open('routes.txt'), encoding='utf-8-sig')))
        config['routes'] = {r['route_id']:r.get('route_short_name','') for r in routes}
        config['scope'] = {r['route_id']:{k:r[k] for k in ('agency_id','route_type') if r.get(k)} for r in routes}
        stops=list(csv.DictReader(io.TextIOWrapper(z.open('stops.txt'),encoding='utf-8-sig')))
    selected={}
    for s in stops:
        if s.get('location_type','') not in ('','0'):continue
        if s['stop_id'] in config.get('stop_ids',[]) or any(q in s['stop_name'].lower() for q in config.get('stop_name_contains',[])):
            selected[s['stop_id']]={'name':s['stop_name'],'lat':float(s['stop_lat']),'lon':float(s['stop_lon'])}
    if not selected:raise ValueError('No configured stops match the current static feed')
    config["table"] = Timetable(cache, config, selected)
    return selected

def feed(raw,captured):
    result=gtfs.FeedMessage();result.ParseFromString(raw)
    if not result.HasField('header') or not result.header.HasField('timestamp'):raise ValueError('Feed missing timestamp')
    age=captured.timestamp()-result.header.timestamp
    if not -60<=age<=300:raise ValueError('Stale or future GTFS feed')
    if result.header.incrementality!=0:raise ValueError('Differential feeds are unsupported')
    return result

def event_key(trip,stop_id,sequence,timezone_name,captured):
    # Never infer an absent service date: IDs can repeat across operating days.
    if not trip.trip_id or not trip.start_date or not sequence:return None
    if not trip.start_date.isdigit() or len(trip.start_date)!=8:return None
    return '|'.join([trip.trip_id,trip.start_date,trip.start_time,stop_id,str(sequence)])

def predictions(message,stops,captured,timezone_name):
    result={}
    for entity in message.entity:
        if not entity.HasField('trip_update'):continue
        t=entity.trip_update
        if t.trip.schedule_relationship in (3,6):continue
        if t.HasField('timestamp') and not -60<=captured.timestamp()-t.timestamp<=300:continue
        for s in t.stop_time_update:
            if s.stop_id not in stops or s.schedule_relationship in (1,2):continue
            if not s.HasField('arrival') or not s.arrival.HasField('time'):continue
            target=s.arrival.time
            if not 30<target-captured.timestamp()<=1800:continue
            key=event_key(t.trip,s.stop_id,s.stop_sequence,timezone_name,captured)
            if not key:continue
            p={'target':key,'target_time':iso(datetime.fromtimestamp(target,captured.tzinfo)),'value':target,'label':f'Route {t.trip.route_id or "unknown"} · trip {t.trip.trip_id}','route':t.trip.route_id,'trip':t.trip.trip_id,'sequence':s.stop_sequence}
            if t.trip.HasField("direction_id"):p["direction_id"]=str(t.trip.direction_id)
            if t.trip.schedule_relationship != 0 or s.schedule_relationship != 0:
                p['nonstandard_service'] = True
            result.setdefault(s.stop_id,{})[key]=p
    return {k:sorted(v.values(),key=lambda p:p['value']) for k,v in result.items()}

def encounters(message,stops,captured,timezone_name):
    result={}
    for entity in message.entity:
        if not entity.HasField('vehicle'):continue
        v=entity.vehicle
        if v.stop_id not in stops or not v.HasField('timestamp') or not -30<=captured.timestamp()-v.timestamp<=120:continue
        if v.trip.schedule_relationship in (3,6):continue
        key=event_key(v.trip,v.stop_id,v.current_stop_sequence,timezone_name,captured)
        if not key:continue
        method=None
        if v.HasField('current_status') and v.current_status==gtfs.VehiclePosition.STOPPED_AT:method='Reported at stop'
        elif v.HasField('position') and v.position.HasField('speed') and 0<=v.position.speed<=1.5:
            stop=stops[v.stop_id]
            if distance((v.position.latitude,v.position.longitude),(stop['lat'],stop['lon']))<=60:method='GPS encounter'
        if method:
            point={'target':key,'value':v.timestamp,'target_time':iso(datetime.fromtimestamp(v.timestamp,captured.tzinfo)),'method':method,'vehicle':v.vehicle.id,'route':v.trip.route_id}
            existing=result.setdefault(v.stop_id,{}).get(key)
            if existing is None or point['value']<existing['value']:result[v.stop_id][key]=point
    return {k:list(v.values()) for k,v in result.items()}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--samples',type=int,default=1);parser.add_argument('--interval',type=int,default=60);args=parser.parse_args()
    if not 1<=args.samples<=15 or not 30<=args.interval<=300:parser.error('Use 1–15 samples, 30–300 seconds apart')
    # One complete STL snapshot per hourly run, independent of the ten-stop sampling loop.
    try:
        from laval import refresh
        refresh(decoder=feed)
    except Exception as error:
        print(f'::warning::Laval unavailable ({type(error).__name__}). Keeping the previous dated board.')
    configs=json.loads((ROOT/'config.json').read_text());metadata={};states=[];active={}
    for agency,config in configs.items():
        key=os.environ.get(config.get('key_env',''),'')
        if config.get('key_env') and not key:
            states.append({'name':config['name'],'status':'awaiting API key'});continue
        try:
            metadata[agency]=stop_metadata(agency,config)
        except ScheduleUnavailable as error:
            # Only this pre-sampling failure can be isolated. Schema, disk and
            # validation failures must still stop the build.
            if not os.getenv('GITHUB_OUTPUT'):
                raise
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as out:
                print('failed=true', file=out)
            print(f'::error::{error}. Keeping the previous dated stop receipts.')
            return
        active[agency]=(config,key)
    if not active:raise ValueError('No transit sources configured')
    counts = {a:dict(vehicle_reports=0, with_stop=0, monitored_stop=0, identifiable_fresh=0, encounters=0) for a in active}
    alerts = {a:capture(a,c,k) for a,(c,k) in active.items()}
    network = NetworkWindow(configs['translink']) if 'translink' in active and args.samples > 1 else None
    positions = (PositionWindow(configs['translink'], ROOT/'.cache/translink.zip')
                 if 'translink' in active else None)
    regional = None
    if 'halifax' in active:
        try:
            regional = HalifaxWindow(configs['halifax'], ROOT/'.cache/halifax.zip')
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, csv.Error) as error:
            print(f'::warning::Halifax network unavailable ({type(error).__name__}). Keeping the previous sample.')
    for sample in range(args.samples):
        records=[]
        for agency,(config,key) in active.items():
            for kind,field,parser_func in [('forecast','trips',predictions),('observation','vehicles',encounters)]:
                source=config[field];url=source+('?'+urlencode({'apikey':key}) if key else '')
                raw=download(url,limit=8_000_000);captured=now();message=feed(raw,captured)
                # Keep legacy Carvolth receipts intact. Do not add a separate
                # per-bay copy of each regional forecast on every poll.
                if agency == 'translink':
                    if kind == 'observation':
                        positions.add(message, captured)
                        last_position_capture = captured
                    elif network:
                        network.add(message, captured)
                    continue
                if agency == 'halifax' and regional is not None:
                    try:
                        regional.add(field, message, raw, captured)
                    except (ValueError, KeyError, TypeError) as error:
                        print(f'::warning::Halifax network sample incomplete ({type(error).__name__}). Keeping the previous sample.')
                        regional = None
                groups=parser_func(message,metadata[agency],captured,config['timezone'])
                if kind == 'observation':
                    c = counts[agency]
                    for e in message.entity:
                        if e.HasField('vehicle'):
                            c['vehicle_reports'] += 1
                            v = e.vehicle
                            c['with_stop'] += int(bool(v.stop_id))
                            if v.stop_id in metadata[agency]:
                                c['monitored_stop'] += 1
                                if (v.HasField('timestamp') and -30 <= captured.timestamp()-v.timestamp <= 120
                                        and v.trip.schedule_relationship not in (3,6)
                                        and event_key(v.trip, v.stop_id, v.current_stop_sequence, config['timezone'], captured)):
                                    c['identifiable_fresh'] += 1
                    c['encounters'] += sum(map(len,groups.values()))
                for stop,points in groups.items():
                    if kind == 'forecast':
                        table = config['table']
                        for p in points:
                            p.update(config["scope"].get(p["route"],{}))
                            if schedule := table.match(p):
                                p['schedule'] = dict(schedule,source=table.source)
                    label=config['name']+' · '+metadata[agency][stop]['name']
                    records.append(record(kind,agency+':'+stop,label,source,raw,points,alerts=alerts[agency],captured_at=iso(captured),issued_at=iso(datetime.fromtimestamp(message.header.timestamp,captured.tzinfo)),provenance='prospective' if kind=='forecast' else 'observed',measurement='stop-encounter',units='unix seconds',stop=metadata[agency][stop]))
        for receipt in records:save(receipt)
        print(f'Sample {sample+1}/{args.samples}: {len(records)} stop receipts',flush=True)
        if sample+1<args.samples:time.sleep(args.interval)
    if positions:
        visits = positions.rows()
        if not save_positions(visits, last_position_capture, ROOT):
            print('::warning::No new verified GPS matches. Keeping the last dated sample.')
        print('TransLink bus visits near a scheduled stop:',len(visits),
              'across',len({r['route'] for r in visits}),'routes',flush=True)
        states.append({'name':'TransLink · Metro Vancouver','status':'collected','gps':positions.coverage})
    if regional is not None:
        try:
            regional.save()
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, csv.Error) as error:
            print(f'::warning::Halifax network unavailable ({type(error).__name__}). Keeping the previous sample.')
    states += [{'name':c['name'],'status':'collected','sample':counts[a]}
               for a,(c,k) in active.items() if a!='translink']
    status(states)
    if network:
        try:
            network.save(ROOT)
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f'::warning::Bus forecast changes unavailable ({type(error).__name__}). Keeping the previous summary.')
    try:
        refresh_stop_schedule(configs, metadata)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, csv.Error) as error:
        print(f'::warning::Scheduled departures unavailable ({type(error).__name__}). Keeping the last validated board.')
if __name__=='__main__':main()
