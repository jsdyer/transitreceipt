import {mountFinland} from './finland.mjs';
import {fold,routes,byName,series,feedLabels,feeds,country,regionalCounts,nearest,files,sum,busCounts} from './world-model.mjs';
const $=id=>document.getElementById(id), val=id=>$(id).value;
const el=(tag,text,cls)=>{
  const n=document.createElement(tag);
  if(text!=null)n.textContent=text;
  if(cls)n.className=cls;
  return n;
};
const a=(label,url)=>{const n=el('a',label);n.href=url;n.rel='noreferrer';return n;};
const btn=(label,fn,cls)=>{const n=el('button',label,cls);n.type='button';n.onclick=fn;return n;};
const fmt=n=>n==null?'—':n.toLocaleString('en-CA');
const pick=rows=>rows[Math.floor(Math.random()*rows.length)];
const opts=(id,values)=>$(id).replaceChildren(...values.map(([k,l])=>new Option(l,k)));
const date=(s,zone='UTC')=>new Date(s).toLocaleString('en-CA',{timeZone:zone,month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'});
const time=(s,zone)=>new Date(s).toLocaleTimeString('en-CA',{timeZone:zone,hour:'numeric',minute:'2-digit'});
const saved=new Map();
async function read(name){
  if(!saved.has(name))saved.set(name,fetch('./data/world/'+name+'.json').then(async r=>{
    if(!r.ok)throw Error('Unavailable');return r.json();
  }).catch(e=>{saved.delete(name);throw e;}));
  return saved.get(name);
}
const transitland=()=>a('Transitland','https://www.transit.land/terms');
function meter(box,name,n,max,color=''){
  const line=el('div',null,'meter'),rail=el('div',null,'rail'),bar=el('span',null,color);
  bar.style.width=(n&&max?100*n/max:0)+'%';
  rail.append(bar);line.append(el('b',fmt(n)),name,rail);box.append(line);
}
function more(box,values,label){
  if(!values.length)return;
  const details=el('details');details.append(el('summary',label+' ('+fmt(values.length)+')'),el('p',values.join(' · ')));
  box.append(details);
}
function url(data){return '?'+new URLSearchParams(Object.entries(data).filter(([,v])=>v!=null&&v!==''));}
function share(box,data){box.append(el('p'));box.lastChild.append(a('Link to this selection',url(data)));}
function list(id,hits,selected,describe,draw){
  const items=$(id+'-list'),panel=$(id+'-card');
  items.replaceChildren();panel.replaceChildren();panel.hidden=!hits.length;
  if(!hits.length)return;
  let current=null,shown=0;
  function select(n,r,jump){
    current?.setAttribute('aria-pressed','false');current=n;
    current.setAttribute('aria-pressed','true');
    panel.replaceChildren();draw(panel,r);
    if(jump&&matchMedia('(max-width:760px)').matches){
      panel.focus({preventScroll:true});panel.scrollIntoView({block:'nearest'});
    }
  }
  const chosen=hits.includes(selected)?selected:hits[0];
  function add(){
    const end=Math.min(hits.length,shown+45);
    for(const r of hits.slice(shown,end)){
      const [title,detail]=describe(r);
      const n=btn(title,()=>select(n,r,true));n.append(el('small',detail));
      n.setAttribute('aria-pressed','false');items.append(n);
      if(r===chosen)select(n,r,false);
    }
    shown=end;
    if(shown<hits.length){
      const next=btn('Show more · '+fmt(hits.length-shown)+' left',()=>{next.remove();add();items.children[end]?.focus();},'repeat');
      items.append(next);
    }
  }
  if(hits.indexOf(chosen)>=45)hits=[chosen,...hits.filter(x=>x!==chosen)];
  add();items.scrollTop=current.offsetTop-items.firstElementChild.offsetTop;
}
const cities={stm:'Montréal',sto:'Gatineau',nyc:'New York',london:'London'};
let visit=0,city,reading;
function cityLinks(){
  $('cities').replaceChildren(...Object.entries(cities).map(([id,label])=>{
    const n=btn(label,()=>{if(id!==city||!reading){history.replaceState(null,'',url({view:'routes',city:id}));loadCity(id);}});
    n.setAttribute('aria-pressed',String(city===id));return n;
  }));
}
function weekly(box,row){
  if(!row.week)return;
  box.append(el('h4','Scheduled trips by service day'));
  const max=Math.max(...row.week);
  for(const [i,n] of row.week.entries()){
    const day=new Date(Date.parse(reading.serviceDate+'T12:00:00Z')+i*86400000);
    meter(box,day.toLocaleDateString('en-CA',{weekday:'short',month:'short',day:'numeric',timeZone:'UTC'}),n,max,i>0?'':'contrast');
  }
  box.append(el('small',fmt(row.stops)+' distinct stops in the timetable. Trips may continue after midnight. A dash means no timetable coverage.'));
  if(!row.arrivals?.length){
    box.append(el('p','No stop predictions in this saved hour.'));return;
  }
  const title=el('h4','First predicted arrival at each stop');
  const input=el('input');input.type='search';input.placeholder='Find a stop by name or number';
  input.setAttribute('aria-label',input.placeholder);
  const arrivals=el('ul');
  const draw=()=>{
    const hits=row.arrivals.filter(r=>fold(r.name+' '+r.stop).includes(fold(input.value)));
    arrivals.replaceChildren(...hits.map(r=>{
      const difference=r.delay==null?'':r.delay===0?' · on schedule':' · '+Math.abs(r.delay)+' sec '+(r.delay<0?'early':'late');
      return el('li',time(r.time,'America/Toronto')+' · '+r.name+' #'+r.stop+difference);
    }));
    if(!hits.length)arrivals.append(el('li','No matching stops.'));
  };
  input.oninput=draw;draw();
  box.append(title,el('p','For the hour after '+date(reading.tripTime,'America/Toronto')+'. Delay shown only when supplied. These were predictions.'),input,arrivals);
}
function timeline(box,row){
  const points=series(reading,row.route), london=city==='london', zone=london?'Europe/London':'America/New_York';
  if(points.length<2){box.append(el('p','First saved check. A history appears after the next successful check.','note'));return;}
  box.append(el('h4',london?'Status at each check':'Vehicles reporting at each check'));
  const slider=el('input'),caption=el('p'),chart=el('div',null,'history');
  slider.type='range';slider.min=0;slider.max=points.length-1;slider.value=slider.max;slider.setAttribute('aria-label','Saved route check');
  const max=Math.max(1,...points.map(r=>r.value));
  const bars=points.map((p,i)=>{
    const bar=el('span');bar.style.height=p.value==null?'0':london?'100%':(100*p.value/max)+'%';
    bar.onclick=()=>{slider.value=i;show();};chart.append(bar);return bar;
  });
  function show(){
    const i=Number(slider.value),p=points[i];
    bars.forEach((b,j)=>{b.style.background=london&&points[j].value?'#ad4523':'#136e78';b.style.outline=j===i?'2px solid #162e41':'';});
    caption.textContent=date(p.time,zone)+' · '+(p.label??(p.value==null?'No report':fmt(p.value)+' vehicles'));
    slider.setAttribute('aria-valuetext',caption.textContent);
  }
  slider.oninput=show;show();
  box.append(chart,slider,caption,el('small','One bar per saved check, oldest first. Blank means no reading. '+(london?'Orange means a status other than Good Service. ':'')+'Gaps between checks can hide changes.'));
}
function routeCard(box,r){
  box.append(el('h3',cities[city]+' · '+routeTitle(r)));
  if(city==='london'){
    box.append(el('p',r.state,'numbers'));
    for(const note of r.reasons)box.append(el('p',note));
  }else{
    box.append(el('p',r.n==null?'No vehicle report':fmt(r.n)+' vehicle'+(r.n===1?'':'s')+' reporting','numbers'));
    if(city==='stm' && r.n){
      const counts=busCounts(r);
      if(counts.length){
        box.append(el('h4','How busy were the buses?'));
        for(const [label,count] of counts)meter(box,label,count,r.n);
        box.append(el('small','Each bar counts buses at the saved time. STM estimates how much space was available. Conditions can change between stops.'));
      }else box.append(el('small','No occupancy reports for these buses.'));
    }
    if(r.directions){
      for(const [i,n] of r.directions.entries())if(i<2||n)meter(box,i===2?'Direction unspecified':'Direction '+i,n,r.n);
      box.append(el('small','Direction codes refer to opposite patterns on this route. The same code can mean different things on other routes.'));
    }
  }
  share(box,{view:'routes',city,route:r.route});
  weekly(box,r);timeline(box,r);
}
function routeTitle(r){return city==='london'?r.name+' · '+r.mode:r.route+(r.name&&r.name!==r.route?' · '+r.name:'');}
function showRoutes(requested){
  const hits=routes(reading,val('route-search'),val('route-kind'),val('route-order'));
  const london=city==='london',qc=city==='stm'||city==='sto';
  const reported=hits.filter(r=>r.n!=null);
  const vehicles=sum(reported.map(r=>r.n));
  $('route-found').textContent=fmt(hits.length)+(hits.length===1?' route · ':' routes · ')+(london?fmt(hits.filter(r=>r.n).length)+' with notices':
    (reported.length?fmt(vehicles)+(vehicles===1?' reporting vehicle':' reporting vehicles'):'No vehicle reports'));
  if(!hits.length)$('route-found').textContent=val('route-kind')==='standing'&&!val('route-search').trim()
    ?'No buses reported standing room only or full at this check. Some buses may have no report.'
    :'No matching routes. Clear the search or change the filter.';
  $('route-lucky').disabled=!hits.length;
  list('route',hits,hits.find(r=>r.route===requested),r=>[routeTitle(r),london?r.state:
    (r.n==null?'No report':r.n+' reporting')+(qc?' · '+fmt(r.scheduled)+' scheduled trips':'')],routeCard);
  $('route-lucky').onclick=()=>showRoutes(pick(hits).route);
}
async function loadCity(id,route){
  const token=++visit;
  city=id;reading=null;cityLinks();
  $('route-board').hidden=true;
  $('route-date').textContent='Reading saved routes…';
  $('route-intro').textContent='';
  const source=$('route-source');source.replaceChildren();
  try{
    const d=await read(city);
    if(token!==visit)return;
    reading=d;
    const london=city==='london', qc=city==='stm'||city==='sto', zone=london?'Europe/London':'America/New_York';
    $('route-intro').textContent=london?'Search by line or street in a service notice. Compare reported disruptions across London modes.':
      'Compare vehicle reports by route at the saved time. A count tells you how many buses reported their position. It does not measure punctuality.'+
      (qc?' Choose a route for seven days of scheduled trips and any recorded stop predictions.':' Only routes with reported vehicles appear.');
    $('route-date').textContent='Saved '+date(d.checked,zone)+' · Hourly samples for seven days. Check the operator before travelling.'+
       (d.sourceTime?' Feed issued '+date(d.sourceTime,zone)+'.':'')+
       (qc&&!d.available?' No recent vehicle feed. Timetables may still be available.':'');
    if(Date.now()-Date.parse(d.checked)>4*3600000)$('route-date').prepend('Older reading. ');
    if(london)source.append(a('Powered by TfL Open Data','https://tfl.gov.uk/'),'. Contains OS data © Crown copyright and database rights '+d.checked.slice(0,4)+'.');
    else if(qc){
      source.append(d.credit+' ');
      if(city==='stm')source.append(a('STM','https://www.stm.info/a-propos/documents-donnees/donnees-ouvertes'),' · ',a('CC BY 4.0','https://creativecommons.org/licenses/by/4.0/'));
      else source.append(a('STO terms','https://sto.ca/en/business/developer-space-open-data/terms-of-use-stos-open-data-and-api-key/'));
      if(d.viaTransitland)source.append(' · ',transitland());
      if(d.scheduleChecked)source.append(' · Timetable checked '+d.scheduleChecked+'.');
    } else source.append('Derived from ',a('MTA Bus Time','https://bustime.mta.info/'),'. CoolCode is independent of the MTA. These are historical counts and may differ from current service.');
    $('route-search').value='';
    $('route-search').placeholder=london?'Try Victoria or a street':qc?'Route number or stop':'Try B63 or M15';
    const occupancy=city==='stm'&&d.rows.some(r=>r.occupancy)
      ?[['occupancy','With occupancy reports'],['standing','Standing room or full']]:[];
    opts('route-kind',[['','All routes'],...(london?[['work','With notices'],...[...new Set(d.rows.map(r=>r.mode))].sort().map(m=>['mode:'+m,m])]:
      qc?[['seen','With vehicles'],...occupancy,['updates','With stop predictions'],['planned','Scheduled on saved date']]:[])]);
    opts('route-order',[[ 'n',london?'Most notices':'Most vehicles'],...(qc?[['scheduled','Most scheduled trips'],['predictions','Most predicted stops']]:[]),['name','Route number or name']]);
    if(qc&&!d.rows.some(r=>r.n))$('route-order').value='scheduled';
    $('route-board').hidden=false;
    showRoutes(route);
  }catch{if(token===visit){reading=null;$('route-date').textContent='The saved route file could not be opened. Try another city or retry this one.';}}
}
for(const id of ['route-search','route-kind','route-order'])$(id).oninput=()=>showRoutes();
$('route-reset').onclick=()=>{$('route-kind').value=$('route-search').value='';showRoutes();};

function showFeeds(d,operators,requested){
  const feedRows=d.rows, canvas=$('globe'),ctx=canvas.getContext('2d');
  const codes=[...new Set(feedRows.map(r=>r.country).filter(Boolean))].sort((a,b)=>byName(country(a),country(b)));
  for(const r of feedRows)r.key=fold([r.provider,r.id,country(r.country),r.region,r.city,r.name,r.kinds].join(' '));
  feedRows.sort((x,y)=>byName(x.provider,y.provider));
  $('net-date').textContent=fmt(feedRows.length)+' feed records · '+fmt(codes.length)+' countries and territories · Checked weekly · '+date(d.checked);
  $('net-board').hidden=false;
  opts('net-country',[['','All countries'],...codes.map(c=>[c,country(c)])]);
  const xy=r=>[(r.coords[1]+180)*4,(90-r.coords[0])*4];
  let hits=[],mapped=[];
  function mark(selected){
    ctx.clearRect(0,0,1440,720);
    ctx.fillStyle='#00556699';
    for(const r of mapped){ctx.beginPath();ctx.arc(...xy(r),5,0,Math.PI*2);ctx.fill();}
    if(selected?.coords){
      ctx.beginPath();ctx.arc(...xy(selected),15,0,Math.PI*2);ctx.fillStyle='#b5421d';ctx.fill();
      ctx.strokeStyle='white';ctx.lineWidth=5;ctx.stroke();
    }
  }
  const place=r=>[r.city,r.region,country(r.country)].filter(Boolean).join(', ');
  function detail(box,r){
    mark(r);
    box.append(el('h3',r.provider),el('p',place(r)),el('strong',feedLabels[r.type]+' · '+r.status));
    if(r.provider==='Société de transport de Laval')
      box.append(a('Find an STL bus or stop','?agency=laval'));
    if(r.name)box.append(el('p',r.name));
    if(r.kinds)box.append(el('p',r.kinds.replaceAll('|',' · ')));
    if(r.official||r.seasonal)box.append(el('p',[r.official?'Marked official':'',r.seasonal?'Seasonal':''].filter(Boolean).join(' · ')));
    if(r.features)box.append(el('p','Published fields include '+r.features.split('|').join(', ')+'.'));
    box.append(a('Open the source listing · '+r.id,'https://mobilitydatabase.org/feeds/'+r.type+'/'+encodeURIComponent(r.id)));
    share(box,{view:'networks',feed:r.id});
    const other=feedRows.filter(t=>t.provider===r.provider&&t.id!==r.id&&t.status==='active');
    if(other.length){
      const filter=btn('See active feeds for this provider ('+fmt(other.length+(r.status==='active'?1:0))+')',()=>{
        reset();$('net-search').value=r.provider;render(r.id);
      },'repeat');box.append(filter);
    }
    if(r.country){
      const stats=regionalCounts(operators.rows,r.country);
      if(stats){
        box.append(el('h4',country(r.country)+' · '+fmt(stats.operators)+' listed operators'));
        const line=el('small','Across this country or territory. Operators can offer several modes. ');line.append(transitland(),' · '+operators.checked.slice(0,10));box.append(line);
        for(const [key,label] of [['bus','Bus'],['rail','Train, metro or tram'],['ferry','Ferry']])meter(box,label,stats[key],stats.operators);
      }
    }
  }
  function render(wanted){
    hits=feeds(feedRows,val('net-search'),val('net-country'),val('net-kind'),$('net-inactive').checked);
    mapped=hits.filter(r=>r.coords);
    const chosen=hits.find(r=>r.id===wanted)||mapped[0]||hits[0];
    $('net-found').textContent=fmt(hits.length)+' feeds · '+fmt(mapped.length)+' mapped';
    $('net-mix').replaceChildren();$('net-totals').replaceChildren();
    for(const [k,l] of Object.entries(feedLabels))meter($('net-mix'),l,hits.filter(r=>r.type===k).length,hits.length);
    $('net-totals').textContent=fmt(new Set(hits.map(r=>r.provider)).size)+' distinct provider names. '+(hits.length?'Try a dot or choose from the list.':'Clear a filter to see more.');
    $('net-lucky').disabled=!hits.length;
    mark(chosen);
    list('net',hits,chosen,r=>[r.provider,place(r)+' · '+feedLabels[r.type]],detail);
  }
  function reset(){
    $('net-country').value=$('net-kind').value=$('net-search').value='';$('net-inactive').checked=false;
  }
  canvas.onclick=e=>{
    const rect=canvas.getBoundingClientRect();
    const found=nearest(mapped,90-(e.clientY-rect.top)*180/rect.height,(e.clientX-rect.left)*360/rect.width-180);
    if(found){
      $('net-country').value=found.country;
      render(found.id);
    }
  };
  $('net-reset').onclick=()=>{reset();render();};
  $('net-lucky').onclick=()=>render(pick(hits).id);
  for(const id of ['country','kind','search','inactive'])$('net-'+id).oninput=()=>render();
  if(requested&&feedRows.some(r=>r.id===requested&&r.status!=='active'))$('net-inactive').checked=true;
  render(requested);
}
function showUK(d,requested){
  const rows=d.rows.sort((a,b)=>b.updated.localeCompare(a.updated));
  const towns=[...new Set(rows.flatMap(r=>r.towns))].sort(byName);
  const knownPlaces=new Set(rows.flatMap(r=>[...r.towns,...r.areas]).map(fold));
  for(const r of rows)r.places=[...r.areas,...r.towns].map(fold);
  $('uk-date').textContent=fmt(rows.length)+' files · '+fmt(towns.length)+' distinct place names · Checked weekly · '+date(d.checked);
  $('uk-board').hidden=false;
  function render(chosen){
    const hits=files(rows,val('uk-a'),val('uk-b'),val('uk-line'),knownPlaces);
    $('uk-found').textContent=fmt(hits.length)+' files · '+fmt(new Set(hits.map(r=>r.operator)).size)+' operators';
    list('uk',hits,hits.find(r=>r.id===Number(chosen)),r=>[r.operator,r.lines.length+' line labels · '+r.towns.length+' places · '+r.updated],(box,r)=>{
      box.append(el('h3',r.operator),el('p','File '+r.id+' · Updated '+r.updated),el('p',r.name,'note'));
      if(r.starts||r.ends)box.append(el('p','Listed period from '+(r.starts||'unknown')+' to '+(r.ends||'no end given')+'. Individual lines can differ.'));
      box.append(a('Open timetable file details','https://data.bus-data.dft.gov.uk/timetable/dataset/'+r.id+'/'));
      share(box,{view:'england',file:r.id});
      const codes=el('div');
      for(const line of r.lines)codes.append(btn(line,()=>{$('uk-line').value=line;render(r.id);},'town'));
      box.append(el('h4','Filter by line label'),codes);
      more(box,r.areas,'Local areas');
      if(r.towns.length){
        box.append(el('h4','Try a second place in this file'));
        const places=el('div');
        for(const town of r.towns)places.append(btn(town,()=>{$('uk-b').value=town;render(r.id);},'town'));
        box.append(places);
      }
    });
  }
  function choose(a='',b='',id){
    $('uk-a').value=a;$('uk-b').value=b;$('uk-line').value='';render(id);
  }
  for(const id of ['uk-a','uk-b','uk-line'])$(id).oninput=()=>{
    const value=fold(val(id));
    $('towns').replaceChildren(...(value?towns.filter(t=>fold(t).startsWith(value)).slice(0,25):[]).map(n=>new Option(n,n)));
    render();
  };
  $('uk-reset').onclick=()=>choose();
  $('uk-demo').onclick=()=>choose('Cambridge','Ely');
  $('uk-lucky').onclick=()=>{
    const r=pick(rows.filter(x=>x.towns.length>1));
    if(r){const t=pick(r.towns);choose(t,pick(r.towns.filter(x=>x!==t)),r.id);}
  };
  render(requested);
}
const tabs=[...document.querySelectorAll('#world-tabs a[data-view]')];
const panels=['compare','connection','routes','networks','england','finland'];
const loaded=new Set();
let originalURL=location.pathname;
let current;
async function open(id,p=new URLSearchParams()){
  current=panels.includes(id)?id:'receipts';
  $('original').hidden=current!=='receipts';
  $('world').hidden=current==='receipts';
  document.querySelector('.skip').href=current==='receipts'?'#explorer':'#world';
  document.querySelector('footer a[href^="#"]').hidden=current!=='receipts';
  for(const n of tabs){
    if(n.dataset.view===current)n.setAttribute('aria-current','page');else n.removeAttribute('aria-current');
  }
  for(const panel of panels)$(panel).hidden=panel!==current;
  if(current==='receipts'||current==='connection'||loaded.has(current))return;
  if(current==='compare'){
    const status=$('cp-status');
    try{
      const [module,data]=await Promise.all([import('./compare.mjs'),read('performance')]);
      if(current==='compare')module.showComparison({$,el,btn,opts,val,url,fmt},data,new URLSearchParams(location.search));
    }catch{
      status.replaceChildren('The saved bus comparison could not be opened. ',btn('Retry',()=>open('compare',p)));
    }
    return;
  }
  loaded.add(current);
  if(current==='finland'){
    mountFinland({$,el,a,btn,list,opts,val},p);
    return;
  }
  if(current==='routes'){
    await loadCity(Object.hasOwn(cities,p.get('city'))?p.get('city'):'stm',p.get('route'));
    return;
  }
  const status=$(id==='networks'?'net-date':'uk-date');
  status.textContent='Reading the saved directory…';
  try{
    if(id==='networks')showFeeds(await read('directory'),await read('operators').catch(()=>({rows:{}})),p.get('feed'));
    else showUK(await read('england'),p.get('file'));
  }catch{
    loaded.delete(id);
    status.replaceChildren('The saved directory could not be opened. ',btn('Retry',()=>open(id,p)));
  }
}
for(const t of tabs)t.onclick=e=>{
  if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
  e.preventDefault();
  $('more-tools').open=false;
  const id=t.dataset.view;
  if(current==='receipts')originalURL=location.pathname+location.search+location.hash;
  const target=id==='receipts'?originalURL:url({view:id,city:id==='routes'?city:null});
  const link=id==='compare'&&!$('cp-board').hidden?$('cp-share').href:id==='finland'&&!$('fi-board').hidden?$('fi-share').href:target;
  history.pushState(null,'',link);open(id);
  window.scrollTo({top:0,behavior:'instant'});
  $('more-tools').querySelector('summary').focus({preventScroll:true});
};
function restore(){
  const p=new URLSearchParams(location.search);
  if(p.get('view')==='routes'&&p.has('city')&&p.get('city')!==city)loaded.delete('routes');
  open(p.get('view'),p);
}
window.addEventListener('popstate',restore);restore();

document.addEventListener('click',e=>{
  if (!$('more-tools').contains(e.target)) $('more-tools').open=false;
});
$('more-tools').addEventListener('keydown',e=>{
  if (e.key==='Escape') {
    $('more-tools').open=false;
    $('more-tools').querySelector('summary').focus();
  }
});
