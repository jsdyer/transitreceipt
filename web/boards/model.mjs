export const boards = {
  paris: {
    name:'Châtelet', zone:'Europe/Paris',
    scope:'Paris · Métro 4 toward Porte de Clignancourt · Platform 463158',
    method:'Paris can supply an expected departure without a scheduled time. In that case, the board shows “Estimate only” because there is no baseline to compare.',
    provider:'Île-de-France Mobilités PRIM',
    source:'https://prim.iledefrance-mobilites.fr/fr/apis/idfm-ivtr-requete_unitaire',
    terms:'Licence Mobilité', licence:'https://prim.iledefrance-mobilites.fr/fr/licences'
  },
  sweden: {
    name:'Göteborg Centralstation', zone:'Europe/Stockholm',
    scope:'Gothenburg · Station area 740000002',
    method:'In Sweden a departure only counts as an estimate when Trafiklab marks it as updated in real time. Other entries show the timetable alone.',
    provider:'data from Trafiklab.se', source:'https://www.trafiklab.se/api/our-apis/trafiklab-realtime-apis/timetables/',
    terms:'CC BY 4.0', licence:'https://creativecommons.org/licenses/by/4.0/'
  }
}

const states = {
  pending:'Waiting for the first check.', missing:'The API credential is missing.',
  rejected:'The provider rejected access.', upstream:'The source was unavailable.',
  quota:'The request limit was reached.', invalid:'The response failed validation.'
}

export function health(item, now=Date.now()) {
  const notes = []
  const failed = item?.status !== 'ok'
  const stale = !!item?.sample && now - Date.parse(item.sample.checkedAt) > 4*3600000
  if (failed) notes.push(states[item?.status ?? 'pending'] ?? 'The check failed.')
  if (failed && item?.sample) notes.push('Showing the last successful sample.')
  if (stale) notes.push('The sample is over four hours old.')
  if (!item?.sample) notes.push('No verified sample is available.')
  return {warning:failed || stale || !item?.sample, notes}
}

export function local(ms, zone, full=false) {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone:zone, hour:'2-digit', minute:'2-digit', second:'2-digit',
    ...(full ? {day:'numeric',month:'short',year:'numeric',timeZoneName:'shortOffset'} : {})
  }).format(new Date(ms))
}

export const predicted = row => row.realtime === true && Number.isSafeInteger(row.expected)
export const paired = row => predicted(row) && Number.isSafeInteger(row.scheduled)
export const time = row => predicted(row) ? row.expected : row.scheduled
const gap = row => paired(row) ? Math.abs(row.expected-row.scheduled) : -1

export function difference(row) {
  if (!paired(row)) return predicted(row) ? 'Estimate only' : 'Schedule only'
  const seconds = gap(row)
  if (!seconds) return 'Same time'
  const m = Math.floor(seconds/60), s = seconds%60
  return [m && m+'m',s && s+'s',row.expected < row.scheduled ? 'earlier' : 'later'].filter(Boolean).join(' ')
}

export function interval(row, start) {
  const elapsed = time(row)-start
  if (elapsed<0 || elapsed>3600) throw new Error('Outside board window')
  return Math.min(3, Math.floor(elapsed/900))
}

export function profile(sample) {
  const start = Date.parse(sample.issuedAt)/1000
  if (!Number.isFinite(start) || !Array.isArray(sample.rows)) throw new Error('Invalid board')
  const slots = Array.from({length:4},()=>({total:0, live:0}))
  let live = 0
  for (const row of sample.rows) {
    if (!Number.isSafeInteger(time(row))) throw new Error('Missing departure time')
    const slot = slots[interval(row,start)]
    slot.total++
    if (predicted(row)) { slot.live++; live++ }
  }
  return {start,slots,live,peak:Math.max(1,...slots.map(x=>x.total)),total:sample.rows.length}
}

const fold = text => text.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'')
const byLine = new Intl.Collator('en',{numeric:true}).compare
export function select(sample, {kind='all',query='',sort='soon',slot=null}={}) {
  const search = fold(query.trim())
  const start = Date.parse(sample.issuedAt)/1000
  return sample.rows.filter(row => {
    if (slot!==null && interval(row,start)!==slot) return false
    if (kind==='realtime' && !predicted(row)) return false
    if (kind==='other' && predicted(row)) return false
    if (kind==='paired' && !paired(row)) return false
    return fold(row.line+' '+row.destination).includes(search)
  }).sort((a,b) => {
    const primary = sort==='difference' ? gap(b)-gap(a) : sort==='line' ? byLine(a.line,b.line) : 0
    return primary || time(a)-time(b)
  })
}
