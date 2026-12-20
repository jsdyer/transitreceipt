"""Trafiklab Timetables, Göteborg Centralstation, area 740000002.

Data from Trafiklab.se (CC BY 4.0). Only departures flagged is_realtime
contain a forecast. Unflagged realtime values repeat the timetable.
https://www.trafiklab.se/api/our-apis/trafiklab-realtime-apis/timetables/
"""
from datetime import datetime, timezone
import json
from time import monotonic
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from networks import CLOCK, Failure, classify_text, download, require
from sweden import public_text

AREA = '740000002'
URL = 'https://realtime-api.trafiklab.se/v1/departures/' + AREA
STOCKHOLM = ZoneInfo('Europe/Stockholm')


def local_time(text, anchor):
    """Trafiklab local dates can repeat in autumn. Reject nonexistent spring dates."""
    require(isinstance(text, str) and len(text) >= 16 and text[10] == 'T')
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is not None:
        return int(moment.timestamp())
    candidates = {int(moment.replace(tzinfo=STOCKHOLM, fold=fold).timestamp()) for fold in (0, 1)}
    valid = [t for t in candidates if datetime.fromtimestamp(t, STOCKHOLM).replace(tzinfo=None) == moment]
    require(valid)
    return min(valid, key=lambda t: (abs(t-anchor), t))


def flag(value):
    require(type(value) is bool or value in ('true', 'false'))
    return value is True or value == 'true'


def parse(data, now):
    require(str(data['query']['query']) == AREA and isinstance(data['departures'], list))
    issued = local_time(data['timestamp'], now.timestamp())
    if not -120 <= now.timestamp()-issued <= 300:
        raise Failure('upstream')
    rows = []
    for call in data['departures']:
        if flag(call['canceled']):
            continue
        live = flag(call['is_realtime'])
        # Use the delay, when supplied, to place a schedule on the correct
        # side of the repeated autumn hour. Never infer an estimate from it.
        delay = call.get('delay')
        delta = delay if live and type(delay) is int else 0
        plan = local_time(call['scheduled'], issued+1800-delta)
        expected = None
        if live:
            expected = local_time(call['realtime'], plan+delta)
        if not issued <= (expected or plan) <= issued+3600:
            continue
        route = call['route']
        line = route.get('designation') or route['name']
        destination = route.get('direction') or route['destination']['name']
        require(public_text(line) and public_text(destination))
        rows.append(dict(line=line, destination=destination, scheduled=plan,
                         expected=expected, realtime=live))
    rows.sort(key=lambda r: r['expected'] or r['scheduled'])
    return dict(issuedAt=datetime.fromtimestamp(issued, timezone.utc).strftime(CLOCK), rows=rows[:80])


def fetch(key, now):
    # Never return an exception with the query URL, API key or raw body.
    try:
        if not key or not key.strip():
            raise Failure('missing')
        if any(not 33 <= ord(c) <= 126 for c in key):
            raise Failure('rejected')
        raw = download(URL+'?'+urlencode({'key':key}), {'Accept':'application/json'},
                       5*1024*1024, monotonic()+35)
        data = json.loads(raw)
        if not isinstance(data, dict) or 'departures' not in data:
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
