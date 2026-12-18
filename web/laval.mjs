import {showCoverage} from './gps-coverage.mjs';
import {applies} from './alerts.mjs';

const el=(tag,text,cls='')=>Object.assign(document.createElement(tag),{textContent:text,className:cls});
const link=(text,href)=>Object.assign(el('a',text),{href,referrerPolicy:'no-referrer'});

export function matchedSample(index,group,events){
  const stop=group.entity.split(':')[1];
  const sample=events.filter(([did,id])=>did===group.did&&id===stop).sort((a,b)=>a[2]-b[2]);
  // A notice may be scoped to just one direction AND stop. Do not infer trip-only
  // or direction_id restrictions from the letters of an STL route_id.
  const selector={route:group.route+group.did,agency_id:'STL',route_type:'3',target:'|||'+stop+'|'};
  const at=Date.parse(index.sources.alerts.captured)/1000;
  const alerts=index.alerts.filter(a=>applies(a,group.entity,selector,at));
  return {sample,alerts};
}

export function showLaval(panel,index,group,events){
  const {sample,alerts}=matchedSample(index,group,events);
  const timeZone=index.timezone;
  const time=t=>new Date(t*1000).toLocaleTimeString('en-US',{timeZone,hour:'numeric',minute:'2-digit',second:'2-digit',hour12:true}).toLowerCase();
  const day=t=>new Date(t*1000).toLocaleDateString('en-CA',{timeZone,month:'short',day:'numeric',year:'numeric'});
  const saved=Date.parse(index.snapshot)/1000;
  const clock=t=>time(t)+(day(t)!==day(saved)?' on '+day(t):'');
  const title=el('p','Route '+group.route+' · #'+group.code+' → '+group.headsign,'overline');
  const late=Date.now()/1000-saved>4*3600;
  panel.replaceChildren(title,el('h2','What did STL report?'),
    el('p',(late?'Older sample · ':'Saved hourly · ')+day(saved)+' at '+time(saved)+' in Laval. Changing the timetable date leaves this sample unchanged.','fine'));
  panel.hidden=false;
  const evidence=el('details','');
  evidence.append(el('summary','How to check these records'));
  for(const [,stop,planned,event,value,trip,date,seq] of sample){
    const row=el('div','','gps-row');
    const gps=event==='gps';
    const cells=[['Scheduled',planned],[gps?'GPS nearby':event==='departure'?'Est. departure':'Est. arrival',value]];
    for(const [name,stamp] of cells){
      const cell=el('div','');
      cell.append(el('small',name),el('strong',clock(stamp)));
      row.append(cell);
    }
    panel.append(row);
    evidence.append(el('p',(gps?'GPS':event==='departure'?'Departure':'Arrival')+' · '+trip+' · Service day '+date+' · Stop '+stop+' · Sequence '+seq));
  }
  if(!sample.length)panel.append(el('p','No estimate or nearby GPS reading matched this stop and direction in this sample.'));
  if(alerts.length){
    const box=el('div','','stl-notices');
    box.append(el('strong','Saved service alerts'),
      el('p','A notice may cover several stops. Check the location in the message.','fine'));
    for(const a of alerts){
      box.append(el('p',a.description||a.title));
      evidence.append(el('p','Alert '+a.id+' · '+group.route+group.did+' · '+group.entity.split(':')[1]));
    }
    panel.append(box);
  }else panel.append(el('p','No matching alert in this sample.','fine'));
  panel.append(el('p','Estimates can change. A GPS reading within 30 metres shows the bus was nearby. Neither confirms an arrival, departure or cancellation.','fine'));
  const examples=el('div','','stl-examples');
  for(const [key,label] of [['estimate','Estimate'],['gps','GPS reading'],['alert','Alert']]){
    const match=index.examples[key];
    if(!match)continue;
    const [line,dir,id]=match;
    if(group.route===line&&group.did===dir&&group.entity==='laval:'+id)continue;
    const url=new URLSearchParams({agency:'laval',line,dir,stop:'laval:'+id});
    examples.append(link(label+' on '+line,'?'+url+'#sample-brief'));
  }
  if(examples.childElementCount)panel.append(examples);
  evidence.append(el('p','We match the dated trip, route, stop ID and sequence. We keep estimates for the next 30 minutes and GPS readings up to two minutes old. The timetable comparison uses the same event as the estimate. For GPS it uses arrival, or departure at the first stop.'));
  evidence.append(el('p','GTFS edition '+index.version+' · Source times in Laval. The agency files change after each update.'));
  for(const [kind,label] of [['trips','Trip updates'],['vehicles','Vehicle positions'],['alerts','Service alerts']]){
    const source=index.sources[kind];
    const p=el('p','');
    p.append(link(label+' (.pb)',source.url),' · Issued '+clock(Date.parse(source.issued)/1000)+' · Saved '+clock(Date.parse(source.captured)/1000));
    evidence.append(p);
  }
  evidence.append(link('STL open data and terms','https://stlaval.ca/affaires/donnees-ouvertes'));
  panel.append(evidence);
  showCoverage(panel,index.coverage,'Laval',index.timezone);
  if(location.hash==='#sample-brief')requestAnimationFrame(()=>panel.scrollIntoView({block:'start'}));
}
