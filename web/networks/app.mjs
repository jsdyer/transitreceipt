import {overlap, change, difference, dates, days, check, num} from './model.mjs'
const el = id => document.getElementById(id)
const text = (id, value) => { el(id).textContent = value }
const names = new Map([['go','GO Transit'],['ottawa','OC Transpo'],['bay','511 Bay Area'],['gotland','Gotland']])
const params = new URLSearchParams(location.search)
const source = names.has(params.get('source')) ? params.get('source') : 'go'
const hourly = source === 'go' || source === 'ottawa'
const eastern = new Intl.DateTimeFormat('en-CA', {timeZone:'America/Toronto', year:'numeric', month:'short', day:'numeric', hour:'numeric', minute:'numeric', second:'numeric', timeZoneName:'short'})
const utc = iso => iso?.replace('T',' ').replace('Z',' UTC')
el(source).setAttribute('aria-current','page')
text('type', names.get(source) + (hourly ? ' · Saved trip reports' : ' · Historical timetable'))
text('question', hourly ? 'Which trips show up in both feeds?' : 'How does service change over a week?')

function bind(ids, fn) {
  const update = () => {
    const values = ids.map(id => el(id).value)
    const query = new URLSearchParams({source})
    ids.forEach((id,i) => query.set(id,values[i]))
    history.replaceState(null,'','?' + query)
    fn(...values)
  }
  for (const id of ids) {
    if ([...el(id).options].some(o => o.value === params.get(id))) el(id).value = params.get(id)
    el(id).addEventListener('change', update)
  }
  update()
}

function reports(data) {
  el('reports').hidden = false
  bind(['base'], base => {
    const result = overlap(data,base)
    text('overlap',result.title)
    text('unmatched',result.details)
    el('shared').style.width = result.width
  })
  for (const [id,feed,trips] of [['gps',data.positions,data.gpsTrips],['update',data.updates,data.updateTrips]]) {
    text(id+'-count',num(trips) + (trips === 1 ? ' trip ID' : ' trip IDs'))
    text(id+'-time',num(feed.reports) + (feed.reports === 1 ? ' report' : ' reports') + ' · Issued ' + eastern.format(feed.issued * 1000))
  }
  text('rules','We count distinct trip IDs in vehicle reports with Ontario-area coordinates and trip updates with at least one stop entry. A repeated ID counts once per feed. Some reports have no trip ID. Feeds must be no more than 20 minutes old and issued within 10 minutes of one another.')
  text('limits','We check roughly hourly. We compare only the trip ID, without checking the service date, stop, route or vehicle. The feeds may describe different runs using the same ID. The counts cover the saved sample only.')
}

function schedule(data) {
  el('schedule').hidden = false
  const datesOfWeek = dates(data.monday)
  text('period',datesOfWeek[0] + ' to ' + datesOfWeek[6] + ' · local service dates')
  const max = Math.max(...data.days)
  for (const [i,day] of days.entries()) {
    for (const id of ['day','reference']) el(id).add(new Option(day,String(i)))
    const row = document.createElement('li')
    const label = document.createElement('span')
    label.textContent = day.slice(0,3) + ' ' + datesOfWeek[i].slice(5)
    const bar = document.createElement('div')
    bar.style.width = 100 * data.days[i] / max + '%'
    const count = document.createElement('b')
    count.textContent = num(data.days[i])
    row.append(label,bar,count)
    el('week').append(row)
  }
  if (data.previous) {
    el('monthly').hidden = false
    text('earlier',data.previous.monday)
    text('later',data.monday)
    for (const [i,day] of days.entries()) {
      const tr = document.createElement('tr')
      const th = document.createElement('th')
      th.scope = 'row'
      th.textContent = day.slice(0,3)
      tr.append(th)
      for (const count of [data.previous.days[i],data.days[i]]) {
        const td = document.createElement('td')
        td.textContent = num(count)
        tr.append(td)
      }
      el('compare').append(tr)
    }
  }
  el('day').value = '6'
  el('reference').value = '2'
  bind(['day','reference'], (day,reference) => {
    text('difference',difference(data.days,+day,+reference))
    if (data.previous) {
      text('change',change(data,+day))
      Array.from(el('compare').children).forEach((tr,i) => tr.classList.toggle('focus', i === +day))
    }
    Array.from(el('week').children).forEach((row,i) => {
      row.classList.toggle('focus', i === +day)
      row.classList.toggle('reference', i === +reference)
    })
  })
  const sample = source === 'bay' ?
    'We look for the latest two available monthly editions among the previous three months. Each week starts on the second Monday.' :
    'We take the week starting on the second Monday of the previous month.'
  text('rules',sample + ' We check daily. Each trip in trips.txt counts once per active service day, after calendar exceptions. We do not expand frequency-based entries into departures.')
  text('limits','A zero may reflect a gap in the archive. Holidays can change the pattern. The displayed week comes from an edition with ' + num(data.templates) + ' trip IDs across all dates. ' +
    (source === 'bay' ? 'Source edition · 511.org regional feed RG for ' + data.monday.slice(0,7) : 'Source edition · Trafiklab KoDa Gotland for ' + data.monday) + '.')
}

async function load() {
  let item
  try {
    const response = await fetch('../data/world/networks.json',{cache:'no-cache'})
    if (!response.ok) throw Error()
    item = (await response.json()).sources[source]
  } catch { item = null }
  const warning = check(item,hourly)
  el('status').classList.toggle('warn',Boolean(warning))
  text('status',(warning || 'Check passed.') + (item?.checkedAt ? ' Last attempt ' + utc(item.checkedAt) + '.' : ''))
  if (!item?.data) return
  el('method').hidden = false
  text('saved','Snapshot collected ' + utc(item.lastSuccessAt))
  if (hourly) reports(item.data)
  else schedule(item.data)
}
load()
