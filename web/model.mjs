export function matchRows(receipt, observations, kind) {
  if (!receipt) return [];
  return receipt.items.map(point => {
    const observed = observations[`${receipt.entity}|${point.target}`];
    const usable = observed && Number.isFinite(observed.value) && (kind !== 'tide' || observed.quality === '1') && (kind !== 'transit' || observed.value > Date.parse(receipt.captured_at)/1000);
    const value = usable ? observed.value : null;
    const error = value === null ? null : kind === 'transit' ? (value-point.value)/60 : point.value-value;
    const origin = receipt.provenance==='published_archive' ? receipt.issued_at : receipt.captured_at;
    return {...point, observed: value, evidence: usable ? observed : null, error, lead:(Date.parse(point.target_time || point.target)-Date.parse(origin))/3600000};
  });
}
export function statistics(rows) {
  const scored=rows.filter(r=>Number.isFinite(r.error));
  return {count:scored.length,total:rows.length,mae:scored.length?scored.reduce((n,r)=>n+Math.abs(r.error),0)/scored.length:null,bias:scored.length?scored.reduce((n,r)=>n+r.error,0)/scored.length:null};
}
export function csv(rows, kind, notice) {
  const quote=value=>`"${String(value??'').replaceAll('"','""')}"`;
  const columns=['target','target_time','label','value','observed','error','lead'];
  if (kind==='transit') {
    columns.push('timetable_utc','estimate_minus_timetable_min','sighting_minus_timetable_min',
      'approximate_stop_time','schedule_version','retrospective_feed_date','schedule_sha256');
    rows=rows.map(r=>!r.schedule?r:{
      ...r,timetable_utc:new Date(r.schedule.value*1000).toISOString(),
      estimate_minus_timetable_min:(r.value-r.schedule.value)/60,
      sighting_minus_timetable_min:r.observed===null?null:(r.observed-r.schedule.value)/60,
      approximate_stop_time:r.schedule.approximate,schedule_version:r.schedule.source.version,
      retrospective_feed_date:r.schedule.source.retrieved,schedule_sha256:r.schedule.source.sha256
    });
  }
  if (notice) {
    columns.push('source_notice');
    rows=rows.map(row=>({...row,source_notice:notice}));
  }
  return [columns.join(','),...rows.map(r=>columns.map(k=>quote(r[k])).join(','))].join('\r\n');
}
export function valueLabel(value, kind) {
  if (value===null || !Number.isFinite(value)) return 'Awaiting observation';
  if (kind==='transit') return new Date(value*1000).toISOString().slice(11,19)+' UTC';
  return new Intl.NumberFormat('en-CA',{maximumFractionDigits:kind==='tide'?3:0}).format(value);
}
export function groupReceipts(receipts) {
  return [...new Map(receipts.map(r=>[r.entity,r.label])).entries()].sort((a,b)=>a[1].localeCompare(b[1]));
}

// Positive always means the comparison time falls later than the reference.
export function comparisons(history, selected, seen) {
  const schedule=selected.schedule?.value;
  const hasSeen=Number.isFinite(seen);
  const bars=[];
  if (hasSeen && Number.isFinite(schedule)) bars.push({label:'Timetable',seconds:seen-schedule});
  for (const {s,p} of history) {
    if (hasSeen && Date.parse(s.captured_at)/1000<seen) {
      bars.push({receipt:s,seconds:seen-p.value});
    } else if (!hasSeen && Number.isFinite(p.schedule?.value)) {
      bars.push({receipt:s,seconds:p.value-p.schedule.value});
    }
  }
  return bars;
}

// Use the same one-visit and unambiguous schedule rules as daily_summary.
export function observedVisits(receipts, observations) {
  const visits=new Map();
  for (const r of receipts) for (const p of r.items) {
    if (!visits.has(p.target)) visits.set(p.target,{times:new Set()});
    const visit=visits.get(p.target);
    if (Number.isFinite(p.schedule?.value)) visit.times.add(p.schedule.value);
    const seen=observations[r.entity+'|'+p.target]?.value;
    if (Number.isFinite(seen) && seen>Date.parse(r.captured_at)/1000) {
      visit.seen=seen;
      if (!visit.receipt || (!visit.point.schedule && p.schedule)) Object.assign(visit,{receipt:r,point:p});
    }
  }
  return [...visits.values()].filter(v=>v.receipt && v.times.size===1)
    .map(v=>({...v,seconds:v.seen-[...v.times][0]})).sort((a,b)=>a.seen-b.seen);
}

export function timing(seconds) {
  if (!Number.isFinite(seconds)) return 'Unknown';
  if (seconds===0) return 'Exact match (0 min)';
  const minutes=Math.floor(Math.abs(seconds)/60), remainder=Math.abs(seconds)%60;
  return [minutes?minutes+' min':'',remainder?remainder+' sec':'',seconds<0?'early':'late'].filter(Boolean).join(' ');
}

// Both offsets use scheduled arrival as their reference. A vehicle report
// describes presence near the stop, never a boarding or departure event.
export function relativeTime(seconds) {
  if (!Number.isFinite(seconds)) return 'No timetable match';
  if (!seconds) return 'At the scheduled time';
  return timing(seconds).replace(/ early$/, ' before schedule').replace(/ late$/, ' after schedule');
}

export function visitClocks(point, seen) {
  const scheduled=point.schedule?.value, hasSchedule=Number.isFinite(scheduled);
  const rows=[
    {kind:'plan',label:point.schedule?.approximate?'Approx. scheduled arrival':'Scheduled arrival',value:scheduled??null},
    {kind:'estimate',label:'Predicted arrival',value:point.value},
    {kind:'seen',label:'First saved sighting',value:seen}
  ];
  return rows.map(row=>({...row,offset:hasSchedule && Number.isFinite(row.value)?row.value-scheduled:null}));
}

export function visitSummary(point, seen) {
  const scheduled=point.schedule?.value;
  if (!Number.isFinite(seen)) return 'No matching sighting for this prediction';
  if (!Number.isFinite(scheduled)) return 'Sighting saved, but no matching timetable';
  const when=t=>t<scheduled?'before schedule':t>scheduled?'after schedule':'at the scheduled time';
  return 'First sighting '+when(seen)+' · Predicted arrival '+when(point.value);
}

export function sightingBand(seconds, minutes) {
  return seconds < -minutes*60 ? 'early' : seconds > minutes*60 ? 'late' : 'within';
}
