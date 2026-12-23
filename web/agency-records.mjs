// Agency-level measures are independent of the stop timetable and the forecast archive.
const valid = n => Number.isFinite(n) && n >= 0 && n <= 100;
const pct = n => n + '%';
// The current GTFS file uses 005 and 099 where public signs show 5 and 99.
// Never turn a RapidBus or NightBus code into a regular route number.
const number = value => /^\d{1,3}$/.test(value) ? String(Number(value)) : value;
export const routeLabel = route => route.includes('/') ?
  'Routes ' + (/^\d+\/\d+$/.test(route) ? route.split('/').map(number).join(' and ') : route) : 'Route ' + number(route);

export function translinkRoute(rows, route) {
  const code = String(route ?? '').trim();
  if (Object.hasOwn(rows, code)) return code;
  if (!/^\d{1,3}$/.test(code)) return;
  // Only match a named member of a published pair. Do not guess an old code
  // from a nearby stop, similar route name or a shared section of road.
  const matches = Object.keys(rows).filter(key => key.split('/').map(number).includes(number(code)));
  return matches.length === 1 ? matches[0] : undefined;
}

function halifaxRoute(rows, code) {
  if (Object.hasOwn(rows, code)) return code;
  // Match a named branch only, e.g. 9B to 9A/B. A bare number may be a former route.
  const branch = /^(\d+)([A-Z])$/.exec(code);
  if (!branch) return;
  return Object.keys(rows).find(group => {
    const match = /^(\d+)([A-Z](?:\/[A-Z])+)$/.exec(group);
    return match && match[1] === branch[1] && match[2].split('/').includes(branch[2]);
  });
}

export function routeRecord(data, city, route) {
  const code = String(route ?? '').trim();
  if (city === 'translink') {
    const {routes, years, csv} = data.translink;
    const group = translinkRoute(routes, code);
    if (!group) return null;
    const rates = routes[group];
    const rate = rates.at(-1);
    if (!valid(rate)) return null;
    return {
      code:group, rate, period:String(years.at(-1)), measure:'annual',
      scope:'TransLink · ' + routeLabel(group) + (group.includes('/') ? ' · Combined' : ' · Whole route'),
      caption:'A departure counts as on time from 1 minute early to 3 minutes late.',
      rows:years.map((year,i) => [String(year),rates[i]]).filter(([,value]) => valid(value)).reverse(),
      url:csv
    };
  }
  if (city !== 'halifax') return null;
  const {routes,period,prior,url} = data.halifax.historical;
  const group = halifaxRoute(routes, code);
  if (!group) return null;
  const {weekday,peak,express} = routes[group];
  const primary = weekday || express;
  if (!valid(primary?.rate)) return null;
  const rows = [[period,primary.rate]];
  if (valid(primary.prior)) rows.push([prior,primary.prior]);
  if (valid(peak?.rate)) rows.push(['Peak · ' + period,peak.rate]);
  return {
    code:group, rate:primary.rate, period, rows,
    measure:weekday ? 'weekday' : 'express',
    scope:'Halifax Transit · ' + routeLabel(group) + (weekday ? ' · Weekdays' : ' · Express'),
    caption:'Halifax measures arrivals at designated stops along the route. Up to 1 minute early or 3 minutes late counted as on time.',
    url:url+'#page='+primary.page,
    peakURL:peak && url+'#page='+peak.page
  };
}

const el = (tag, content, cls) => {
  const n = document.createElement(tag);
  if (content != null) n.textContent = content;
  if (cls) n.className = cls;
  return n;
};
function link(title, url) {
  const a = el('a', title);
  a.href = url;
  a.rel = 'noreferrer';
  return a;
}

function bars(rows) {
  const list = el('ul', null, 'ar-bars');
  list.setAttribute('aria-label','On-time percentages');
  for (const [period,value] of rows) {
    const line = el('li'), track = el('span',null,'ar-track'), fill = el('i');
    track.setAttribute('aria-hidden','true');
    fill.style.width = pct(value);
    track.append(fill);
    line.append(el('span',period), track, el('b',pct(value)));
    list.append(line);
  }
  return list;
}

function comparison(data,city,record) {
  const box = el('div', null, 'ar-compare');
  const label = el('label', record ? 'Compare with another route' : 'See results for another route');
  const select = el('select');
  select.id = 'ar-compare';
  const output = el('div');
  output.id = 'ar-comparison';
  output.setAttribute('aria-live','polite');
  const routes = city === 'halifax' ? data.halifax.historical.routes : data.translink.routes;
  const codes = Object.keys(routes).filter(key => key !== record?.code)
    .sort((a,b)=>a.localeCompare(b,'en',{numeric:true}));
  select.add(new Option('Choose a route',''));
  for (const code of codes) select.add(new Option(routeLabel(code),code));
  select.onchange = () => {
    output.replaceChildren();
    const other = routeRecord(data,city,select.value);
    if (!other) return;
    // Avoid a direct ranking of express service against a weekday sample.
    output.append(el('strong',other.scope), bars(other.rows));
    if (record && record.measure !== other.measure)
      output.append(el('p','The report separates express and weekday services. These cover different trips.'));
    output.append(link('Source for '+routeLabel(other.code),other.url));
    if (other.peakURL) output.append(' · ',link('Peak hours',other.peakURL));
  };
  label.append(select);
  box.append(label,output);
  return box;
}

function translinkSources(panel,source) {
  const {regional} = source;
  const note = el('p');
  note.append('For a separate regional measure, ',link('TransLink’s service quality chart',regional.url),
    ' reports '+pct(regional.rate)+' of departures on time in '+regional.period+
    ' across Metro Vancouver on services spaced more than 12 minutes apart. This figure covers many routes.');
  const links = el('p');
  links.append(link('Annual route data (CSV)',source.csv),' · ',link('Service review',source.source),
    ' · ',link('2019 measurement guide, p. 8',source.guide));
  const credit = el('p',null,'ar-credit');
  credit.append(link(source.attribution,source.licence));
  panel.append(note, links, credit);
}

function halifaxSources(panel,source,record) {
  const {historical,recent,network} = source;
  const direction = recent.improved.includes(record.code) ? 'improved' :
    recent.declined.includes(record.code) ? 'declined' : '';
  const update = el('p');
  if (direction) {
    update.append('Halifax reports that on-time performance for '+routeLabel(record.code)+
      ' '+direction+' in '+recent.period+' compared with '+recent.prior+
      '. The newer report gives no updated percentage for this route. ');
  }
  const latest = network.at(-1);
  const previous = network.find(q => Number(q.start.slice(0,4)) === Number(latest.start.slice(0,4))-1 &&
    q.start.slice(4) === latest.start.slice(4));
  update.append('Across the conventional bus network, ',
    link(pct(latest.rate)+' of arrivals were on time in '+recent.period,recent.url));
  if (previous) update.append(', compared with ',link(pct(previous.rate)+' a year earlier',previous.url));
  update.append('.');
  const links = el('p');
  links.append(link('Route report (PDF)',record.url));
  if (record.peakURL) links.append(' · ',link('Peak hours',record.peakURL));
  links.append(' · ',link('How Halifax counted arrivals',historical.url+'#page='+historical.methodPage));
  panel.append(update,links);
}

function sourceDetails(data,city,record) {
  const section = el('details');
  section.append(el('summary',record ? 'Compare routes and see sources' : 'Sources'));
  if (record) section.append(comparison(data,city,record));
  if (city === 'halifax') halifaxSources(section,data.halifax,record);
  else translinkSources(section,data.translink);
  const checked = data[city].checked || data.checked;
  section.append(el('p','Route sources checked '+checked+'.','ar-credit'));
  if (city === 'translink') {
    const related = el('p');
    related.append('Looking for door-to-door service? ',
      link('TransLink’s HandyDART trip records (scanned PDF, 2 pages)',
        'https://www.translink.ca/-/media/translink/documents/about-translink/freedom-of-information/handydart-trips-taxis-and-undelivered-trips.pdf'),
      ' cover trips, taxi use and undelivered trips. These counts are separate from scheduled bus performance.');
    section.append(related);
  }
  return section;
}

function display(data,city,record) {
  const headline = el('h2', city==='translink'
    ? 'In '+record.period+', '+pct(record.rate)+' of scheduled departures were on time'
    : pct(record.rate)+' on time in '+record.period);
  headline.id = 'ar-title';
  if (city==='translink') {
    const source = el('p',null,'ar-byline');
    source.append('Source · ',link('TransLink’s '+record.period+' route report (CSV)', record.url));
    const scope = record.code.includes('/') ? 'both routes together' : 'the whole route';
    const explanation = 'This is TransLink’s annual result for '+scope+'. Changing the stop or time won’t change it. '+record.caption;
    return [el('p','Historical · '+record.scope,'overline'),headline,
      el('p',explanation,'ar-rule'),source,bars(record.rows),sourceDetails(data,city,record)];
  }
  return [el('p','Historical · '+record.scope,'overline'),headline,bars(record.rows),el('p',record.caption,'ar-rule'),sourceDetails(data,city,record)];
}

let current = 0, pending;
export async function showRecords(city, route) {
  const request = ++current;
  const panel = document.getElementById('agency-records');
  panel.hidden = true;
  panel.removeAttribute('aria-labelledby');
  panel.replaceChildren();
  if (!route || !['translink','halifax'].includes(city)) return;
  try {
    pending ??= fetch('./data/agency-records.json').then(response=>{
      if (!response.ok) throw new Error('Route report unavailable');
      return response.json();
    });
    const data = await pending;
    if (request !== current) return;
    const record = routeRecord(data,city,route);
    if (!record) {
      if (city === 'translink') {
        const year = data.translink.years.at(-1);
        const title = el('h2','No on-time rate for '+routeLabel(String(route))+' in '+year);
        title.id = 'ar-title';
        panel.append(el('p','Historical · TransLink · '+year+' report','overline'),title,
          comparison(data,city,null),sourceDetails(data,city,null));
        panel.setAttribute('aria-labelledby','ar-title');
      } else {
        panel.append(el('p',routeLabel(route)+' · No separate on-time rate appears in this report.','ar-rule'));
      }
      panel.hidden=false;
      return;
    }
    panel.replaceChildren(...display(data,city,record));
    panel.setAttribute('aria-labelledby','ar-title');
    panel.hidden = false;
  } catch (error) {
    if (request !== current) return;
    pending = null;
    panel.append(el('p','The historical on-time report is unavailable.','ar-rule'));
    panel.hidden=false;
    console.warn('Could not load the published route performance.',error);
  }
}
