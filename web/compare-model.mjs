export const bands=['00:00–05:59','06:00–09:59','10:00–14:59','15:00–18:59','19:00–23:59'];
export const monthLabel=m=>new Date(m+'-01T12:00:00Z').toLocaleDateString('en-CA',{month:'short',year:'numeric',timeZone:'UTC'});
export const yearBefore=m=>String(Number(m.slice(0,4))-1)+m.slice(4);
export const percent=n=>Number.isFinite(n)?n.toFixed(1)+'%':'—';
export function summary(counts){
  const [early,inside,late]=counts,total=early+inside+late;
  const rate=n=>total?100*n/total:null;
  return {counts,total,early:rate(early),inside:rate(inside),late:rate(late)};
}
export function combine(rows){
  return summary(rows.reduce((s,r)=>s.map((n,i)=>n+r[i]),[0,0,0]));
}
export function monthRows(data){
  return data.rows.map(r=>({...r,win:r.winnipeg?combine(r.winnipeg.days):null}))
    .sort((a,b)=>b.month.localeCompare(a.month));
}
export function splitMonth(w,route,day){
  const rows=bands.map(()=>[0,0,0]);
  for(const [code,[,numbers]] of Object.entries(w.routes)){
    if(route&&route!==code)continue;
    numbers.forEach((n,i)=>{
      const d=Math.floor(i/15),band=Math.floor(i%15/3);
      if(day==='both'||String(d)===day)rows[band][i%3]+=n;
    });
  }
  return {times:rows.map(summary),all:combine(rows)};
}
export function change(a,b){
  if(!Number.isFinite(a)||!Number.isFinite(b))return null;
  return Math.round(10*(a-b))/10;
}
export function direction(w,e){
  if(w==null||e==null)return 'Choose another shared month to measure change.';
  if(w===0&&e===0)return 'Both rates held steady at the displayed precision.';
  if(w===0||e===0)return (w===0?'Winnipeg':'Edmonton')+' held steady to one decimal place.';
  if(w*e<0)return 'The cities moved in opposite directions.';
  return w>0?'Both cities had a higher share inside the window.':'Both cities had a lower share inside the window.';
}
