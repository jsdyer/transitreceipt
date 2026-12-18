// The two times are the timetable and a measured position. Never derive a door event.
import {showCoverage} from './gps-coverage.mjs';
const el=(tag,text='',cls='')=>Object.assign(document.createElement(tag),{textContent:text,className:cls});
const dateFmt=new Intl.DateTimeFormat('en-CA',{timeZone:'Etc/GMT+7',month:'short',day:'numeric',year:'numeric'});
const timeFmt=new Intl.DateTimeFormat('en-US',{timeZone:'Etc/GMT+7',hour:'numeric',minute:'2-digit',hour12:true});
const exactFmt=new Intl.DateTimeFormat('en-US',{timeZone:'Etc/GMT+7',hour:'numeric',minute:'2-digit',second:'2-digit',hour12:true});
const exact=s=>exactFmt.format(s*1000).toLowerCase();
const date=s=>dateFmt.format(s*1000);
const clock=s=>timeFmt.format(s*1000).toLowerCase();
const number=n=>n.toLocaleString('en-CA');
const key=g=>[g.entity,g.code,g.did].join('|');

// The same stop number can be used by trips with different destinations.
// Scope to the same line, stop ID, public code and direction, across branches.
export function matchPositions(data, groups) {
  const result=new Map();
  if(!data || !Array.isArray(data.visits) || !Number.isFinite(Date.parse(data.checked)))return result;
  const available=new Map(groups.filter(g=>g.route===data.route).map(g=>[key(g),g]));
  for(const row of data.visits){
    if(!Array.isArray(row)||row.length!==6)continue;
    const [stop,code,did,plan,seen,kind]=row;
    const k=['translink:'+stop,code,did].join('|');
    if(!available.has(k)||![plan,seen,kind].every(Number.isSafeInteger)||kind<0||kind>3||
      Math.abs(seen-plan)>7200 || seen<=0 || seen*1000>Date.parse(data.checked))continue;
    if(!result.has(k))result.set(k,{group:available.get(k),times:[]});
    result.get(k).times.push({plan,seen,origin:kind>=2,approximate:Boolean(kind%2)});
  }
  for(const entry of result.values())entry.times.sort((a,b)=>b.seen-a.seen);
  return result;
}

function showTime(target,row) {
  const {origin,approximate,plan,seen}=row;
  const pair=el('div','','gps-row');
  for(const [title,value] of [[(origin?'Scheduled departure':'Scheduled arrival'),plan],['GPS near stop',seen]]){
    const block=el('div');
    block.append(el('small',title),el('strong',clock(value)),el('small',date(value)));
    pair.append(block);
  }
  const note=origin
    ? 'This trip starts here. The bus may wait at the bay, so its GPS time can’t tell us when it left.'
    : 'The bus was within 30 metres of this stop. It could have been moving or waiting. The exact arrival time is unknown.';
  const detail=el('details');
  detail.append(el('summary','See the recorded times'),el('p','Timetable · '+exact(plan)+' on '+date(plan)+'. First GPS reading within 30 metres · '+exact(seen)+' on '+date(seen)+'. All times are local to Vancouver.','sample-limit'));
  target.replaceChildren(pair,el('p',(approximate?'TransLink marks the timetable time as approximate. ':'')+note,'sample-limit'),detail);
}

function draw(panel, group, matches, meta, pick, routes){
  const mine=matches.get(key(group))?.times || [];
  const alternatives=Array.from(matches.values()).filter(r=>key(r.group)!==key(group))
    .sort((a,b)=>Number(a.times[0].origin)-Number(b.times[0].origin)||b.times[0].seen-a.times[0].seen);
  panel.replaceChildren(el('p','Route '+group.route+' · Stop #'+group.code+(group.bearing?' · '+group.bearing.toLowerCase()+'bound':''),'overline'));
  if(mine.length){
    const pair=el('div');
    pair.setAttribute('aria-live','polite');
    showTime(pair,mine[0]);
    panel.append(pair);
    if(mine.length>1){
      const label=el('label','Compare another trip at this stop');
      const picker=el('select');
      picker.id='gps-trip';
      mine.forEach((r,i)=>picker.add(new Option(date(r.seen)+' · GPS at '+exact(r.seen),String(i))));
      picker.onchange=()=>showTime(pair,mine[picker.selectedIndex]);
      label.append(picker);
      panel.append(label);
    }
  }else{
    panel.append(el('p','No GPS reading near this stop in the sample through '+date(Date.parse(meta.checked)/1000)+'. We check for about 10 minutes each hour, so we miss many trips.','gps-empty'));
  }
  if(alternatives.length){
    const label=el('label','Other stops with GPS times on the '+group.route);
    const picker=el('select');
    picker.id='gps-stop';
    picker.add(new Option('Choose a stop…',''));
    for(const {group:g} of alternatives){
      picker.add(new Option(g.name+' · #'+g.code+' · '+(g.bearing||g.headsign),key(g)));
    }
    picker.onchange=()=>{if(picker.value)pick(matches.get(picker.value).group);};
    label.append(picker);
    panel.append(label);
  }
  const details=el('details');
  details.id='gps-coverage';
  details.append(el('summary','GPS coverage and other routes'));
  const lines=Object.keys(meta.routes).filter(r=>Object.hasOwn(routes,r)).sort((a,b)=>a.localeCompare(b,'en',{numeric:true}));
  const stamp=Date.parse(meta.checked)/1000;
  const total=Object.values(meta.routes).reduce((a,n)=>a+n,0);
  const range=date(meta.first)===date(stamp)?date(stamp):date(meta.first)+' – '+date(stamp);
  details.append(el('p',range+' · Last checked at '+clock(stamp)+' Vancouver time.','sample-limit'),
    el('p',number(total)+' scheduled stop visits matched GPS readings at '+number(meta.stops)+' stops on '+number(lines.length)+' routes. A bus can appear at several stops.','sample-limit'),
    el('p','For each scheduled visit we keep the first GPS time within 30 metres of the reported stop. The trip, service day, route, stop and stop order must match the timetable. Times here include all destinations in the selected direction. Each check covers only part of the hour.','sample-limit'));
  const label=el('label','Routes with GPS readings');
  const routePicker=el('select');
  routePicker.id='gps-route';
  routePicker.add(new Option('Choose a route…',''));
  for(const code of lines)routePicker.add(new Option(code+' · '+routes[code],code));
  routePicker.onchange=()=>{if(routePicker.value)pick(null,routePicker.value);};
  label.append(routePicker);
  const source=el('a','TransLink vehicle positions');
  source.href='https://www.translink.ca/about-us/doing-business-with-translink/app-developer-resources/gtfs/gtfs-realtime';
  source.rel='noreferrer';
  details.append(label,source);
  panel.append(details);
  showCoverage(panel,meta.coverage,'Vancouver','Etc/GMT+7');
  panel.hidden=false;
}

export function positionPanel(panel,read,routeNames,pick){
  let request=0,meta;
  const cache=new Map();
  return async(group,groups,preferMatched=false)=>{
    const token=++request;
    panel.replaceChildren();
    panel.hidden=true;
    if(!group)return;
    try{
      meta??=read('world/positions/index');
      const index=await meta;
      if(token!==request)return;
      if(!Number.isFinite(index.first)||!Number.isFinite(Date.parse(index.checked)))throw Error();
      let matches=new Map();
      if(Object.hasOwn(index.routes,group.route)){
        const route=group.route;
        if(!cache.has(route))cache.set(route,read('world/positions/'+route));
        const doc=await cache.get(route);
        if(token!==request)return;
        if(doc.route!==route || doc.checked!==index.checked)throw Error();
        matches=matchPositions(doc,groups);
      }
      if(preferMatched && matches.size){
        const choices=[...matches.values()];
        const target=choices.find(c=>!c.times[0].origin)||choices[0];
        if(key(target.group)!==key(group)){pick(target.group);return;}
      }
      draw(panel,group,matches,index,pick,routeNames);
    }catch{
      if(token!==request)return;
      cache.delete(group.route);
      meta=null;
      panel.replaceChildren(el('p','Recent GPS times are unavailable for Route '+group.route+' at #'+group.code+'. You can still check TransLink for the next bus.'));
      panel.hidden=false;
    }
  };
}
