"""Create a source-attributed index of Canadian transit-feed providers."""
from collections import defaultdict
from common import TRANSLINK_NOTICE
import hashlib
from html import escape
import json
from pathlib import Path
import xml.etree.ElementTree as ET

BASE = 'https://coolcode.ca/transitreceipt/'
NOTICE = f'<p class="notice">{escape(TRANSLINK_NOTICE)}</p>'


def page(title, url, body, prefix, description=None):
    description = description or title + " in MobilityData’s transit feed catalogue."
    return f'''<!doctype html><html lang="en-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} · Transit Receipt</title><meta name="description" content="{escape(description, quote=True)}"><link rel="canonical" href="{url}"><link rel="icon" href="{prefix}ticket.svg"><link rel="stylesheet" href="{prefix}style.css"><script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script></head><body data-tool-id="transitreceipt"><header class="directory-head"><a href="{prefix}"><img src="{prefix}ticket.svg" width="40" height="40" alt="">Transit Receipt</a><a href="https://coolcode.ca/">CoolCode.ca</a></header><main><section><h1>{escape(title)}</h1>{body}<p>No CoolCode account · No ads · <a href="/about/#our-commitments">How CoolCode works</a></p></section></main></body></html>'''


def build_feeds(root, stage):
    data = json.loads((Path(root) / 'web/data/feeds.json').read_text(encoding='utf-8'))
    directory = Path(stage) / 'feeds'
    directory.mkdir()
    groups = defaultdict(list)
    for record in data['records']:
        if record['status'] == 'active':
            groups[record['provider']].append(record)
    routes, links = [], []
    for provider, records in sorted(groups.items()):
        slug = hashlib.sha256(provider.encode()).hexdigest()[:16]
        folder = directory / slug
        folder.mkdir()
        details = ''.join(f'<li>{escape(row["type"])} · {escape(row["municipality"])} · {escape(row["province"])} · {escape(row["id"])}</li>' for row in records)
        body = f'''<p>MobilityData lists {len(records)} active feed entries for this provider in the snapshot retrieved {escape(data['retrieved'])}.</p><ul>{details}</ul><p>A catalogue status is not a live availability check. A provider may require registration or impose its own terms for an underlying feed. GTFS describes schedules, GTFS-Realtime describes live transit updates, and GBFS describes shared mobility feeds.</p><p><a href="{escape(data['source'], quote=True)}">MobilityData catalogue and licence</a> · <a href="../">Search Canadian feeds</a> · <a href="../../">Compare saved bus predictions</a></p>'''
        if provider == 'TransLink Vancouver':
            body = '<p class="notice"><a href="../../?agency=translink#explorer">Follow saved bus estimates at Carvolth Exchange in Langley →</a> · <a href="../../development-charges/">What do developers pay TransLink?</a></p>' + body
        elif provider == 'Halifax Transit':
            body = '<p class="notice"><a href="../../?agency=halifax#explorer">Compare Halifax bus estimates with vehicle sightings →</a></p>' + body
        url = BASE + 'feeds/'  + slug + '/'
        (folder / 'index.html').write_text(page(provider + ' transit data', url, body, '../../'), encoding='utf-8')
        routes.append(url)
        links.append(f'<li><a href="./{slug}/">{escape(provider)}</a> · {len(records)} active entries</li>')
    body = f'''<p>Search {len(data['records'])} Canadian feed catalogue entries from MobilityData, including historical and inactive entries. The search initially shows the entries marked active.</p><p>Catalogue metadata is CC0. Underlying feeds have their own terms and may require a key. Retrieved {escape(data['retrieved'])}.</p><label for="feed-query">Agency, community or feed type <input id="feed-query" type="search" value="Halifax Transit"></label><label><input id="feed-all" type="checkbox"> Include inactive and deprecated entries</label><p id="feed-status" role="status">Loading the catalogue…</p><ul id="feed-results"></ul><h2>Browse active providers</h2><ul>{''.join(links)}</ul><p><a href="{escape(data['source'], quote=True)}">MobilityData catalogue and licence</a></p><script type="module" src="../feeds.mjs"></script>'''
    (directory / 'index.html').write_text(page('Canadian transit data feeds', BASE + 'feeds/', body, '../'), encoding='utf-8')
    sitemap = ET.Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    for url in [BASE, BASE + 'feeds/', BASE + 'development-charges/'] + routes + stop_pages(stage):
        ET.SubElement(ET.SubElement(sitemap, 'url'), 'loc').text = url
    ET.ElementTree(sitemap).write(Path(stage) / 'sitemap.xml', encoding='utf-8', xml_declaration=True)


def stop_pages(stage):
    """One indexable, stable stop page with links back to local day comparisons."""
    from urllib.parse import urlencode
    catalog = json.loads((stage/'data/browse.json').read_text())
    routes, links = [], []
    for agency, a in catalog['agencies'].items():
        for entity, stop in sorted(a['stops'].items()):
            slug = entity.replace(':','-')
            path = 'stops/'+slug+'/'
            folder = stage/path
            folder.mkdir(parents=True,exist_ok=True)
            title = a['name']+' · '+stop['name']+' bus arrivals'
            description = 'Explore saved arrival estimates at '+stop['name']+' and see where vehicle sightings can be compared with the published timetable.'
            days = []
            for day in stop['days']:
                s = day['summary']
                query = dict(agency=agency,entity=entity,day=day['day'])
                if day.get('comparison'):
                    query.update(day['comparison'])
                elif day.get('example'):
                    query.update(day['example'])
                href = '../../?'+escape(urlencode(query))+'#explorer'
                result = (f"{s['early']} earlier, {s['equal']} exact, {s['late']} later than timetable"
                          if s['compared'] else 'No timetable and sighting pair')
                days.append(f'<li><a href="{href}">{day["day"]} · {day["count"]} receipts</a> · '
                            f'{s["compared"]} of {s["visits"]} visits compared · {result}</li>')
            body = (f'<p>{escape(description)}</p><h2>Choose a local date</h2>'
                    '<p>Each visit counts once per date the prediction was saved. A sighting is a sampled vehicle report. '
                    'Gaps are common and a first sighting can follow the actual arrival. Exact means the same second. '
                    'The transit agency may use a different on-time window.</p><ul>'+''.join(days)+'</ul>'
                    '<p><a href="../">All sampled stops</a> · <a href="../../#method">Sources and matching rules</a></p>')
            if agency=='translink':
                body=NOTICE+body
                body+='<p><a href="../../development-charges/">How much could a development near Carvolth Exchange pay TransLink?</a></p>'
            (folder/'index.html').write_text(page(title,BASE+path,body,'../../',description))
            routes.append(BASE+path)
            links.append(f'<li><a href="./{slug}/">{escape(title)}</a> · {len(days)} dates</li>')
    title = 'Halifax and TransLink bus arrival history by stop'
    description = 'Browse sampled Halifax stops and Carvolth Exchange bays by local date. Compare bus estimates, timetables and first vehicle sightings.'
    body = '<p>'+description+'</p><ul>'+''.join(links)+'</ul><a href="../feeds/">Canadian transit feed directory</a>'
    if 'translink' in catalog['agencies']:
        body=NOTICE+body
    (stage/'stops/index.html').write_text(page(title,BASE+'stops/',body,'../',description))
    return [BASE+'stops/']+routes
