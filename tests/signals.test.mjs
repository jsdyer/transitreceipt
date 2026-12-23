import test from 'node:test'
import assert from 'node:assert/strict'
import {cities, health, local, recentWindow, share, summary} from '../web/signals/model.mjs'

const checkedAt = '2026-12-19T23:50:00Z'
const sample = {checkedAt, total:90, located:72, timed:60, recent:45}

test('changing the denominator keeps the same recent positions', () => {
  assert.deepEqual(share(sample, 'all'), {label:'50%', width:50, denominator:90})
  assert.deepEqual(share(sample, 'timed'), {label:'75%', width:75, denominator:60})
  assert.match(summary(sample, 'all'), /45 of 90 reports/)
  assert.match(summary(sample, 'timed'), /45 of 60 timed positions/)
})

test('zero, missing time and an empty feed have different meanings', () => {
  const item = {...sample, timed:0, recent:0}
  assert.equal(share(item, 'all').label, '0%')
  assert.equal(share(item, 'timed').label, '—')
  assert.match(summary(item, 'timed'), /No timed/)
  assert.match(summary({...item, total:0, located:0}, 'all'), /no position reports/)
  assert.equal(share(null, 'all').label, '—')
  assert.equal(share(undefined, 'timed').label, '—')
})

test('rounding cannot turn a tiny share into zero or a partial share into 100%', () => {
  const label = recent => share({recent, total:4000}, 'all').label
  assert.equal(label(0), '0%')
  assert.equal(label(1), '<0.1%')
  assert.equal(label(3999), '>99.9%')
  assert.equal(label(4000), '100%')
})

test('saved counts never conceal a rejected or overdue latest check', () => {
  const now = Date.parse(checkedAt)
  const ok = {status:'ok', checkedAt, sample}
  assert.equal(health(ok, now).warning, false)
  assert.equal(health(ok, now + 5*3600000).badge, 'Overdue')
  const rejected = {...ok, status:'rejected'}
  assert.match(health(rejected, now).message, /rejected.+last successful/)
  assert.match(health(rejected, now + 5*3600000).message, /rejected.+over four hours old/)
  for (const status of ['pending', 'rejected', 'missing', 'quota', 'invalid', 'upstream']) {
    const result = health({status, sample:null}, now)
    assert.equal(result.warning, true)
    assert.match(result.message, /No verified snapshot/)
  }
})

test('local dates use the network’s time zone and seasonal clock changes', () => {
  assert.match(local(checkedAt, cities.montevideo.zone), /19 Dec 2026.*20:50/)
  assert.match(local(checkedAt, cities.auckland.zone), /20 Dec 2026.*12:50/)
  assert.match(local(checkedAt, cities.sydney.zone), /20 Dec 2026.*10:50/)
  assert.match(local(checkedAt, cities.prague.zone), /20 Dec 2026.*00:50/)
  assert.match(local(checkedAt, cities.washington.zone), /19 Dec 2026.*18:50/)
  assert.match(local('2026-06-19T23:50:00Z', cities.washington.zone), /19 Jun 2026.*19:50/)
})

test('the local reporting window uses the check when the issue time is absent, including midnight', () => {
  const checkedAt = '2026-12-20T03:01:00Z'
  assert.match(recentWindow({issuedAt:null, checkedAt}, cities.montevideo.zone),
    /19 Dec.*23:56:00.*20 Dec.*00:02:00/)
  assert.match(recentWindow({issuedAt:'2026-12-20T02:55:00Z', checkedAt}, cities.saopaulo.zone),
    /23:50:00.*23:56:00/)
})
