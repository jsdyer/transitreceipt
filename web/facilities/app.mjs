import {stations,types,states,validate,stale,selectRows} from './model.mjs';

const $ = id=>document.getElementById(id);
const station=$('station');
const endpoint='https://coolcode-mobility-api.jeffdyer.workers.dev/facilities';
const local=new Intl.DateTimeFormat('en-GB',{
  timeZone:'Europe/Berlin', dateStyle:'long',timeStyle:'medium'
});
const day=new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Berlin',dateStyle:'short'});
let report=null, request=null, failure='';

function add(parent,tag,value,cls) {
  const element=document.createElement(tag);
  element.textContent=value;
  if(cls)element.className=cls;
  parent.append(element);
  return element;
}

function notice(){
  const old=report && stale(report,Date.now());
  const same=report && Date.now()-Date.parse(report.fetchedAt)<180000;
  const summary=$('status');
  const pending=request?'Checking '+stations.get(station.value)+'…':'';
  const saved=report && (failure || old || request) ? ' Earlier report shown. Check again for an update.' : '';
  const info=report && same?'Checks within three minutes may show the same report.':'';
  summary.textContent=(pending || failure || (old?'Over five minutes old.':info))+saved;
  summary.classList.toggle('alert',Boolean(failure||old));
  $('check').disabled=Boolean(request);
  $('check').textContent=request?'Checking…':report?'Check again':'Check status';
}

function draw(){
  if(!report)return;
  const rows=selectRows(report.results,$('kind').value,$('state').value,$('search').value);
  const list=$('facilities');
  list.replaceChildren();
  const today=day.format(new Date());
  for(const row of rows){
    const li=add(list,'li','');
    add(li,'strong',types[row.type]+' · '+row.id);
    add(li,'b',states[row.state],row.state);
    const place=add(li,'p',row.description||'Location unavailable');
    if(row.description)place.lang='de';
    if(row.reason && row.state!=='ACTIVE')add(li,'small','DB note · '+row.reason.replaceAll('_',' '));
    if(row.plannedReturn){
      const note=row.plannedReturn<today?'Previous return estimate':'Planned return';
      add(li,'small',note+' · '+row.plannedReturn);
    }
  }
  $('shown').textContent=rows.length ? rows.length+' of '+report.results.length+' shown'
    : 'No matches. Try fewer filters.';
}

function reset(){
  for(const id of ['search','kind','state'])$(id).value='';
  draw();
}

function choose(){
  request?.abort();
  request=null;report=null;failure='';
  $('report').hidden=true;
  $('facilities').replaceChildren();
  $('plan').href='https://www.bahnhof.de/downloads/station-plans/'+station.value+'.pdf';
  $('plan').textContent=stations.get(station.value)+' plan (PDF)';
  reset();
  notice();
}

async function lookup(event){
  event.preventDefault();
  if(request || !stations.has(station.value))return;
  const id=station.value;
  const current=request=new AbortController();
  const timer=setTimeout(()=>current.abort(),18000);
  failure='';
  notice();
  try{
    const response=await fetch(endpoint+'?station='+id,{
      signal:current.signal,credentials:'omit',referrerPolicy:'no-referrer',cache:'no-store',redirect:'error'
    });
    const data=await response.json();
    if(request!==current)return;
    if(!response.ok){
      const code=data?.error?.code;
      failure=['quota','limited'].includes(code)?'The request limit has been reached. Try later.':
        ['rejected','missing'].includes(code)?'CoolCode’s DB connection needs attention.':
          'DB status is unavailable. Try again later.';
      return;
    }
    report=validate(data,id,Date.now());
    $('reported').textContent=report.name;
    $('clock').textContent='Retrieved '+local.format(new Date(report.fetchedAt))+' · Berlin time';
    const total=$('stats');
    total.replaceChildren();
    for (const state of ['ACTIVE','INACTIVE','UNKNOWN']){
      const item=add(total,'p','',state);
      add(item,'strong',report.results.filter(row=>row.state===state).length);
      item.append(states[state]);
    }
    $('report').hidden=false;
    draw();
  }catch{
    if(request===current)failure='Could not verify the station report. Try again or check DB.';
  }finally{
    clearTimeout(timer);
    if(request===current){request=null;notice();}
  }
}

for(const [id,name] of stations)station.add(new Option(name,id));
const preferred=new URLSearchParams(location.search).get('station');
if(stations.has(preferred))station.value=preferred;
station.disabled=false;
choose();
station.onchange=()=>{
  choose();
  history.replaceState(null,'','?station='+station.value);
};
$('lookup').onsubmit=lookup;
$('reset').onclick=reset;
$('kind').onchange=$('state').onchange=$('search').oninput=draw;
document.addEventListener('visibilitychange',()=>{if(!document.hidden)notice();});
setInterval(notice,15000);
