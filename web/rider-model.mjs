import {monthRows,splitMonth} from './compare-model.mjs';

// Only the two departure datasets can answer the on-time question. Stop
// estimates and sampled vehicle positions must never enter this calculation.
export function availableMonths(data,city){
  return monthRows(data).filter(r=>city==='winnipeg'
    ? r.win?.total>0 : city==='edmonton' && Number.isFinite(r.edmonton));
}

export function departureResult(row,city,route=''){
  if(city==='edmonton' && Number.isFinite(row?.edmonton)){
    return {rate:row.edmonton,split:null};
  }
  if(city!=='winnipeg'||!row?.winnipeg)return null;
  const w=row.winnipeg;
  if(route && !Object.hasOwn(w.routes,route))return null;
  const split=route?splitMonth(w,route,'both').all:row.win;
  if(!split?.total)return null;
  const [y,m]=row.month.split('-').map(Number);
  const days=w.days.filter(day=>day.some(n=>n>0)).length;
  return {rate:split.inside,split,days,monthDays:new Date(Date.UTC(y,m,0)).getUTCDate()};
}

export function estimatedGap(point){
  const schedule=point?.schedule;
  if(!Number.isFinite(schedule?.value)||!Number.isFinite(point.value))return null;
  const delta=point.value-schedule.value;
  if(!delta)return 'The estimate agreed with the timetable. That does not confirm an on-time arrival.';
  const minutes=Math.floor(Math.abs(delta)/60),seconds=Math.abs(delta)%60;
  const unit=(n,label)=>n+' '+label+(n===1?'':'s');
  const duration=[minutes && unit(minutes,'minute'),seconds && unit(seconds,'second')].filter(Boolean).join(' and ');
  return 'The estimate was '+duration+(delta>0?' later':' earlier')+' than the timetable. We don’t know when the bus actually arrived.';
}

// A position near a stop can come from a traffic light or a waiting bus.
export function reportMeaning(observation,receipt){
  if(!(observation?.value > Date.parse(receipt.captured_at)/1000))return 'unknown';
  return observation.method==='Reported at stop'?'stopped':
    observation.method==='GPS encounter'?'near':'unknown';
}
