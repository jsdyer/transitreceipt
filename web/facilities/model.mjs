// Numeric station references verified against DB's station plans, 19 December 2026.
// The live Worker has the same allowlist. Hbf is Hauptbahnhof.
export const stations = new Map([
  ['1071','Berlin Hauptbahnhof'], ['855','Bremen Hbf'], ['1343','Dresden Hbf'],
  ['1401','Düsseldorf Hbf'], ['1866','Frankfurt (Main) Hbf'], ['2514','Hamburg Hbf'],
  ['2545','Hannover Hbf'], ['3320','Köln Hbf'], ['3631','Leipzig Hbf'],
  ['4234','München Hbf'], ['4593','Nürnberg Hbf'], ['6071','Stuttgart Hbf']
]);
export const types = {ELEVATOR:'Lift', ESCALATOR:'Escalator'};
export const states = {INACTIVE:'Out of service', UNKNOWN:'Unknown', ACTIVE:'Operating'};
const text = x => x==null || (typeof x==='string' && x.length<=200);
const date = d => typeof d==='string' && /^\d{4}-\d\d-\d\d$/.test(d) &&
  Number.isFinite(Date.parse(d)) && new Date(d).toISOString().slice(0,10)===d;

export function validate(data, station, now) {
  if (!stations.has(station) || data?.station!==Number(station) || data.truncated!==false ||
      !text(data.name) || !data.name?.trim() || !Array.isArray(data.results) ||
      !data.results.length || data.results.length>400 || !Number.isFinite(Date.parse(data.fetchedAt)) ||
      !/^\d{4}-\d\d-\d\dT.+Z$/.test(data.fetchedAt) || Date.parse(data.fetchedAt)>now+60000) {
    throw new Error('invalid');
  }
  const ids=new Set();
  for(const row of data.results){
    if(!Number.isSafeInteger(row?.id) || row.id<1 || ids.has(row.id) ||
        !Object.hasOwn(types,row.type) || !Object.hasOwn(states,row.state) ||
        !text(row.description) || !text(row.reason) ||
        (row.plannedReturn!=null && (row.state!=='INACTIVE'||!date(row.plannedReturn)))){
      throw new Error('invalid');
    }
    ids.add(row.id);
  }
  return data;
}

export function stale(data,now){
  return now-Date.parse(data.fetchedAt)>5*60*1000;
}

export function selectRows(rows, kind, state, query) {
  const terms = query.toLowerCase().trim().split(/\s+/);
  const rank = Object.keys(states);
  return rows.filter(r=> {
    const haystack = [r.id,r.description,types[r.type]].join(' ').toLowerCase();
    return (!kind || r.type===kind) && (!state || r.state===state) &&
      terms.every(term=> haystack.includes(term));
  }).sort((a,b)=>rank.indexOf(a.state)-rank.indexOf(b.state) || a.id-b.id);
}
