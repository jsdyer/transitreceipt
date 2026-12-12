"""Verify public feed shapes. Report only field names, counts and HTTP status."""
import json, os, urllib.request as req
from urllib.parse import urlencode
from concurrent.futures import ThreadPoolExecutor

class Strict(req.HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def read(url,q=None,headers=None,body=None):
    request=req.Request(url+('?' + urlencode(q) if q else ''),headers={'User-Agent':'CoolCode.ca Transit Receipt/1.0 (https://coolcode.ca/transitreceipt/)',**(headers or {})},data=json.dumps(body).encode() if body else None)
    with req.build_opener(Strict).open(request,timeout=30) as f:
        data=f.read(30_000_000)
    return data

def key(name):return os.environ[name].strip()
def test(n):
    try:
        if n=='nyc':
            from google.transit import gtfs_realtime_pb2 as rt
            msg=rt.FeedMessage()
            msg.ParseFromString(read('https://gtfsrt.prod.obanyc.com/vehiclePositions',{'key':key('MTA_BUS_TIME_API_KEY')}))
            return n,len(msg.entity),sum(bool(i.vehicle.trip.route_id) for i in msg.entity)
        if n=='bods':
            d=json.loads(read('https://data.bus-data.dft.gov.uk/api/v1/dataset/',{'api_key':key('BODS_API_KEY'),'limit':100,'status':'published'}))
            return n,int(d['count']),len(d['results']),list(d['results'][0])
        if n=='mdb':
            d=json.loads(read('https://api.mobilitydatabase.org/v1/tokens',headers={'Content-Type':'application/json'},body={'refresh_token':key('MOBILITY_DATABASE_REFRESH_TOKEN')}))
            f=json.loads(read('https://api.mobilitydatabase.org/v1/feeds',{'limit':500},headers={'Authorization':'Bearer '+d['access_token']}))
            return n,len(f),list(f[0]),list(f[0]['locations'][0]) if f[0].get('locations') else []
        if n=='tfl':
            d=json.loads(read('https://api.tfl.gov.uk/Line/Mode/tube,overground,dlr,elizabeth-line,tram,bus/Status',{'app_key':key('TFL_API_KEY')}))
            return n,len(d),len({i['id'] for i in d})
        if n=='land':
            d=json.loads(read('https://transit.land/api/v2/rest/operators',{'limit':1000},headers={'apikey':key('TRANSITLAND_API_KEY')}))
            f=d['operators']
            return n,len(f),list(f[0]),list(d.get('meta') or {}),type(f[0].get('places')).__name__,list(f[0]['places'][0]) if f[0].get('places') else []
    except Exception as e:return n,type(e).__name__,getattr(e,'code',0)
with ThreadPoolExecutor(5) as pool:
    for result in pool.map(test,['nyc','bods','tfl','mdb','land']):print('Source shape',result)
