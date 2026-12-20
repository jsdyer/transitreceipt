import {test} from 'node:test'
import assert from 'node:assert/strict'
import {age, date, message, read, share} from '../web/swiss/model.mjs'

const now = Date.parse('2026-12-20T12:00:00Z')
const iso = offset => new Date(now+offset).toISOString()
function feed(extra = {}, envelope = {}) {
  return {fetchedAt:iso(0), truncated:false, results:[{
    issuedAt:iso(-20000), updates:1200, withStops:1199, cancelled:12, edition:'20261217', ...extra
  }], ...envelope}
}

test('stop and cancellation counts can overlap and the denominator is updates', () => {
  const row = read(feed(),now)
  assert.equal(share(row.cancelled,row.updates).label,'1%')
  assert.equal(share(row.withStops,row.updates).label,'99.9%')
  assert.equal(share(1,100000).label,'<0.1%')
  assert.equal(share(99999,100000).label,'>99.9%')
  assert.equal(age(row),'20 s')
  assert.equal(row.expires,now+30000)
})

test('a quiet feed has no shares and no invented edition', () => {
  const row = read(feed({updates:0, withStops:0, cancelled:0, edition:null}),now)
  assert.equal(row.edition,null)
  assert.deepEqual(share(row.cancelled,row.updates), {width:0,label:'—'})
  assert.equal(share(0,100).label,'0%')
})

test('bad denominators, duplicates and malformed input fail before rendering', () => {
  for (const bad of [{updates:'1200'}, {updates:1.5}, {withStops:1201}, {cancelled:-1},
      {cancelled:NaN}, {edition:23}, {edition:'\n'}, {edition:'x'.repeat(101)},
      {issuedAt:'2026-02-31T12:00:00Z'}]) assert.throws(() => read(feed(bad),now), /invalid/)
  for (const envelope of [{truncated:true},{results:[]},{results:[{},{}]},{fetchedAt:null}]) {
    assert.throws(() => read(feed({},envelope),now),/invalid/)
  }
})

test('response lifetime starts at the original fetch and handles clock differences', () => {
  assert.equal(read(feed(),now+29999).expires,now+30000)
  assert.throws(() => read(feed(),now+30000), /expired/)
  assert.throws(() => read(feed(),now-5001), /invalid/)
  assert.equal(read(feed(),now-1000).expires,now+29000)
  assert.equal(age(read(feed({issuedAt:iso(5000)}),now)), 'Feed clock ahead by 5 s')
  for (const delta of [-300001, 60001]) assert.throws(() => read(feed({issuedAt:iso(delta)}),now), /invalid/)
})

test('Swiss civil time follows the summer transition and UTC remains available', () => {
  assert.match(date(now,'Europe/Zurich'),/13:00:00/)
  assert.match(date(now,'UTC'),/12:00:00/)
  assert.match(date(Date.parse('2026-07-01T12:00Z'),'Europe/Zurich'),/14:00:00/)
})

test('diagnostics use fixed messages without echoing input', () => {
  assert.match(message('rejected'),/rejected/)
  assert.match(message('limited'),/minute/)
  assert.equal(message('whatever upstream text'),message('unavailable'))
})
