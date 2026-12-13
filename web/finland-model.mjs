// Fintraffic / digitraffic.fi, CC BY 4.0. Derive public-stop timings in seconds.
const codePattern = /^[A-ZÅÄÖ0-9]{1,8}$/u;
const text = s => typeof s === 'string' ? s.trim() : '';
export function passengerStations(rows) {
  if (!Array.isArray(rows)) throw Error('Invalid station list');
  const stations = new Map();
  for (const row of rows) {
    if (row?.countryCode === 'FI' && row.passengerTraffic === true &&
        codePattern.test(text(row.stationShortCode)) && text(row.stationName)) {
      stations.set(row.stationShortCode, row.stationName.trim());
    }
  }
  if (!stations.size) throw Error('Missing stations');
  return new Map([...stations].sort((a,b) => a[1].localeCompare(b[1],'fi')));
}
export function stationPath(code) {
  if (!codePattern.test(code)) throw Error('Invalid station');
  return 'live-trains/station/' + encodeURIComponent(code) +
    '?arrived_trains=15&arriving_trains=15&departed_trains=15&departing_trains=15&train_categories=Commuter,Long-distance';
}
function instant(raw) {
  if (typeof raw !== 'string' || !/^\d{4}-\d{2}-\d{2}T.*(Z|[+-]\d\d:\d\d)$/.test(raw)) return null;
  const ms = Date.parse(raw);
  return Number.isFinite(ms) ? ms : null;
}
function stoppingTime(row, cancelled) {
  if (!row || row.commercialStop !== true || row.trainStopping !== true ||
      !['ARRIVAL','DEPARTURE'].includes(row.type) || !codePattern.test(text(row.stationShortCode))) return null;
  const scheduled = instant(row.scheduledTime);
  if (scheduled === null) return null;
  const actual = instant(row.actualTime), estimate = instant(row.liveEstimateTime);
  const kind = cancelled || row.cancelled ? 'Cancelled' : actual !== null ? 'Recorded' :
    estimate !== null ? 'Estimate' : 'Schedule only';
  const at = kind === 'Recorded' ? actual : kind === 'Estimate' ? estimate : null;
  return {code:row.stationShortCode, type:row.type, kind, scheduled, at,
    seconds:at === null ? null : Math.round((at - scheduled) / 1000)};
}
export function stationCalls(rows, code) {
  if (!Array.isArray(rows)) throw Error('Invalid train list');
  const calls = new Map();
  for (const train of rows) {
    if (!['Commuter','Long-distance'].includes(train?.trainCategory) ||
        !Array.isArray(train.timeTableRows) || !Number.isSafeInteger(train.trainNumber)) continue;
    const stops = train.timeTableRows.map(r => stoppingTime(r, train.cancelled)).filter(Boolean);
    const label = [text(train.commuterLineID) || text(train.trainType), train.trainNumber].join(' ').trim();
    for (const event of stops) {
      if (event.code !== code) continue;
      const key = [label, event.type, event.scheduled].join('/');
      calls.set(key, {event, stops, label, category:train.trainCategory, key});
    }
  }
  return [...calls.values()].sort((a,b) => a.event.scheduled - b.event.scheduled);
}
export function breakdown(calls, minutes) {
  const limit = minutes * 60, stats = {early:0, within:0, late:0, recorded:0};
  for (const {event} of calls) {
    if (event.kind !== 'Recorded') continue;
    stats.recorded++;
    stats[event.seconds < -limit ? 'early' : event.seconds > limit ? 'late' : 'within']++;
  }
  return stats;
}
function duration(seconds) {
  const n = Math.abs(seconds);
  return [n >= 60 ? Math.floor(n/60)+'m' : '', n % 60 ? n%60+'s' : ''].filter(Boolean).join(' ');
}
export function difference(seconds) {
  if (seconds === null) return '—';
  if (!seconds) return 'On time';
  return duration(seconds) + (seconds < 0 ? ' early' : ' late');
}
export function progress(calls, station) {
  const records = calls.filter(c => c.kind === 'Recorded');
  if (records.length < 2) return '';
  const first = records[0], last = records.at(-1);
  const change = last.seconds - first.seconds;
  const direction = change > 0 ? 'lost ' : 'made up ';
  const phrase = change ? 'the train '+direction+duration(change)+' against its timetable' :
    'the train kept the same gap from its timetable';
  return 'From '+station(first.code)+' to '+station(last.code)+', '+phrase+'.';
}
