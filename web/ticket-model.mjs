import {bands,change,monthLabel,splitMonth} from './compare-model.mjs';
import {byRoute} from './departure-model.mjs';

export function routeLabel(code,name){
  const prefix='Route '+code+' ';
  const label=name?.startsWith(prefix)?name.slice(prefix.length):name;
  return !label||label===code?'Route '+code:code+' · '+label;
}

// Never mix scheduled times or stop estimates into a departure comparison.
export function comparisonOptions(months,row,city,route,requested){
  if(city==='edmonton'){
    const options=months.filter(r=>r!==row).map(r=>[r.month,monthLabel(r.month)]);
    const prior=options.find(([m])=>m<row.month);
    return {options,value:options.some(([id])=>id===requested)?requested:(prior||options[0])?.[0]};
  }
  const routes=Object.entries(row.winnipeg.routes).sort(([a],[b])=>a.localeCompare(b,'en',{numeric:true}));
  const options=routes.filter(([code])=>code!==route).map(([code,[name]])=>[code,routeLabel(code,name)]);
  if(route)options.unshift(['','All routes']);
  const value=requested!=null&&requested!==route?requested:route?'':byRoute(row,'total')[0]?.code;
  // A route in a saved link may disappear in a different month.
  if(value&&!Object.hasOwn(row.winnipeg.routes,value))options.push([value,'Route '+value+' · no records']);
  return {options,value};
}

export function comparisonRows(months,row,city,route,against,days,slot){
  if(city==='edmonton'){
    return [row,months.find(r=>r.month===against)].filter(Boolean).map(r=>({
      city:'Edmonton',label:monthLabel(r.month),month:r.month,rate:r.edmonton
    }));
  }
  return [route,against].map(code=>{
    const parts=splitMonth(row.winnipeg,code,days);
    const split=slot==='all'?parts.all:parts.times[Number(slot)];
    return {city:'Winnipeg',label:code?'Route '+code:'All routes',month:row.month,
      days:days==='both'?'All days':days==='0'?'Mon-Fri':'Sat-Sun',
      time:slot==='all'?'All day':bands[Number(slot)],rate:split.inside,split};
  });
}

export function comparisonGap([a,b]){
  // Keep the displayed gap consistent with the two rounded rates.
  const shown=n=>Number.isFinite(n)?Number(n.toFixed(1)):null;
  return change(shown(a.rate),shown(b?.rate));
}

export function comparisonCSV(rows){
  const header='City,Month,Route,Days,Local time,On time (%),Early,On time,Late,Recorded departures';
  const lines=rows.map(r=>[r.city,r.month,r.split?r.label:'All routes',r.days,r.time,
    r.rate?.toFixed(1),...(r.split?.counts??[null,null,null]),r.split?.total]
    .map(s=>'"'+String(s??'').replaceAll('"','""')+'"').join(','));
  return [header,...lines,''].join('\r\n');
}
