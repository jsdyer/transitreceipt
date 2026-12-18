import {showCoverage} from './gps-coverage.mjs';

const el=(tag,text='',cls='')=>Object.assign(document.createElement(tag),{textContent:text,className:cls});
const link=(text,href)=>Object.assign(el('a',text),{href,referrerPolicy:'no-referrer'});

export function eventsAt(group,events){
  const stop=group.entity.split(':')[1];
  return events.filter(([dir,id])=>dir===group.did&&id===stop).sort((a,b)=>a[4]-b[4]);
}

export function showHalifax(panel,index,group,events){
  const sample=eventsAt(group,events);
  const timeZone=index.timezone;
  const day=t=>new Date(t*1000).toLocaleDateString('en-CA',{timeZone,month:'short',day:'numeric',year:'numeric'});
  const time=t=>new Date(t*1000).toLocaleTimeString('en-US',{timeZone,hour:'numeric',minute:'2-digit',second:'2-digit',hour12:true}).toLowerCase();
  const end=Date.parse(index.snapshot)/1000;
  const clock=t=>time(t)+(day(t)===day(end)?'':' on '+day(t));
  const older=Date.now()/1000-end>4*3600;
  panel.replaceChildren(el('p','Route '+group.route+' · #'+group.code+' · Saved reports','overline'),
    el('h2','What did Halifax Transit report?'),
    el('p',(older?'Older sample · ':'Sample through ')+day(end)+' at '+time(end)+' Halifax time. The date picker changes the timetable only.','sample-limit'));
  panel.hidden=false;
  if(sample.length){
    const view=el('div');
    view.setAttribute('aria-live','polite');
    function display([,stop,planned,event,stamp,trip,date,seq,saved,approx]){
      const row=el('div','','gps-row');
      const estimate=event==='arrival',origin=event==='origin';
      for(const [name,value] of [[origin?'Scheduled departure':'Scheduled arrival',planned],
                                  [estimate?'Estimated arrival':'GPS near stop',stamp]]){
        const cell=el('div');
        cell.append(el('small',name),el('strong',clock(value)));
        row.append(cell);
      }
      const note=estimate?'This was a prediction. A bus can arrive earlier or later.':
        origin?'The bus was near its starting stop. It may have waited there before leaving.':
        'The bus was within 30 metres of the stop. It could still have been moving.';
      const detail=el('details');
      detail.append(el('summary','Check this report'),el('p','Saved at '+clock(saved)+' · Trip '+trip+' · Service day '+date+' · Stop '+stop+' · Sequence '+seq+'.'),
        el('p','GTFS edition '+index.version+'. We match this stop and direction across destinations. We retain the first forecast or nearby reading for each scheduled visit during the sample.'),
        link(estimate?'Current trip updates (.pb)':'Current vehicle positions (.pb)',index.sources[estimate?'trips':'vehicles']));
      view.replaceChildren(row,el('p',(approx?'The timetable time is approximate. ':'')+note,'sample-limit'),detail);
    }
    if(sample.length>1){
      const label=el('label','Choose a report');
      const choice=el('select');
      sample.forEach((event,i)=>choice.add(new Option((event[3]==='arrival'?'Estimate':'GPS')+' · '+clock(event[4])+' · Trip '+event[5],String(i))));
      choice.onchange=()=>display(sample[choice.selectedIndex]);
      label.append(choice);
      panel.append(label);
    }
    display(sample[0]);
    panel.append(view);
  }else{
    panel.append(el('p','No estimate or nearby GPS reading for this stop and direction in this sample. The bus may have passed between checks.'));
  }
  const examples=el('div','','stl-examples');
  for(const [key,label] of [['estimate','Estimate'],['gps','Nearby GPS']]){
    const target=index.examples[key];
    if(!target)continue;
    const [line,dir,id]=target;
    if(group.route===line&&group.did===dir&&group.entity==='halifax:'+id)continue;
    const query=new URLSearchParams({agency:'halifax',line,dir,stop:'halifax:'+id,report:key});
    examples.append(link(label+' on '+line+' at #'+index.stops[id][0],'?'+query+'#sample-brief'));
  }
  if(examples.childElementCount)panel.append(examples);
  showCoverage(panel,index.coverage,'Halifax',timeZone);
  if(location.hash==='#sample-brief'){
    const wanted=new URLSearchParams(location.search).get('report');
    if(wanted&&panel.querySelector('select')){
      const n=sample.findIndex(r=>wanted==='gps'?r[3]!=='arrival':r[3]==='arrival');
      if(n>=0){
        const select=panel.querySelector('select');
        select.selectedIndex=n;
        select.onchange();
      }
    }
    requestAnimationFrame(()=>panel.scrollIntoView({block:'start'}));
  }
}
