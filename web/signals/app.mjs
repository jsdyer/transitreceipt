import {cities, health, local, num, recentWindow, share, summary} from './model.mjs'

const el = id => document.getElementById(id)
const data = JSON.parse(el('signals-data').textContent)
const base = el('base')

function selected() {
  const city = new URLSearchParams(location.search).get('city')
  return Object.hasOwn(cities, city) ? city : 'auckland'
}

function network(city, info) {
  const link = document.createElement('a')
  link.href = '?city=' + city
  link.dataset.city = city
  for (const [type, text] of Object.entries({name:info.name, scope:info.scope, share:'', track:'', date:'', warning:''})) {
    const span = document.createElement('span')
    span.className = type
    span.textContent = text
    link.append(span)
  }
  link.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button) return
    event.preventDefault()
    if (city !== selected()) history.pushState(null, '', link.href)
    render()
  })
  el('cities').append(link)
  return link
}

const links = Object.entries(cities).map(([city, info]) => network(city, info))

function render() {
  const current = selected()
  for (const link of links) {
    const key = link.dataset.city
    const item = data[key]
    const {label, width} = share(item?.sample, base.value)
    const {badge} = health(item)
    if (key === current) link.setAttribute('aria-current', 'true')
    else link.removeAttribute('aria-current')
    link.querySelector('.share').textContent = label
    link.querySelector('.track').style.setProperty('--width', width + '%')
    link.querySelector('.date').textContent = item?.sample ? local(item.sample.checkedAt, cities[key].zone, true) : ''
    link.querySelector('.warning').textContent = badge
  }
  const {name, scope, provider, zone, url} = cities[current]
  const item = data[current]
  const {warning, message} = health(item)
  const s = item?.sample
  el('city-name').textContent = name
  el('source').href = url
  el('source').textContent = 'Source · ' + provider
  el('status').classList.toggle('warn', warning)
  el('status').textContent = scope + ' · ' + message +
    (warning && item?.checkedAt ? ' Latest check ' + local(item.checkedAt, zone) + '.' : '')
  el('stages').hidden = !s
  if (!s) {
    for (const id of ['summary','total','located','timed','recent','excluded','issued','collected','window']) el(id).textContent = ''
    return
  }
  el('summary').textContent = summary(s, base.value)
  for (const key of ['total','located','timed','recent']) {
    el(key).textContent = num(s[key])
    el(key).parentElement.classList.toggle('base', key === (base.value === 'timed' ? 'timed' : 'total'))
  }
  el('excluded').textContent = [
    num(s.total - s.located) + ' without usable coordinates',
    num(s.located - s.timed) + ' without a usable time',
    num(s.timed - s.recent) + ' outside the window'
  ].join(' · ')
  el('issued').textContent = s.issuedAt ? 'Feed issued ' + local(s.issuedAt, zone) : 'No issue time supplied. Using collection time.'
  el('collected').textContent = 'Collected ' + local(s.checkedAt, zone)
  el('window').textContent = recentWindow(s, zone)
}

base.addEventListener('change', render)
window.addEventListener('popstate', render)
render()
