import {cities, statuses, readReport, difference, side, byRoute, select, csv, sourceNote} from './model.mjs';

const $ = id => document.getElementById(id);
const requested = new URLSearchParams(location.search).get('city');
const city = Object.hasOwn(cities,requested) ? requested : 'portland';
const info = cities[city];
const path = '../data/world/' + city + '.json';
const format = options => new Intl.DateTimeFormat('en-GB',{timeZone:info.zone,...options});
const clock = format({hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});
const day = format({day:'numeric',month:'short',year:'numeric'});
const zone = format({timeZoneName:'shortOffset',hour:'numeric'});
const offset = date => zone.formatToParts(date).find(p=>p.type==='timeZoneName').value;
const stamp = date => day.format(date)+' · '+clock.format(date)+' '+offset(date);
function element(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function link(text, url) {
  const node = element('a',text);
  node.href = url;
  return node;
}
function timeCell(label, seconds, start) {
  const cell = element('div',undefined,'time');
  const instant = seconds*1000;
  cell.append(element('span',label+' '),element('b',clock.format(instant)));
  if (day.format(instant) !== day.format(start)) cell.append(element('small',day.format(instant)));
  if (offset(instant) !== offset(start)) cell.append(element('small',offset(instant)));
  return cell;
}
function trip(row,start) {
  const li = element('li');
  const identity = element('div',undefined,'identity');
  const where = element('div');
  where.append(element('strong',row.stop),element('small',row.towards));
  identity.append(element('b',row.route),where);
  li.append(identity,timeCell('Scheduled',row.scheduled,start),timeCell('Forecast',row.forecast,start),
    element('b',difference(row),'diff '+side(row)));
  return li;
}
function board(doc) {
  const {sample} = doc;
  const start = Date.parse(sample.issuedAt);
  const end = start+3600000;
  $('window').textContent = 'Forecast window · '+stamp(start)+' to '+
    (day.format(start)===day.format(end) && offset(start)===offset(end) ? clock.format(end) : stamp(end));
  const route = $('route'), query = $('query'), sort = $('sort');
  const routes = [...new Set(sample.rows.map(r=>r.route))].sort(byRoute);
  for (const name of routes) route.add(new Option(name,name));
  const bins = Array.from(document.querySelectorAll('[data-side]'));
  let group = '', visible = [];
  function update() {
    const {counts,selected} = select(sample.rows,{group,route:route.value,query:query.value,sort:sort.value});
    visible = selected;
    const total = counts.early+counts.same+counts.late;
    for (const btn of bins) {
      const key = btn.dataset.side;
      btn.setAttribute('aria-pressed',String(group===key));
      btn.querySelector('b').textContent = counts[key];
      btn.querySelector('i').style.setProperty('--share', (total ? 100*counts[key]/total : 0)+'%');
    }
    $('shown').textContent = selected.length ? 'Showing '+selected.length+' of '+sample.rows.length+' saved trips' :
      'No trips match these filters.';
    $('rows').replaceChildren(...selected.map(row=>trip(row,start)));
    $('csv').disabled = !visible.length;
  }
  route.onchange = sort.onchange = query.oninput = update;
  for (const btn of bins) btn.onclick = () => {
    group = group === btn.dataset.side ? '' : btn.dataset.side;
    update();
  };
  $('clear').onclick = () => {
    group = route.value = query.value = '';
    sort.value = 'soon';
    update();
  };
  $('csv').onclick = () => {
    const url = URL.createObjectURL(new Blob(['\uFEFF',csv(doc,visible)],{type:'text/csv;charset=utf-8'}));
    const download = link('CSV',url);
    download.download = city+'-forecasts-'+sample.checkedAt.slice(0,10)+'.csv';
    download.click();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  };
  update();
  $('board').hidden = false;
}

document.querySelector('[data-city="'+city+'"]').setAttribute('aria-current','page');
$('heading').textContent = info.title;
$('area').textContent = info.area;
$('method').textContent = info.method;
$('share').href = '?city='+city;
$('credit').append(link(info.credit,info.source),' · ',link(info.label,info.licence));
if (info.terms) $('credit').append(element('p',info.terms));

async function load() {
  try {
    const response = await fetch(path,{cache:'no-cache'});
    if (!response.ok) throw new Error('Unavailable');
    const doc = await response.json();
    const {alert,notice} = readReport(city,doc);
    for (const [key,label] of Object.entries(info.sources)) {
      const receipt = doc.sources[key];
      const last = receipt.status === 'ok' ? '' : receipt.lastSuccessAt ?
        ' · Last successful check '+stamp(Date.parse(receipt.lastSuccessAt)) : ' · No previous success';
      $('checks').append(element('li',label+' · '+statuses[receipt.status]+' · '+stamp(Date.parse(doc.checkedAt))+last));
    }
    $('credit').append(element('p',sourceNote(doc)));
    $('json').href = path;
    $('json').hidden = false;
    if (doc.sample) board(doc);
    $('notice').classList.toggle('alert',alert);
    $('notice').textContent = notice;
  } catch {
    $('board').hidden = true;
    $('notice').classList.add('alert');
    $('notice').textContent = 'This city’s saved report could not be loaded or verified. Try again later or choose another city.';
  }
}
load();
