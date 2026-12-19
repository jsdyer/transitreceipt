const seconds=iso=>{
  if (typeof iso!=='string'||!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(iso)) throw Error('Invalid UTC timestamp');
  const ms=Date.parse(iso);
  if(!Number.isFinite(ms)||new Date(ms).toISOString().replace('.000','')!==iso) throw Error('Invalid UTC timestamp');
  return ms/1000;
};
const count=n=>Number.isSafeInteger(n)&&n>=0;
const text=value=>typeof value==='string'&&!!value.trim();
const sourceStatus={
  ok:'Checked',missing:'Missing credential',rejected:'API access rejected',quota:'Request limit reached',
  upstream:'Source unavailable',invalid:'Unexpected data'
};
export function validate(data){
  const checked=seconds(data.checkedAt);
  const {sources,issue,sample}=data;
  if(![null,'stale','invalid','unmatched'].includes(issue))throw Error('Unexpected check');
  for(const s of [sources.static,sources.realtime]){
    if(!Object.hasOwn(sourceStatus,s.status)||seconds(s.checkedAt)!==checked||
       (s.lastSuccessAt!==null&&seconds(s.lastSuccessAt)>seconds(s.checkedAt))||
       (s.status==='ok'&&s.lastSuccessAt!==s.checkedAt))throw Error('Invalid source');
  }
  const current=!issue&&sources.static.status==='ok'&&sources.realtime.status==='ok';
  if(sample===null&&!current)return data;
  if(!sample||current!==(sample.checkedAt===data.checkedAt))throw Error('Invalid sample date');
  const issued=seconds(sample.issuedAt);
  const captured=seconds(sample.checkedAt);
  if(sample.operator!=='ul'||captured>checked||captured-issued< -120||captured-issued>300||!Array.isArray(sample.rows)||
     !sample.rows.length||sample.matched!==sample.rows.length||
     !count(sample.updates)||!count(sample.cancelled)||sample.cancelled+sample.matched>sample.updates)throw Error('Invalid totals');
  for(const r of sample.rows){
    if(![r.route,r.stop,r.towards].every(text)||!count(r.forecast)||!count(r.scheduled)||
       Math.abs(r.scheduled-issued)>7200||r.forecast<issued||r.forecast>issued+3600||
       r.forecast-r.scheduled!==r.delay)throw Error('Invalid forecast');
  }
  return data;
}

export function warning(data,now=Date.now()){
  const notes=[];
  for(const [key,label] of [['static','Timetable'],['realtime','Trip updates']]){
    const state=data.sources[key].status;
    if(state!=='ok')notes.push(label+' · '+sourceStatus[state]+'.');
  }
  if(data.issue)notes.push({
    unmatched:'No usable timetable matches in the latest feed.',
    invalid:'The latest comparison failed validation.',
    stale:'The forecast feed was out of date.'
  }[data.issue]);
  if(!data.sample)notes.push('No verified sample is available yet.');
  else{
    if(notes.length||data.sample.checkedAt!==data.checkedAt)notes.push('Showing an earlier verified sample.');
    if(now-Date.parse(data.sample.checkedAt)>42*3600000)notes.push('The saved sample is over 42 hours old.');
  }
  return notes.join(' ');
}

export const ranges=[
  '5 min or more earlier','1 to <5 min earlier','<1 min either way','1 to <5 min later','5 min or more later'
];
export const bin=s=>s<=-300?0:s<=-60?1:s<60?2:s<300?3:4;

export function delta(s){
  if(s===0)return 'As scheduled';
  const n=Math.abs(s);
  const value=[n>=60?Math.floor(n/60)+'m':'',n%60?n%60+'s':''].filter(Boolean).join(' ');
  return value+(s>0?' later':' earlier');
}
const fold=s=>s.normalize('NFD').replace(/\p{M}/gu,'').toLowerCase();
const sorts={
  time:(a,b)=>a.forecast-b.forecast,
  change:(a,b)=>Math.abs(b.delay)-Math.abs(a.delay),
  early:(a,b)=>a.delay-b.delay,
  late:(a,b)=>b.delay-a.delay
};

export function select(rows,{route='',search='',sort='time',bucket=null}={}){
  const words=fold(search).trim().split(/\s+/);
  const totals=ranges.map(()=>0), ordered=[];
  for(const row of rows){
    if(route&&row.route!==route)continue;
    const haystack=fold(row.stop+' '+row.towards+' '+row.route);
    if(!words.every(w=>haystack.includes(w)))continue;
    const index=bin(row.delay);
    totals[index]++;
    if(bucket===null||bucket===index)ordered.push(row);
  }
  ordered.sort((a,b)=>sorts[sort](a,b)||sorts.time(a,b));
  return {totals,ordered};
}

const formatter=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Stockholm',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});
export function clock(epoch){
  const parts=Object.fromEntries(formatter.formatToParts(new Date(epoch*1000)).map(x=>[x.type,x.value]));
  return {day:[parts.day,parts.month,parts.year].join(' '),time:[parts.hour,parts.minute,parts.second].join(':')};
}
