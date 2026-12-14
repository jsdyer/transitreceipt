// Lead is time to the estimate when it was saved, independent of the outcome.
export const leadBands = [
  [0, 300, 'Under 5 min'],
  [300, 600, '5 to under 10 min'],
  [600, 900, '10 to under 15 min'],
  [900, 1800, '15 to 30 min']
];

export function pairedVisits(receipts, observations, band) {
  const [lo, hi] = leadBands.find(([start]) => start === band);
  const visits = new Map();
  for (const receipt of receipts) {
    const saved = Date.parse(receipt.captured_at) / 1000;
    for (const point of receipt.items) {
      const key = receipt.entity + '|' + point.target;
      if (!visits.has(key)) visits.set(key, {times: new Set()});
      const visit = visits.get(key);
      if (Number.isFinite(point.schedule?.value)) visit.times.add(point.schedule.value);
      const sighting = observations[key];
      if (!Number.isFinite(sighting?.value) || sighting.value <= saved) continue;
      visit.sighted = true;
      const lead = point.value - saved;
      if (!Number.isFinite(lead) || lead < lo || lead > hi || (lead === hi && hi !== 1800)) continue;
      visit.rows = (visit.rows || 0) + 1;
      // Input order cannot change the chosen forecast. Break simultaneous ties by ID.
      if (!visit.pick || saved > visit.pick.saved ||
          (saved === visit.pick.saved && receipt.id > visit.pick.receipt.id)) {
        visit.pick = {receipt, point, saved, lead, sighting};
      }
    }
  }
  const counts = {total: visits.size, missing: 0, outside: 0, unpaired: 0, rows: 0};
  const pairs = [];
  for (const {times, pick, sighted, rows} of visits.values()) {
    if (!sighted) counts.missing++;
    else if (!pick) counts.outside++;
    // The chosen row must show the same unambiguous timetable in the receipt view.
    else if (times.size !== 1 || !times.has(pick.point.schedule?.value)) counts.unpaired++;
    else {
      const {point, sighting} = pick;
      const prediction = sighting.value - point.value;
      const timetable = sighting.value - point.schedule.value;
      const margin = Math.abs(timetable) - Math.abs(prediction);
      counts.rows += rows;
      pairs.push({...pick, prediction, timetable, margin, start: point.sequence === 1});
    }
  }
  pairs.sort((a,b) => a.sighting.value - b.sighting.value);
  return {counts, pairs};
}

const buckets = [
  ['3+', 'at least 3 minutes earlier'],
  ['1–<3', '1 to under 3 minutes earlier'],
  ['<1', 'under 1 minute earlier'],
  ['0', 'exactly on the second'],
  ['<1', 'under 1 minute later'],
  ['1–<3', '1 to under 3 minutes later'],
  ['3+', 'at least 3 minutes later']
];

export function distribution(visits, reference) {
  const values = visits.map(v => v[reference]).sort((a,b) => a-b);
  const bins = buckets.map(([label, name]) => ({label, name, visits: [], starts: 0}));
  const closer = {prediction: 0, timetable: 0, tie: 0};
  for (const v of visits) {
    const seconds = v[reference];
    const n = Math.abs(seconds);
    const bin = bins[3 + Math.sign(seconds) * (n >= 180 ? 3 : n >= 60 ? 2 : 1)];
    bin.visits.push(v);
    if (v.start) bin.starts++;
    closer[v.margin > 0 ? 'prediction' : v.margin < 0 ? 'timetable' : 'tie']++;
  }
  // Linear interpolation between adjacent ranks, including for small samples.
  function quantile(fraction) {
    if (!values.length) return null;
    const position = (values.length - 1) * fraction;
    const lower = Math.floor(position);
    return values[lower] + (values[Math.ceil(position)] - values[lower]) * (position - lower);
  }
  return {bins, closer, median: quantile(.5), q1: quantile(.25), q3: quantile(.75)};
}
