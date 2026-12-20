import {age, date, message, read, share} from './model.mjs'

const $ = id => document.getElementById(id)
const endpoint = 'https://coolcode-mobility-api.jeffdyer.workers.dev/swiss'
const button = $('check')
let current, timer, deadline

function status(text, warning = false) {
  $('status').textContent = text
  $('status').classList.toggle('warn', warning)
}

function clear() {
  clearTimeout(timer)
  current = null
  $('report').hidden = true
  for (const id of ['updates','withStops','cancelled','stops-share','cancelled-share',
                    'issued','fetched','age','edition','note']) $(id).textContent = ''
  for (const id of ['stops-bar','cancelled-bar']) $(id).style.width = '0%'
}

function verifyAge() {
  if (!current) return
  if (Date.now() >= current.expires || performance.now() >= deadline) {
    clear()
    status(message('expired'), true)
    return
  }
  const zone = $('zone').value
  $('issued').textContent = date(current.issued, zone)
  $('fetched').textContent = date(current.fetched, zone)
}

function show(sample) {
  current = sample
  const remaining = Math.max(0, sample.expires - Date.now())
  deadline = performance.now() + remaining
  timer = setTimeout(() => {
    clear()
    status(message('expired'), true)
  }, remaining)
  const {updates, withStops, cancelled, edition} = sample
  for (const key of ['updates','withStops','cancelled']) {
    $(key).textContent = sample[key].toLocaleString('en-CA')
  }
  for (const [key, count] of [['stops',withStops],['cancelled',cancelled]]) {
    const {label, width} = share(count, updates)
    $(key+'-share').textContent = label
    $(key+'-bar').style.width = width + '%'
  }
  $('edition').textContent = edition ?? 'Not supplied'
  $('age').textContent = age(sample)
  $('note').textContent = updates
    ? 'Both shares use all trip updates. A message can belong to both groups.'
    : 'This check contained no trip updates. A share cannot be calculated.'
  $('report').hidden = false
  status('Snapshot ready. The figures clear 30 seconds after the check.')
  verifyAge()
}

async function checkFeed() {
  if (button.disabled) return
  button.disabled = true
  clear()
  status('Checking the Swiss feed…')
  const request = new AbortController()
  const timeout = setTimeout(() => request.abort(), 20000)
  try {
    const response = await fetch(endpoint, {credentials:'omit', referrerPolicy:'no-referrer',
      cache:'no-store', redirect:'error', signal:request.signal})
    const data = await response.json()
    if (!response.ok) {
      status(message(data?.error?.code), true)
      return
    }
    show(read(data))
  } catch (error) {
    clear()
    status(message(error?.message), true)
  } finally {
    clearTimeout(timeout)
    button.disabled = false
    button.textContent = 'Check again'
  }
}

button.addEventListener('click', checkFeed)
$('zone').addEventListener('change', verifyAge)
document.addEventListener('visibilitychange', verifyAge)
window.addEventListener('pageshow', verifyAge)
button.disabled = false
