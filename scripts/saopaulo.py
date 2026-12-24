"""SPTrans Olho Vivo v2.1. Only the inferred feed minute and derived counts leave CI.

https://www.sptrans.com.br/desenvolvedores/api-do-olho-vivo-guia-de-referencia/documentacao-api/
"""
from datetime import datetime, timedelta, timezone
from http.cookiejar import CookieJar
import json
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener
from zoneinfo import ZoneInfo

from networks import CLOCK, Failure, NoRedirect, classify_text, http_state, require

BASE = 'https://api.olhovivo.sptrans.com.br/v2.1'
ZONE = ZoneInfo('America/Sao_Paulo')
MAX_BYTES = 12 * 1024 * 1024
SESSION_SECONDS = 70  # One login plus one citywide read, within the 120 s clock check.


def issued_at(hour, now):
    # hr contains a local clock only. Pick the nearest calendar day across midnight.
    require(isinstance(hour, str) and re.fullmatch(r'[0-9]{1,2}:[0-9]{2}', hour))
    local = now.astimezone(ZONE)
    h, m = map(int, hour.split(':'))
    minute = local.replace(hour=h, minute=m, second=0, microsecond=0)
    nearest = min((minute + timedelta(days=d) for d in (-1, 0, 1)),
                  key=lambda t: abs(t - local))
    issued = nearest.astimezone(timezone.utc)
    if not -120 <= (now-issued).total_seconds() <= 1200:
        raise Failure('upstream')
    return issued


def measurement(value):
    # SPTrans documents ta as UTC even when the suffix is absent.
    if not isinstance(value, str) or 'T' not in value:
        return 0
    try:
        date = datetime.fromisoformat(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return max(0, int(date.timestamp()))
    except (ValueError, OverflowError, OSError):
        return 0


def positions(data, now):
    try:
        issued = issued_at(data['hr'], now)
        stamp = int(issued.timestamp())
        lines = data['l']
        require(isinstance(lines, list))
        latest = {}
        for line in lines:
            reports = line['vs']
            require(isinstance(reports, list) and type(line['qv']) is int and line['qv'] == len(reports))
            for report in reports:
                prefix = report['p']
                require(type(prefix) in (int, str) and re.fullmatch('[0-9]{1,15}', str(prefix)))
                key = int(prefix)
                require(key > 0)
                lat, lon = report.get('py'), report.get('px')
                located = (type(lat) in (int, float) and type(lon) in (int, float)
                           and -90 <= lat <= 90 and -180 <= lon <= 180 and (lat, lon) != (0, 0))
                t = measurement(report.get('ta'))
                # One report per prefix, independent of line order. At the same
                # timestamp prefer a usable position, including untimed records.
                candidate = (t if t <= stamp+60 else 0, located)
                latest[key] = max(candidate, latest.get(key, (0, False)))
        # A day-old response can have the right hh:mm. Check the dated reports too.
        newest = max((t for t, _ in latest.values()), default=0)
        if newest and newest < stamp - 12*3600:
            raise Failure('upstream')
        timed = [t for t, located in latest.values() if located and t]
        return dict(issuedAt=issued.strftime(CLOCK), total=len(latest),
                    located=sum(located for _, located in latest.values()), timed=len(timed),
                    recent=sum(t >= stamp-300 for t in timed))
    except Failure:
        raise
    except Exception:
        raise Failure('invalid') from None


def request(opener, path, deadline, *, login=False):
    req = Request(BASE + path, data=b'' if login else None, headers={
        'User-Agent': 'CoolCode-TransitReceipt/1 (+https://coolcode.ca/transitreceipt/)',
        'Accept': 'application/json', 'Accept-Encoding': 'identity', 'Cache-Control': 'no-store'})
    limit = 4096 if login else MAX_BYTES
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise Failure('upstream')
    try:
        with opener.open(req, timeout=remaining) as response:
            if response.status != 200:
                raise Failure(http_state(response.status))
            body = response.read(limit + 1)
            if time.monotonic() > deadline:
                raise Failure('upstream')
    except HTTPError as exc:
        with exc:
            state = http_state(exc.code)
            if exc.code in (400, 403):
                result = classify_text(exc.read(2048))
                if result != 'invalid':
                    state = result
            raise Failure(state) from None
    if not 0 < len(body) <= limit:
        raise Failure('invalid')
    try:
        data = json.loads(body)
    except (UnicodeError, ValueError):
        raise Failure(classify_text(body[:2048])) from None
    if data is False:
        raise Failure('rejected')
    if (login and data is not True) or (not login and (not isinstance(data, dict) or 'l' not in data)):
        raise Failure(classify_text(body[:2048])) from None
    return data


def fetch(city, key, now):
    if city != 'saopaulo':
        raise Failure('invalid')
    if not isinstance(key, str) or not key or any(not 33 <= ord(c) <= 126 for c in key):
        raise Failure('rejected')
    try:
        # The API mandates a query token only on login. Discard the private
        # session after its single fixed-host lookup, including on errors.
        session = build_opener(NoRedirect(), HTTPCookieProcessor(CookieJar()))
        deadline = time.monotonic() + SESSION_SECONDS
        request(session, '/Login/Autenticar?' + urlencode({'token':key}), deadline, login=True)
        data = request(session, '/Posicao', deadline)
    except Failure:
        raise
    except Exception:
        # Network errors can include the full login URL or a session cookie.
        raise Failure('upstream') from None
    return positions(data, now)
