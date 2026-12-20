"""GTFS Realtime vehicle position coverage. Keep only aggregate counters and feed time."""
from datetime import datetime, timezone
import gzip
import io
import time

from google.protobuf.message import DecodeError
from google.transit import gtfs_realtime_pb2 as gtfs

from networks import CLOCK, Failure, classify_text, download, require


# PID's vehicle feed covers several modes. WMATA's feed here is Metrobus only.
FEEDS = {
    'prague': ('https://api.golemio.cz/v2/vehiclepositions/gtfsrt/vehicle_positions.pb',
               'X-Access-Token'),
    'washington': ('https://api.wmata.com/gtfs/bus-gtfsrt-vehiclepositions.pb', 'api_key'),
    # Realtime Compat includes Auckland buses, trains and ferries.
    'auckland': ('https://api.at.govt.nz/realtime/legacy/vehiclelocations',
                 'Ocp-Apim-Subscription-Key'),
    # NSW bus feed, without a Sydney municipal boundary.
    'sydney': ('https://api.transport.nsw.gov.au/v1/gtfs/vehiclepos/buses', 'Authorization'),
}
MAX_BYTES = 16 * 1024 * 1024


def positions(raw, now):
    """Measure a full position feed against its issue time, without retaining its rows."""
    try:
        require(0 < len(raw) <= MAX_BYTES)
        if raw.startswith(b'\x1f\x8b'):
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw = stream.read(MAX_BYTES + 1)
            require(0 < len(raw) <= MAX_BYTES)
        message = gtfs.FeedMessage()
        try:
            message.ParseFromString(raw)
        except DecodeError:
            # Some gateways return HTML or JSON error text with status 200.
            body = raw[:2048].lower()
            state = classify_text(body)
            if state == 'invalid' and any(problem in body for problem in
                                          (b'invalid subscription key', b'invalid token',
                                           b'invalid_token', b'expired token')):
                state = 'rejected'
            raise Failure(state) from None
        header = message.header
        require(message.IsInitialized() and header.incrementality == gtfs.FeedHeader.FULL_DATASET)
        require(header.gtfs_realtime_version in ('1.0', '2.0') and header.timestamp > 0)
        issued = header.timestamp
        if not -120 <= int(now.timestamp()) - issued <= 1200:
            raise Failure('upstream')

        seen = set()
        located = timed = recent = 0
        for row in message.entity:
            require(row.id and row.id not in seen and not row.is_deleted and row.HasField('vehicle'))
            seen.add(row.id)
            report = row.vehicle
            lat, lon = report.position.latitude, report.position.longitude
            # Ignore missing coordinates, non-finite values and the common (0,0) default.
            if not (-90 <= lat <= 90 and -180 <= lon <= 180 and (lat or lon)):
                continue
            located += 1
            measured = report.timestamp
            if 0 < measured <= issued + 60:
                timed += 1
                if measured >= issued - 300:
                    recent += 1
        return dict(issuedAt=datetime.fromtimestamp(issued, timezone.utc).strftime(CLOCK),
                    total=len(message.entity), located=located, timed=timed, recent=recent)
    except Failure:
        raise
    except Exception:
        # Suppress decoder errors that could contain provider text.
        raise Failure('invalid') from None


def fetch(city, key, now):
    if city not in FEEDS:
        raise Failure('invalid')
    url, header = FEEDS[city]
    if not isinstance(key, str) or not key or any(not 33 <= ord(c) <= 126 for c in key):
        raise Failure('rejected')
    headers = {header: 'apikey ' + key if city == 'sydney' else key, 'Accept-Encoding': 'identity'}
    if city == 'auckland':
        headers['Accept'] = 'application/x-protobuf'  # The default is JSON.
    try:
        raw = download(url, headers, MAX_BYTES, time.monotonic() + 35)
    except Failure:
        raise
    except Exception:
        raise Failure('upstream') from None
    return positions(raw, now)
