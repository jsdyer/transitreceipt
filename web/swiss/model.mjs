export const lifetime = 30_000

const messages = new Map([
  ['limited','Checks are busy. Wait about a minute before trying again.'],
  ['quota','The Swiss feed has reached its request limit. Try again later.'],
  ['upstream','The Swiss feed is unavailable or out of date. Try again later.'],
  ['invalid','The Swiss feed response could not be verified. Try again later.'],
  ['missing','The Swiss connection needs attention. Its access key is missing.'],
  ['rejected','The Swiss connection needs attention. The provider rejected access.'],
  ['unavailable','The Swiss lookup service is unavailable. Try again later.'],
  ['expired','This snapshot has expired. Check again for a fresh update.']
])

export function message(code) {
  return messages.get(code) ?? messages.get('unavailable')
}

function check(condition) {
  if (!condition) throw new Error('invalid')
}

function instant(value) {
  check(typeof value === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,3})?Z$/.test(value))
  const ms = Date.parse(value)
  check(Number.isFinite(ms) && new Date(ms).toISOString().slice(0,19) === value.slice(0,19))
  return ms
}

export function read(payload, now = Date.now()) {
  check(payload?.truncated === false && Array.isArray(payload.results) && payload.results.length === 1)
  const row = payload.results[0]
  check(row && typeof row === 'object')
  const {updates, withStops, cancelled, edition} = row
  check([updates, withStops, cancelled].every(v => Number.isSafeInteger(v) && v >= 0 && v <= updates))
  check(edition === null || (typeof edition === 'string' && edition.trim() &&
    edition.length <= 100 && !/[\x00-\x1f\x7f-\x9f]/.test(edition)))
  const issued = instant(row.issuedAt)
  const fetched = instant(payload.fetchedAt)
  check(Number.isFinite(now) && fetched <= now + 5000 && issued <= fetched + 60000 && issued >= fetched - 300000)
  const expires = Math.min(now, fetched) + lifetime
  if (expires <= now) throw new Error('expired')
  return {updates, withStops, cancelled, edition, fetched, issued, expires}
}

export function share(count, total) {
  if (total === 0) return {label:'—', width:0}
  const width = 100 * count / total
  const label = width > 0 && width < 0.05 ? '<0.1%' :
    width < 100 && width >= 99.95 ? '>99.9%' : Number(width.toFixed(1)) + '%'
  return {label, width}
}

export function date(ms, timeZone) {
  return new Intl.DateTimeFormat('en-GB', {timeZone, year:'numeric', month:'short', day:'numeric',
    hour:'2-digit', minute:'2-digit', second:'2-digit', timeZoneName:'shortOffset'}).format(ms)
}

export function age(sample) {
  const seconds = Math.floor((sample.fetched - sample.issued)/1000)
  return seconds < 0 ? 'Feed clock ahead by ' + -seconds + ' s' : seconds + ' s'
}
