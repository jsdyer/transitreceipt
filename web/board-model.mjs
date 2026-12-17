// Compare complete dated departures in absolute time. A route number alone
// cannot tell us which way the rider wants to travel.
export function localClock(zone) {
  const date=new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'});
  const time=new Intl.DateTimeFormat('en-GB',{timeZone:zone,hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
  return seconds=>({day:date.format(seconds*1000),clock:time.format(seconds*1000)});
}
export function services(agency){
  const groups=new Map();
  for (const [entity,stop] of Object.entries(agency.stops)){
    for(const [day,rows] of Object.entries(stop.days)){
      for(const [at,route,headsign,approximate] of rows){
        const key=JSON.stringify([route,entity,headsign]);
        if(!groups.has(key))groups.set(key,{entity,name:stop.name,code:stop.code,route,headsign,trips:[]});
        groups.get(key).trips.push({day,at,approximate:!!approximate});
      }
    }
  }
  const byName=new Intl.Collator('en',{numeric:true});
  for(const g of groups.values()){
    g.trips.sort((a,b)=>a.at-b.at);
    g.trips=g.trips.filter((t,i,ts)=>!i||t.at!==ts[i-1].at);
  }
  return [...groups.values()].sort((a,b)=>byName.compare(a.route,b.route)||byName.compare(a.name,b.name)||byName.compare(a.headsign,b.headsign));
}
export function direction(groups,route,entity,headsign){
  const choices=groups.filter(g=>g.route===route);
  const best=items=>[...items].sort((a,b)=>b.trips.length-a.trips.length)[0];
  return choices.find(g=>g.entity===entity && g.headsign===headsign)
         ||best(choices.filter(g=>g.entity===entity))||best(choices);
}
export function scheduleWindow(trips,day,after,clock,now=null){
  const daily=trips.filter(t=>t.day===day);
  const next=trips.findIndex(t=>now!==null ? t.at>=now :
    t.day>day || (t.day===day && clock(t.at).clock>=after));
  const shown=next<0?[]:trips.slice(next,next+4);
  const [first,second]=shown;
  return {daily,shown,gap:second?second.at-first.at:null};
}
export function timeLabel(hhmm){
  const [h,m]=hhmm.split(':');
  return (Number(h)%12||12)+':'+m+(Number(h)>=12?' pm':' am');
}
export function duration(seconds){
  const hours=Math.floor(seconds/3600),minutes=Math.floor(seconds%3600/60),rest=seconds%60;
  return [hours&&hours+' hr',minutes&&minutes+' min',rest&&rest+' sec'].filter(Boolean).join(' ')||'0 min';
}
export function transferScenario(first,second,clock){
  // Use only unambiguous same-day departures and labelled example arrivals.
  if(!first||!second||first.day!==second.day||first.approximate||second.approximate)return null;
  const minutes=t=>{const [h,m]=clock(t.at).clock.split(':');return Number(h)*60+Number(m);};
  const a=minutes(first),b=minutes(second);
  if(a<5||b<=a||b-a>=720||second.at-first.at!==(b-a)*60||first.at%60)return null;
  const fmt=n=>String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0');
  return {scheduled:fmt(a-5),actual:fmt(a-2),walk:'3',planned:fmt(a),left:fmt(a),next:fmt(b)};
}
export function changeSummary(bucket){
  if(!bucket?.total)return null;
  const {total,earlier,later}=bucket;
  return {total,earlier,later,changed:earlier+later,steady:total-earlier-later};
}

// Fleet Sheet is route-wide. Halifax Next also accepts stop IDs and service dates.
export function boardLink(city,group,date) {
  const line=group?.route;
  if(!line || !/^[A-Z0-9]+$/.test(line))return null;
  if(city==='translink')return {
    href:'https://coolcode.ca/translink/#'+line,
    label:'Route '+line+' vehicle positions in Fleet Sheet →'
  };
  if(city!=='halifax'||!/^halifax:\d+$/.test(group.entity)||!/^\d{4}-\d{2}-\d{2}$/.test(date))return null;
  const stop=group.entity.split(':')[1];
  const params=new URLSearchParams({stop,route:line,date});
  return {href:'https://coolcode.ca/halifaxnext/?'+params+'#board',
    label:'Route '+line+' departures at #'+group.code+' in Halifax Next →'};
}
