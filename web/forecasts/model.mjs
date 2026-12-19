export const cities = {
  portland: {
    title: 'Portland arrivals', zone: 'America/Los_Angeles', hours: 4,
    sources: {portland: 'TriMet* Arrivals v2'},
    area: 'Six downtown stops in Portland, Oregon, around SW 5th and 6th at Alder and Pioneer Courthouse Square.',
    method: 'We check hourly for boardable, estimated arrivals. The window starts at the feed timestamp. Some timetable times are interpolated. Schedule-only entries and Portland Streetcar are excluded. Data is provided as is.',
    source: 'https://developer.trimet.org/ws_docs/arrivals2_ws.shtml',
    credit: 'TriMet* Arrivals v2', terms: '* TriMet and TransitTracker are registered trademarks of TriMet. All rights reserved.',
    licence: 'https://developer.trimet.org/appid/registration/', label: 'Terms of use'
  },
  helsinki: {
    title: 'Helsinki departures', zone: 'Europe/Helsinki', hours: 4,
    sources: {helsinki: 'Digitransit HSL'},
    area: 'Two stations by Helsinki Central Railway Station, Rautatientori and Elielinaukio.',
    method: 'Every hour we request up to 60 departures per station. We keep only trips marked as updated in real time. The window starts at retrieval because the source gives no separate timestamp for each prediction.',
    source: 'https://www.digitransit.fi/en/developers/apis/1-routing-api/stops/',
    credit: '© Digitransit via HSL', licence: 'https://creativecommons.org/licenses/by/4.0/', label: 'CC BY 4.0'
  },
  stockholm: {
    title: 'Stockholm departures', zone: 'Europe/Stockholm', hours: 42,
    sources: {static: 'Sweden 3 timetable', realtime: 'SL trip updates'},
    area: 'SL services in Stockholm County with a matching trip, service date and stop in the national timetable.',
    method: 'Once a day we match SL trip updates to the GTFS Sweden 3 timetable. The window starts at the feed timestamp. We omit ambiguous matches and trips without an eligible departure prediction. Coverage varies by route.',
    source: 'https://www.trafiklab.se/api/gtfs-datasets/gtfs-sweden/',
    credit: 'Samtrafiken / Trafiklab GTFS Sweden 3', licence: 'https://creativecommons.org/publicdomain/zero/1.0/', label: 'CC0 1.0'
  }
};

export const statuses = {
  ok: 'Check passed', missing: 'Credential missing', rejected: 'Access rejected',
  upstream: 'Provider unavailable', quota: 'Request limit reached', invalid: 'Data failed validation'
};
function requireValid(value) {
  if (!value) throw new Error('Invalid forecast report');
}
function timestamp(value) {
  const ms = Date.parse(value);
  requireValid(typeof value === 'string' && Number.isFinite(ms) &&
    new Date(ms).toISOString().replace('.000Z','Z') === value);
  return ms;
}
export function readReport(city, doc, now=Date.now()) {
  requireValid(Object.hasOwn(cities, city) && doc?.city === city);
  const checked = timestamp(doc.checkedAt);
  const names = Object.keys(cities[city].sources);
  requireValid(checked <= now+300000 && Object.keys(doc.sources).length === names.length);
  const failures = [];
  for (const name of names) {
    const receipt = doc.sources[name];
    requireValid(receipt?.checkedAt === doc.checkedAt && Object.hasOwn(statuses, receipt.status));
    const last = receipt.lastSuccessAt;
    requireValid((last === null || timestamp(last) <= checked) &&
      (last === doc.checkedAt) === (receipt.status === 'ok'));
    if (receipt.status !== 'ok') failures.push(cities[city].sources[name] + ' — ' + statuses[receipt.status]);
  }
  const {issue, sample} = doc;
  requireValid(issue === null || (!failures.length && ['quiet','unmatched'].includes(issue)));
  const retained = Boolean(failures.length || issue);
  if (sample === null) requireValid(retained);
  else {
    const captured = timestamp(sample.checkedAt);
    const issued = timestamp(sample.issuedAt);
    requireValid(captured <= checked && (captured < checked) === retained &&
      captured-issued >= -120000 && captured-issued <= 300000 &&
      Number.isInteger(sample.total) && sample.total > 0 && sample.total <= 1e6 &&
      Array.isArray(sample.rows) && sample.rows.length === Math.min(sample.total,100));
    for (const row of sample.rows) {
      requireValid([row.route,row.stop,row.towards].every(v =>
        typeof v === 'string' && v.trim() && v.length <= 320 && !/[\u0000-\u001f]/.test(v)) &&
        Number.isInteger(row.forecast) && Number.isInteger(row.scheduled) &&
        row.forecast >= issued/1000 && row.forecast <= issued/1000+3600 &&
        Math.abs(row.scheduled-issued/1000) <= 7200);
    }
  }
  const overdue = now-checked > cities[city].hours*3600000;
  const notes = [];
  if (overdue) notes.push('The source check is overdue.');
  if (failures.length) notes.push(failures.join(' · ') + '.');
  if (issue === 'quiet') notes.push('The latest check found no eligible forecasts.');
  if (issue === 'unmatched') notes.push('The latest forecasts could not be matched to the timetable.');
  if (!sample) notes.push('No earlier sample is available.');
  else {
    if (retained) notes.push('Showing the previous sample.');
    if (sample.total > sample.rows.length) notes.push('Showing the earliest 100 of ' + sample.total + ' matched trips. Filters and downloads cover these 100.');
    else notes.push(sample.total + (sample.total === 1 ? ' matched trip.' : ' matched trips.'));
    notes.push('Actual times are unknown.');
  }
  return {alert: overdue || retained, notice: notes.join(' ')};
}

const fold = value => value.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'');
export const delta = row => row.forecast - row.scheduled;
export const side = row => delta(row) === 0 ? 'same' : delta(row) < 0 ? 'early' : 'late';
export function difference(row) {
  const seconds = Math.abs(delta(row));
  if (!seconds) return 'Same time';
  const m = Math.floor(seconds/60), s = seconds%60;
  return [m && m+'m',s && s+'s',delta(row)<0?'earlier':'later'].filter(Boolean).join(' ');
}
export const byRoute = new Intl.Collator('en', {numeric:true}).compare;
export function select(rows, {route, query='', sort, group}) {
  const search = fold(query.trim());
  const counts = {early:0,same:0,late:0};
  const selected = rows.filter(row => {
    if ((route && row.route !== route) || !fold(row.stop+' '+row.towards).includes(search)) return false;
    counts[side(row)]++;
    return !group || side(row) === group;
  });
  selected.sort((a,b) => {
    const primary = sort === 'gap' ? Math.abs(delta(b))-Math.abs(delta(a)) :
      sort === 'route' ? byRoute(a.route,b.route) : 0;
    return primary || a.forecast-b.forecast;
  });
  return {counts, selected};
}
export function sourceNote(doc) {
  return (doc.sample ? 'Retrieved ' + doc.sample.checkedAt + '. ' : '') +
    'Filtered and matched by CoolCode.';
}
function cell(value) {
  if (typeof value === 'number') return String(value);
  const safe = /^\s*[=+\-@]/.test(value) ? "'"+value : value;
  return '"'+safe.replaceAll('"','""')+'"';
}
export function csv(doc, rows) {
  const city = cities[doc.city];
  const citation = [city.credit,city.source,city.label,city.licence,city.terms,sourceNote(doc)].filter(Boolean).join(' ');
  return [
    ['city_and_event','route','stop','towards','scheduled_utc','forecast_utc','difference_seconds',
      'time_zone','window_start_utc','sample_checked_utc','last_check_utc','last_result','source'],
    ...rows.map(r => [city.title,r.route,r.stop,r.towards,new Date(r.scheduled*1000).toISOString(),
      new Date(r.forecast*1000).toISOString(),delta(r),city.zone,doc.sample.issuedAt,doc.sample.checkedAt,
      doc.checkedAt,doc.issue || Object.entries(doc.sources).map(([k,v])=>k+' '+v.status).join(' / '),citation])
  ].map(row => row.map(cell).join(',')).join('\r\n')+'\r\n';
}
