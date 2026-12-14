import {splitMonth,yearBefore} from './compare-model.mjs';
import {departureResult} from './rider-model.mjs';

export const times=['12 am–6 am','6–10 am','10 am–3 pm','3–7 pm','7 pm–12 am'];
export const metrics=['early','inside','late'];

export function byTime(selected,route,days,metric) {
  const rows=splitMonth(selected.winnipeg,route,days).times;
  let peak=-1;
  rows.forEach((row,i)=>{
    if(row.total && (peak<0 || row[metric]>rows[peak][metric]))peak=i;
  });
  return {rows,peak};
}

// A route number can be reassigned. Show only the same published route name.
export function comparable(row,selected,city,route='') {
  const result=departureResult(row,city,route);
  if(!result)return null;
  if(city==='winnipeg' && route &&
      row.winnipeg.routes[route][0]!==selected.winnipeg.routes[route]?.[0])return null;
  return {month:row.month,rate:result.rate,total:result.split?.total,
    partial:result.days<result.monthDays};
}

export function series(months,selected,city,route,annual=false) {
  const list=[];
  for(const row of months){
    if(annual && row.month.slice(5)!==selected.month.slice(5))continue;
    const item=comparable(row,selected,city,route);
    if(item)list.push(item);
  }
  return list;
}

// Keep the newest month on top and the selection visible when browsing back.
export function monthWindow(rows,month,limit=6) {
  const index=rows.findIndex(r=>r.month===month);
  if(index<0)return [];
  const start=Math.max(0,Math.min(index,rows.length-limit));
  return rows.slice(start,start+limit);
}

export function baseline(rows,month) {
  const [y,m]=month.split('-').map(Number);
  const prior=new Date(Date.UTC(y,m-2,1)).toISOString().slice(0,7);
  return rows.find(r=>r.month===yearBefore(month)) || rows.find(r=>r.month===prior);
}

export function byRoute(selected,sort) {
  const rows=[];
  for(const [code,[name]] of Object.entries(selected.winnipeg.routes)) {
    const split=departureResult(selected,'winnipeg',code)?.split;
    if(!split)continue;
    let short=name||'';
    if(short.startsWith('Route '+code+' '))short=short.slice(code.length+7);
    if(short===code)short='';
    rows.push({code,name:short,...split});
  }
  return rows.sort((a,b)=>b[sort]-a[sort]||b.total-a.total||a.code.localeCompare(b.code,'en',{numeric:true}));
}
