"""Create a source-attributed index of Canadian transit-feed providers."""
from collections import defaultdict
from datetime import date
import hashlib
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import urlencode
import xml.etree.ElementTree as ET

from common import TRANSLINK_NOTICE

BASE = 'https://coolcode.ca/transitreceipt/'
NOTICE = f'<p class="notice">{escape(TRANSLINK_NOTICE)}</p>'


def page(title, url, body, prefix, description=None, *, styles=""):
    description = description or title + " in MobilityData’s transit feed catalogue."
    return f'''<!doctype html><html lang="en-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)} · Transit Receipt</title><meta name="description" content="{escape(description, quote=True)}"><link rel="canonical" href="{url}"><link rel="icon" href="{prefix}ticket.svg"><link rel="stylesheet" href="{prefix}style.css">{styles}<script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script></head><body data-tool-id="transitreceipt"><header class="directory-head"><a href="{prefix}"><img src="{prefix}ticket.svg" width="40" height="40" alt="">Transit Receipt</a><a href="https://coolcode.ca/">CoolCode.ca</a></header><main><section><h1>{escape(title)}</h1>{body}<p>No CoolCode account · No ads · <a href="/about/#our-commitments">How CoolCode works</a></p></section></main></body></html>'''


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
        body = f'''<p>MobilityData lists {len(records)} active feed entries for this provider in the snapshot retrieved {escape(data['retrieved'])}.</p><ul>{details}</ul><p>A catalogue status is not a live availability check. A provider may require registration or impose its own terms for an underlying feed. GTFS describes schedules, GTFS-Realtime describes live transit updates, and GBFS describes shared mobility feeds.</p><p><a href="{escape(data['source'], quote=True)}">MobilityData catalogue and licence</a> · <a href="../">Search Canadian feeds</a> · <a href="../../">Transit Receipt</a></p>'''
        if provider == 'TransLink Vancouver':
            body = '<p class="notice"><a href="../../?agency=translink#explorer">See past estimates at Carvolth Exchange in Langley</a> · <a href="../../development-charges/">What do developers pay TransLink?</a></p>' + body
        elif provider == 'Société de transport de Laval':
            body = '<p class="notice"><a href="../../?agency=laval#explorer">Find an STL stop, scheduled departures and saved Laval service updates</a></p>' + body
        elif provider == 'Halifax Transit':
            body = '<p class="notice"><a href="../../?agency=halifax#explorer">See past Halifax bus estimates</a></p>' + body
        url = BASE + 'feeds/'  + slug + '/'
        (folder / 'index.html').write_text(page(provider + ' transit data', url, body, '../../'), encoding='utf-8')
        routes.append(url)
        links.append(f'<li><a href="./{slug}/">{escape(provider)}</a> · {len(records)} active entries</li>')
    body = f'''<p>Search {len(data['records'])} Canadian feed catalogue entries from MobilityData, including historical and inactive entries. The search initially shows the entries marked active.</p><p>Catalogue metadata is CC0. Underlying feeds have their own terms and may require a key. Retrieved {escape(data['retrieved'])}.</p><label for="feed-query">Agency, community or feed type <input id="feed-query" type="search" value="Halifax Transit"></label><label><input id="feed-all" type="checkbox"> Include inactive and deprecated entries</label><p id="feed-status" role="status">Loading the catalogue…</p><ul id="feed-results"></ul><h2>Browse active providers</h2><ul>{''.join(links)}</ul><p><a href="{escape(data['source'], quote=True)}">MobilityData catalogue and licence</a></p><script type="module" src="../feeds.mjs"></script>'''
    (directory / 'index.html').write_text(page('Canadian transit data feeds', BASE + 'feeds/', body, '../'), encoding='utf-8')
    sitemap = ET.Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    for url in [BASE, BASE + 'feeds/', BASE + 'development-charges/', BASE + 'gaps/', BASE + 'networks/', BASE + 'facilities/', BASE + 'sweden/', BASE + 'forecasts/', BASE + 'signals/', BASE + 'boards/', BASE + 'swiss/'] + routes + stop_pages(stage):
        ET.SubElement(ET.SubElement(sitemap, 'url'), 'loc').text = url
    ET.ElementTree(sitemap).write(Path(stage) / 'sitemap.xml', encoding='utf-8', xml_declaration=True)


# These are standalone pages. Use ordinary links and month groups without requiring JS.
STOP_STYLES = """<style>
main {max-width:64rem}
main h2 {font:700 1.25rem/1.3 system-ui,sans-serif;margin-top:1.6rem}
main details {border-bottom:1px solid var(--line)}
main summary {cursor:pointer;font-weight:650;padding:.7rem 0}
main .choices {list-style:none;display:grid;gap:.5rem;padding:0;margin:.25rem 0 1rem;
  grid-template-columns:repeat(auto-fill,minmax(min(100%,16rem),1fr))}
main .dates {grid-template-columns:repeat(auto-fill,minmax(min(100%,8rem),1fr));text-align:center}
main ul.choices li {margin:0}
.choices a {display:block;height:100%;padding:.65rem;background:white;border:1px solid var(--line);
  color:var(--accent);font-weight:600;border-radius:.4rem;overflow-wrap:anywhere}
.choices a:hover {background:var(--accent-light)}
</style>"""

# Only link to current service through the agency. Archive links use local save dates.
AGENCY_PAGES = {
    'halifax': ('Halifax Transit', 'Halifax Transit schedules',
                'https://www.halifax.ca/transportation/halifax-transit/routes-schedules'),
    'translink': ('TransLink', 'TransLink Next Bus', 'https://www.translink.ca/next-bus'),
}


def date_links(agency, entity, days):
    months = defaultdict(list)
    for day in sorted(days, key=lambda d: d['day'], reverse=True):
        if not day.get('count'):
            continue
        local = date.fromisoformat(day['day'])
        query = dict(agency=agency, entity=entity, day=day['day'])
        query.update(day.get('comparison') or day.get('example') or {})
        href = '../../?' + escape(urlencode(query)) + '#explorer'
        label = f'{local:%A, %B} {local.day}, {local.year}'
        months[local.strftime('%B %Y')].append(
            f'<li><a href="{href}" aria-label="{label}"><time datetime="{local}">'
            f'{local:%a, %b} {local.day}</time></a></li>')
    if not months:
        return '<p>No arrival estimates have been saved for this stop yet.</p>'
    groups = []
    for month, links in months.items():
        expanded = ' open' if not groups else ''
        groups.append(f'<details{expanded}><summary>{month}</summary>'
                      f'<ul class="choices dates">{"".join(links)}</ul></details>')
    return '<h2>When was the estimate saved?</h2><p>Choose a date in local time.</p>' + ''.join(groups)


def stop_order(pair):
    # Sort Bay 2 before Bay 11, and keep similarly named stops together.
    return re.sub(r'\d+', lambda match: match.group().zfill(8), pair[1]['name'].casefold())


def stop_pages(stage):
    """Retain each stop's public address without interpreting estimates as arrivals."""
    catalog = json.loads((stage / 'data/browse.json').read_text())
    routes, groups = [], []
    index = stage / 'stops'
    index.mkdir(exist_ok=True)
    for agency, a in catalog['agencies'].items():
        provider, label, url = AGENCY_PAGES.get(agency, (a['name'], '', ''))
        today = f'<p>Travelling today? <a href="{url}">{label}</a></p>' if url else ''
        links = []
        for entity, stop in sorted(a['stops'].items(), key=stop_order):
            slug = entity.replace(':', '-')
            path = 'stops/' + slug + '/'
            folder = stage / path
            folder.mkdir(exist_ok=True)
            name = stop['name']
            title = name + ' · past bus estimates'
            description = f'Browse arrival estimates that {provider} published for {name} by local date.'
            body = (f'<p>These are {escape(provider)}’s past arrival estimates. '
                    'We only saved occasional updates, so we can’t confirm when the bus actually arrived. Choose a date to see one saved trip.</p>'
                    + today + date_links(agency, entity, stop['days'])
                    + '<p><a href="../">Choose another stop</a> · '
                      f'<a href="../../?agency={escape(agency)}#method">How the archive works</a></p>')
            if agency == 'translink':
                body += ('<p><a href="../../development-charges/">TransLink development charges</a></p>'
                         + NOTICE)
            (folder / 'index.html').write_text(page(title, BASE + path, body, '../../', description,
                                                     styles=STOP_STYLES), encoding='utf-8')
            routes.append(BASE + path)
            if any(day.get('count') for day in stop['days']):
                links.append(f'<li><a href="./{escape(slug)}/">{escape(name)}</a></li>')
        if links:
            heading = 'Langley · TransLink' if agency == 'translink' else provider
            groups.append(f'<h2>{escape(heading)}</h2>{today}<ul class="choices">{"".join(links)}</ul>')
    title = 'Past bus estimates by stop'
    description = 'Find the arrival estimates Halifax Transit and TransLink published for selected stops in Halifax and Langley.'
    body = ('<p>Choose a stop to see what the agency predicted on a past date. '
            'These saved estimates can’t tell you whether a bus was late.</p>'
            + (''.join(groups) or '<p>No dates are available yet.</p>')
            + '<p><a href="../feeds/">Canadian transit feed directory</a></p>')
    if 'translink' in catalog['agencies']:
        body += NOTICE
    (index / 'index.html').write_text(page(title, BASE + 'stops/', body, '../', description,
                                            styles=STOP_STYLES), encoding='utf-8')
    return [BASE + 'stops/'] + routes
