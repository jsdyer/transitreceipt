export const names=['','Jan–Mar','Apr–Jun','Jul–Sep','Oct–Dec'];
export const cumulative=['','Jan–Mar','Jan–Jun','Jan–Sep','Jan–Dec'];
export const period=(q,scope)=>scope==='ytd'?cumulative[q]:names[q];
export const asNumber=(row,scope,key)=>row?.[scope]?.[key]?.n??null;

export function compare(row,base,scope){
  const p=asNumber(row,scope,'passengers'), p0=asNumber(base,scope,'passengers');
  const o=asNumber(row,scope,'ontime'), o0=asNumber(base,scope,'ontime');
  const same=row && base && row.q===base.q && row.year!==base.year;
  return {p,p0,o,o0,
    growth:same && p!==null && p0>0 ? (p/p0-1)*100:null,
    points:same && o!==null && o0!==null ? o-o0:null};
}

export function links(row,scope,sources){
  const refs=new Map();
  for(const [name,measurement] of Object.entries(row[scope])){
    const {source,page}=measurement;
    const url=sources[source].url+'#page='+page;
    if(!refs.has(url))refs.set(url,{url,source,page,items:[]});
    refs.get(url).items.push(name==='ontime'?'punctuality':'passengers');
  }
  return Array.from(refs.values());
}

export function rowsCSV(bundle,captured){
  const out=[['start_year','quarter','scope','months','passengers_thousands','on_time_pct','passenger_pdf','on_time_pdf','capture_utc']];
  for(const row of bundle.rows)for(const scope of ['quarter','ytd']){
    const content=['passengers','ontime'].map(name=>row[scope][name]);
    out.push([row.year,row.q,scope,period(row.q,scope),...content.map(x=>x?.n??''),
      ...content.map(x=>x?bundle.sources[x.source].url+'#page='+x.page:''),captured]);
  }
  return out.map(line=>line.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(',')).join('\r\n')+'\r\n';
}
