import {byDay, disruptions, duration, trip} from './model.mjs';

const $ = id => document.getElementById(id);
const query = new URLSearchParams(location.search);
const count = value => value.toLocaleString('en-CA');
const clock = stamp => new Date(stamp * 1000).toLocaleTimeString('en-GB', {timeZone:'America/Halifax'});
const calendar = (iso, format) => new Date(iso+'T12:00Z').toLocaleDateString('en-GB', {...format, timeZone:'UTC'});

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function link(values) {
  const parameters = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) if (value) parameters.set(key, value);
  history.replaceState(null, '', '?' + parameters);
}

function timeline(label, first, next, gap) {
  const row = element('div', '');
  row.append(element('h3', label), element('strong', gap ? duration(gap) : 'No comparison'));
  const times = element('p', '');
  times.append(element('span', first ? clock(first) : 'Unmatched'),
    element('span', next ? clock(next) : 'Unmatched'));
  row.append(times);
  $('timeline').append(row);
}

function halifax(data) {
  const days = byDay(data);
  const all = [...days.values()];
  const eligible = all.reduce((sum, day) => sum + day.eligible, 0);
  const matched = all.reduce((sum, day) => sum + day.matched, 0);
  const example = [...days].find(([, day]) => day.eligible);
  $('sample').textContent = 'Across nine days we matched ' + matched + ' of ' + data.rows.length +
    ' calls. Only ' + eligible + ' of ' + (data.rows.length - days.size) + ' adjacent pairs qualified for comparison.';
  $('edition').textContent = 'Halifax timetable edition ' + data.source.version + '.';
  for (const day of days.keys()) {
    const iso = day.slice(0,4)+'-'+day.slice(4,6)+'-'+day.slice(6);
    $('date').add(new Option(calendar(iso, {weekday:'short', day:'numeric', month:'short'}), day));
  }

  function selectBus() {
    const day = days.get($('date').value);
    const {first, next, planned, observed, reason, largest} = day.pairs[$('bus').selectedIndex];
    link({day:$('date').value, trip:trip(first)});
    $('bus-title').textContent = next ? 'From the missed bus to the next one' : 'Last bus of this service day';
    $('timeline').replaceChildren();
    $('receipts').replaceChildren();
    if (next) {
      timeline('Timetable', first.planned, next.planned, planned);
      timeline('GPS sightings', first.seen, next.seen, observed);
    }
    let note = reason;
    if (observed) {
      note = observed === planned ? 'Both gaps were equal.' : 'The GPS gap was ' +
        duration(Math.abs(observed - planned)) + (observed < planned ? ' shorter' : ' longer') + ' than scheduled.';
      note += ' The longest interval between saved samples was ' + largest + ' seconds.';
    }
    $('difference').textContent = note;
    for (const row of [first, next].filter(Boolean)) {
      const group = element('p', 'Trip ' + trip(row) + ' · ');
      for (const [key, label] of [['forecast','Estimate'], ['observation','GPS']]) {
        if (!row[key]) continue;
        const a = element('a', label + ' (gz)');
        a.href = '../' + row[key];
        a.download = '';
        group.append(a);
      }
      if (!row.forecast) group.append('No matched estimate');
      $('receipts').append(group);
    }
  }

  function listTrips() {
    const day = days.get($('date').value);
    $('trips').replaceChildren();
    for (const {first, observed} of day.pairs) {
      if ($('unmatched').checked && first.seen) continue;
      const tr = document.createElement('tr');
      const cell = document.createElement('td');
      const choose = element('button', clock(first.planned).slice(0,5));
      choose.setAttribute('aria-label', 'Check the bus at ' + choose.textContent);
      choose.onclick = () => {
        $('bus').value = trip(first);
        selectBus();
        $('bus').focus();
        $('bus').scrollIntoView({block:'center'});
      };
      cell.append(choose);
      tr.append(cell, element('td', first.seen ? clock(first.seen) : 'Unmatched'),
        element('td', observed ? duration(observed) : '—'));
      $('trips').append(tr);
    }
  }

  function selectDate(day, selected) {
    if (!days.has(day)) day = example[0];
    $('date').value = day;
    const {pairs, matched, unmatched, forecasts} = days.get(day);
    $('coverage').textContent = 'On this day, ' + forecasts + ' of ' + pairs.length +
      ' scheduled calls had a matching estimate. ' + matched + ' had a qualifying GPS reading. ' +
      unmatched + ' were unmatched.';
    $('bus').replaceChildren();
    for (const {first, observed} of pairs) {
      const label = clock(first.planned).slice(0,5) + (observed ? ' · GPS pair' : first.seen ? ' · GPS' : ' · Unmatched');
      $('bus').add(new Option(label, trip(first)));
    }
    if (!pairs.some(p => trip(p.first) === selected)) selected = trip((pairs.find(p => p.observed) || pairs[0]).first);
    $('bus').value = selected;
    selectBus();
    listTrips();
  }

  $('example').onclick = () => selectDate(example[0]);
  $('bus').onchange = selectBus;
  $('date').onchange = () => selectDate($('date').value);
  $('unmatched').onchange = listTrips;
  selectDate(query.get('day'), query.get('trip'));
}

function toronto(data) {
  $('month').add(new Option('All months', ''));
  for (const month of Object.keys(data.months).reverse()) {
    $('month').add(new Option(calendar(month+'-01', {month:'long', year:'numeric'}), month));
  }
  $('line').add(new Option('All lines', ''));
  const lines = data.lines.map((line, index) => new Option(line || 'Line missing', index));
  lines.sort((a,b) => a.text.localeCompare(b.text, 'en', {numeric:true}));
  $('line').append(...lines);

  function render() {
    const month = $('month').value, line = $('line').value;
    const {total, positive, longer, reasons} = disruptions(data, month, line);
    link({view:'toronto', month, line:line ? data.lines[line] || 'missing' : ''});
    $('count').textContent = count(total) + (total === 1 ? ' report' : ' reports');
    $('summary').textContent = total ? count(positive) + ' with a positive delay to the following bus. ' +
      count(total - positive) + ' listed zero minutes.' : 'No reports here. This cannot establish whether buses ran on time.';
    $('longer').textContent = total ? count(longer) + ' with at least 15 minutes of delay.' : '';
    $('codes').replaceChildren();
    $('rest').replaceChildren();
    $('more').open = false;
    $('more').hidden = reasons.length <= 5;
    reasons.forEach(({code, count:n, label}, i) => {
      const li = element('li', '');
      li.append(element('span', code + ' · ' + label), element('b', count(n)));
      const bar = document.createElement('div');
      bar.style.width = 100 * n / reasons[0].count + '%';
      li.append(bar);
      $(i < 5 ? 'codes' : 'rest').append(li);
    });
  }
  $('month').onchange = $('line').onchange = render;
  $('reset').onclick = () => { $('month').value = $('line').value = ''; render(); };
  if (Object.hasOwn(data.months, query.get('month'))) $('month').value = query.get('month');
  const line = query.get('line');
  const index = data.lines.indexOf(line === 'missing' ? '' : line);
  if (index >= 0) $('line').value = String(index);
  render();
}

const west = query.get('view') === 'toronto';
const view = west ? 'toronto' : 'halifax';
$(west ? 'west' : 'east').setAttribute('aria-current', 'page');
if (west) document.title = 'TTC bus disruptions · Transit Receipt';
try {
  const response = await fetch('./' + view + '.json');
  if (!response.ok) throw new Error();
  (west ? toronto : halifax)(await response.json());
  $('status').hidden = true;
  $(view).hidden = false;
} catch {
  $('status').textContent = 'Could not open this archive. Reload the page or try the other city.';
}
