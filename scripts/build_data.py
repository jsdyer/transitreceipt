"""Build a recent dashboard while keeping every receipt downloadable."""
import gzip,json,shutil
from datetime import timedelta
from pathlib import Path
from common import attribution,date,validate

def assemble(root,output):
    receipts=[]; manifest=[]
    for path in sorted((root/'archive').glob('*/*.json.gz')):
        item=validate(json.loads(gzip.decompress(path.read_bytes())))
        relative=path.relative_to(root).as_posix()
        # Keep tracked receipts immutable. Only the downloadable copies of
        # pre-notice TransLink records need a metadata field added at build time.
        destination=output/relative
        destination.parent.mkdir(parents=True,exist_ok=True)
        notice=attribution(item['entity'])
        if notice and item.get('source_notice') != notice['source_notice']:
            item={**item, **notice}
            destination.write_bytes(gzip.compress((json.dumps(item,ensure_ascii=False,separators=(',',':'))+'\n').encode(),mtime=0))
        else:
            shutil.copyfile(path,destination)
        item['file']=relative
        manifest.append({**notice, **{k:item.get(k) for k in ['id','kind','entity','label','captured_at','issued_at','provenance','source_url','source_sha256','file']}})
        receipts.append(item)
    if not receipts: raise ValueError('No real source receipts; collect before building')
    alerts={r['id']:r for r in receipts if r['kind']=='alerts'}
    (output/'data'/'alerts').mkdir(parents=True,exist_ok=True)
    for r in receipts:
        key=r.get('alerts')
        if key and key!='unavailable':
            a=alerts.get(key)
            if not a or a['entity']!=r['entity'].split(':')[0] or date(a['captured_at'])>date(r['captured_at']):
                raise ValueError('Missing, unrelated or future alert receipt')
    latest=max(date(r['captured_at']) for r in receipts)
    cutoff=latest-timedelta(days=14)
    recent=[r for r in receipts if date(r['captured_at'])>=cutoff]
    predictions=[]; observations={}
    for r in recent:
        if r['kind']=='forecast': predictions.append(r)
        elif r['kind']=='observation':
            for p in r['items']:
                key=r['entity']+'|'+p['target']
                obs=dict(p,captured_at=r['captured_at'],source_url=r['source_url'],file=r['file'])
                if key not in observations or (r.get('measurement')=='stop-encounter' and p['value']<observations[key]['value']) or (r.get('measurement')!='stop-encounter' and r['captured_at']>observations[key]['captured_at']): observations[key]=obs
    data={'schema':1,'last_capture':max(r['captured_at'] for r in receipts),'archive_began':min(r['captured_at'] for r in receipts),'archive_count':len(receipts),'receipts':sorted(predictions,key=lambda r:r['captured_at'],reverse=True),'observations':observations,'collection':json.loads((root/'collection-status.json').read_text())}
    (output/'data').mkdir(exist_ok=True)
    if any(r.get('source_notice') for r in recent):
        data.update(attribution('translink'))
    (output/'data/index.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n')
    # Keep operational checks independent of the growing receipt archive.
    status = {key: data[key] for key in ('archive_count', 'last_capture', 'collection')}
    (output/'data/status.json').write_text(json.dumps(status, ensure_ascii=False) + '\n', encoding='utf-8')
    (output/'data/archive.json').write_text(json.dumps(manifest,ensure_ascii=False,separators=(',',':'))+'\n')
    from delivery import archive_options
    archive_options(output / "data", manifest)
    browse(receipts, json.loads((root/"config.json").read_text()), output/"data", dict(status, archive_began=data["archive_began"]), root/"timetables")
    return data


def browse(receipts, agencies, output, status, reference_dir):
    """Keep first paint small. Each local stop-day has its own evidence and predictions."""
    from zoneinfo import ZoneInfo
    from collections import defaultdict
    references = {}
    for path in reference_dir.glob("*.json.gz"):
        references[path.name.split(".")[0]] = json.loads(gzip.decompress(path.read_bytes()))
    examples = defaultdict(dict)
    days = defaultdict(list)
    sightings = defaultdict(dict)
    catalog = dict(status, agencies={
        key: dict(**attribution(key), name=a['name'], timezone=a.get('display_timezone', a['timezone']), stops={})
        for key, a in agencies.items()
    })
    for item in receipts:
        if item['kind']=='alerts':continue
        entity = item['entity']
        agency = agencies[entity.split(':')[0]]
        if item['kind'] == 'forecast':
            local = date(item['captured_at']).astimezone(ZoneInfo(agency.get('display_timezone', agency['timezone'])))
            days[entity, local.date().isoformat()].append(item)
        else:
            for point in item['items']:
                key = entity + '|' + point['target']
                previous = sightings[entity].get(key)
                if previous is None or point['value'] < previous['value']:
                    sightings[entity][key] = dict(point, file=item['file'])
    (output/'days').mkdir()
    for (entity, day), items in sorted(days.items(), reverse=True):
        agency, stop = entity.split(':', 1)
        config = agencies[agency]
        items.sort(key=lambda r:r['captured_at'], reverse=True)
        evidence = {}
        matched = 0
        rows = []
        for item in items:
            stamp = date(item['captured_at']).timestamp()
            points = []
            hits = 0
            for p in item['items']:
                key = entity + '|' + p['target']
                seen = sightings[entity].get(key)
                if seen and seen['value'] > stamp:
                    evidence[key] = seen
                    hits += 1
                # Older immutable receipts predate capture-time route labels.
                ref = config.get('route_reference', {})
                route = p.get('public_route')
                if not route and ref.get('from','') <= day <= ref.get('through',''):
                    route = ref.get('routes', {}).get(p.get('route'))
                schedule = p.get('schedule')
                reference = references.get(agency, {})
                if schedule is None and item['captured_at'] <= reference.get('through',''):
                    hit = reference['matches'].get(p['target']+'|'+p.get('route',''))
                    if hit:
                        schedule = dict(hit, source=reference['source'])
                p.update(public_route=route, schedule=schedule)  # Share the same comparison with the featured example.
                uid = item.get('alerts')
                if uid and uid != 'unavailable':
                    observed = seen and seen['value'] > stamp
                    # Keep one example per visit in this sampling window, preferring a later sighting.
                    old = examples[uid].get(key)
                    if not old or (observed and not old['seen']):
                        scope = {field:p[field] for field in ('target','route','public_route','agency_id','route_type','direction_id') if field in p}
                        examples[uid][key] = dict(scope,entity=entity,day=day,receipt=item['id'],
                                                  at=seen['value'] if observed else p['value'],seen=bool(observed))
                points.append(p)
            matched += bool(hits)
            rows.append(dict(id=item['id'], entity=entity, captured_at=item['captured_at'],
                             issued_at=item.get('issued_at'), source_url=item['source_url'],
                             file=item['file'], hits=hits, items=points, alerts=item.get('alerts')))
        summary = daily_summary(rows, evidence)
        path = f'days/{agency}-{stop}-{day}.json'
        (output/path).write_text(json.dumps(dict(**attribution(agency), receipts=rows, observations=evidence, summary=summary),
                                            separators=(',', ':'))+'\n')
        record = catalog['agencies'][agency]['stops'].setdefault(entity, dict(
            name=items[0]['label'].removeprefix(config['name']+' · '), days=[]))
        seen = {}
        example = None
        for row in reversed(rows):
            for point in row['items']:
                first = seen.setdefault(point['target'], point['value'])
                if first != point['value']:
                    example = dict(receipt=row['id'], target=point['target'])
        comparison = next((dict(receipt=r['id'], target=p['target']) for r in rows
                           for p in r['items'] if p['schedule'] and
                           evidence.get(entity+'|'+p['target'],{}).get('value',0) > date(r['captured_at']).timestamp()), None)
        record['days'].append(dict(day=day, file=path, summary=summary, comparison=comparison, example=example, count=len(rows), matched=matched,
                                   latest=rows[0]['captured_at'], latestMatch=next((r['captured_at'] for r in rows if r['hits']), None)))
    # Load this index and the selected window only when the visitor opens the archive.
    windows = defaultdict(list)
    for r in sorted((r for r in receipts if r['kind']=='alerts'),key=lambda r:r['captured_at'],reverse=True):
        uid = r['id']
        windows[r['entity']].append(dict(**attribution(r['entity']), id=uid,at=r['captured_at'],count=len(r['items'])))
        visits = sorted(examples[uid].values(),key=lambda v:not v['seen'])
        (output/'alerts'/(uid+'.json')).write_text(json.dumps(dict(r,visits=visits),separators=(',',':'))+'\n')
    (output/'alerts/index.json').write_text(json.dumps(windows,separators=(',',':'))+'\n')
    (output/'browse.json').write_text(json.dumps(catalog, separators=(',', ':'))+'\n')

def daily_summary(rows, evidence):
    """Count each trip-stop visit once on this capture date, even after repeated estimates."""
    from collections import Counter
    from statistics import median
    visits = {}
    for row in rows:
        for p in row['items']:
            visit = visits.setdefault(p['target'], {'times':set(), 'seen':None})
            if p.get('schedule'):
                visit['times'].add(p['schedule']['value'])
            seen = evidence.get(row['entity']+'|'+p['target'])
            if seen and seen['value'] > date(row['captured_at']).timestamp():
                visit['seen'] = seen['value']
    differences = [v['seen']-next(iter(v['times'])) for v in visits.values()
                   if v['seen'] is not None and len(v['times']) == 1]
    counts = Counter('early' if n < 0 else 'late' if n > 0 else 'equal' for n in differences)
    return dict(visits=len(visits), compared=len(differences), early=counts['early'],
                equal=counts['equal'], late=counts['late'],
                median=median(differences) if differences else None)
