export const cities = {
  montevideo: {name:'Montevideo', scope:'Bus reports', zone:'America/Montevideo',
    provider:'Intendencia de Montevideo · Servicios de Transporte Público', url:'https://api.montevideo.gub.uy/apidocs/publictransport'},
  saopaulo: {name:'São Paulo', scope:'SPTrans buses', zone:'America/Sao_Paulo',
    provider:'SPTrans · Olho Vivo', url:'https://www.sptrans.com.br/desenvolvedores/api-do-olho-vivo-guia-de-referencia/documentacao-api/'},

  auckland: {name:'Auckland', scope:'Buses, trains and ferries', zone:'Pacific/Auckland',
    provider:'Auckland Transport', url:'https://at.govt.nz/about-us/at-data-sources/'},
  prague: {name:'Prague', scope:'PID network', zone:'Europe/Prague',
    provider:'Golemio · Prague Integrated Transport', url:'https://api.golemio.cz/pid/docs/openapi/'},
  washington: {name:'Washington, DC', scope:'Metrobus', zone:'America/New_York',
    provider:'WMATA', url:'https://developer.wmata.com/'},
  sydney: {name:'NSW buses', scope:'Sydney time', zone:'Australia/Sydney',
    provider:'Transport for NSW', url:'https://opendata.transport.nsw.gov.au/datalicence'}
}

export const num = value => value.toLocaleString('en-CA')
export function local(iso, zone, brief = false) {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone:zone, month:'short', day:'numeric', hour:'2-digit', minute:'2-digit',
    ...(brief ? {} : {year:'numeric', second:'2-digit', timeZoneName:'shortOffset'})
  }).format(new Date(iso))
}

export function recentWindow(sample, zone) {
  const reference = Date.parse(sample.issuedAt ?? sample.checkedAt)
  const clock = new Intl.DateTimeFormat('en-GB', {
    timeZone:zone, day:'numeric', month:'short', hour:'2-digit', minute:'2-digit', second:'2-digit'
  })
  return 'Recent readings · ' + clock.formatRange(reference - 300000, reference + 60000) +
    ' local time, including one minute for clock differences.'
}

export function share(sample, base) {
  const denominator = base === 'timed' ? sample?.timed : sample?.total
  if (!denominator) return {label:'—', width:0, denominator}
  const width = 100 * sample.recent / denominator
  const label = width > 0 && width < 0.05 ? '<0.1%' :
    width < 100 && width >= 99.95 ? '>99.9%' : Number(width.toFixed(1)) + '%'
  return {label, width, denominator}
}

const messages = {
  pending:'Waiting for the first check.',
  missing:'A credential is missing.',
  rejected:'The provider rejected API access.',
  quota:'The provider’s request limit was reached.',
  upstream:'The source was unavailable or the feed time was out of range.',
  invalid:'The response could not be verified.'
}

export function health(item, now = Date.now()) {
  const sample = item?.sample
  const failed = item?.status !== 'ok'
  const overdue = !!sample && now - Date.parse(sample.checkedAt) > 4 * 3600000
  const reason = failed ? messages[item?.status ?? 'pending'] ?? 'The check failed.' : ''
  if (!sample) return {warning:true, badge:'No sample', message:(reason + ' No verified snapshot is available.').trim()}
  if (failed || overdue) return {
    warning:true, badge:failed ? 'Previous sample' : 'Overdue',
    message:(reason + (overdue ? ' Sample over four hours old.' : '') + ' Showing the last successful snapshot.').trim()
  }
  return {warning:false, badge:'', message:'Saved snapshot.'}
}

export function summary(sample, base) {
  const {denominator, label} = share(sample, base)
  if (!sample.total) return 'The feed contained no position reports in this check.'
  if (!denominator) return 'No timed positions were available to calculate a share.'
  const unit = base === 'timed' ? 'timed positions' : 'reports'
  return 'Recent positions · ' + num(sample.recent) + ' of ' + num(denominator) + ' ' +
    (denominator === 1 ? unit.slice(0,-1) : unit) + ' (' + label + ')'
}
