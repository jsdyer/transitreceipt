import {boards, health, local, difference, paired, predicted, profile, select} from './model.mjs'

const el = id => document.getElementById(id)
function node(tag, text, cls) {
  const element = document.createElement(tag)
  if (text!==undefined) element.textContent = text
  if (cls) element.className = cls
  return element
}

let data, city, slot = null
const base = el('board')
const links = document.querySelectorAll('#cities a')
const minutes = i => (i*15)+'–'+((i+1)*15)+' min'
const date = iso => local(Date.parse(iso),boards[city].zone,true)

function listing(row) {
  const trip = node('div',undefined,'trip')
  trip.append(node('b',row.line),node('span',row.destination))
  function cell(label, epoch) {
    const div = node('div',undefined,'time')
    div.append(node('small',label),epoch===null ? '—' : local(epoch*1000,boards[city].zone))
    return div
  }
  const result = node('li')
  result.append(trip,cell('Scheduled',row.scheduled),cell('Estimate',predicted(row)?row.expected:null),
    node('span',difference(row),paired(row)?'difference paired':'difference'))
  return result
}

function filter() {
  const sample = data[city].sample
  const rows = select(sample,{slot,query:el('query').value,kind:el('kind').value,sort:el('sort').value})
  for (const b of el('timeline').children) b.setAttribute('aria-pressed',String(Number(b.dataset.slot)===slot))
  el('shown').textContent = (!sample.rows.length ? 'No departures in this sample.' :
    rows.length ? rows.length+' of '+sample.rows.length+' shown' : 'No matching departures') +
    (slot===null?'':' · '+minutes(slot))
  el('rows').replaceChildren(...rows.map(listing))
}

function reset() {
  slot=null
  el('query').value=''
  el('sort').value='soon'
  el('kind').value='all'
}

function chart(sample) {
  const {slots,peak,live,total} = profile(sample)
  el('coverage').textContent = total ? live+' of '+total : 'No departures'
  el('metric').textContent = total ? (total===1?'departure':'departures')+' with a real-time estimate' : 'in this saved window'
  el('timeline').replaceChildren(...slots.map(({total,live}, i) => {
    const button = node('button', minutes(i))
    button.type='button'
    button.dataset.slot=String(i)
    button.setAttribute('aria-label',minutes(i)+' · '+live+' of '+total+' with an estimate')
    const bar = node('span',undefined,'bar')
    for (const n of [live,total-live]) {
      const section = node('i')
      section.style.width=(n/peak*100)+'%'
      bar.append(section)
    }
    button.append(bar,node('b',live+' of '+total))
    button.addEventListener('click',()=>{slot = slot===i ? null : i;filter()})
    return button
  }))
}

function render() {
  const requested = new URLSearchParams(location.search).get('city')
  city = Object.hasOwn(boards,requested) ? requested : 'paris'
  for (const a of links) {
    if (a.dataset.city===city) a.setAttribute('aria-current','page')
    else a.removeAttribute('aria-current')
  }
  const info = boards[city]
  el('station').textContent=info.name
  el('scope').textContent=info.scope
  el('method').textContent=info.method
  el('provider').textContent=info.provider
  el('provider').href=info.source
  el('terms').textContent=info.terms
  el('terms').href=info.licence
  el('paris-credit').hidden=city!=='paris'
  base.hidden=true
  el('window').textContent=''
  el('rows').replaceChildren()
  reset()
  try {
    if (!data) throw new Error('No data')
    const item=data[city]
    const {warning,notes}=health(item)
    if (item?.checkedAt) notes.push('Latest check · '+date(item.checkedAt))
    const sample=item?.sample
    if (sample) {
      chart(sample)
      filter()
      const end=Date.parse(sample.issuedAt)+3600000
      el('window').textContent='Local window · '+date(sample.issuedAt)+' to '+local(end,info.zone,true)
      if (sample.checkedAt!==item.checkedAt) notes.push('Sample saved · '+date(sample.checkedAt))
      base.hidden=false
    }
    el('status').classList.toggle('warn',warning)
    el('status').textContent=notes.join(' ')
  } catch {
    el('status').classList.add('warn')
    el('status').textContent='The saved board could not be read. Try again later or open the source below.'
  }
}

for (const a of links) {
  a.addEventListener('click',ev=>{
    if (ev.button || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return
    ev.preventDefault()
    if (a.dataset.city===city) return
    history.pushState(null,'',a.href)
    render()
  })
}
window.addEventListener('popstate',render)
for (const id of ['sort','kind']) el(id).addEventListener('change',filter)
el('query').addEventListener('input',filter)
el('clear').addEventListener('click',()=>{reset();filter()})
try {
  const response=await fetch('../data/world/boards.json')
  if (response.ok) data=await response.json()
} catch { /* Show a retry message below. */ }
render()
