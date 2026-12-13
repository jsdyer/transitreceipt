import {fold} from './world-model.mjs';
import {passengerStations, stationCalls, stationPath, breakdown, difference, progress} from './finland-model.mjs';
const base = 'https://rata.digitraffic.fi/api/v1/';
const clock = new Intl.DateTimeFormat('en-GB', {timeZone:'Europe/Helsinki', day:'numeric', month:'short',
  hour:'2-digit', minute:'2-digit', second:'2-digit'});
const stamp = new Intl.DateTimeFormat('en-GB', {timeZone:'Europe/Helsinki', dateStyle:'medium',timeStyle:'medium'});
const when = ms => clock.format(ms);
async function read(path, controller) {
  const timer = setTimeout(() => controller.abort(), 18000);
  try {
    const response = await fetch(base + path, {
      headers:{'Digitraffic-User':'CoolCode/TransitReceipt 1.0'},
      credentials:'omit',referrerPolicy:'no-referrer',signal:controller.signal
    });
    if (!response.ok) throw Error('HTTP ' + response.status);
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}

export function mountFinland({$, el, a, btn, list, opts, val}, params) {
  let stations, board = [], selected, active, request;
  const station = code => stations.get(code) || code;
  const mode = () => val('fi-event') === 'ARRIVAL' ? 'arrivals' : 'departures';
  const status = $('fi-date');
  const choice = $('fi-station');
  const wanted = params.get('station') || 'HKI';
  if (params.get('event') === 'DEPARTURE') $('fi-event').value = 'DEPARTURE';

  function choices(code) {
    const q = fold(val('fi-search'));
    const rows = [...stations].filter(([key,name]) => fold(name+' '+key).includes(q));
    opts('fi-station', rows.map(([key,name]) => [key, name+' · '+key]));
    if (rows.some(([key])=>key===code)) choice.value = code;
    if (!rows.length) choice.add(new Option('No matching station', ''));
    choice.disabled = $('fi-load').disabled = !rows.length;
  }
  function draw(card, train) {
    selected = train.key;
    const {event,stops} = train;
    card.append(el('h3',train.label+' · '+station(stops[0].code)+' → '+station(stops.at(-1).code)));
    const title = event.type === 'ARRIVAL' ? 'Arrival' : 'Departure';
    card.append(el('p', title+' at '+station(active)+' · '+event.kind+
      (event.at === null ? '' : ' '+when(event.at)+' · '+difference(event.seconds))));
    const calls = stops.filter(s => s.type === event.type || s === stops[0] || s === stops.at(-1));
    const insight = progress(calls,station);
    if (insight) card.append(el('p',insight,'date'));
    const scale = Math.max(60, ...calls.map(s => Math.abs(s.seconds ?? 0)));
    card.append(el('p','Left is early, right is late. Stripes mark estimates. Scale extends '+(scale/60).toFixed(1)+' min each way.', 'note'));
    const trail = el('ol',null,'fi-trail');
    for (const stop of calls) {
      const li = el('li');
      if (stop === event) li.className = 'fi-here';
      const name = el('div');
      name.append(el('b',station(stop.code)),el('small',(stop.type==='DEPARTURE'?'Departs ':'Arrives ')+when(stop.scheduled)));
      const visual = el('div',null,'fi-scale');
      visual.setAttribute('aria-hidden','true');
      if (stop.seconds !== null) {
        const bar = el('i',null,(stop.seconds < 0 ? 'early' : 'late')+(stop.kind==='Estimate'?' estimate':''));
        bar.style.width = Math.abs(stop.seconds)/scale*50+'%';
        visual.append(bar);
      }
      const result = el('div');
      result.append(el('b', stop.at === null ? stop.kind : difference(stop.seconds)));
      if (stop.at !== null) result.append(el('small',stop.kind+' '+when(stop.at)));
      li.append(name,visual,result);
      trail.append(li);
    }
    card.append(trail);
  }
  function render() {
    const calls = board.filter(t => t.event.type===val('fi-event') &&
      (!val('fi-category') || t.category===val('fi-category')));
    const mins = Number(val('fi-window'));
    const count = breakdown(calls,mins);
    $('fi-summary').textContent = calls.length ?
      count.recorded ? count.within+' of '+count.recorded+' recorded '+mode()+' within '+mins+' min of schedule. '+count.early+' earlier and '+count.late+' later.' :
      'No recorded '+mode()+' in this selection. Estimates and schedules may be available.' :
      'No matching '+mode()+'. Try both train types, switch direction or choose another station.';
    $('fi-share').href = '?'+new URLSearchParams({view:'finland',station:active,event:val('fi-event')});
    if (!$('finland').hidden) history.replaceState(null,'',$('fi-share').href);
    const first = calls.find(t=>t.key===selected) || calls.filter(t=>t.event.kind==='Recorded').at(-1);
    list('fi',calls,first, t => {
      const {event} = t;
      const end = mode()==='arrivals' ? ' from '+station(t.stops[0].code) : ' to '+station(t.stops.at(-1).code);
      return [t.label+end, when(event.scheduled)+' · '+event.kind+
        (event.seconds===null?'':' · '+difference(event.seconds))];
    }, draw);
    const items = $('fi-list');
    const current = items.querySelector('[aria-pressed=true]');
    if (current) items.scrollTop -= Math.max(0,(items.clientHeight-current.offsetHeight)/2);
  }

  async function load(code) {
    request?.abort();
    const controller = request = new AbortController();
    $('fi-board').hidden = true;
    status.textContent = 'Checking Fintraffic for passenger trains…';
    try {
      if (!stations) {
        const metadata = await read('metadata/stations',controller);
        if (request!==controller) return;
        stations = passengerStations(metadata);
        $('fi-presets').replaceChildren(...['HKI','TPE','OL','ROI'].filter(key=>stations.has(key)).map(key=>
          btn(station(key),()=>load(key))));
        $('fi-controls').hidden = false;
      }
      $('fi-search').value = '';
      choices(code);
      if (!stations.has(code)) {
        status.textContent = 'This station code is unavailable. Choose a passenger station and load its trains.';
        return;
      }
      status.textContent = 'Checking trains at '+station(code)+'…';
      const path = stationPath(code);
      const rows = await read(path,controller);
      if (request!==controller) return;
      board = stationCalls(rows,code);
      active = code;
      selected = null;
      $('fi-category').value = '';
      status.replaceChildren(station(code)+' · Checked '+stamp.format(new Date())+' Finland time · ',
        a('Source data',base+path));
      $('fi-board').hidden = false;
      render();
    } catch {
      if (request!==controller) return;
      status.replaceChildren('Fintraffic could not provide the '+(stations?'train list for '+station(code):'station list')+'. ',
        btn('Try again',()=>load(code)));
    }
  }
  $('fi-search').oninput = () => choices(choice.value);
  $('fi-controls').onsubmit = e => { e.preventDefault(); if (choice.value) load(choice.value); };
  for (const id of ['fi-category','fi-event','fi-window']) $(id).onchange = render;
  load(wanted);
}
