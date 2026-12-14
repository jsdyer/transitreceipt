import {services,direction,localClock,timeLabel,duration,scheduleWindow,transferScenario,changeSummary} from './board-model.mjs';
import {testTimetable} from './connection.mjs';
import {showCrowding} from './crowding.mjs';
import {showRecords} from './agency-records.mjs';

const $=id=>document.getElementById(id);
const make=(tag,text,cls)=>Object.assign(document.createElement(tag),{textContent:text||'',className:cls||''});
const number=n=>n.toLocaleString('en-CA');
const shortDay=day=>new Date(day+'T12:00:00Z').toLocaleDateString('en-CA',{timeZone:'UTC',month:'short',day:'numeric',year:'numeric'});
const dayLabel=day=>new Date(day+'T12:00:00Z').toLocaleDateString('en-CA',{timeZone:'UTC',weekday:'short',month:'short',day:'numeric'});
const localTime=t=>timeLabel(t.clock);
const read=async path=>{
  const res=await fetch('./data/'+path+'.json');
  if(!res.ok)throw Error('Data unavailable');
  return res.json();
};

function showMoves(city,changes,route,entity){
  const panel=$('moves');
  panel.replaceChildren();
  panel.hidden=true;
  const group=changes?.agencies[city];
  const data=group?.routes[route]?.stops?.[entity];
  const summary=changeSummary(data);
  if(!summary)return;
  const clock=localClock(group.timezone),{earlier,steady,later,changed,total}=summary;
  const label=make('p','Route '+route+' · '+data.name,'overline');
  const heading=make('h2','Did the arrival estimate change?');
  const text=make('p');
  text.append(make('strong',number(changed)+' of '+number(total)+' visits'),' had an estimate that moved by at least two minutes between our first and last checks.');
  panel.append(label,heading,text);
  const split=make('ul','','change-strip');
  for(const [name,n] of [['2+ min earlier',earlier],['Under 2 min',steady],['2+ min later',later]]){
    const li=make('li');
    li.append(make('b',number(n)),make('span',name));
    split.append(li);
  }
  panel.append(split);
  const sample=make('div','','move-example');
  const links=make('div','','move-buttons');
  function show(item){
    const diff=item.last.eta-item.first.eta;
    const description=item.same?'Same estimate throughout':diff?duration(Math.abs(diff))+(diff>0?' later':' earlier'):'Back to the original estimate';
    const heading=make('strong',shortDay(item.day)+' · '+description);
    const link=make('a','Open this trip →');
    const {day,receipt,target}=item;
    link.href='?'+new URLSearchParams({agency:city,entity,day,receipt,target})+'#explorer';
    sample.replaceChildren(heading);
    const exactTime=n=>new Date(n*1000).toLocaleTimeString('en-US',{timeZone:group.timezone,hour:'numeric',minute:'2-digit',second:'2-digit',hour12:true}).toLowerCase();
    for(const p of [item.first,item.last]){
      const at=clock(p.at),eta=clock(p.eta);
      const row=make('p');
      row.append('At '+localTime(at)+(at.day!==day?' on '+dayLabel(at.day):'')+', the agency estimated ',make('b',exactTime(p.eta)+(eta.day!==at.day?' next day':'')),'.');
      sample.append(row);
    }
    sample.append(link);
    [...links.children].forEach((b,i)=>b.setAttribute('aria-pressed',String(data.examples[i]===item)));
  }
  data.examples.forEach(x=>{
    const d=x.last.eta-x.first.eta;
    const b=make('button',d>=120?'Moved later':d<=-120?'Moved earlier':x.same?'Stayed the same':'Small change');
    b.onclick=()=>show(x);
    links.append(b);
  });
  if(data.examples.length){
    if(data.examples.length>1)panel.append(links);
    sample.setAttribute('aria-live','polite');
    panel.append(sample);
    show(data.examples[0]);
  }
  panel.append(make('p',shortDay(data.from)+' – '+shortDay(data.to)+'. We sampled trips with at least two updates. These changes tell us what a rider saw in the forecast. They can’t confirm when a bus arrived.','fine'));
  panel.hidden=false;
}

let selectedTrip=null,onTrip=null;
export function useTrip(trip){
  selectedTrip=trip;
  if(onTrip)onTrip(trip);
}

export async function mountBoard({city,initial}){
  const langley=city==='translink';
  const wanted=langley?'555':'1',home=langley?'translink:11799':'halifax:6107';
  const route=$('bus-route'),way=$('bus-way'),day=$('bus-day'),after=$('bus-time'),status=$('board-status');
  const snapshots=read('forecast-changes').catch(()=>null);
  const board=await read('world/stop-schedule').catch(()=>null);
  const data=board?.[city];
  const groups=data?services(data):[];
  if(!groups.length){
    status.textContent='This stop timetable is unavailable. Check the agency for departures.';
    const changes=await snapshots;
    const group=changes?.agencies[city];
    const choices=Object.keys(group?.routes||{});
    if(choices.length){
      route.replaceChildren(...choices.map(k=>new Option(k,k)));
      route.value=choices.includes(wanted)?wanted:choices[0];
      const fallback=()=>{
        const stops=group.routes[route.value].stops;
        way.replaceChildren(...Object.entries(stops).map(([v,s])=>new Option(s.name,v)));
        showRecords(city,route.value);
        way.onchange=()=>showMoves(city,changes,route.value,way.value);
        way.onchange();
      };
      route.onchange=fallback;
      fallback();
      $('bus-controls').hidden=false;
    }
    return;
  }
  const clock=localClock(data.timezone),localNow=()=>clock(Date.now()/1000);
  const fixedDay=initial.get('date'),fixedAfter=initial.get('after');
  const codes=[...new Set(groups.map(g=>g.route))];
  let current,automatic=false,changes=null,active=null;
  route.replaceChildren(...codes.map(code=>new Option(code,code)));
  const hasDate=d=>data.days.includes(d);
  day.replaceChildren(...data.days.map(d=>new Option(dayLabel(d),d)));
  const when=t=>(t.approximate?'≈ ':'')+localTime(clock(t.at));
  const stopName=g=>g.name.replace('Carvolth Exchange @ ','');
  const selection=()=>new URLSearchParams({agency:city,line:current.route,stop:current.entity,to:current.headsign,date:day.value,after:after.value});
  function updateLink(save){
    const url='?'+selection();
    $('service-link').href=url+'#bus-guide';
    if(save&&$('saved-result').hidden&&!$('original').hidden&&!$('archive-tools').open)
      history.replaceState(null,'',url);
  }
  function startAt(t){
    automatic=false;
    day.value=t.day;
    after.value=clock(t.at).clock;
    $('all-times').open=false;
    render(true,t.at);
    $('next-buses').querySelector('button')?.focus({preventScroll:true});
    $('board').scrollIntoView({block:'nearest'});
  }
  function render(save=false,at=null){
    const g=current;
    if(!after.value)after.value='00:00';
    const today=localNow().day,expired=!hasDate(today);
    const from=automatic&&!expired?Date.now()/1000:at;
    const {daily,shown,gap}=scheduleWindow(g.trips,day.value,after.value,clock,from);
    const [first,second]=shown;
    $('bus-now').hidden=expired;
    $('board-place').textContent='Route '+g.route+' · '+g.name+' → '+g.headsign;
    $('board-note').textContent=(expired?'Saved schedule only. Current dates are unavailable. ':'')+
      (langley?'Langley':'Halifax')+' local time · Scheduled departures only. Delays and cancellations can change these times.';
    const grid=$('next-buses');
    grid.replaceChildren();
    for(const [i,t] of shown.entries()){
      const item=make('button');
      item.type='button';
      const caption=t.day!==day.value?dayLabel(t.day):!i?'First option':'Then';
      item.append(make('small',caption),make('strong',when(t)));
      item.setAttribute('aria-label','Start from '+when(t)+' on '+dayLabel(t.day));
      item.onclick=()=>startAt(t);
      grid.append(item);
    }
    const msg=$('bus-gap');
    msg.replaceChildren();
    if(!first){
      msg.textContent='No later pickup in this timetable. Try an earlier time, a different date or another direction.';
    }else if(!second){
      msg.textContent='This is the last pickup for this direction in the saved timetable.';
    }else{
      if(first.day!==day.value)msg.append('The first option is on '+dayLabel(first.day)+'. ');
      msg.append('Miss the '+when(first)+' bus? The next '+g.route+' to this destination is scheduled ',
        make('strong',duration(gap)+' later'),'.');
    }
    const label=dayLabel(day.value);
    const approx=daily.some(t=>t.approximate)||shown.some(t=>t.approximate);
    const count=daily.length;
    $('bus-span').textContent=label+' · '+(count>1?count+' departures from '+when(daily[0])+' to '+when(daily.at(-1)):count?'One pickup at '+when(daily[0]):'No pickups scheduled for this direction')+'.'+(approx?' ≈ means the agency gives an approximate time.':'');
    const times=$('day-times');
    $('all-times').hidden=!count;
    times.replaceChildren(...daily.map(t=>{
      const button=make('button',when(t));
      button.type='button';
      if(t===first)button.setAttribute('aria-current','time');
      button.onclick=()=>startAt(t);
      return button;
    }));
    const scenario=transferScenario(first,second,clock);
    const walk=$('test-walk');
    walk.hidden=!scenario;
    if(scenario)walk.onclick=()=>testTimetable(scenario,
      'Example · Route '+g.route+' from '+g.name+' on '+shortDay(first.day)+'. The two departures come from the timetable. Assume both leave as scheduled and it takes 3 minutes to reach the stop. You planned to arrive 5 minutes early but arrived only 2 minutes early. Change the times to try your own connection.',
      data.source_notice);
    $('service-link').hidden=false;
    updateLink(save);
  }
  function choose(g,save=false){
    current=g;
    route.value=g.route;
    const options=groups.filter(r=>r.route===g.route);
    way.replaceChildren(...options.map(r=>new Option(stopName(r)+' → '+r.headsign,String(groups.indexOf(r)))));
    way.value=String(groups.indexOf(g));
    if(active!==g.route){
      active=g.route;
      if(langley)showCrowding(g.route);
      showRecords(city,g.route).catch(()=>{$('agency-records').hidden=true;});
    }
    showMoves(city,changes,g.route,g.entity);
    render(save);
  }
  function now(){
    const local=localNow();
    automatic=hasDate(local.day);
    day.value=automatic?local.day:data.days.at(-1);
    after.value=automatic?local.clock:'06:00';
  }
  now();
  const preferred=initial.get('line')||wanted;
  const chosen=direction(groups,preferred,initial.get('stop')||home,initial.get('to'));
  if(hasDate(fixedDay)&&/^([01]\d|2[0-3]):[0-5]\d$/.test(fixedAfter)){
    automatic=false;day.value=fixedDay;after.value=fixedAfter;
  }
  const notice=[];
  if(fixedDay&&!hasDate(fixedDay))notice.push('That date is outside the saved timetable. Showing '+shortDay(day.value)+'.');
  if(!chosen || initial.has('stop') && (chosen.entity!==initial.get('stop')||chosen.headsign!==initial.get('to') && initial.has('to')))
    notice.push('The linked route or direction isn’t in this edition. Check the selection below.');
  status.hidden=!notice.length;
  status.textContent=notice.join(' ');
  const link=make('a','Agency timetable (ZIP)');
  link.href=data.source;
  $('board-source').replaceChildren(link,' · Checked '+shortDay(clock(Date.parse(data.checked)/1000).day)+'. Regular pickups at selected stops only.'+(langley?'':' '+data.source_notice));
  choose(chosen||direction(groups,wanted,home)||groups[0]);
  $('bus-controls').hidden=$('board').hidden=false;
  function changeService(g){
    status.hidden=true;
    $('saved-result').hidden=true;
    $('question').textContent='How often was my bus on time?';
    choose(g,true);
  }
  route.onchange=()=>changeService(direction(groups,route.value,current.entity));
  way.onchange=()=>changeService(groups[Number(way.value)]);
  day.onchange=after.onchange=()=>{automatic=false;status.hidden=true;render(true);};
  $('bus-now').onclick=()=>{now();status.hidden=true;render(true);};
  // Never leave a "now" selection frozen while the page sits open.
  const tick=()=>{
    if(!automatic||document.hidden||$('original').hidden)return;
    const t=localNow();
    if(t.day!==day.value||t.clock!==after.value){now();render();}
  };
  setInterval(tick,15000);
  document.addEventListener('visibilitychange',tick);
  snapshots.then(data=>{changes=data;showMoves(city,changes,current.route,current.entity);});
  onTrip=({entity,route,scheduled})=>{
    const exact=Number.isFinite(scheduled)?groups.find(g=>g.route===route&&g.entity===entity&&g.trips.some(t=>t.at===scheduled)):null;
    const g=exact||direction(groups,route,entity);
    if(!g||g.entity!==entity){
      status.textContent='This saved trip has no matching pickup here. The controls below explore another service.';
      status.hidden=false;
      return;
    }
    if(exact){
      const i=exact.trips.findIndex(t=>t.at===scheduled);
      const following=exact.trips[i+1];
      if(following && following.day===exact.trips[i].day){
        $('same-trip').hidden=false;
        $('same-trip').textContent='Next scheduled pickup after '+when(exact.trips[i])+' · '+when(following)+' →';
        $('same-trip').onclick=()=>startAt(exact.trips[i]);
      }
      const t=clock(scheduled);
      automatic=false;day.value=t.day;after.value=t.clock;
    }else now();
    choose(g);
  };
  if(selectedTrip)onTrip(selectedTrip);
  if(location.hash==='#bus-guide')$('bus-guide').scrollIntoView();
}
