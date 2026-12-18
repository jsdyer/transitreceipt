import {boardLink,services,direction,localClock,timeLabel,duration,scheduleWindow,transferScenario,changeSummary} from './board-model.mjs';
import {testTimetable} from './connection.mjs';
import {showCrowding} from './crowding.mjs';
import {showRecords} from './agency-records.mjs?v=20261215-2';

import {networkGroups,publicCode,selectGroup,finder} from './translink.mjs?v=20261218-1';
import {showNetworkMoves} from './network-samples.mjs?v=20261215-2';

import {showLaval} from './laval.mjs?v=20261218-1';
import {showHalifax} from './halifax.mjs';
import {positionPanel} from './bus-positions.mjs?v=20261218-1';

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

function showMoves(city,changes,route,entity,network){
  const panel=$('moves');
  panel.replaceChildren();
  panel.hidden=true;
  const group=changes?.agencies[city];
  const data=group?.routes[route]?.stops?.[entity];
  const summary=changeSummary(data);
  if(!summary){
    if(city==='translink')showNetworkMoves(panel,network,route);
    return;
  }
  const clock=localClock(group.timezone),{earlier,steady,later,changed,total}=summary;
  const label=make('p',(city==='translink'?'Archive · ':'')+'Route '+route+' · '+data.name,'overline');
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
  if(city==='translink'){
    // The archived bay examples ended when regional GPS sampling started.
    // Keep them accessible without replacing the active route comparison.
    const past=make('details');
    past.id='past-estimates';
    past.append(make('summary','Earlier estimates at this bay'),...Array.from(panel.childNodes));
    showNetworkMoves(panel,network,route);
    panel.append(past);
  }
  panel.hidden=false;
}

let selectedTrip=null,onTrip=null;
export function useTrip(trip){
  selectedTrip=trip;
  if(onTrip)onTrip(trip);
}

export async function mountBoard({city,initial}){
  const laval=city==='laval',halifax=city==='halifax',vancouver=city==='translink';
  const wanted=laval?'151':vancouver?'99':'1',home=laval?'laval:CP40151':vancouver?'translink:11606':'halifax:6107';
  const route=$('bus-route'),way=$('bus-way'),day=$('bus-day'),after=$('bus-time'),status=$('board-status');
  const toward=$('bus-direction'),serving=$('serving');
  const snapshots=laval?Promise.resolve(null):read('forecast-changes').catch(()=>null);
  const samples=vancouver?read('world/network-samples').catch(()=>null):Promise.resolve(null);
  // Older deployments and cached copies may still have the seven-stop board.
  const data=await read('world/'+city+'/index').catch(async error=>{
    if(!halifax)throw error;
    return (await read('world/stop-schedule'))[city];
  });
  const metro=Boolean(data.routes);
  let groups=metro?[]:services(data);
  const codes=metro?Object.keys(data.routes).sort((a,b)=>a.localeCompare(b,'en',{numeric:true}))
    :[...new Set(groups.map(g=>g.route))];
  if(!codes.length)throw Error('No routes available');
  const clock=localClock(data.timezone),localNow=()=>clock(Date.now()/1000);
  const fixedDay=initial.get('date'),fixedAfter=initial.get('after');
  const routes=new Map();
  let current,automatic=false,changes=null,network,active=null,request=0,clearSearch=()=>{};
  route.replaceChildren(...codes.map(code=>new Option(metro?code+' · '+data.routes[code].replaceAll('/',' / '):code,code)));
  // An older cached page may lack the new summary and heading ID.
  const brief=$('sample-brief');
  const gps=vancouver && brief ? positionPanel(brief,read,data.routes,(stop,line)=>{
    if(line)changeRoute(line,null,true);
    else {leaveTrip();choose(stop,true);}
  }) : null;
  if(metro){
    $('board').querySelector('h2').textContent='Scheduled departures';
    $('route-links').prepend($('agency-link'));
    $('towards-picker').hidden=false;
    $('pickup-label').textContent='Board at';
    $('bus-controls').classList.add('network-controls');
    $('stop-directory').textContent='Saved stop records at Carvolth and in Halifax';
    $('board-credit').textContent=data.source_notice;
    $('board-credit').hidden=false;
  }
  const companion=make('a');
  companion.referrerPolicy='no-referrer';
  companion.hidden=true;
  companion.id='route-companion';
  $('route-links').append(companion);
  const hasDate=d=>data.days.includes(d);
  day.replaceChildren(...data.days.map(d=>new Option(dayLabel(d),d)));
  const when=t=>(t.approximate?'≈ ':'')+localTime(clock(t.at));
  const selection=()=>new URLSearchParams({agency:city,line:current.route,stop:current.entity,to:current.headsign,...(metro?{dir:current.did}:{}),date:day.value,after:after.value});
  function updateLink(save){
    const destination=boardLink(city,current,day.value);
    companion.hidden=!destination;
    if(destination){
      companion.href=destination.href;
      companion.textContent=destination.label;
    } else companion.removeAttribute('href');
    const url='?'+selection();
    $('service-link').href=url+'#bus-guide';
    if(!laval)$('open-alerts').href=url+'#service-history';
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
    if(!g)return;
    if(!after.value)after.value='00:00';
    const today=localNow().day,expired=!hasDate(today);
    const from=automatic&&!expired?Date.now()/1000:at;
    const {daily,shown,gap}=scheduleWindow(g.trips,day.value,after.value,clock,from);
    const [first,second]=shown;
    $('bus-now').hidden=expired;
    $('board-place').textContent='Route '+g.route+' · '+g.name+' → '+g.headsign;
    $('board-note').textContent=(expired?'Saved schedule only. Current dates are unavailable. ':'')+
      (laval?'Laval':vancouver?'Metro Vancouver':'Halifax')+' local time · Scheduled departures only. Delays and cancellations can change these times.';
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
        make('strong',(first.approximate||second.approximate?'about '+duration(Math.max(1,Math.round(gap/60))*60):duration(gap))+' later'),'.');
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
  function moves(){
    if(!current||laval)return;
    showMoves(city,changes,current.route,current.entity,network);
  }
  function nextBus(code){
    if(!vancouver){$('agency-link').hidden=false;return;}
    const direct=/^\d{5}$/.test(code);
    const link=$('agency-link');
    link.href=direct
      ? 'https://www.translink.ca/schedules-and-maps/stop/'+code+'/schedule'
      : 'https://www.translink.ca/next-bus';
    link.textContent=direct?'Next bus at #'+code+' on TransLink':'Check TransLink departures';
    link.hidden=false;
  }
  function choose(g,save=false,preferMatched=false){
    const prev=current;
    current=g;
    route.value=g.route;
    if(metro){
      nextBus(g.code);
      gps?.(g,groups,preferMatched);
      if(laval)showLaval(brief,data,g,network);
      if(halifax)showHalifax(brief,data,g,network);
      const options=[...new Map(groups.map(v=>[v.way,v])).values()];
      toward.replaceChildren(...options.map(v=>new Option(
        v.headsign+(options.some(t=>t!==v&&t.headsign===v.headsign)?' · '+v.bearing.toLowerCase()+'bound':''),v.way)));
      toward.value=String(g.way);
      const stops=groups.filter(v=>v.way===g.way);
      way.replaceChildren(...stops.map(v=>new Option(v.name+(v.name.endsWith('('+v.code+')')?'':' · #'+v.code),String(groups.indexOf(v)))));
      serving.replaceChildren();
      const other=g.lines.filter(line=>line!==g.route);
      serving.hidden=!other.length;
      if(other.length){
        serving.append(make('span','Also at stop #'+g.code));
        for(const code of other){
          const link=make('button',code);
          link.type='button';
          link.setAttribute('aria-label','Route '+code+' at stop '+g.code);
          link.onclick=()=>changeRoute(code,g.entity);
          serving.append(link);
        }
      }
      if(vancouver&&(prev?.route!==g.route||prev.bearing!==g.bearing))showCrowding(g.route,g.bearing);
    }else{
      way.replaceChildren(...groups.filter(r=>r.route===g.route)
        .map(r=>new Option(r.name+' → '+r.headsign,String(groups.indexOf(r)))));
    }
    way.value=String(groups.indexOf(g));
    if(!laval&&active!==g.route){
      active=g.route;
      showRecords(city,g.route);
    }
    $('all-times').open=false;
    $('bus-controls').hidden=$('board').hidden=false;
    way.disabled=toward.disabled=false;
    moves();
    render(save);
  }
  // Never leave another route's numbers on screen while a download is pending.
  async function load(code){
    if(!metro)return true;
    const token=++request;
    if(groups[0]?.route===code)return true;
    companion.hidden=true;
    companion.removeAttribute('href');
    current=null;
    groups=[];
    route.value=code;
    way.disabled=toward.disabled=true;
    way.replaceChildren();toward.replaceChildren();
    if(!laval)showRecords(city,null); // Invalidate a pending report for the previous route.
    gps?.(null);
    if(!vancouver)brief.hidden=true;
    for(const name of ['board','serving','moves','service-link','agency-link'])$(name).hidden=true;
    active=null;
    if(vancouver)showCrowding(null);
    status.hidden=false;
    status.textContent='Loading Route '+code+'…';
    try{
      if(!routes.has(code))routes.set(code,read('world/'+city+'/'+code));
      const raw=await routes.get(code);
      if(token!==request)return false;
      if(raw.route!==code)throw Error('Route mismatch');
      if(!vancouver){
        if(raw.checked!==data.snapshot)throw Error('Sample edition mismatch');
        network=raw.events;
      }
      groups=networkGroups(data,raw);
      if(!groups.length)throw Error('Missing route');
      status.hidden=true;
      return true;
    }catch(error){
      routes.delete(code);
      if(token===request){
        nextBus();
        status.hidden=false;
        const retry=make('button','Try again');
        retry.onclick=()=>changeRoute(code);
        status.replaceChildren('The timetable for Route '+code+' is unavailable. ',retry);
      }
      return false;
    }
  }
  function now(){
    const local=localNow();
    automatic=hasDate(local.day);
    day.value=automatic?local.day:data.days.at(-1);
    after.value=automatic?local.clock:'06:00';
  }
  function leaveTrip(){
    status.hidden=true;
    $('saved-result').hidden=true;
    $('question').textContent=laval?'Laval bus times and alerts':metro?'Bus schedules and on-time history':'How often was my bus on time?';
    clearSearch();
  }
  function chooseMetro(code,entity,to,did){
    if(!vancouver&&did){
      const directed=groups.filter(g=>g.did===did&&(!entity||g.entity===entity));
      if(directed.length)return selectGroup(directed,entity,to,did);
    }
    const stop=entity||(!to&&(vancouver&&code==='555'?'translink:11799':code===wanted?home:null));
    return selectGroup(groups,stop,to,did);
  }
  async function changeRoute(code,entity,preferMatched=false){
    leaveTrip();
    if(metro){
      if(await load(code))choose(chooseMetro(code,entity),true,preferMatched);
    }else choose(direction(groups,code,current.entity),true);
  }
  if(metro){
    clearSearch=finder(data,(code,id)=>changeRoute(code,id));
    $('bus-controls').hidden=false;
    toward.onchange=()=>{
      leaveTrip();
      choose(selectGroup(groups.filter(v=>v.way===Number(toward.value)),current.entity),true);
    };
  }
  route.onchange=()=>changeRoute(route.value);
  way.onchange=()=>{leaveTrip();choose(groups[Number(way.value)],true);};
  now();
  const preferred=metro?publicCode(initial.get('line')||(vancouver&&initial.has('entity')?'555':wanted)):initial.get('line')||wanted;
  const line=codes.includes(preferred)?preferred:codes.includes(wanted)?wanted:codes[0];
  if(hasDate(fixedDay)&&/^([01]\d|2[0-3]):[0-5]\d$/.test(fixedAfter)){
    automatic=false;day.value=fixedDay;after.value=fixedAfter;
  }
  const link=make('a','Agency timetable (ZIP)');
  link.href=data.source;
  $('board-source').replaceChildren(link,' · Checked '+shortDay(clock(Date.parse(data.checked)/1000).day)+
    (metro?'. Regular bus pickups only.':'. Regular pickups at selected stops only. '+data.source_notice));
  snapshots.then(d=>{changes=d;moves();});
  if(vancouver)samples.then(d=>{network=d;moves();});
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
  onTrip=async ({entity,route,scheduled})=>{
    if(metro){
      route=publicCode(route);
      if(!codes.includes(route)){
        status.textContent='This archived route is outside the current timetable. Choose a bus to explore.';
        status.hidden=false;
        return;
      }
      if(!await load(route))return;
    }
    const exact=Number.isFinite(scheduled)?groups.find(g=>g.route===route&&g.entity===entity&&g.trips.some(t=>t.at===scheduled)):null;
    const g=exact||(metro?selectGroup(groups,entity):direction(groups,route,entity));
    if(!g||g.entity!==entity){
      if(metro&&g)choose(g);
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
  if(await load(line)){
    const stop=initial.get('stop');
    let entity=stop;
    if(metro&&stop&&!stop.includes(':')){
      const matches=groups.filter(g=>g.code===stop||g.entity===city+':'+stop);
      const keys=new Set(matches.map(g=>g.entity));
      if(keys.size===1)entity=matches[0].entity;
    }
    const chosen=metro?chooseMetro(line,entity,initial.get('to'),initial.get('dir')):
      direction(groups,line,entity||home,initial.get('to'));
    const notice=[];
    if(fixedDay&&!hasDate(fixedDay))notice.push('That date is outside the saved timetable. Showing '+shortDay(day.value)+'.');
    if(line!==preferred || (entity&&chosen.entity!==entity) || (initial.has('to')&&chosen.headsign!==initial.get('to')))
      notice.push('The linked route, stop or destination isn’t in this timetable. Check the selection below.');
    status.hidden=!notice.length;
    status.textContent=notice.join(' ');
    choose(chosen);
    if(selectedTrip)await onTrip(selectedTrip);
  }
  if(location.hash==='#bus-guide')$('bus-guide').scrollIntoView();
}
