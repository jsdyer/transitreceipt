"""Create a source-attributed index of Canadian transit-feed providers."""
from collections import defaultdict
import hashlib
from html import escape
import json
from pathlib import Path
import xml.etree.ElementTree as ET

BASE = 'https://coolcode.ca/transitreceipt/'


def page(title, url, body, prefix):
    return f'''<!doctype html><html lang="en-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} · Transit Receipt</title><meta name="description" content="{escape(title, quote=True)} in MobilityData's transit feed catalogue."><link rel="canonical" href="{url}"><link rel="stylesheet" href="{prefix}style.css"><script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script></head><body data-tool-id="transitreceipt"><header><a href="https://coolcode.ca/">CoolCode.ca</a> · <a href="{prefix}">Transit Receipt</a></header><main><section><h1>{escape(title)}</h1>{body}<p>No CoolCode account · No ads · <a href="/about/#our-commitments">How CoolCode works</a></p></section></main></body></html>'''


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
            body = '<p class="notice"><a href="../../?agency=translink#explorer">Follow saved bus estimates at Carvolth Exchange in Langley →</a></p>' + body
        elif provider == 'Halifax Transit':
            body = '<p class="notice"><a href="../../?agency=halifax#explorer">Compare Halifax bus estimates with vehicle sightings →</a></p>' + body
        url = BASE + 'feeds/'  + slug + '/'
        (folder / 'index.html').write_text(page(provider + ' transit data', url, body, '../../'), encoding='utf-8')
        routes.append(url)
        links.append(f'<li><a href="./{slug}/">{escape(provider)}</a> · {len(records)} active entries</li>')
    body = f'''<p>Search {len(data['records'])} Canadian feed catalogue entries from MobilityData, including historical and inactive entries. The search initially shows the entries marked active.</p><p>Catalogue metadata is CC0. Underlying feeds have their own terms and may require a key. Retrieved {escape(data['retrieved'])}.</p><label for="feed-query">Agency, community or feed type <input id="feed-query" type="search" value="Halifax Transit"></label><label><input id="feed-all" type="checkbox"> Include inactive and deprecated entries</label><p id="feed-status" role="status">Loading the catalogue…</p><ul id="feed-results"></ul><h2>Browse active providers</h2><ul>{''.join(links)}</ul><p><a href="{escape(data['source'], quote=True)}">MobilityData catalogue and licence</a></p><script type="module" src="../feeds.mjs"></script>'''
    (directory / 'index.html').write_text(page('Canadian transit data feeds', BASE + 'feeds/', body, '../'), encoding='utf-8')
    sitemap = ET.Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    for url in [BASE, BASE + 'feeds/'] + routes:
        ET.SubElement(ET.SubElement(sitemap, 'url'), 'loc').text = url
    ET.ElementTree(sitemap).write(Path(stage) / 'sitemap.xml', encoding='utf-8', xml_declaration=True)
