// Distinct trips with a dated stop call. Keep the latest window separate from the 7-day GPS archive.
export function coverageWindow(data,timeZone) {
  if(!data)return null;
  const {eligible,matched,start,end}=data;
  if(![eligible,matched,start,end].every(Number.isSafeInteger)||matched<0||matched>eligible||
    start<=0||end<start||end-start>=86400)return null;
  const day=t=>new Date(t*1000).toLocaleDateString('en-CA',{timeZone,month:'short',day:'numeric',year:'numeric'});
  const time=t=>new Date(t*1000).toLocaleTimeString('en-US',{timeZone,hour:'numeric',minute:'2-digit',second:'2-digit',hour12:true}).toLowerCase();
  let label=day(start)+' · '+time(start);
  if(start!==end)label+=' – '+(day(end)!==day(start)?day(end)+' · ':'')+time(end);
  return {eligible,matched,label};
}

export function showCoverage(panel,data,city,timeZone) {
  const el=(tag,text='')=>Object.assign(document.createElement(tag),{textContent:text});
  const view=coverageWindow(data,timeZone);
  const box=el('details');
  box.className='gps-window';
  if(!view){
    box.append(el('summary','GPS trip counts unavailable'),el('p','This edition has no count of eligible trips. A set of matched stops alone can’t tell us how many trips were checked.'));
  }else{
    const n=v=>v.toLocaleString('en-CA');
    box.append(el('summary',city+' GPS · '+n(view.eligible)+(view.eligible===1?' eligible trip · ':' eligible trips · ')+n(view.matched)+' matched'),
      el('p',view.label+' · '+city+' time. All routes in this sample.'),
      el('p','Eligible trips had a GPS reading up to two minutes old tied to a scheduled boarding stop. Each trip counts once per service day, even after repeated checks.'),
      el('p','A matched trip had at least one reading within 30 metres of its reported stop. A moving bus can qualify. This cannot confirm an arrival time or a missed trip.'));
    if(city==='Halifax')box.append(el('p','We exclude a reading if its stop order conflicts with the timetable or its reported service day puts it over two hours from schedule. This can affect trips after midnight.'));
  }
  panel.append(box);
}
