#!/usr/bin/env python3
"""Build a browser tool using Python's standard library; no network required."""
from datetime import datetime
from html import escape
import json
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import urlencode, urlsplit
from feed_pages import build_feeds
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def metadata(root=ROOT):
    tool = json.loads((root / "tool.json").read_text(encoding="utf-8"))
    required = {"id", "title", "description", "category", "tags", "icon", "url", "source", "hosting", "access", "data_info"}
    if not isinstance(tool, dict) or not required.issubset(tool) or set(tool) - required - {"result_directory"}:
        raise ValueError("tool.json has missing or unknown fields")
    for key in required - {"tags", "data_info"}:
        if not isinstance(tool[key], str) or not tool[key].strip():
            raise ValueError(f"tool.json: {key} must be a nonempty string")
    if not SLUG.fullmatch(tool["id"]) or tool["url"] != f'/{tool["id"]}/' or tool["hosting"] != "project":
        raise ValueError("Use a lowercase tool ID, matching /id/ URL and project hosting")
    if not isinstance(tool["tags"], list) or not all(isinstance(t, str) and t.strip() for t in tool["tags"]):
        raise ValueError("tags must be an array of nonempty strings")
    if tool["access"] != "browser":
        raise ValueError("This starter produces an immediately usable browser tool; use access: browser")
    info = tool["data_info"]
    if (not isinstance(info, dict) or info.get("mode") not in ("snapshot", "live", "local", "reference", "mixed")
            or not isinstance(info.get("detail"), str) or not info["detail"].strip()):
        raise ValueError("Describe the tool's inputs for its homepage card in data_info")
    guide = (root / "README.md").read_text(encoding="utf-8")
    begin, end = "<!-- coolcode:guide -->", "<!-- /coolcode:guide -->"
    if guide.count(begin) != 1 or guide.count(end) != 1 or not guide.partition(begin)[2].partition(end)[0].strip() or guide.index(begin) > guide.index(end):
        raise ValueError("Include a practical README note between the coolcode:guide markers")
    source = urlsplit(tool["source"])
    if source.scheme != "https" or not source.hostname or source.username is not None or any(c.isspace() for c in tool["source"]) or "\\" in tool["source"]:
        raise ValueError("source must be an HTTPS URL without credentials or whitespace")
    return tool


def halifax_links(board):
    """Match only an unambiguous last scheduled call per stop, route and local day."""
    stops = {}
    for entity, stop in board['stops'].items():
        days = {}
        for day, rows in stop['days'].items():
            final = {}
            for stamp, line, destination, _ in rows:
                if line in final and final[line][0] == stamp and final[line][1] != destination:
                    final[line] = [stamp, None]
                else:
                    final[line] = [stamp, destination]
            days[day] = {key: value for key, value in final.items() if value[1]}
        stops[entity] = {'code': stop['code'], 'days': days}
    return {'sha256': board['sha256'], 'stops': stops, 'source_notice': board['source_notice']}


def timing_examples(data, agencies):
    """Link a real early and late sighting when each exists in the recent edition."""
    links = {}
    for receipt in data["receipts"]:
        agency = receipt["entity"].split(":", 1)[0]
        settings = agencies[agency]
        zone = ZoneInfo(settings.get("display_timezone", settings["timezone"]))
        captured = datetime.fromisoformat(receipt["captured_at"].replace("Z", "+00:00"))
        for point in receipt["items"]:
            observation = data["observations"].get(receipt["entity"]+"|"+point["target"])
            if not point.get("schedule") or not observation or observation["value"] <= captured.timestamp():
                continue
            gap = observation["value"] - point["schedule"]["value"]
            direction = "early" if gap < 0 else "late" if gap > 0 else "exact"
            if direction in links:
                continue
            day = captured.astimezone(zone).date()
            query = urlencode(dict(agency=agency, entity=receipt["entity"], day=day,
                                   receipt=receipt["id"], target=point["target"]))
            label = f'{abs(gap)//60} min {abs(gap)%60} sec {direction}' if gap else 'Exact timetable match'
            label = label.replace(' early', ' before schedule').replace(' late', ' after schedule')
            links[direction] = f'<a href="?{escape(query)}#explorer">{escape(settings["name"])} · Vehicle report {label} · {day}</a>'
    return '<p class="examples"><strong>Try a recorded sighting</strong> '+ ' · '.join(
        links[k] for k in ("early","exact","late") if k in links) + '</p>' if links else ''


def stop_example(data, agencies):
    fallback = matched = None
    for receipt in data["receipts"]:
        captured = datetime.fromisoformat(receipt["captured_at"].replace("Z", "+00:00"))
        for point in receipt["items"]:
            if fallback is None:
                fallback = (receipt, point, None)
            observed = data["observations"].get(receipt["entity"] + "|" + point["target"])
            if observed and observed["value"] > captured.timestamp():
                if point.get("schedule"):
                    return example_markup(receipt, point, observed, agencies)
                matched = matched or (receipt, point, observed)
    if matched:
        return example_markup(*matched, agencies)
    if fallback:
        return example_markup(*fallback, agencies)
    return '<p>No stop predictions were retained during this collection window.</p><a href="#method">Read the collection coverage</a>'


def example_markup(receipt, point, observed, agencies):
    agency = agencies.get(receipt["entity"].split(":", 1)[0], {})
    zone = ZoneInfo(agency.get("display_timezone", agency.get("timezone", "UTC")))
    predicted = datetime.fromtimestamp(point["value"], zone)
    day = predicted.strftime("%b %d, %Y").replace(" 0", " ")
    route = point.get("route")
    name = point.get("public_route") or agency.get("route_reference", {}).get("routes", {}).get(route)
    prefix = " for feed route ID " if agency.get("route_reference") and not name else " for Route "
    subject = prefix + str(name or route) if route else ""
    text = f'The saved arrival estimate{subject} was {predicted:%H:%M:%S %Z}.'
    if observed:
        sighting = datetime.fromtimestamp(observed["value"], zone)
        stamp = sighting.strftime("%H:%M:%S %Z")
        if predicted.date() != sighting.date():
            stamp += sighting.strftime(" on %b %d, %Y")
        seconds = int(observed["value"] - point["value"])
        minutes, remainder = divmod(abs(seconds), 60)
        duration = " ".join(part for part in (f"{minutes} min" if minutes else "", f"{remainder} sec" if remainder else "") if part)
        difference = f'{duration} {"later" if seconds > 0 else "earlier"} than predicted' if seconds else "the predicted time"
        text += f' The first retained vehicle sighting was at {stamp}, {difference}.'
    else:
        text += " No matching sighting is available in this snapshot."
    if observed and point.get("schedule"):
        schedule = point["schedule"]
        planned = datetime.fromtimestamp(schedule["value"], zone)
        delta = observed["value"] - schedule["value"]
        minute, second = divmod(abs(delta), 60)
        gap = " ".join(x for x in [f"{minute} min" if minute else "", f"{second} sec" if second else ""] if x)
        direction = "later" if delta > 0 else "earlier"
        timing = f"{gap} {direction}" if delta else "at the same time"
        qualifier = "approximate " if schedule["approximate"] else ""
        text += f" The {qualifier}timetable time was {planned:%H:%M:%S}. The sighting was {timing}."
    source = f'<a href="./{escape(receipt["file"], quote=True)}">Saved prediction</a>'
    if observed:
        source += f' · <a href="./{escape(observed["file"], quote=True)}">Vehicle sighting</a>'
    action = "Inspect this stop comparison" if observed else "Inspect this saved prediction"
    local_day = datetime.fromisoformat(receipt["captured_at"].replace("Z","+00:00")).astimezone(zone).date()
    query = urlencode(dict(agency=receipt["entity"].split(":", 1)[0], entity=receipt["entity"],
                           day=local_day, receipt=receipt["id"], target=point["target"]))
    verified = "yes" if observed and point.get("schedule") else "no"
    return (
        f'<span class="ticket-label">SAVED STOP EXAMPLE · {day}</span>'
        f'<h2>{escape(receipt["label"])}</h2><p>{escape(text)}</p>'
        f'<a id="open-example" data-observed="{verified}" href="?{escape(query)}#explorer" data-receipt="{escape(receipt["id"], quote=True)}" '
        f'data-entity="{escape(receipt["entity"], quote=True)}" data-day="{local_day}" data-target="{escape(point["target"], quote=True)}">{action} ↓</a>'
        f'<details><summary>Source receipts</summary><p id="example-evidence">{source}</p></details>'
    )


def build(root=ROOT):
    tool = metadata(root)
    output = root / "dist"
    if output.is_symlink():
        raise ValueError("dist must not be a symlink")
    web = root / "web"
    if web.is_symlink() or any(p.is_symlink() for p in web.rglob("*")):
        raise ValueError("web/ must not contain symlinks")
    with tempfile.TemporaryDirectory(prefix="coolcode-tool-") as temporary:
        stage = Path(temporary) / "site"
        shutil.copytree(web, stage)
        from boards import publish as board_health
        from signals import embed as signal_health
        from networks import health
        from sweden import health as sweden_health
        from forecasts import health as forecast_health
        networks = stage / 'data/world/networks.json'
        sweden = stage / 'data/world/sweden.json'
        (stage / 'api-health.json').write_text(json.dumps(
            health(json.loads(networks.read_bytes()) if networks.exists() else None) +
            sweden_health(json.loads(sweden.read_bytes()) if sweden.exists() else None) +
            forecast_health(stage / 'data/world') + signal_health(stage) + board_health(stage))+'\n')
        index = stage / "index.html"
        page = index.read_text(encoding="utf-8")
        for token, key in {"TITLE": "title", "DESCRIPTION": "description", "TOOL_ID": "id", "SOURCE_URL": "source"}.items():
            placeholder = "{{" + token + "}}"
            if placeholder not in page:
                raise ValueError(f"Missing template placeholder: {placeholder}")
            page = page.replace(placeholder, escape(tool[key], quote=True))
        slug = tool["id"]
        on_coolcode = (
            slug != "coolcode-tool-template"
            and tool["source"].rstrip("/") == f"https://github.com/jsdyer/{slug}"
        )
        reporting = {
            "{{VISIT_COUNTER}}": '<script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script>',
            "{{ISSUE_LINK}}": f'<a href="https://coolcode.ca/report/?tool={slug}" referrerpolicy="no-referrer">Report an issue</a>',
        }
        for placeholder, markup in reporting.items():
            if placeholder not in page:
                raise ValueError(f"Missing template placeholder: {placeholder}")
            page = page.replace(placeholder, markup if on_coolcode else "")
        if re.search(r"\{\{[A-Z_]+\}\}", page):
            raise ValueError("Unresolved template placeholder in web/index.html")
        from build_data import assemble
        data = assemble(root, stage)
        from delivery import publish_options
        page = page.replace("<!-- receipt-downloads -->", publish_options(stage))
        from forecast_changes import write_changes
        write_changes(stage / 'data')
        from laval import split as split_laval
        split_laval(stage)
        from halifax import split as split_halifax
        split_halifax(stage)
        schedule = stage / 'data/world/stop-schedule.json'
        if schedule.exists():
            from stop_schedule import verify
            boards = json.loads(schedule.read_bytes())
            verify(boards)
            if 'halifax' in boards:
                (stage / 'data/halifax-links.json').write_text(
                    json.dumps(halifax_links(boards['halifax']),separators=(',', ':'))+'\n')
            if 'translink' in boards:
                from translink_network import split
                from network_samples import empty, verify as verify_samples
                split(stage, boards['translink'])
                from position_history import split as split_positions
                window = next((p['gps'] for p in data['collection']['providers']
                               if p['name']=='TransLink · Metro Vancouver' and 'gps' in p),None)
                split_positions(stage,window)
                samples = stage / 'data/world/network-samples.json'
                if samples.exists():
                    verify_samples(json.loads(samples.read_bytes()))
                else:
                    samples.write_text(json.dumps(empty())+'\n')
            stamps = {k: v['checked'] for k,v in boards.items() if k != 'checked'}
            # Check the older of the two local timetables independently from the hourly feed.
            stamps['oldest'] = min(stamps.values())
            (stage / 'data/schedule-status.json').write_text(json.dumps(stamps)+'\n')
        agencies = json.loads((root / "config.json").read_text(encoding="utf-8"))
        page = page.replace("<!-- stop-example -->", stop_example(data, agencies))
        page = page.replace("<!-- timing-examples -->", timing_examples(data, agencies))
        from common import TRANSLINK_NOTICE
        page = page.replace("<!-- translink-notice -->", escape(TRANSLINK_NOTICE))
        index.write_text(page, encoding="utf-8")
        if tool['id'] == 'transitreceipt' and tool['source'] == 'https://github.com/jsdyer/transitreceipt':
            build_feeds(root, stage)
            if datetime.now().year > 2026:
                print("::warning::Review the dated TransLink development charge bylaw and accounts.")
        (stage / ".nojekyll").touch()
        if output.exists():
            shutil.rmtree(output)
        shutil.copytree(stage, output)
    print(f'Built dist/ for {tool["id"]}')


if __name__ == "__main__":
    try:
        build()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Build failed: {exc}")
