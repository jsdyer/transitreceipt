import {panels,read} from './world-data.mjs';
import {routeLabel} from './ticket-model.mjs';
import {mountTicket,stopExamples,toolFinder} from './ticket.mjs';
import {availableMonths,departureResult,estimatedGap,reportMeaning} from './rider-model.mjs';
import {byTime,times,baseline,series} from './departure-model.mjs';
import {renderInsights} from './departure-insights.mjs';
import {percent} from './compare-model.mjs';

const $=id=>document.getElementById(id);
const write=(id,str)=>{$(id).textContent=str;};
const create=(tag,text)=>Object.assign(document.createElement(tag),{textContent:text});
const number=n=>n.toLocaleString('en-CA');
const month=m=>new Date(m+'-01T12:00:00Z').toLocaleDateString('en-CA',{month:'long',year:'numeric',timeZone:'UTC'});
const places={
  winnipeg:['Winnipeg','https://data.winnipeg.ca/d/cymk-nyei'],
  edmonton:['Edmonton','https://data.edmonton.ca/d/sfwk-p9kr'],
  laval:['STL','https://stlaval.ca/horaire/bus','Check STL schedules','Laval'],
  translink:['TransLink','https://www.translink.ca/next-bus','Check TransLink departures','Carvolth Exchange · Langley'],
  halifax:['Halifax Transit','https://www.halifax.ca/transportation/halifax-transit/routes-schedules','Check Halifax Transit schedules','Halifax · selected stops']
};
const initial=new URLSearchParams(location.search);
const requested=initial.get('agency')||initial.get('entity')?.split(':')[0];
export const archiveHash=()=>['#archive','#archive-tools','#errors','#day-title','#service-history','#method'].includes(location.hash);
export const stopCity=['halifax','translink'].includes(requested)?requested:archiveHash()?'halifax':null;
const city=requested==='laval'?'laval':stopCity||(initial.get('city')==='edmonton'?'edmonton':'winnipeg');
const [name,source,action,locationName]=places[city];
const isWin=city==='winnipeg';
let board;
const dayExample=initial.has('entity') && initial.has('day') && !initial.has('receipt') && location.hash==='#explorer';
export const exact=dayExample||initial.has('receipt')||initial.has('target');

function splitBar(split){
  const box=$('breakdown');
  box.replaceChildren();
  box.hidden=!split;
  if(!split)return;
  const bar=create('div',''),key=create('ul','');
  bar.className='ribbon';bar.setAttribute('aria-hidden','true');
  for(const [id,label] of [['early','Early'],['inside','On time'],['late','Late']]){
    const band=create('i',''),entry=create('li','');
    band.className=entry.className=id;
    band.style.width=split[id]+'%';
    bar.append(band);
    entry.append(create('span',label),create('strong',percent(split[id])));
    key.append(entry);
  }
  box.append(bar,key);
}
export async function loadDepartures(){
  const data=await read(isWin?'performance':'edmonton-months');
  const months=availableMonths(data,city);
  if(!months.length)throw Error('No departure data');
  const period=$('period'),line=$('line');
  const set=(el,id)=>{if([...el.options].some(o=>o.value===id))el.value=id;};
  period.replaceChildren(...months.map(r=>new Option(month(r.month),r.month)));
  const shared=initial.has('view')?new URLSearchParams():initial;
  set(period,shared.get('month'));
  $('line-field').hidden=!isWin;
  const row=()=>months[period.selectedIndex];
  const ticket=mountTicket({months,city,shared,share});
  function render(){
    const selected=row(),route=line.value,v=departureResult(selected,city,route);
    const current=month(selected.month),label=(isWin?(route?'Route '+route:'All routes'):'Citywide')+' · '+current;
    write('result-label',label);
    ticket.show(selected,route,v?.rate);
    $('window-rule').hidden=$('rule-example').hidden=!isWin||!v;
    splitBar(v?.split);
    $('compare-more').hidden=!selected.win?.total||!Number.isFinite(selected.edmonton);
    $('compare-more').href='?'+new URLSearchParams({view:'compare',month:selected.month,route});
    if(v){
      $('headline').replaceChildren(create('strong',percent(v.rate)),
        ' of '+(isWin?'recorded departures':'departures at designated stops')+' were on time.');
    }else write('headline','No departure records for this selection.');
    let note='',sample='';
    if(v?.split){
      note='Based on '+number(v.split.total)+' departures at bus stops.';
      if(v.days<v.monthDays)note+=' City records cover '+v.days+' of '+v.monthDays+' days.';
      sample=number(v.split.counts[1])+' departures were on time, '+number(v.split.counts[0])+' were early and '+number(v.split.counts[2])+' were late. Each stop counts separately, so one bus trip can appear many times.';
    }else if(v){
      note='Edmonton publishes one citywide percentage. It does not separate early and late departures.';
      sample='Edmonton measures buses at selected stops along each route. Its published notes disagree about whether a bus can leave one minute early. We show the city’s own percentage.';
    }
    const insight=$('rush-note');
    insight.replaceChildren();
    if(v?.split){
      const {rows,peak}=byTime(selected,route,'both','late');
      if(peak>=0&&rows[peak].late>0){
        insight.append(create('b',times[peak]+' · '),percent(rows[peak].late)+' left over 5 minutes late, the highest share of the day.');
      }
    }else if(v){
      const other=baseline(series(months,selected,city),selected.month);
      if(other)insight.append(create('b',month(other.month)+' · '),percent(other.rate)+' were on time.');
    }
    insight.hidden=!insight.textContent;
    write('coverage-note',note);
    write('sample-note',sample);
    write('source-note',(isWin?'Winnipeg Transit uses GPS to record departures at stops. ':'')+'CoolCode checked the monthly records on '+data.checked.slice(0,10)+'.');
    const ref=create('a',isWin?'Winnipeg Transit departure data':'Edmonton bus performance data');
    ref.href=source;
    const licence=create('a','Open Government Licence – '+name);
    licence.href=isWin?'https://data.winnipeg.ca/open-data-licence':'https://data.edmonton.ca/stories/s/Open-Government-Licence-Edmonton/msh8-if28/';
    renderInsights({months,selected,city,route,
      chooseMonth:m=>{period.value=m;period.onchange();},
      chooseRoute:r=>{line.value=r;line.onchange();}});
    $('record-source').replaceChildren(ref,' · Contains information licensed under the ',licence,'.');
  }
  function routes(preferred){
    if(isWin){
      const items=Object.entries(row().winnipeg.routes).sort(([a],[b])=>a.localeCompare(b,'en',{numeric:true}));
      line.replaceChildren(new Option('All routes',''),...items.map(([code,[label]])=>new Option(routeLabel(code,label),code)));
      if(preferred&&!Object.hasOwn(row().winnipeg.routes,preferred)){
        line.add(new Option('Route '+preferred+' · no records',preferred));
      }
      set(line,preferred);
    }
    render();
  }
  function share(){
    const query=new URLSearchParams({city,month:period.value});
    if(line.value)query.set('route',line.value);
    ticket.addParams(query);
    history.replaceState(null,'','?'+query);
  }
  period.onchange=()=>{routes(line.value);share();};
  line.onchange=()=>{render();share();};
  routes(shared.get('route'));
  $('rider-status').hidden=true;
  $('departures').hidden=false;
}

export function savedAnswer(title,body,detail=locationName){
  $('saved-result').hidden=false;
  $('same-trip').hidden=true;
  $('record-history').replaceChildren();
  const top=create('p',detail);top.className='overline';
  $('local-answer').replaceChildren(top,create('h2',title),create('p',body));
  $('estimate-info').open=false;
  $('estimate-info').hidden=true;
  $('estimate-copy').replaceChildren();
}
export function showTrip({r,point,observation,zone,stop,route,history}){
  const date=seconds=>new Date(seconds*1000);
  const calendar=seconds=>date(seconds).toLocaleDateString('en-CA',{day:'numeric',month:'short',year:'numeric',timeZone:zone});
  const saved=Date.parse(r.captured_at)/1000;
  function clock(seconds,precise=false){
    const opts={hour:'numeric',minute:'2-digit',hour12:true,timeZone:zone};
    if(precise)opts.second='2-digit';
    return date(seconds).toLocaleTimeString('en-US',opts).toLowerCase()+(calendar(seconds)!==calendar(saved)?' on '+calendar(seconds):'');
  }
  const status=reportMeaning(observation,r);
  const place=[dayExample?'One saved trip':'',route,stop,calendar(saved)].filter(Boolean).join(' · ');
  const plan=point.schedule;
  const expected=Number.isFinite(plan?.value) ? 'The timetable '+(plan.approximate?'gave an approximate time of ':'said ')+clock(plan.value)+'. ' : '';
  const position=status==='stopped'?name+' reported the bus stopped here at '+clock(observation.value)+'. We don’t know when it arrived or left.':
    status==='near'?'GPS put the bus near this stop at '+clock(observation.value)+'. It may have been waiting or passing nearby.':
    'We only have an estimate from '+name+'. We don’t know when the bus arrived or left.';
  savedAnswer(status==='stopped'?'The bus was at the stop.':'Actual arrival time unknown',expected+position,place);
  board?.then(module=>module.useTrip({entity:r.entity,route:point.public_route || String(point.route),scheduled:plan?.value}),()=>{});
  if(history.length>1){
    const first=history[0].p.value,last=history.at(-1).p.value;
    const same=history.every(h=>h.p.value===first);
    const info=$('record-history');
    const from=clock(Date.parse(history[0].s.captured_at)/1000),to=clock(Date.parse(history.at(-1).s.captured_at)/1000);
    info.append(create('strong',same?'All '+history.length+' updates gave the same estimate.':'The arrival estimate changed.'));
    info.append(create('p',same?'Between '+from+' and '+to+', the agency kept showing '+clock(first)+' for this stop.':
      'First estimate at '+from+' → '+clock(first,true)+'. Last estimate at '+to+' → '+clock(last,true)+'.'));
  }
  const copy=$('estimate-copy');
  copy.append(create('p','At '+clock(saved,true)+', CoolCode saved an update from '+name+'. It estimated the bus would arrive at '+clock(point.value,true)+'. The update didn’t say how '+name+' calculated that estimate.'));
  const gap=estimatedGap(point);
  if(gap)copy.append(create('p','The timetable '+(plan.approximate?'gave an approximate time of ':'said ')+clock(plan.value,true)+'. '+gap));
  copy.append(create('p','All times are local. CoolCode checks periodically and can miss a bus between checks.'));
  $('estimate-info').hidden=false;
}

export function start(){
  toolFinder();
  const currentPlace=document.querySelector('[data-place="'+city+'"]');
  currentPlace.setAttribute('aria-current','page');
  write('bus-destination',currentPlace.textContent.toUpperCase());
  if(!stopCity&&city!=='laval'){
    const load=()=>loadDepartures().catch(()=>{
      write('rider-status','We couldn’t load the monthly departure records. ');
      const retry=create('button','Try again');
      retry.onclick=()=>location.reload();$('rider-status').append(retry);
    });
    // Links to the other tools should not load the hidden dashboard.
    if(panels.includes(initial.get('view')))$('original').addEventListener('show-rider',load,{once:true});
    else load();
    return;
  }
  const laval=city==='laval';
  write('signal-kind','Bus schedules');
  write('question',laval?'Laval bus times and alerts':exact?'Was this bus on time?':'Bus schedules and on-time history');
  $('rider-status').hidden=true;
  $('local-stops').hidden=false;
  $('agency-link').href=source;
  write('agency-link',action);
  $('translink-notice').hidden=city!=='translink';
  $('open-alerts').href='?agency='+city+'#service-history';
  $('archive-tools').hidden=laval;
  if(laval){
    $('laval-intro').hidden=false;
    $('bus-guide').classList.add('stl');
    $('open-alerts').parentElement.hidden=true;
    $('route-links').querySelector('a[href="#sample-brief"]').textContent='Saved estimates, GPS and alerts';
    $('sample-brief').setAttribute('aria-label','STL sample for the selected stop');
  }
  if(city==='halifax'){
    if($('halifax-gaps')) $('halifax-gaps').hidden=false;
    $('route-links').querySelector('a[href="#sample-brief"]').textContent='Estimates and GPS';
    $('sample-brief').setAttribute('aria-label','Halifax sample for the selected stop');
  }
  if(exact&&!laval)savedAnswer('Checking this trip…','');
  stopExamples(city);
  board=import('./board.mjs?v=20261218-1');
  board.then(module=>module.mountBoard({city,initial})).catch(()=>{
    write('board-status','The timetable is unavailable. Check the agency’s site for departures.');
  });
}
