import {routeLabel,translinkRoute} from './agency-records.mjs';

// Order follows TransLink's service day, which starts at 4 am.
const periods = [[4,'4–6 am'],[6,'6–9 am'],[9,'9 am–3 pm'],[15,'3–6 pm'],
  [18,'6–9 pm'],[21,'9 pm–midnight'],[24,'Midnight–4 am']];
const directions = {WEST:'Westbound',EAST:'Eastbound',NORTH:'Northbound',SOUTH:'Southbound'};
const days = {MF:'Weekdays',Sat:'Saturday','Sun/Hol':'Sunday / holiday'};
const seasons = {Fall:'Fall',Summer:'Summer'};
const choose = (choices,value) => choices.includes(value) ? value : choices[0];
const keys = (labels,values) => Object.keys(labels).filter(key=>Object.hasOwn(values,key));

export function crowdingView(data,route,wanted={}) {
  const code=translinkRoute(data.routes, route);
  if (!code) return null;
  const byDirection=data.routes[code];
  const options={direction:keys(directions,byDirection)};
  const direction=choose(options.direction,wanted.direction);
  if (!direction) return null;
  const byDay=byDirection[direction];
  options.day=keys(days,byDay);
  const day=choose(options.day,wanted.day);
  if (!day) return null;
  const bySeason=byDay[day];
  options.season=keys(seasons,bySeason);
  const season=choose(options.season,wanted.season);
  if (!season) return null;
  const shares=data.capacity?.[code]?.[direction]?.[day]?.[season];
  const rows=periods.map(([hour,label])=>({label,value:bySeason[season][hour],share:shares?.[hour]}))
    .filter(r=>Number.isFinite(r.value)&&r.value>=0);
  if (!rows.length) return null;
  const peak=Math.max(...rows.map(r=>r.value));
  const busiest=rows.filter(r=>r.value===peak).map(r=>r.label);
  return {code,options,direction,day,season,rows,peak,busiest};
}

// The seasonal file has no counts for paired routes. Keep the agency's
// annual figures intact rather than splitting them into individual routes.
export function annualPassengerView(data,route) {
  const code=translinkRoute(data.annual||{},route);
  if (!code) return null;
  const rows=data.years.map((year,i)=>({label:String(year),value:data.annual[code][i]}))
    .filter(r=>Number.isFinite(r.value)&&r.value>=0).reverse();
  return rows.length && rows[0].label===String(data.year) ? {code,rows} : null;
}

const el=(tag,text)=>{
  const e=document.createElement(tag);
  if (text!=null) e.textContent=text;
  return e;
};
function link(label,href){
  const a=el('a',label);
  a.href=href;
  a.rel='noreferrer';
  return a;
}
function drawBars(bars,rows,scale,highlight) {
  bars.replaceChildren(...rows.map(({label,value})=>{
    const line=el('li'),track=el('span'),fill=el('i');
    track.setAttribute('aria-hidden','true');
    fill.style.width=value/scale*100+'%';
    track.append(fill);
    if (value===highlight) line.className='busiest';
    line.append(el('span',label),track,el('b',value.toFixed(1)));
    return line;
  }));
}

function render(panel,data,route,direction,annual=null){
  const marker=el('p','TransLink · '+routeLabel(route)+' · '+data.year);
  marker.className='overline';
  const heading=el('h2',annual ? 'How busy were these buses?' : 'When was this bus busiest?');
  heading.id='crowding-title';
  const controls=el('div'),result=el('p'),bars=el('ul');
  controls.className='crowding-filters';
  result.id='crowding-result';
  result.setAttribute('aria-live','polite');
  bars.id='crowding-bars';
  bars.setAttribute('aria-label','Average passengers on board at the busiest point of each trip');
  const selection={direction};
  function picker(key,label,labels){
    const field=el('label',label);
    const select=el('select');
    select.id='crowding-'+key;
    const single=el('b');
    field.append(select,single);
    controls.append(field);
    select.onchange=()=>{
      selection[key]=select.value;
      update();
    };
    return v=>{
      const options=v.options[key];
      select.replaceChildren(...options.map(k=>new Option(labels[k],k)));
      select.value=v[key];
      select.hidden=options.length===1;
      single.hidden=!select.hidden;
      single.textContent=labels[v[key]];
    };
  }
  const pickers=annual ? [] : [picker('direction','Direction',directions),picker('day','Day',days),picker('season','Season',seasons)];
  const details=el('details');
  const source=el('p');
  source.append(annual ? link('Annual passenger data (CSV)',data.annual_csv) : link('Seasonal passenger data (CSV)',data.csv),
    ' · ',link('How TransLink counts passengers',data.guide+'#page=6'));
  if (!annual) source.append(' · ',link('Hours and seasons',data.guide+'#page=9'));
  const credit=el('p');
  credit.append(link(data.attribution,data.licence),' Checked '+data.checked+'.');
  details.append(el('summary','How to read this chart'),
    el('p','For each trip, TransLink takes the highest number of passengers on board and averages those counts across trips in the same time period. The busiest point can be anywhere along the route.'),
    el('p',annual ? 'These past averages can’t tell you if a seat will be free.' :
      'The percentage compares the average passenger count at that point with the bus’s capacity. Above 100% means more riders than the planned capacity. Summer covers June to August and fall covers September to December. These past averages can’t tell you if a seat will be free.'),source,credit);
  panel.setAttribute('aria-labelledby',heading.id);
  panel.replaceChildren(marker,heading,controls,result,bars,details);
  if (annual) {
    controls.remove();
    const scope=route.includes('/') ? 'TransLink reports these routes together. ' : '';
    result.append('Trips averaged ',el('strong',annual.rows[0].value.toFixed(1)+' passengers'),' at their busiest point in '+data.year+'.');
    bars.after(el('p',scope+'Only annual figures are available.'));
    const scale=Math.max(1,...annual.rows.map(r=>r.value));
    drawBars(bars,annual.rows,scale);
    panel.hidden=false;
    return;
  }
  // Keep a common passenger scale across directions and seasons for this route.
  const all=Object.values(data.routes[route]).flatMap(byDay=>Object.values(byDay))
    .flatMap(bySeason=>Object.values(bySeason)).flatMap(byHour=>Object.values(byHour));
  const scale=Math.max(10,Math.ceil(Math.max(...all.filter(Number.isFinite))/10)*10);
  function update(){
    const v=crowdingView(data,route,selection);
    panel.hidden=!v;
    if (!v) return;
    for (const picker of pickers) picker(v);
    const share=v.busiest.length===1 ? v.rows.find(row=>row.value===v.peak).share : null;
    const context=Number.isFinite(share) ? ' ('+share.toFixed(1)+'% of capacity)' : '';
    result.replaceChildren(el('strong',v.busiest.join(' and ')),' trips averaged ',
      el('strong',v.peak.toFixed(1)+' passengers'),' at their busiest point'+context+'.');
    drawBars(bars,v.rows,scale,v.peak);
  }
  update();
}
let pending, request=0;
export async function showCrowding(route,direction){
  const token=++request;
  const panel=document.getElementById('crowding');
  panel.hidden=true;
  panel.replaceChildren();
  panel.removeAttribute('aria-labelledby');
  if (!route) return;
  try {
    pending??=fetch('./data/crowding.json').then(response=>{
      if (!response.ok) throw Error('No passenger data');
      return response.json();
    });
    const data=await pending;
    if (token!==request) return;
    const view=crowdingView(data,route,{direction});
    if (view) render(panel,data,view.code,direction);
    else {
      const annual=annualPassengerView(data,route);
      if (annual) render(panel,data,annual.code,null,annual);
    }
  } catch(error) {
    if(token!==request) return;
    pending=null;
    console.warn('Could not load historical passenger counts.',error);
  }
}
