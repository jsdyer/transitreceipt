"""One downtown Portland sample from the Arrivals v2 service.

Only estimated, boardable arrivals are comparable to the scheduled stop time.
https://developer.trimet.org/ws_docs/arrivals2_ws.shtml
"""
from datetime import datetime, timezone
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from networks import CLOCK, Failure, NoRedirect, classify_text, http_state, require


URL = 'https://developer.trimet.org/ws/v2/arrivals'
KEY = 'TRIMET_APP_ID'
# SW 5th & Alder, SW 6th & Alder, Pioneer Square South and North,
# Pioneer Place/SW 5th, Pioneer Courthouse/SW 6th.
STOPS = ('7586', '7747', '8334', '8383', '7646', '7777')
MAX_BYTES = 2_000_000


def error_state(raw):
    text = raw[:4096].lower()
    if re.search(rb'(quota|throttl|exceed.{0,50}limit|limit.{0,50}exceed)', text):
        return 'quota'
    if re.search(rb'app(lication)?[ _-]?id\b', text):
        return 'rejected'
    if re.search(rb'(temporarily unavailable|maintenance|server error)', text):
        return 'upstream'
    return classify_text(text)


def request_data(key):
    query = urlencode({'locIDs': ','.join(STOPS), 'minutes': 60, 'json': 'true',
                       'showPosition': 'false', 'appID': key}, safe=',')
    request = Request(URL + '?' + query, headers={
        'Accept': 'application/json',
        'User-Agent': 'CoolCode-TransitReceipt/1 (+https://coolcode.ca/transitreceipt/)'
    })
    try:
        with build_opener(NoRedirect()).open(request, timeout=25) as response:
            if response.status != 200:
                raise Failure('upstream')
            raw = response.read(MAX_BYTES + 1)
            require(0 < len(raw) <= MAX_BYTES)
            return raw
    except HTTPError as err:
        with err:
            status = http_state(err.code)
            if err.code in (400, 403):
                reason = error_state(err.read(4096))
                if reason != 'invalid' or err.code == 400:
                    status = reason
            raise Failure(status) from None


def seconds(ms):
    if isinstance(ms, str) and re.fullmatch(r'[0-9]{13}', ms):
        ms = int(ms)
    require(type(ms) is int and 10**12 <= ms < 10**13)
    return ms // 1000


def label(value):
    require(isinstance(value, str))
    text = ' '.join(value.replace('\u200b', '').split())
    require(0 < len(text) <= 150 and text.isprintable()
            and not re.search(r'https?://|appid=|[<>]', text, re.I))
    return text


def parse(raw, now):
    try:
        body = json.loads(raw)
    except (ValueError, UnicodeError):
        raise Failure(error_state(raw)) from None
    data = body.get('resultSet', body)
    if data.get('errorMessage') or data.get('error'):
        raise Failure(error_state(json.dumps(data.get('errorMessage') or data['error']).encode()))
    require('resultSet' in body)
    issued = seconds(data['queryTime'])
    if not -120 <= now.timestamp() - issued <= 300:
        raise Failure('upstream')

    stops = {}
    for item in data['location']:
        stop_id = str(item['id'])
        require(stop_id in STOPS and stop_id not in stops)
        stops[stop_id] = (label(item['desc']), item.get('passengerCode'))
    require(set(stops) == set(STOPS))
    require(isinstance(data['arrival'], list))

    trips = {}
    for item in data['arrival']:
        status = item['status']
        require(status in ('estimated', 'scheduled', 'delayed', 'canceled', 'cancelled'))
        if status != 'estimated':
            continue
        # Streetcar can repeat its forecast as the schedule. An equal pair on
        # ordinary buses or light rail, however, is a legitimate zero difference.
        if any(item.get(k) for k in ('streetCar', 'nextBusFeed', 'dropOffOnly',
                                     'newTrip', 'trackingError')):
            continue
        stop, access = stops[str(item.get('locid', item.get('locID')))]
        if access in ('A', 'N'):
            continue
        scheduled, forecast = seconds(item['scheduled']), seconds(item['estimated'])
        if not issued <= forecast <= issued + 3600:
            continue
        require(abs(scheduled - issued) <= 7200)
        trip = item.get('tripID', item.get('tripId'))
        require(type(trip) in (int, str) and str(trip).strip())
        route = str(item['route'])
        require(route.isascii() and route.isdigit() and len(route) <= 6)
        sign = label(item.get('fullSign') or item.get('fullsign') or item.get('shortSign'))
        row = dict(route=route, stop=stop, towards=sign, scheduled=scheduled, forecast=forecast)
        # Ties can occur when a trip visits multiple nearby platforms.
        rank = (forecast, scheduled, route, stop, sign)
        if str(trip) not in trips or rank < trips[str(trip)][0]:
            trips[str(trip)] = (rank, row)
    rows = [row for _, row in sorted(trips.values(), key=lambda pair: pair[0])]
    return dict(issuedAt=datetime.fromtimestamp(issued, timezone.utc).strftime(CLOCK),
                rows=rows[:100], total=len(rows))


def collect(now, keys):
    key = (keys.get(KEY) or '').strip()
    if not key:
        return {'portland': 'missing'}, None
    try:
        sample = parse(request_data(key), now)
        require(key not in json.dumps(sample, ensure_ascii=False))
        return {'portland': 'ok'}, sample
    except Failure as exc:
        state = exc.args[0] if exc.args else None
        if state not in ('quota', 'rejected', 'upstream'):
            state = 'invalid'
    except OSError:
        state = 'upstream'
    except Exception:
        # HTTP exceptions can contain the app ID. Only return fixed states.
        state = 'invalid'
    return {'portland': state}, None
