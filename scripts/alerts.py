"""One separately dated GTFS-RT alert snapshot per agency and sampling window."""
from datetime import datetime, timezone
import json
from urllib.parse import urlencode
from google.transit import gtfs_realtime_pb2 as gtfs
from common import download, iso, now, record, save


def english(field):
    choices = sorted(field.translation, key=lambda t: 0 if t.language.lower().startswith('en') else 1 if not t.language else 2)
    return next((t.text.strip()[:1800] for t in choices if t.text.strip()), '')


def selector(entity):
    # Every specified restriction must match. Preserve unknown restrictions as unsupported.
    result = {}
    for field, value in entity.ListFields():
        if field.name == 'trip':
            for key, val in value.ListFields():
                if key.name in ('trip_id','route_id','direction_id','start_date','start_time'):
                    result['trip.'+key.name] = str(val)
                else:
                    result['unsupported'] = 'trip.'+key.name
        elif field.name in ('route_id','stop_id','agency_id','route_type','direction_id'):
            result[field.name] = str(value)
        else:
            result['unsupported'] = field.name
    return result


def snapshot(agency, config, raw, captured):
    feed = gtfs.FeedMessage.FromString(raw)
    header = feed.header
    if (not feed.IsInitialized() or header.incrementality or
            not -60 <= captured.timestamp()-header.timestamp <= 86400):
        raise ValueError('Missing, differential or out-of-date alert feed')
    notices = []
    for entity in feed.entity:
        if entity.is_deleted or not entity.HasField('alert'):
            raise ValueError('Unexpected alert feed entity')
        alert = entity.alert
        periods = [[getattr(p,k) if p.HasField(k) else None for k in ('start','end')]
                   for p in alert.active_period]
        notices.append(dict(id=entity.id, title=english(alert.header_text) or 'Service notice',
                            description=english(alert.description_text), periods=periods,
                            effect=gtfs.Alert.Effect.Name(alert.effect),
                            selectors=[selector(s) for s in alert.informed_entity]))
    return record('alerts',agency,config['name'],config['alerts'],raw,notices,
                  captured_at=iso(captured), issued_at=iso(datetime.fromtimestamp(header.timestamp,timezone.utc)))


def capture(agency, config, key):
    url = config['alerts'] + ('?'+urlencode({'apikey':key}) if key else '')
    try:
        raw = download(url,limit=8_000_000)
        receipt = snapshot(agency,config,raw,now())
        if key and key in json.dumps(receipt):
            raise ValueError('Credential in source')
        path = save(receipt)
        print(agency,len(receipt['items']),'service alerts saved',flush=True)
        return path.name.split('-')[-1].split('.')[0]
    except Exception as error:
        # Alert outages must not interrupt vehicle sampling or expose the authenticated URL.
        print('::warning::',agency,'alert snapshot unavailable',type(error).__name__,flush=True)
        return 'unavailable'
