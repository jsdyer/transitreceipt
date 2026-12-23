"""Aggregate Intendencia de Montevideo bus reports. No feed clock is supplied.

https://api.montevideo.gub.uy/apidocs/publictransport
https://api.montevideo.gub.uy/docs/manualdeconexion.pdf
"""
from datetime import datetime, timezone
import json
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from networks import Failure, NoRedirect, classify_text, http_state, require

TOKEN = 'https://mvdapi-auth.montevideo.gub.uy/auth/realms/pci/protocol/openid-connect/token'
BUSES = 'https://api.montevideo.gub.uy/api/transportepublico/buses'
HEADERS = {'Accept': 'application/json', 'Accept-Encoding': 'identity', 'Cache-Control': 'no-store',
           'User-Agent': 'CoolCode-TransitReceipt/1 (+https://coolcode.ca/transitreceipt/)'}
MAX_BYTES = 8 * 1024 * 1024


def measured_at(value):
    if not isinstance(value, str) or 'T' not in value:
        return None
    try:
        when = datetime.fromisoformat(value)
        # The municipal schema defines timestamp as UTC.
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return when.timestamp()
    except (ValueError, OSError, OverflowError):
        return None


def has_position(location):
    if not isinstance(location, dict) or location.get('type') != 'Point':
        return False
    point = location.get('coordinates')
    if not isinstance(point, list) or len(point) != 2:
        return False
    lon, lat = point
    return (type(lon) in (int, float) and type(lat) in (int, float)
            and -180 <= lon <= 180 and -90 <= lat <= 90 and (lon, lat) != (0, 0))


def positions(rows, now):
    # Use the same second as the published check. Measuring relative to the
    # newest bus instead could make an old response appear current.
    reference = int(now.timestamp())
    located = timed = recent = newest = 0
    if not isinstance(rows, list):
        raise Failure('invalid')
    for row in rows:
        if (not isinstance(row, dict) or ('busId' not in row and row.get('eType') != 'bus')
                or not ('location' in row or 'timestamp' in row)):
            raise Failure('invalid')
        if not has_position(row.get('location')):
            continue
        located += 1
        measured = measured_at(row.get('timestamp'))
        if measured is not None and 0 < measured <= reference + 60:
            timed += 1
            newest = max(newest, measured)
            recent += measured >= reference - 300
    # A nonempty response in an unrecognized schema is not a quiet hour.
    if rows and not timed:
        raise Failure('invalid')
    if timed and newest < reference - 1200:
        raise Failure('upstream')
    return dict(issuedAt=None, total=len(rows), located=located, timed=timed, recent=recent)


def request(session, req, deadline, limit):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise Failure('upstream')
    try:
        with session.open(req, timeout=remaining) as response:
            if response.status != 200:
                raise Failure(http_state(response.status))
            body = response.read(limit + 1)
            if time.monotonic() > deadline:
                raise Failure('upstream')
    except HTTPError as exc:
        with exc:
            state = http_state(exc.code)
            if exc.code in (400, 403):
                message = exc.read(2048).lower()
                if b'invalid_client' in message or b'unauthorized_client' in message:
                    state = 'rejected'
                elif classify_text(message) == 'quota':
                    state = 'quota'
            raise Failure(state) from None
    if not 0 < len(body) <= limit:
        raise Failure('invalid')
    try:
        data = json.loads(body)
    except (UnicodeError, ValueError):
        raise Failure(classify_text(body[:2048])) from None
    if isinstance(data, dict) and 'error' in data:
        if data['error'] in ('invalid_client', 'unauthorized_client', 'invalid_token'):
            raise Failure('rejected')
        raise Failure(classify_text(body[:2048]))
    return data


def fetch(city, pair, now):
    require(city == 'montevideo')
    client_id, secret = pair
    try:
        session = build_opener(NoRedirect())
        deadline = time.monotonic() + 35
        form = urlencode({'grant_type': 'client_credentials', 'client_id': client_id,
                          'client_secret': secret}).encode('ascii')
        login = Request(TOKEN, data=form, headers={
            **HEADERS, 'Content-Type': 'application/x-www-form-urlencoded'})
        auth = request(session, login, deadline, 64 * 1024)
        token = auth.get('access_token') if isinstance(auth, dict) else None
        if (not isinstance(token, str) or not token or len(token) > 16384
                or any(not 33 <= ord(c) <= 126 for c in token)
                or str(auth.get('token_type', 'Bearer')).lower() != 'bearer'):
            raise Failure('invalid')
        req = Request(BUSES, headers={**HEADERS, 'Authorization': 'Bearer ' + token})
        rows = request(session, req, deadline, MAX_BYTES)
    except Failure:
        raise
    except Exception:
        # Never forward provider text, credentials, request URLs or headers.
        raise Failure('upstream') from None
    return positions(rows, now)
