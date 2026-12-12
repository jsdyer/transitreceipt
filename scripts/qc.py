"""Aggregate bus GTFS-RT by public route. Private requests never leave the runner."""
from datetime import datetime, timezone
from hashlib import sha256
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler, Request
import os
import re

from google.transit import gtfs_realtime_pb2 as gtfs

AGENT = 'CoolCode-Receipts/1.0 (+https://coolcode.ca/transitreceipt/)'
STM_ROOT = 'https://api.stm.info/pub/od/gtfs-rt/ic/v2/'
STO_ROOT = 'https://gtfs.sto.ca/download.php'


class NoRedirects(HTTPRedirectHandler):
    """A different host must never receive credentials."""
    def redirect_request(self, *args):
        return None


def realtime_request(city, kind, when):
    headers = {'User-Agent': AGENT, 'Cache-Control': 'no-cache'}
    if city == 'stm':
        endpoint = {'positions': 'vehiclePositions', 'trips': 'tripUpdates'}[kind]
        key = os.environ['STM_CLIENT_ID'].strip()
        if not key:
            raise ValueError('Missing STM ID')
        headers['apiKey'] = key
        url = STM_ROOT + endpoint
    elif city == 'stm_via_transitland':
        endpoint = {'positions': 'vehicle_positions.pb', 'trips': 'trip_updates.pb'}[kind]
        key = os.environ['TRANSITLAND_API_KEY'].strip()
        if not key:
            raise ValueError('Missing Transitland key')
        headers['apikey'] = key
        url = ('https://transit.land/api/v2/rest/feeds/f-f25d-socitdetransportdemontral~rt/'
               'download_latest_rt/' + endpoint)
    elif city == 'sto':
        key = os.environ['STO_GTFS_RT_PUBLIC_KEY'].strip().upper()
        secret = os.environ['STO_GTFS_RT_SECRET'].strip()
        if not re.fullmatch('[A-F0-9]{32}', key) or not re.fullmatch('[a-fA-F0-9]{64}', secret):
            raise ValueError('Check STO configuration')
        stamp = when.astimezone(timezone.utc).strftime('%Y%m%dT%H%MZ')
        signature = sha256((secret + stamp).encode()).hexdigest().upper()
        kind = {'positions': 'vehicule', 'trips': 'trip'}[kind]
        url = STO_ROOT + '?' + urlencode({'hash': signature, 'file': kind, 'key': key})
    else:
        raise ValueError('Unknown source')
    return Request(url, headers=headers)


def realtime(city, kind):
    try:
        req = realtime_request(city, kind, datetime.now(timezone.utc))
        with build_opener(NoRedirects()).open(req, timeout=25) as response:
            data = response.read(25_000_001)
        if len(data) > 25_000_000:
            raise ValueError('Unexpected size')
        feed = gtfs.FeedMessage.FromString(data)
        if not feed.IsInitialized() or not feed.header.timestamp or feed.header.incrementality:
            raise ValueError('Invalid feed')
        return feed
    except HTTPError as err:
        invalid = city == 'stm' and err.read(64).strip().lower() == b'invalid api key'
        print(city, kind, 'HTTP', int(err.code), 'key rejected' if invalid else '')
    except KeyError:
        print(city, kind, 'Configuration missing')
    except Exception:
        print(city, kind, 'Feed unavailable or invalid')
    return None
