import {leadBands, pairedVisits, distribution} from './errors-model.mjs';

const $ = name => document.getElementById('error-' + name);
const el = (tag, text = '') => {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
};
const link = (text, href) => Object.assign(el('a', text), {href});
const count = n => n + (n === 1 ? ' visit' : ' visits');
const slotOf = clock => clock.slice(0, 3) + (Number(clock.slice(3, 5)) < 30 ? '00' : '30');

export function showErrors({data, day, agency, stop, route, arrival, dateOf, time, diff, signed, openVisit, preferred}) {
  const scope = {agency, entity:data.receipts[0].entity, day:day.day};
  const switches = document.querySelectorAll('[data-reference]');
  const lead = $('lead'), position = $('position'), slot = $('slot');
  let reference = preferred.reference === 'timetable' ? 'timetable' : 'prediction';
  let selected = /^[0-6]$/.test(preferred.bin) ? Number(preferred.bin) : null;
  $('stop').textContent = stop + ' · ' + day.day;
  $('data').href = './data/' + day.file;
  lead.replaceChildren(...leadBands.map(([value,,label]) => new Option(label, value)));
  lead.value = leadBands.some(([v]) => String(v) === preferred.lead) ? preferred.lead : '300';
  position.value = ['later', 'start'].includes(preferred.position) ? preferred.position : 'all';
  const scheduleSlot = v => slotOf(arrival(v.point.schedule.value));

  const dated = seconds => (dateOf(seconds) === day.day ? '' : dateOf(seconds) + ' ') + arrival(seconds);

  function visitRow(v) {
    const {receipt, point, sighting, margin} = v;
    const item = el('article');
    const button = el('button', route(point) + ' · Trip ' + point.trip + ' · Saved ' + time(receipt.captured_at));
    button.onclick = () => openVisit(v);
    const result = !margin ? 'Equally close' :
      (margin > 0 ? 'Prediction' : 'Timetable') + ' closer by ' + diff(Math.abs(margin)).replace(/ later$/, '');
    const values = el('p', 'Prediction ' + signed(v.prediction) + ' · Timetable ' + signed(v.timetable) + ' · ');
    values.append(el('strong', result));
    const params = new URLSearchParams({...scope, receipt:receipt.id, target:point.target});
    item.append(button, values,
      el('p', 'Sighting ' + dated(sighting.value) + ' · ' + sighting.method +
        ' · Sequence ' + point.sequence + (v.start ? ' (possible start)' : '') +
        ' · ' + (point.schedule.approximate ? 'Approximate timetable' : 'Scheduled') + ' ' +
        dated(point.schedule.value) + ' · Predicted ' + dated(point.value) +
        ' · Lead ' + diff(v.lead).replace(/ later$/, '')),
      link('Trip on ' + day.day, '?' + params + '#explorer'), ' · ',
      link('Saved prediction', './' + receipt.file), ' · ',
      link('Vehicle report', './' + sighting.file), ' · ',
      link('Agency timetable (current ZIP)', point.schedule.source.url));
    return item;
  }

  function draw(requestedSlot) {
    const {counts, pairs} = pairedVisits(data.receipts, data.observations, Number(lead.value));
    const chosen = pairs.filter(v => position.value === 'all' || v.start === (position.value === 'start'));
    const slots = [...new Set(chosen.map(scheduleSlot))].sort();
    slot.replaceChildren(new Option('All day', ''), ...slots.map(t =>
      new Option(t + '–' + t.slice(0,3) + (t.endsWith('00') ? '29' : '59'), t)));
    if (slots.includes(requestedSlot)) slot.value = requestedSlot;
    const visits = chosen.filter(v => !slot.value || scheduleSlot(v) === slot.value);
    const n = visits.length;
    const {bins, closer, median, q1, q3} = distribution(visits, reference);
    for (const b of switches) b.setAttribute('aria-pressed', String(b.dataset.reference === reference));
    $('count').textContent = 'Sighting − ' + reference + ' · ' + count(n).replace(' ', '\u00a0');
    $('plot').hidden = $('list').hidden = !n;
    $('bars').replaceChildren();
    $('range').replaceChildren();
    $('wins').textContent = '';
    $('starts').textContent = '';
    $('sample').textContent = count(pairs.length) + ' from ' + counts.rows +
      (counts.rows === 1 ? ' eligible prediction row' : ' eligible prediction rows') + ' before stop sequence and time filters. Short sampling windows miss many buses. This sample cannot score a route.';
    $('excluded').textContent = 'Of ' + counts.total + ' distinct predicted visits, ' + counts.missing +
      ' had no later sighting, ' + counts.outside + ' had a sighting but no prediction in this range and ' +
      counts.unpaired + ' more lacked a consistent timetable on the chosen receipt.';
    $('coverage').textContent = counts.total + ' predicted visits · ' +
      (counts.total - counts.missing) + ' with later sightings · ' + counts.missing + ' without';
    if (n) {
      $('range').append('Median ', el('strong', signed(median)), el('br'), 'Middle half ', el('strong', signed(q1) + ' to ' + signed(q3)));
      $('wins').textContent = 'Closer to the sighting · Prediction ' + closer.prediction +
        ' · Timetable ' + closer.timetable + ' · Tied ' + closer.tie;
      $('starts').textContent = 'Stripes mark sequence 1 (' + visits.filter(v => v.start).length +
        ' of ' + n + '), a possible trip start.';
    } else {
      $('range').textContent = 'No paired visits here. Try another lead time, stop sequence or date.';
    }
    const peak = Math.max(1, ...bins.map(b => b.visits.length));
    const params = new URLSearchParams({...scope, lead:lead.value, position:position.value, reference});
    if (slot.value) params.set('slot', slot.value);
    function inspect(i, open) {
      selected = bins[i]?.visits.length ? i : null;
      const bin = bins[selected];
      [...$('bars').children].forEach((b, j) => b.setAttribute('aria-pressed', String(selected === j)));
      params.delete('bin');
      if (bin) params.set('bin', selected);
      $('share').href = '?' + params + '#errors';
      $('selected').textContent = bin ? count(bin.visits.length) + ' · ' + bin.name + ' · ' + reference :
        'Inspect all ' + count(n);
      $('rows').replaceChildren(...(bin?.visits || visits).map(visitRow));
      $('list').open = !!bin || open;
      if (open) $('selected').scrollIntoView({block:'nearest'});
    }
    if (n) bins.forEach((bin, i) => {
      const size = bin.visits.length;
      const button = el('button');
      button.className = i < 3 ? 'before' : i > 3 ? 'after' : 'zero';
      button.disabled = !size;
      button.setAttribute('aria-label', count(size) + ' ' + bin.name + ', ' + bin.starts + ' at sequence 1');
      button.setAttribute('aria-controls', 'error-list');
      const column = el('span'), stripes = el('i');
      column.style.height = 100 * size / peak + '%';
      stripes.style.height = (size ? 100 * bin.starts / size : 0) + '%';
      column.append(stripes);
      const track = el('span');
      track.append(column);
      button.append(el('strong', String(size)), track, el('span', bin.label));
      button.onclick = () => inspect(selected === i ? null : i, true);
      $('bars').append(button);
    });
    inspect(selected, false);
  }

  for (const input of [lead, position, slot]) input.onchange = () => {
    selected = null;
    draw(input === slot ? slot.value : '');
  };
  for (const button of switches) button.onclick = () => {
    if (reference === button.dataset.reference) return;
    reference = button.dataset.reference;
    selected = null;
    draw(slot.value);
  };
  $('reset').onclick = () => {
    lead.value = '300';
    position.value = 'all';
    reference = 'prediction';
    selected = null;
    draw('');
  };
  draw(preferred.slot);
  if (location.hash === '#errors' && preferred.day === day.day) {
    document.getElementById('errors').scrollIntoView({behavior:'instant'});
  }
}
