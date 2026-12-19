export const days = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
export const num = n => n.toLocaleString('en-CA')
const percentage = (n, base) => (100 * n / base).toFixed(1).replace(/\.0$/, '') + '%'

export function overlap(data, base) {
  const gps = base === 'gps'
  const total = gps ? data.gpsTrips : data.updateTrips
  const unmatched = total - data.shared
  const other = gps ? 'stop updates' : 'vehicle positions'
  return total ? {
    title: num(data.shared) + ' of ' + num(total) + (total === 1 ? ' trip ID also appears in ' : ' trip IDs also appear in ') + other + ' (' + percentage(data.shared, total) + ').',
    details: num(unmatched) + (unmatched === 1 ? ' ID was' : ' IDs were') + ' missing from the other feed.',
    width: percentage(data.shared, total)
  } : {
    title: 'No distinct trip IDs in that feed.',
    details: 'We cannot measure the overlap without a trip ID.',
    width:'0%'
  }
}

export function difference(counts, day, reference) {
  const delta = counts[day] - counts[reference]
  if (day === reference) return 'Choose two different days to compare.'
  if (delta === 0) return 'Both days list ' + num(counts[day]) + ' trip entries.'
  const change = counts[reference] ? ' (' + percentage(Math.abs(delta), counts[reference]) + ')' : ''
  return days[day] + ' lists ' + num(Math.abs(delta)) + (delta > 0 ? ' more' : ' fewer') +
    (Math.abs(delta) === 1 ? ' trip entry' : ' trip entries') + change + ' than ' + days[reference] + '.'
}

export function dates(monday) {
  const first = Date.parse(monday + 'T00:00:00Z')
  return days.map((_, i) => new Date(first + i * 86400000).toISOString().slice(0,10))
}

export function check(item, hourly, now = Date.now()) {
  const errors = {pending:'Waiting for the first check.', missing:'Credential missing.', rejected:'API access rejected.',
    quota:'API limit reached.', upstream:'Source unavailable or feed timestamps out of range.', invalid:'No usable records, an unexpected format or a file above the size limit.'}
  if (!item) return 'The saved counts could not be loaded. Please retry later.'
  if (item.status !== 'ok') return (errors[item.status] || 'Source check failed.') + (item.data ?
    ' Showing the last successful snapshot.' : ' No verified snapshot is available.')
  if (now - Date.parse(item.checkedAt) > (hourly ? 4 : 42) * 3600000) return 'Check overdue. Showing the last successful snapshot.'
  return ''
}

export function change(data, day) {
  const earlier = data.previous.days[day]
  const delta = data.days[day] - earlier
  const which = days[day] + ' in ' + data.monday.slice(0,7)
  const since = ' compared with ' + data.previous.monday.slice(0,7) + '.'
  if (delta === 0) return which + ' has the same count as ' + data.previous.monday.slice(0,7) + '.'
  const share = earlier ? ' (' + percentage(Math.abs(delta), earlier) + ')' : ''
  return which + ' has ' + num(Math.abs(delta)) + (delta > 0 ? ' more' : ' fewer') +
    (Math.abs(delta) === 1 ? ' trip entry' : ' trip entries') + share + since
}
