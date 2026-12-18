import {start,stopCity,showTrip,savedAnswer,archiveHash,exact} from './rider.mjs?v=20261218-1';
import {showErrors} from './errors.mjs';
import {offerReceipt} from './connection.mjs';
import {applies} from './alerts.mjs';
import {sightingBand, matchRows, statistics, csv, comparisons, observedVisits, relativeTime, visitClocks, visitSummary} from './model.mjs';
import config from './config.mjs?v=20261215-2';
const $ = id => document.getElementById(id);
const text = (id, value) => { $(id).textContent = value; };
function el(tag, value) {
  const n = document.createElement(tag);
  if (value != null) n.textContent = value;
  return n;
}
function link(label, href) {
  const a = el('a',label);
  a.href = href;
  return a;
}
function options(id, pairs, preferred) {
  $(id).replaceChildren(...pairs.map(([value,label]) => new Option(label,value)));
  if (pairs.some(([v]) => v === preferred)) $(id).value = preferred;
}
async function read(file) {
  const response = await fetch('./data/'+file);
  if (!response.ok) throw new Error('Archive unavailable');
  return response.json();
}
const fmt = n => n.toLocaleString('en-CA',{maximumFractionDigits:2});
const utc = s => s?.replace('T',' ').slice(0,19)+' UTC';
const example = $('open-example');
const archive = $('archive-tools');
const original = new URLSearchParams(location.search);
let specificTrip = exact;
// Expanding the archive or browsing service notices must not select a trip
// for the rider. Only update the summary after a trip is deliberately chosen.
archive.addEventListener('change',e=>{
  if(e.target.matches('#entity,#day,#hour,#receipt,#trip')) specificTrip=true;
},true);
archive.addEventListener('click',e=>{
  if(e.target.closest('#older,#newer,#jump,#visits button,#error-rows button,#open-example')) specificTrip=true;
},true);
let catalog, agency, stops, zone, data, rows=[], version=0;
const current = id => $(id).value;
const days = () => stops[current('entity')].days;
const sum = (list,key) => list.reduce((n,d)=>n+d[key],0);
const time = stamp => zone.format(new Date(stamp));
const hour = r => time(r.captured_at).slice(0,2);
const arrival = n => time(n*1000);
const route = p => p.public_route ? 'Route '+p.public_route :
  (agency==='translink' ? 'Feed route ID ' : 'Route ')+(p.route||'unknown');
const diff = seconds => {
  if (!seconds) return 'unchanged';
  const n = Math.abs(seconds);
  return [Math.floor(n/60) ? Math.floor(n/60)+' min':'',n%60 ? n%60+' sec':'',seconds>0?'later':'earlier'].filter(Boolean).join(' ');
};
const receipt = () => data.receipts.find(r=>r.id===current('receipt'));
function url(params) {
  return '?'+new URLSearchParams(params)+'#explorer';
}
function alertUrl(snapshot) {
  return '?' + new URLSearchParams({ agency: snapshot.entity, alert: snapshot.id }) + '#service-history';
}
for (const [id,value] of Object.entries(config.text)) if ($(id)) text(id,value);
for (const p of config.method) $('explanation').append(el('p',p));
for (const source of config.sources) {
  const li=el('li');
  li.append(link(source.label,source.url));
  $('sources').append(li);
}

function chooseAgency(key, preferred={}) {
  version++;
  agency=key;
  const a=catalog.agencies[key];
  stops=a.stops;
  zone=new Intl.DateTimeFormat('en-GB',{timeZone:a.timezone,hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23',timeZoneName:'short'});
  if($('service-history').open)loadWindows(preferred.alert);
  const list=Object.entries(stops).sort((a,b)=>a[1].name.localeCompare(b[1].name,'en',{numeric:true}));
  const total=list.flatMap(([,s])=>s.days);
  const matched=sum(total,'matched');
  const local=key==='translink'?'Langley, BC · Pacific time':'Halifax, NS · Atlantic time';
  text('scope',key==='translink' ? 'Carvolth archive · Pacific time · These older estimates show what TransLink predicted. ' : local+' · '+list.length+' sampled stops. '+(!total.length?'No saved predictions yet.':
    matched ? fmt(matched)+' receipts include a later sighting.' :
    'Predictions only so far. Follow a trip below to see how the estimate moved. Missing sightings cannot tell us whether the bus arrived.'));
  if(key==='translink'){
    const current=el('a','See GPS times across Metro Vancouver');
    current.href='?agency=translink&line=555&stop=61717#bus-guide';
    $('scope').append(current);
  }
  const sample=key!=='translink' && catalog.collection.providers.find(p=>p.name===a.name)?.sample;
  text('sample',sample ? 'Latest window · '+fmt(sample.vehicle_reports)+' vehicle reports. '+fmt(sample.with_stop)+' named a stop, '+fmt(sample.monitored_stop)+' named a sampled stop and '+fmt(sample.identifiable_fresh)+' were fresh with matching fields. '+fmt(sample.encounters)+' met the sighting criteria.':'');
  $('browse').hidden=!total.length;
  $('export').disabled=true;
  if (!total.length) return;
  $('jump').hidden=!matched;
  options('entity',list.map(([k,s])=>[k,s.name]),preferred.entity);
  if (!Object.hasOwn(stops,preferred.entity)) return selectLatest(Boolean(matched));
  else return chooseDay(preferred);
}
function selectLatest(withMatch) {
  const candidates=Object.entries(stops).flatMap(([entity,s])=>s.days.map(d=>({...d,entity})))
    .filter(d=>!withMatch||d.matched).sort((a,b)=>withMatch ? b.latestMatch.localeCompare(a.latestMatch) : b.latest.localeCompare(a.latest));
  const d=withMatch ? candidates.find(d=>d.comparison)||candidates[0] : candidates.find(d=>d.example)||candidates[0];
  $('entity').value=d.entity;
  return chooseDay({day:d.day,withMatch,...(withMatch ? d.comparison : d.example)});
}
function chooseDay(preferred={}) {
  const best=days().find(d=>d.comparison)||days().find(d=>d.matched);
  options('day',days().map(d=>[d.day,d.day]),preferred.day||best?.day);
  return loadDay(preferred);
}
async function loadDay(preferred={}) {
  offerReceipt(null);
  const request=++version;
  $('result').hidden=true;
  $('export').disabled=$('older').disabled=$('newer').disabled=true;
  $('permalink').removeAttribute('href');
  options('hour',[]); options('receipt',[]);
  for (const id of ['timing-detail','trip-alerts','raw-data','daily-report']) $(id).open=false;
  text('load','Loading this stop…');
  try {
    const day=days().find(d=>d.day===current('day'));
    if (!preferred.receipt && !Object.hasOwn(preferred,'oldest')) {
      preferred={withMatch:true,...preferred,...day.comparison};
    }
    const result=await read(day.file);
    if (version!==request) return;
    data=result;
    const selected=data.receipts.find(r=>r.id===preferred.receipt) ||
      (preferred.withMatch && data.receipts.find(r=>r.hits)) || data.receipts.at(preferred.oldest ? -1 : 0);
    if (preferred.receipt && (selected.id!==preferred.receipt ||
        (preferred.target && !selected.items.some(p=>p.target===preferred.target)))) {
      savedAnswer('This trip is unavailable.','Choose another date or check the agency’s schedule.');
      text('load','This saved trip could not be found. Choose a stop or day.');
      return false;
    }
    const hours=[...new Set(data.receipts.map(hour))];
    options('hour',hours.map(h=>[h,h+':00–'+h+':59']),hour(selected));
    $('filter').value='all';
    chooseHour(selected.id);
    if (selected.items.some(p=>p.target===preferred.target)) {
      $('trip').value=preferred.target;
      trend();
    }
    const localDate = new Intl.DateTimeFormat('en-CA',{timeZone:catalog.agencies[agency].timezone});
    const unavailable=!day.summary.compared;
    $('report-chart').hidden=unavailable;
    $('report-chart').open=!unavailable && location.hash==='#errors';
    $('day-chart').hidden=unavailable;
    $('daily-report').hidden=unavailable;
    if(!unavailable) showErrors({data, day, agency, route, arrival, time, diff, signed, stop:stops[selected.entity].name,
      dateOf:seconds => localDate.format(new Date(seconds * 1000)),
      preferred, openVisit({receipt,point}) {
        $('hour').value=hour(receipt);
        chooseHour(receipt.id);
        $('trip').value=point.target;
        trend();
        $('plot-title').focus();
      }});

    return true;
  } catch (e) {
    if (version===request) {
      text('load','Could not open this stop. Try another date or reload the page.');
      savedAnswer('This stop could not be loaded.','Try another date or check the agency’s schedule.');
      console.error(e);
    }
    return false;
  }
}
function chooseHour(id) {
  const list=data.receipts.filter(r=>hour(r)===current('hour'));
  id ||= list.find(r=>r.hits)?.id;
  options('receipt',list.map(r=>[r.id,time(r.captured_at)+' · '+r.items.length+' trip'+(r.items.length===1?'':'s')]),id);
  render();
}
function step(delta) {
  const i=data.receipts.indexOf(receipt())+delta;
  const r=data.receipts[i];
  if (r) {
    $('hour').value=hour(r);
    chooseHour(r.id);
  } else {
    const d=days()[days().findIndex(d=>d.day===current('day'))+delta];
    if (d) {
      $('day').value=d.day;
      loadDay({oldest:delta<0});
    }
  }
}
function signed(seconds) {
  return (seconds>0?'+':seconds<0?'−':'')+fmt(Math.abs(seconds)/60)+' min';
}
function scale(parent,entries) {
  parent.replaceChildren();
  if (!entries.length) return;
  const span=Math.max(1,...entries.map(x=>Math.ceil(Math.abs(x.seconds)/60)));
  const axis=el('div');axis.className='minute-axis';
  const ticks=span<=3 ? Array.from({length:span*2+1},(_,i)=>i-span) : [-span,0,span];
  for (const tick of ticks) axis.append(el('span',tick>0?'+'+tick:String(tick)));
  parent.append(el('strong','Minutes'),axis);
  for (const entry of entries) {
    const track=el('span'),bar=el('i'),seconds=entry.seconds;
    track.className='scale';
    bar.className=seconds<0?'early':seconds>0?'late':'exact';
    bar.style.width=Math.abs(seconds)/(60*span)*50+'%';
    track.append(bar);
    const label=el(entry.open?'button':'strong',entry.name+' · '+relativeTime(seconds));
    if (entry.open) label.onclick=entry.open;
    parent.append(label,track);
  }
}
function compare(r,history,sighting) {
  const point=history.find(h=>h.s===r).p;
  const schedule=point.schedule;
  const seen=sighting && sighting.value>Date.parse(r.captured_at)/1000 ? sighting.value : null;
  const seconds=stamp=>arrival(stamp).slice(0,8).split(':').reduce((n,x)=>60*n+Number(x),0);
  offerReceipt(seen!==null && schedule ? {
    due:seconds(schedule.value),seen:seconds(seen),
    title:route(point)+' · '+stops[r.entity].name+' · '+new Intl.DateTimeFormat('en-CA',{timeZone:catalog.agencies[agency].timezone}).format(new Date(schedule.value*1000))+' local'+(schedule.approximate?' · Approximate timetable':''),
    credit:catalog.agencies[agency].source_notice||''
  }:null);
  const observed=seen!==null && schedule ? seen-schedule.value : null;
  text('trip-id',route(point)+' · trip '+point.trip);
  text('answer',seen===null?'Actual arrival time unknown':visitSummary(point,seen));
  $('cx-open').hidden=seen===null||!schedule;
  $('jump').hidden=!days().some(d=>d.matched)||seen!==null;
  if (seen===null) $('estimates').open=false;
  const explanation=$('accuracy');
  if (seen===null) {
    explanation.textContent='This time came from the transit agency’s estimate. We didn’t record the bus at this stop. We can’t say whether it arrived early, on time or late.';
  } else {
    const vehicle=sighting.vehicle?'Bus '+sighting.vehicle:'The bus';
    const report=sighting.method==='GPS encounter'
      ? vehicle+' was within 60 metres of the stop and moving at 5.4 km/h or less, according to GPS.'
      : sighting.method==='Reported at stop'
        ? 'The agency marked '+vehicle.toLowerCase()+' as stopped at this stop.'
        : 'The feed reported '+vehicle.toLowerCase()+' near the stop.';
    const gap=seen===point.value?'The report matched the prediction to the second.':
      'This report was '+diff(seen-point.value)+' than the predicted arrival.';
    explanation.replaceChildren(report+' '+gap+' At a terminal a bus may wait before boarding. The report cannot tell us exactly when the bus arrived, opened its doors or left.');
    if (sighting.file) explanation.append(' ',link('Vehicle report (.json.gz)','./'+sighting.file));
  }
  const clocks=visitClocks(point,seen);
  const span=Math.max(1,...clocks.map(c=>Math.abs(c.offset??0)));
  const date=new Intl.DateTimeFormat('en-CA',{timeZone:catalog.agencies[agency].timezone,month:'short',day:'numeric'});
  const savedDay=date.format(new Date(r.captured_at));
  const graphRows=$('timing');
  graphRows.replaceChildren();
  for (const {kind,label,value,offset} of clocks) {
    if (value===null) continue;
    const row=el('li'), clock=el('div');
    row.className='clock '+kind;
    const day=date.format(new Date(value*1000));
    const stamp=(day===savedDay?'':day+' · ')+arrival(value);
    clock.append(el('span',label),el('strong',stamp));
    row.append(clock);
    if (seen!==null && offset!==null) {
      const track=el('div'),bar=el('i');
      track.className='scale';
      track.setAttribute('aria-hidden','true');
      bar.className=offset<0?'early':offset>0?'late':'exact';
      bar.style.width=Math.abs(offset)/span*50+'%';
      track.append(bar);
      row.append(track,el('span',kind==='plan'?'Timetable reference':relativeTime(offset)));
    }
    graphRows.append(row);
  }
  text('key',seen===null?'These times describe the plan and the estimate only.':schedule?'The centre line marks scheduled arrival. Left is earlier and right is later.':'No matching timetable was available for this trip.');
  const bars=comparisons(history,point,seen).filter(b=>b.receipt);
  const identical=bars.length>1 && bars.every(b=>b.seconds===bars[0].seconds);
  $('estimates').hidden=seen===null||!bars.length;
  text('estimate-label',bars.length+' saved prediction'+(bars.length===1?'':'s')+(identical?' · all gave the same difference':'')+' · inspect individual times');
  text('bar-title',seen!==null?'Sighting compared with each prediction':'Predictions compared with the timetable');
  text('bar-help',seen!==null?'Each row compares the sighting with one estimate. Zero means that prediction matched the sighting. Positive means the sighting came later than predicted.':
    'These rows only show how far the estimates were from the timetable. A zero means the estimate matched the schedule. Orange means a later estimate. The arrival remains unknown.');
  const graph=$('minutes');
  graph.replaceChildren();
  if (bars.length) {
    const span=Math.max(1,...bars.map(b=>Math.ceil(Math.abs(b.seconds)/60)));
    const axis=el('div');axis.className='axis';
    axis.append(el('span','−'+span+' earlier'),el('strong','0'),el('span','+'+span+' later'));
    graph.append(el('strong','Saved at'),axis,el('strong','Minutes'));
    for (const {receipt:s,seconds,label} of bars) {
      const name=el(s?'button':'strong',s?time(s.captured_at).slice(0,8):label);
      if (s) {
        name.setAttribute('aria-pressed',String(s===r));
        name.setAttribute('aria-label','Estimate saved '+time(s.captured_at)+', '+signed(seconds));
        name.onclick=()=>{
          $('hour').value=hour(s);
          chooseHour(s.id);
          graph.querySelector('[aria-pressed=true]').focus({preventScroll:true});
        };
      }
      const track=el('span'),bar=el('i');
      track.className='scale';
      bar.className=seconds<0?'early':seconds>0?'late':'exact';
      bar.style.width=Math.abs(seconds)/(60*span)*50+'%';
      track.append(bar);
      graph.append(name,track,el('span',signed(seconds).replace(' min','')));
    }
  }
  const source=$('schedule-source');
  source.replaceChildren();
  if (schedule) {
    const info=schedule.source;
    source.append(link('Agency timetable (current GTFS ZIP)',info.url),
      document.createTextNode(' · Compared with '+(info.version||'the static feed')+
        (info.retrieved?' downloaded '+info.retrieved+'. This retrospective match may include revisions since the prediction.': ' saved during collection.')+
        (schedule.approximate?' The agency marks this stop time as approximate.':'')));
    const details=el('details');
    details.append(el('summary','Schedule file fingerprint'),el('code','SHA-256 '+info.sha256));
    source.append(details);
  }
  const summary=data.summary;
  text('day-title',stops[r.entity].name+' · '+current('day'));
  text('day-summary',fmt(summary.compared)+' of '+fmt(summary.visits)+' distinct predicted visits had both a timetable match and a later sighting.'+
    (summary.compared?' Median sighting difference '+signed(summary.median)+'.':' No early or late count is available.'));
  const visits=observedVisits(data.receipts,data.observations);
  const minutes=Number(current('tolerance'));
  const counts={early:0,within:0,late:0};
  for(const v of visits) counts[sightingBand(v.seconds,minutes)]++;
  text('window-summary',visits.length
    ? counts.within+' of '+visits.length+' compared visits ('+Math.round(100*counts.within/visits.length)+'%) fell inside your window, including its endpoints. A sighting can precede boarding. This is a personal comparison, not an agency punctuality measure.'
    : 'No comparable visits for this window.');
  $('day-counts').replaceChildren();
  if(visits.length) {
    for(const [key,label] of [['early','Earlier'],['within',minutes?'Within ±'+minutes+' min':'Exact'],['late','Later']]) {
      const meter=el('meter');
      meter.max=visits.length;
      meter.value=counts[key];
      meter.setAttribute('aria-label',label+' relative to the selected window');
      $('day-counts').append(el('span',label),meter,el('strong',fmt(counts[key])));
    }
  }
  const panel=$('visits');
  panel.replaceChildren();
  if (visits.length) {
    const graph=el('div'); graph.className='visit-graph';
    panel.append(el('h4','Sightings compared with the timetable'),el('p','Choose a visit to inspect its saved prediction. Times below are first sightings.'),graph);
    scale(graph,visits.map(v=>({name:route(v.point)+' · '+arrival(v.seen)+' · '+sightingBand(v.seconds,minutes),seconds:v.seconds,open:()=>{
      $('hour').value=hour(v.receipt);
      chooseHour(v.receipt.id);
      $('trip').value=v.point.target;trend();
      $('plot-title').focus();
    }})));
  }
  panel.append(el('p',fmt(summary.visits-summary.compared)+' visits lack a usable sighting and timetable pair and are excluded from the graph.'));
  $('stop-link').href='./stops/'+r.entity.replace(':','-')+'/';
  $('stop-link').nextElementSibling.href='https://coolcode.ca/connections/transit-weather/?'+new URLSearchParams({stop:r.entity});
}

const stamp = (t) =>
  t == null
    ? 'open'
    : new Date(t * 1000).toISOString().slice(0, 16).replace('T', ' ') + ' UTC';
const scopeNames = {
  agency_id:'agency', route_id:'feed route', stop_id:'stop', direction_id:'direction',
  route_type:'route type', 'trip.trip_id':'trip', 'trip.route_id':'trip route',
  'trip.direction_id':'trip direction', 'trip.start_time':'start time', 'trip.start_date':'service date'
};
function notice(n) {
  const d = el('details'),
    scope = n.selectors.slice(0, 5).map((s) =>
      Object.entries(s)
        .map(([k, v]) => (scopeNames[k] || k) + ' ' + v)
        .join(', '),
    );
  d.append(
    el('summary', n.title),
    el('p', n.description),
    el('p', 'Agency notice ' + n.id + ' · ' + n.effect.toLowerCase().replaceAll('_',' ')),
    el(
      'p',
      n.periods.map(([s, e]) => stamp(s) + ' to ' + stamp(e)).join(' · ') ||
        'No time limits supplied',
    ),
    el(
      'p',
      scope.join(' or ') + (n.selectors.length > 5 ? ' … see the download for all restrictions.' : '') ||
        'No specific scope supplied',
    ),
  );
  return d;
}

let windowVersion = 0,
  windowIndex,
  selectedWindow;
function renderWindow() {
  const box = $('alert-list'),
    a = selectedWindow;
  box.replaceChildren();
  if (!a) return;
  const q = current('alert-search').trim().toLowerCase();
  let count = 0;
  const list = el('div');
  for (const n of a.items) {
    if (
      q &&
      ![n.id, n.title, n.description, n.effect, JSON.stringify(n.selectors)]
        .join(' ')
        .toLowerCase()
        .includes(q)
    )
      continue;
    const match = a.visits.find((v) => applies(n, v.entity, v, v.at));
    if (!match && $('alert-hits').checked) continue;
    const d = notice(n);
    if (match) {
      const { entity, day, receipt, target } = match;
      d.append(
        link(
          'Open ' +
            route(match) +
            ' · ' +
            stops[entity].name +
            ' · ' +
            (match.seen ? 'vehicle sighting' : 'prediction'),
          url({ agency, entity, day, receipt, target }),
        ),
      );
      d.querySelector('summary').append(' · bus example');
    }
    count++;
    list.append(d);
  }
  text(
    'alert-status',
    count +
      ' of ' +
      a.items.length +
      ' notices shown. Feed issued ' +
      utc(a.issued_at) +
      '. Snapshot saved ' +
      utc(a.captured_at) +
      '.',
  );
  box.append(
    link('Link to this snapshot', alertUrl(a)),
    ' · ',
    link('Download saved notices (.json.gz)', './' + a.file),
    list,
  );
}
async function loadWindow() {
  const token = ++windowVersion;
  selectedWindow = null;
  renderWindow();
  text('alert-status', 'Reading the saved snapshot…');
  try {
    const result = await read('alerts/' + current('alert-date') + '.json');
    if (token !== windowVersion) return;
    selectedWindow = result;
    renderWindow();
  } catch {
    if (token === windowVersion)
      text('alert-status', 'This saved snapshot could not be opened.');
  }
}
async function loadWindows(preferred) {
  const token = ++windowVersion;
  selectedWindow = null;
  renderWindow();
  $('alert-date').replaceChildren();
  text('alert-status', 'Reading the alert archive…');
  try {
    windowIndex ||= await read('alerts/index.json');
    if (token !== windowVersion) return;
    const windows = windowIndex[agency] || [];
    options(
      'alert-date',
      windows.map((w) => [w.id, utc(w.at) + ' · ' + w.count + ' notices']),
      preferred,
    );
    if (!windows.length) {
      text(
        'alert-status',
        'No alert snapshots have been saved for this agency yet.',
      );
      return;
    }
    if (preferred && current('alert-date') !== preferred) {
      $('alert-date').selectedIndex = -1;
      text(
        'alert-status',
        'This snapshot is unavailable. Choose another saved time.',
      );
      return;
    }
    await loadWindow();
  } catch {
    if (token === windowVersion)
      text('alert-status', 'The alert archive could not be opened.');
  }
}
$('alert-search').oninput = renderWindow;
$('alert-hits').onchange = renderWindow;
$('alert-date').onchange = () => loadWindow();

$('service-history').ontoggle = () => {
  if (agency && $('service-history').open) {
    const q = new URLSearchParams(location.search);
    loadWindows(q.get('agency') === agency ? q.get('alert') : null);
  }
};

let alertVersion = 0,
  cachedAlerts;
async function showAlerts(r, point, sighting) {
  const version = ++alertVersion,
    box = $('alerts');
  box.replaceChildren(el('h4', 'Service alerts at the time'));
  if (!r.alerts || r.alerts === 'unavailable') {
    box.append(
      el(
        'p',
        r.alerts
          ? 'The alert feed was unavailable for this sample.'
          : 'No alert snapshot was saved with this older receipt.',
      ),
    );
    return;
  }
  const loading = el('p', 'Reading saved notices…');
  box.append(loading);
  try {
    const a =
      cachedAlerts?.id === r.alerts
        ? cachedAlerts
        : await read('alerts/' + r.alerts + '.json');
    if (version !== alertVersion) return;
    cachedAlerts = a;
    const seen = sighting && sighting.value > Date.parse(r.captured_at) / 1000;
    const at = seen ? sighting.value : point.value;
    const matches = a.items.filter((n) => applies(n, r.entity, point, at));
    loading.textContent =
      matches.length +
      ' matching ' +
      (matches.length === 1 ? 'notice' : 'notices') +
      ' at the ' +
      (seen ? 'vehicle sighting' : 'predicted arrival') +
      '. ' +
      a.label +
      ' feed issued ' +
      utc(a.issued_at) +
      ', saved ' +
      utc(a.captured_at) +
      '.';
    for (const m of matches) {
      const d = notice(m);
      d.open = true;
      box.append(d);
    }
    const all = el('details');
    all.append(
      el(
        'summary',
        'All ' + a.items.length + ' agency notices in this snapshot',
      ),
    );
    for (const n of a.items) all.append(notice(n));
    box.append(
      all,
      el(
        'p',
        'A match needs the stated route, stop, trip or other restrictions and a published time window covering the visit, if supplied. Missing details can hide a match. A notice alone cannot explain a delay.',
      ),
      link('Search notices in this snapshot', alertUrl(a)),
      ' · ',
      link('Download this alert snapshot (.json.gz)', './' + a.file),
    );
  } catch {
    if (version === alertVersion)
      loading.textContent = 'The saved alert snapshot could not be opened.';
  }
}

function trend() {
  const r=receipt(), target=current('trip');
  $('permalink').href=url({agency,entity:r.entity,day:current('day'),receipt:r.id,target});
  const history=data.receipts.flatMap(s=>s.items.filter(p=>p.target===target).map(p=>({s,p}))).reverse();
  const first=history[0].p.value, last=history.at(-1).p.value;
  const sighting=data.observations[r.entity+'|'+target];
  compare(r,history,sighting);
  const point=history.find(x=>x.s.id===r.id).p;
  const label=agency==='translink'&&!point.public_route?'':route(point);
  if (specificTrip){
    text('question','Was this bus on time?');
    showTrip({r,point,history,observation:sighting,zone:catalog.agencies[agency].timezone,stop:stops[r.entity].name,route:label});
  }
  ++alertVersion;
  $('alerts').replaceChildren();
  const expand=()=>{if ($('trip-alerts').open && !$('alerts').childElementCount) showAlerts(r,point,sighting);};
  $('trip-alerts').ontoggle=expand;
  expand();
  text('trend',history.length===1?'One estimate saved on this local date.':
    history.length+' estimates on this local date. First to last, the arrival estimate was '+diff(last-first)+'.');
  const early=Math.min(...history.map(h=>h.p.value)), late=Math.max(...history.map(h=>h.p.value));
  const chart=$('chart');
  chart.replaceChildren(el('strong','Saved at'),el('strong','Earlier → later'),el('strong','Estimated arrival'));
  for (const {s,p} of history) {
    const b=el('button',time(s.captured_at).slice(0,8));
    b.setAttribute('aria-label','Open receipt saved '+time(s.captured_at));
    b.setAttribute('aria-pressed',String(s===r));
    b.onclick=()=>{
      $('hour').value=hour(s);
      chooseHour(s.id);
      $('history').open=true;
      chart.querySelector('[aria-pressed=true]').focus({preventScroll:true});
    };
    const line=el('span'), dot=el('i');
    line.className='track';
    dot.style.left=(late===early?50:100*(p.value-early)/(late-early))+'%';
    line.append(dot);
    const clock=el('span',arrival(p.value).slice(0,8));
    const dayFmt=new Intl.DateTimeFormat('en-CA',{timeZone:catalog.agencies[agency].timezone});
    if (dayFmt.format(new Date(p.value*1000))!==dayFmt.format(new Date(s.captured_at))) clock.append(' (+1 day)');
    chart.append(b,line,clock);
  }
  const note=sighting && sighting.value>Date.parse(r.captured_at)/1000 ?
    'First retained sighting at '+arrival(sighting.value)+'.':'No matching later sighting for this receipt.';
  text('chart-caption',note+' Select a saved time to inspect that receipt. Dots span the earliest to latest estimate for this trip. Identical estimates line up.');
}
function render() {
  const r=receipt(), all=matchRows(r,data.observations,'transit'), stats=statistics(all);
  const i=data.receipts.indexOf(r);
  $('older').disabled=i===data.receipts.length-1 && current('day')===days().at(-1).day;
  $('newer').disabled=i===0 && current('day')===days()[0].day;
  text('load','');
  text('plot-title',stops[r.entity].name+' · Predictions saved '+time(r.captured_at)+' on '+current('day').replaceAll('-','‑'));
  const ranked=[...all].sort((a,b)=>Number(b.observed!==null && !!b.schedule)-Number(a.observed!==null && !!a.schedule)||Number(b.observed!==null)-Number(a.observed!==null));
  options('trip',ranked.map(p=>[p.target,route(p)+' · estimated '+arrival(p.value)]),current('trip'));
  trend();
  text('matched',stats.count+' / '+stats.total);
  text('mae',stats.count?fmt(stats.mae)+' min':'—');
  text('bias',stats.count?(stats.bias>0?'+':'')+fmt(stats.bias)+' min':'—');
  text('mae-help','Average distance from the estimate, ignoring direction');
  $('receipt-meta').replaceChildren(el('span','Saved '+utc(r.captured_at)),link('Saved receipt (.json.gz)','./'+r.file),link('Feed endpoint',r.source_url));
  if (r.issued_at) $('receipt-meta').append(el('span','Issued '+utc(r.issued_at)));
  rows=all.filter(p=>current('filter')==='all'||(current('filter')==='matched')===(p.observed!==null));
  $('export').disabled=!rows.length;
  $('rows').replaceChildren();
  const headings=[...document.querySelectorAll('#result th')].map(th=>th.textContent);
  const dateFmt=new Intl.DateTimeFormat('en-CA',{timeZone:catalog.agencies[agency].timezone,month:'short',day:'numeric'});
  const dated=n=>dateFmt.format(new Date(n*1000))+' · '+arrival(n);
  for (const p of rows) {
    const tr=el('tr');
    tr.dataset.target=p.target;
    const name=el('td',route(p));
    name.append(el('small','Trip '+p.trip+(p.public_route?' · feed ID '+p.route:'')));
    const evidence=el('td');
    if (p.evidence) evidence.append(link(p.evidence.method,'./'+p.evidence.file));
    else evidence.textContent='No vehicle report';
    const cells=[name,el('td',dated(p.value)),el('td',p.observed===null?'Unknown':dated(p.observed)),
      el('td',p.error===null?'Unknown':p.error===0?'Same time':diff(p.observed-p.value)),el('td',fmt(p.lead*60)+' min'),evidence];
    cells.forEach((td,i)=>{td.dataset.label=headings[i];tr.append(td);});
    $('rows').append(tr);
  }
  $('empty').hidden=Boolean(rows.length);
  text('empty','No trips match this filter. Choose All trips.');
  text('table-note','Times use the local stop clock. CSV includes timetable comparisons when available. The error column is sighting minus estimate in minutes. Lead is in hours.');
  $('result').hidden=false;

}
$('tolerance').onchange=trend;
$('entity').onchange=()=>chooseDay();
$('day').onchange=()=>loadDay();
$('hour').onchange=()=>chooseHour();
$('receipt').onchange=render;
$('trip').onchange=trend;
$('filter').onchange=render;
$('older').onclick=()=>step(1);
$('newer').onclick=()=>step(-1);
$('jump').onclick=()=>selectLatest(true);
$('export').onclick=()=>{
  const href=URL.createObjectURL(new Blob([csv(rows,'transit',catalog.agencies[agency].source_notice)],{type:'text/csv;charset=utf-8'}));
  const a=link('Download',href);
  a.download='transitreceipt-'+receipt().id+'.csv';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(href),1000);
};
async function init() {
  catalog=await read('browse.json');
  text('archive-date',catalog.archive_began.slice(0,10));
  text('archive-count',fmt(catalog.archive_count)+' permanent receipts including predictions, sightings and alert snapshots');
  const checked=catalog.collection.checked_at;
  text('status',((Date.now()-Date.parse(checked))/3600000>config.staleHours?'Collection overdue. ':'')+'Last checked '+utc(checked));
  text('coverage',catalog.collection.providers.map(p=>p.name+' · '+p.status).join(' / '));
  const query=Object.fromEntries(original);
  const a=catalog.agencies[stopCity];
  if(!a)throw Error('Archive unavailable');
  if ((original.has('receipt') || original.has('target')) &&
      (!query.entity || !query.day || !query.receipt || (original.has('target') && !query.target))) {
    savedAnswer('This trip link is incomplete.','Choose a stop and date from the stop directory.');
    archive.hidden=true;
    return;
  }
  if (query.entity && (!Object.hasOwn(a.stops,query.entity) ||
      (query.day && !a.stops[query.entity].days.some(d=>d.day===query.day)))) {
    savedAnswer('This stop or date is unavailable.','Choose a different date from the stop directory.');
    archive.hidden=true;
    return;
  }
  await chooseAgency(stopCity,query);
  if(location.hash==='#service-history'){
    $('service-history').open=true;
    $('service-history').scrollIntoView();
  }
  if(location.hash==='#method')$('method').scrollIntoView();
  if(location.hash==='#day-title' && !$('daily-report').hidden){
    $('daily-report').open=true;
    $('day-title').scrollIntoView();
  }
  example?.addEventListener('click',async event=>{
    const {entity,day,receipt,target}=example.dataset;
    if(entity.split(':')[0]!==agency)return;
    event.preventDefault();
    if (!await chooseAgency(agency,{entity,day,receipt,target})) return;
    $('plot-title').focus();
  });
}
start();
const methodLink=document.querySelector('footer a[href="#method"]');
if(original.get('agency')==='laval'){
  methodLink.href='#sample-brief';
  methodLink.onclick=()=>{
    const details=$('sample-brief').querySelector('details');
    if(details)details.open=true;
  };
} else if (stopCity) {
  function load(){
    init().catch(error=>{
      console.error(error);
      text('load','Could not load saved estimates. Please try again.');
      savedAnswer('The archive is unavailable.','Check the agency’s schedule for current information.');
    });
  }
  function reveal(){
    if(archiveHash()){
      archive.open=true;
      if(location.hash==='#errors') $('report-chart').open=true;
      if(location.hash==='#method') $('research').open=true;
      if(location.hash==='#service-history') $('service-history').open=true;
    }
  }
  reveal();
  window.addEventListener('hashchange',reveal);
  if(archive.open || specificTrip) load();
  else archive.addEventListener('toggle',load,{once:true});
} else {
  methodLink.href='#about-results';
  methodLink.onclick=()=>{$('about-results').open=true;};
}
