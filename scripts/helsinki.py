"""One fixed Digitransit HSL query, retaining only matched public departures.

Source: https://www.digitransit.fi/en/developers/apis/1-routing-api/stops/
Station IDs checked in https://infopalvelut.storage.hsldev.com/gtfs/hsl.zip.
The API reports serviceDay and offsets, but no per-prediction publication time.
"""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import re
from urllib.error import HTTPError
from urllib.request import Request, build_opener
from zoneinfo import ZoneInfo

from networks import CLOCK, Failure, NoRedirect, classify_text, http_state, require

KEY = 'DIGITRANSIT_SUBSCRIPTION_KEY'
ENDPOINT = 'https://api.digitransit.fi/routing/v2/hsl/gtfs/v1'
STATIONS = {'railwaySquare': 'HSL:1000003', 'elielSquare': 'HSL:1000002'}
LIMIT = 1_000_000
LOCAL = ZoneInfo('Europe/Helsinki')
# One request with a fixed upper bound for each station across all its platforms.
_FIELDS = """{
  gtfsId
  name
  stoptimesWithoutPatterns(numberOfDepartures: 60, timeRange: 3600) {
    serviceDay scheduledDeparture realtimeDeparture departureDelay
    realtime realtimeState pickupType headsign
    stop { gtfsId }
    trip { gtfsId tripHeadsign route { shortName } }
  }
}"""
QUERY = 'query CoolCodeDepartures {\n' + '\n'.join(
    f'  {name}: station(id: "{gtfs_id}") ' + _FIELDS
    for name, gtfs_id in STATIONS.items()
) + '\n}'


def _error(body):
    """Map error messages and GraphQL extension codes to safe receipt states."""
    text = body.lower().replace(b'_', b' ').replace(b'-', b' ')
    if re.search(rb'(too many requests|rate limit|quota|throttl|resource exhausted)', text):
        return 'quota'
    if re.search(rb'(unauthenticated|forbidden|invalid subscription|missing subscription)', text):
        return 'rejected'
    state = classify_text(text)
    if state == 'invalid' and re.search(rb'(internal server error|unavailable|gateway timeout)', text):
        return 'upstream'
    return state


def _download(key, now):
    request = Request(ENDPOINT, data=json.dumps({'query': QUERY}).encode(), headers={
        'digitransit-subscription-key': key,
        'User-Agent': 'CoolCode-TransitReceipt/1 (+https://coolcode.ca/transitreceipt/)',
        'Content-Type': 'application/json', 'Accept': 'application/json',
        'Cache-Control': 'no-cache'
    })
    try:
        with build_opener(NoRedirect()).open(request, timeout=25) as response:
            if response.status != 200:
                raise Failure(http_state(response.status))
            age = int(response.headers.get('Age', '0'))
            date = response.headers.get('Date')
            if not 0 <= age <= 300 or (date and not -120 <=
                    (now - parsedate_to_datetime(date)).total_seconds() <= 300):
                raise Failure('upstream')
            return response.read(LIMIT + 1)
    except HTTPError as error:
        with error:
            code = error.code
            state = http_state(code)
            if code in (400, 403):
                reason = _error(error.read(4096))
                if reason != 'invalid' or code == 400:
                    state = reason
        raise Failure(state) from None


def _label(value):
    require(isinstance(value, str) and 0 < len(value.strip()) <= 160
            and value.isprintable() and not re.search(r'https?://|[?&]key=', value, re.I))
    return value.strip()


def _sample(raw, now):
    require(0 < len(raw) <= LIMIT)
    try:
        doc = json.loads(raw)
    except (UnicodeDecodeError, ValueError):
        raise Failure(_error(raw[:4096])) from None
    # A partial GraphQL response cannot establish complete station coverage.
    if not isinstance(doc, dict) or doc.get('errors') or not doc.get('data'):
        raise Failure(_error(raw))
    issued = int(now.timestamp())
    unique = {}
    seen = {}
    for alias, expected in STATIONS.items():
        station = doc['data'][alias]
        require(station['gtfsId'] == expected)
        stop = _label(station['name'])
        calls = station['stoptimesWithoutPatterns']
        require(isinstance(calls, list) and len(calls) <= 60)
        for call in calls:
            require(type(call['realtime']) is bool)
            # The API also fills realtimeDeparture with the timetable for some calls.
            if (not call['realtime'] or call['realtimeState'] != 'UPDATED'
                    or call['pickupType'] != 'SCHEDULED'):
                continue
            day, scheduled, forecast, delay = (call[name] for name in (
                'serviceDay', 'scheduledDeparture', 'realtimeDeparture', 'departureDelay'))
            require(all(type(v) is int for v in (day, scheduled, forecast, delay)))
            require(0 <= scheduled < 172800 and -3600 <= forecast < 176400
                    and forecast - scheduled == delay)
            # Accept midnight or the GTFS noon-minus-12h base on DST transitions.
            origin = datetime.fromtimestamp(day, LOCAL)
            require(origin.minute == origin.second == 0 and (
                origin.hour == 0 or datetime.fromtimestamp(day + 43200, LOCAL).hour == 12))
            # Offsets can exceed 24:00. The API already supplies the base instant
            # for this service day, including the local UTC offset. Never rezone it.
            scheduled += day
            forecast += day
            if not issued - 300 <= forecast <= issued + 7200:
                raise Failure('upstream')
            if not issued <= forecast <= issued + 3600:
                continue
            require(abs(scheduled - issued) <= 7200)
            tid, sid = call['trip']['gtfsId'], call['stop']['gtfsId']
            require(all(isinstance(v, str) and v.startswith('HSL:') and len(v) > 4
                        for v in (tid, sid)))
            row = dict(route=_label(call['trip']['route']['shortName']), stop=stop,
                       towards=_label(call['headsign'] or call['trip']['tripHeadsign']),
                       scheduled=scheduled, forecast=forecast)
            # Prevent contradictory repeats and multiple counts for one trip.
            require(seen.setdefault((tid, day, sid, scheduled), row) == row)
            ref = (tid, day)
            if ref not in unique or forecast < unique[ref]['forecast']:
                unique[ref] = row
    rows = sorted(unique.values(), key=lambda r: (r['forecast'], r['route'], r['stop'], r['towards']))
    return dict(issuedAt=now.astimezone(timezone.utc).strftime(CLOCK),
                rows=rows[:100], total=len(rows))


def collect(now, keys, fetch=_download):
    """Return a fixed status and a sanitized sample, never a raw provider error."""
    try:
        key = keys.get(KEY, '').strip()
        if not key:
            raise Failure('missing')
        require(now.utcoffset() is not None)
        sample = _sample(fetch(key, now), now)
        require(key not in json.dumps(sample, ensure_ascii=False))
        return {'helsinki': 'ok'}, sample
    except Failure as error:
        state = str(error)
        if state not in ('missing', 'rejected', 'quota', 'upstream', 'invalid'):
            state = 'invalid'
    except (OSError, EOFError):
        state = 'upstream'
    except Exception:
        state = 'invalid'
    return {'helsinki': state}, None
