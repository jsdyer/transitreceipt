"""Dated educational sample of one Châtelet Métro 4 platform from PRIM.

Contains information from Île-de-France Mobilités PRIM, made available
under the Licence Mobilité. https://cloud.fabmob.io/s/eYWWJBdM3fQiFNm/download
https://prim.iledefrance-mobilites.fr/fr/apis/idfm-ivtr-requete_unitaire
"""
from datetime import datetime, timezone
import json
from time import monotonic

from networks import CLOCK, Failure, classify_text, download, require
from sweden import public_text

PLATFORM = 'STIF:StopPoint:Q:463158:'
URL = 'https://prim.iledefrance-mobilites.fr/marketplace/stop-monitoring?MonitoringRef=' + PLATFORM
LINE = 'STIF:Line::C01374:'


def epoch(text):
    moment = datetime.fromisoformat(text)
    require(moment.tzinfo is not None)
    return int(moment.timestamp())


def value(field):
    if isinstance(field, list):
        return value(field[0]) if field else None
    return field.get('value') if isinstance(field, dict) else field


def parse(data, now):
    service = data['Siri']['ServiceDelivery']
    delivery, = service['StopMonitoringDelivery']
    require(isinstance(service['StopMonitoringDelivery'], list))
    if delivery.get('ErrorCondition') or delivery.get('Status', True) not in (True, 'true'):
        raise Failure('upstream')
    issued = epoch(delivery.get('ResponseTimestamp') or service['ResponseTimestamp'])
    if not -120 <= now.timestamp()-issued <= 300:
        raise Failure('upstream')
    visits = delivery['MonitoredStopVisit']
    require(isinstance(visits, list))
    rows = []
    for visit in visits:
        require(value(visit['MonitoringRef']) == PLATFORM)
        trip = visit['MonitoredVehicleJourney']
        require(value(trip['LineRef']) == LINE)
        call = trip['MonitoredCall']
        status = call.get('DepartureStatus', '').lower()
        if status in ('cancelled','canceled','missed','departed','notexpected','noreport'):
            continue
        # SIRI's default onTime does not imply a supplied scheduled departure.
        plan = epoch(call['AimedDepartureTime']) if call.get('AimedDepartureTime') else None
        expected = epoch(call['ExpectedDepartureTime']) if call.get('ExpectedDepartureTime') else None
        if plan is None and expected is None:
            # An arrival-only call cannot supply a departure.
            require(call.get('ExpectedArrivalTime') or call.get('AimedArrivalTime'))
            continue
        if not issued <= (expected or plan) <= issued+3600:
            continue
        destination = (value(call.get('DestinationDisplay')) or value(trip.get('DestinationName'))
                       or value(trip.get('DirectionName')))
        require(public_text(destination))
        rows.append(dict(line='M4', destination=destination, scheduled=plan,
                         expected=expected, realtime=expected is not None))
    rows.sort(key=lambda r: r['expected'] or r['scheduled'])
    return dict(issuedAt=datetime.fromtimestamp(issued, timezone.utc).strftime(CLOCK), rows=rows[:80])


def fetch(key, now):
    try:
        if not key or not key.strip():
            raise Failure('missing')
        if any(not 33 <= ord(c) <= 126 for c in key):
            raise Failure('rejected')
        raw = download(URL, {'Accept':'application/json','apikey':key},
                       2*1024*1024, monotonic()+35)
        data = json.loads(raw)
        if not isinstance(data, dict) or 'Siri' not in data:
            raise Failure(classify_text(raw[:2048]))
        result = parse(data, now)
        require(key not in json.dumps(result, ensure_ascii=False))
        return result
    except Failure as exc:
        state = str(exc) if str(exc) in ('missing','rejected','quota','upstream') else 'invalid'
    except OSError:
        state = 'upstream'
    except Exception:
        state = 'invalid'
    raise Failure(state)
