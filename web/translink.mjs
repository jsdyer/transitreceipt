import {localClock} from './board-model.mjs';

// Public route numbers, stop codes and internal GTFS IDs have different meanings.
export const publicCode=value=>String(value??'').trim().toUpperCase().replace(/^0+(?=\d)/,'');
const clean=value=>value.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,' ').trim();
const matches=(name,words)=>words.every(w=>name.includes(w));
export function searchNetwork(index,input){
  const query=clean(input).replace(/^(?:stop|route|bus) /,'');
  if(!query)return [];
  const words=query.split(' '), results=[];
  for(const [code,title] of Object.entries(index.routes)){
    const key=code.toLowerCase();
    const rank=code===publicCode(query)?0:key.startsWith(query)?2:matches(clean(code+' '+title),words)?4:null;
    if(rank!==null)results.push({rank,code,title});
  }
  for(const [id,[number,name,lines]] of Object.entries(index.stops)){
    let rank;
    if(number===query)rank=1;
    else if(number.startsWith(query))rank=3;
    else if(!/^\d+$/.test(query)&&matches(clean(name),words))rank=5;
    else continue;
    results.push({rank,id,number,name,lines});
  }
  return results.sort((a,b)=>a.rank-b.rank||
    (a.name||a.code).localeCompare(b.name||b.code,'en',{numeric:true}));
}

// Expand the selected stop only. The dated day boundaries come from the agency
// calendar, including previous service days with departures after 24:00.
export function networkGroups(index,raw){
  if(raw.sha256!==index.sha256)throw Error('The route edition changed.');
  const [lo,hi]=index.bounds;
  const clock=index.agency?localClock(index.timezone):null;
  const result=[];
  raw.ways.forEach(([did,bearing,headsign,stops],way)=>{
    for(const [stop,services] of stops){
      const [code,name,lines]=index.stops[stop];
      let count=0,timed=0,trips;
      for(const [sid,times] of Object.entries(services)){
        const days=index.bases[sid].length;
        count+=days*times.length;
        timed+=days*times.filter(t=>!(t%2)).length;
      }
      result.push({entity:(index.agency||'translink')+':'+stop,code,name,lines,headsign,way,bearing,did,route:raw.route,count,timed,
        get trips(){
          if(!trips){
            trips=[];
            for(const [sid,values] of Object.entries(services)){
              for(const base of index.bases[sid])for(const value of values){
                const at=base+Math.floor(value/2);
                if(at<lo||at>=hi)continue;
                trips.push({at,day:clock?clock(at).day:index.days[Math.floor((at-lo)/86400)],approximate:!!(value%2)});
              }
            }
            trips.sort((a,b)=>a.at-b.at||Number(a.approximate)-Number(b.approximate));
            trips=trips.filter((t,i,list)=>!i||t.at!==list[i-1].at);
          }
          return trips;
        }
      });
    }
  });
  return result;
}

export function selectGroup(groups,entity,headsign,did){
  // A specific boarding stop wins over an unrelated branch with more service.
  const atStop=groups.filter(g=>g.entity===entity);
  const candidates=atStop.length?atStop:groups;
  const toward=candidates.filter(g=>g.headsign===headsign && (!did||did===g.did));
  if(atStop.length)return [...(toward.length?toward:atStop)].sort((a,b)=>b.count-a.count)[0];
  const main=toward.length?toward:candidates.filter(g=>g.way===candidates[0].way);
  return [...main].sort((a,b)=>b.timed-a.timed||b.count-a.count)[0];
}

export function finder(index,go){
  const input=document.getElementById('bus-search'),out=document.getElementById('bus-matches');
  const number=n=>n.toLocaleString('en-CA');
  document.getElementById('network-size').textContent=number(Object.keys(index.routes).length)+' routes · '+
    (index.agency==='laval'
      ? number(new Set(Object.values(index.stops).map(([code])=>code)).size)+' stop numbers'
      : number(Object.keys(index.stops).length)+' boarding stops');
  document.getElementById('network-search').hidden=false;
  function clear(){out.replaceChildren();out.hidden=true;input.value='';}
  function show(){
    const query=input.value.trim();
    out.replaceChildren();
    out.hidden=!query;
    if(!query)return;
    const hits=searchNetwork(index,query);
    const message=document.createElement('p');
    message.textContent=hits.length?'Choose a route or a bus at your stop.':'No match. Try a route number, stop number or part of a street name.';
    out.append(message);
    const list=document.createElement('div');
    out.append(list);
    function button(text,code,id,stop){
      const b=document.createElement('button');
      b.type='button';b.textContent=text;
      if(stop)b.setAttribute('aria-label','Route '+code+' at '+stop);
      b.onclick=()=>{
        clear();go(code,id?(index.agency||'translink')+':'+id:null);
        document.getElementById('bus-route').focus({preventScroll:true});
      };
      return b;
    }
    let offset=0;
    const more=document.createElement('button');
    more.type='button';more.className='show-more';
    function append(){
      for(const hit of hits.slice(offset,offset+8)){
        const row=document.createElement('div');
        if(hit.id){
          const text=document.createElement('span');
          text.textContent=hit.name+(hit.name.endsWith('('+hit.number+')')?'':' · #'+hit.number);
          row.append(text);
          for(const code of hit.lines)row.append(button(code,code,hit.id,text.textContent));
        }else row.append(button(hit.code+' · '+hit.title,hit.code));
        list.append(row);
      }
      offset+=8;
      more.hidden=offset>=hits.length;
      more.textContent='More matches ('+number(hits.length-offset)+' left)';
    }
    more.onclick=append;
    out.append(more);append();
  }
  input.oninput=show;
  input.onkeydown=e=>{
    if(e.key==='Escape')clear();
    if(e.key==='ArrowDown'){e.preventDefault();out.querySelector('button')?.focus();}
    if(e.key==='Enter'){e.preventDefault();out.querySelector('button')?.click();}
  };
  return clear;
}
