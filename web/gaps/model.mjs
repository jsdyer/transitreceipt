export const serviceDay = row => row.target.split('|')[1];
export const trip = row => row.target.split('|')[0];

export function duration(seconds) {
  const minutes = Math.floor(seconds / 60);
  return minutes + ' min' + (seconds % 60 ? ' ' + seconds % 60 + ' sec' : '');
}

function comparison(first, next, polls) {
  if (!next) return {reason: 'Last scheduled call in this service day. We stop here.'};
  const planned = next.planned - first.planned;
  if (planned <= 0) return {reason: 'The schedule does not establish trip order.'};
  if (!first.seen || !next.seen) return {planned, reason: 'At least one of these trips lacks a matched GPS reading. We never skip ahead to a later sighting.'};
  if (next.seen <= first.seen || next.captured <= first.captured) {
    return {planned, reason: 'The sightings do not establish the same trip order.'};
  }
  // A stop forecast saved by the same run is evidence of a poll, not a vehicle sighting.
  const samples = (polls[first.window] || []).filter(stamp => stamp > first.captured && stamp < next.captured);
  const stamps = [first.captured, ...samples, next.captured];
  const largest = Math.max(...stamps.slice(1).map((stamp, i) => stamp - stamps[i]));
  if (!first.window || first.window !== next.window || !polls[first.window] || largest > 90) {
    return {planned, reason: 'Collection gap. The readings span separate runs or lack a saved sample at least every 90 seconds.'};
  }
  return {planned, observed: next.seen - first.seen, largest};
}

export function byDay({rows, polls}) {
  const days = new Map();
  for (const row of rows) {
    const day = serviceDay(row);
    if (!days.has(day)) days.set(day, []);
    days.get(day).push(row);
  }
  for (const [day, visits] of days) {
    // Fix the next call before applying any display filter, including "unmatched".
    const pairs = visits.map((first, i) => ({
      first, next: visits[i+1], ...comparison(first, visits[i+1], polls)
    }));
    const matched = visits.filter(row => row.seen).length;
    days.set(day, {
      pairs, matched, unmatched: visits.length - matched,
      forecasts: visits.filter(row => row.forecast).length,
      eligible: pairs.filter(pair => pair.observed).length
    });
  }
  return days;
}

export function disruptions({months, codes}, period = '', line = '') {
  const counts = new Map();
  let total = 0, positive = 0, longer = 0;
  for (const [month, rows] of Object.entries(months)) {
    if (period && period !== month) continue;
    for (const [index, code, count, affected, fifteen] of rows) {
      if (line !== '' && Number(line) !== index) continue;
      total += count;
      positive += affected;
      longer += fifteen;
      counts.set(code, (counts.get(code) || 0) + count);
    }
  }
  const reasons = [...counts].map(([code, count]) => ({
    code, count, label: codes[code] || 'No published description in this key'
  })).sort((a, b) => b.count - a.count || a.code.localeCompare(b.code));
  return {total, positive, longer, reasons};
}
