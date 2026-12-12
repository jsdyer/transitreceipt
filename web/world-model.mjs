// Place and route labels are matched locally, including accented French names.
export const fold = value => String(value ?? '').normalize('NFD').replace(/\p{M}/gu,'').toLowerCase().trim();
export const matches = (value,query) => fold(query).split(/\s+/).every(word=>fold(value).includes(word));
export const byName = (a,b)=>a.localeCompare(b,'en-CA',{numeric:true});
export const sum = values=>values.reduce((n,x)=>n+(x??0),0);
export const occupancyLabels = {
  EMPTY:'Empty or nearly empty', MANY_SEATS_AVAILABLE:'Many seats available',
  FEW_SEATS_AVAILABLE:'Few seats available', STANDING_ROOM_ONLY:'Standing room only',
  CRUSHED_STANDING_ROOM_ONLY:'Limited standing room', FULL:'Full',
  NOT_ACCEPTING_PASSENGERS:'Not accepting passengers', NOT_BOARDABLE:'Not for boarding'
};
export function busCounts(row){
  const counts=Object.entries(occupancyLabels)
    .filter(([key])=>row.occupancy?.[key]>0)
    .map(([key,label])=>[label,row.occupancy[key]]);
  const unknown=row.n-sum(counts.map(([,n])=>n));
  if(counts.length&&unknown>0)counts.push(['Occupancy unavailable',unknown]);
  return counts;
}
export function routes(data,query,filter,sort){
  return data.rows.filter(row=>{
    if(filter==='occupancy' && !row.occupancy)return false;
    if(filter==='standing' && !['STANDING_ROOM_ONLY','CRUSHED_STANDING_ROOM_ONLY','FULL'].some(k=>row.occupancy?.[k]))return false;
    if(filter==='seen' && row.n==null)return false;
    if(filter==='updates' && !row.predictions)return false;
    if(filter==='work' && !row.n)return false;
    if(filter==='planned' && !row.scheduled)return false;
    if(filter.startsWith('mode:') && row.mode!==filter.slice(5))return false;
    return matches([row.route,row.name,row.state,...(row.reasons||[]),
      ...(row.arrivals||[]).map(a=>a.stop+' '+a.name)].join(' '),query);
  }).sort((a,b)=>(sort==='name'?0:((b[sort]??-1)-(a[sort]??-1)))||byName(a.route,b.route));
}
export function series(data,id){
  return data.samples.map(([time,counts,known])=>{
    if(data.metric==='notices'){
      const label=known.includes(id)?(counts[id]??'Good Service'):null;
      return {time,value:!label||label==='No status'?null:Number(label!=='Good Service'),label};
    }
    return {time,value:counts[id]??null};
  });
}
export const feedLabels={gtfs:'Timetables',gtfs_rt:'Real-time feeds',gbfs:'Shared bikes and scooters'};
const names=new Intl.DisplayNames('en-CA',{type:'region'});
export function country(code){
  if(!/^[A-Z]{2}$/.test(code))return 'Location unlisted';
  return names.of(code);
}
export function regionalCounts(groups,code){
  const terms={US:'United States of America',TR:'Turkey',AX:'Aland',CZ:'Czech Republic',
    CD:'Democratic Republic of the Congo',HK:'Hong Kong S.A.R.',CI:'Ivory Coast',MK:'Macedonia',
    RS:'Republic of Serbia',VI:'United States Virgin Islands'};
  return groups[terms[code]||country(code)];
}
export function feeds(rows,query,place,kind,includeAll){
  const words=fold(query).split(/\s+/);
  return rows.filter(r=>(includeAll||r.status==='active')&&(!place||place===r.country)&&
    (!kind||kind===r.type||(kind==='seasonal'&&r.seasonal)||(kind==='official'&&r.official))&&
    words.every(w=>r.key.includes(w)));
}
export function nearest(rows,lat,lon){
  let best=null,dist=Infinity;
  for(const r of rows){
    if(!r.coords)continue;
    const [y,x]=r.coords;
    const dx=Math.min(Math.abs(x-lon),360-Math.abs(x-lon));
    const d=(lat-y)**2+(dx*Math.cos(lat*Math.PI/180))**2;
    if(d<dist){best=r;dist=d;}
  }
  return best;
}
export function files(rows,a,b,q,knownPlaces=new Set()){
  const first=fold(a),second=fold(b),term=fold(q);
  return rows.filter(r=>(!term||fold(r.operator).includes(term)||r.lines.some(s=>fold(s)===term)||String(r.id)===term)&&
     [first,second].every(t=>!t||r.places.some(p=>knownPlaces.has(t)?p===t:p.includes(t))));
}
