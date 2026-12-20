import {test} from 'node:test'
import assert from 'node:assert/strict'
import {boards,health,local,profile,select,difference,interval,predicted} from '../web/boards/model.mjs'

const issuedAt='2026-12-20T09:00:00Z'
const start=Date.parse(issuedAt)/1000
const estimate={line:'M4',destination:'Porte de Clignancourt',realtime:true,scheduled:null,expected:start+899}
const schedule={line:'12',destination:'Mölndal',realtime:false,scheduled:start+900,expected:null}
const early={line:'2',destination:'Landvetter',realtime:true,scheduled:start+1845,expected:start+1800}
const late={line:'3',destination:'Partille',realtime:true,scheduled:start+3500,expected:start+3600}
const sample={issuedAt,checkedAt:issuedAt,rows:[late,estimate,early,schedule]}

test('the chart and individual times agree at quarter-hour boundaries and the inclusive hour end',()=>{
  const {slots,live,total,peak}=profile(sample)
  assert.equal(live,3)
  assert.equal(total,4)
  assert.equal(peak,1)
  assert.deepEqual(slots.map(s=>s.live),[1,0,1,1])
  for (const [slot,row] of [estimate,schedule,early,late].entries()) {
    assert.equal(interval(row,start),slot)
    assert.deepEqual(select(sample,{slot}),[row])
  }
  for (const offset of [-1,3601]) assert.throws(()=>interval({...early,expected:start+offset},start))
})

test('estimates without a schedule and schedules without an estimate cannot imply a zero difference',()=>{
  assert.equal(difference(estimate),'Estimate only')
  assert.equal(difference(schedule),'Schedule only')
  assert.equal(difference(early),'45s earlier')
  assert.equal(difference(late),'1m 40s later')
  assert.equal(difference({...late,expected:late.scheduled}),'Same time')
  assert.equal(predicted({...schedule,expected:schedule.scheduled}),false)
  assert.equal(predicted({...schedule,realtime:true}),false)
  assert.deepEqual(select(sample,{kind:'paired'}),[early,late])
  assert.deepEqual(select(sample,{kind:'other'}),[schedule])
  assert.deepEqual(select(sample,{kind:'realtime'}),[estimate,early,late])
})

test('search ignores accents, sorting compares numeric lines, and the saved list remains unchanged',()=>{
  assert.deepEqual(select(sample,{query:'molndal'}),[schedule])
  assert.deepEqual(select(sample,{query:'M4',kind:'other'}),[])
  assert.deepEqual(select(sample,{sort:'difference'}),[late,early,estimate,schedule])
  assert.deepEqual(select(sample,{sort:'line'}),[early,late,schedule,estimate])
  assert.deepEqual(sample.rows,[late,estimate,early,schedule])
})

test('an empty board, a failed first check and an older sample have different states',()=>{
  const quiet={status:'ok',sample:{...sample,rows:[]}}
  assert.equal(profile(quiet.sample).total,0)
  assert.equal(health(quiet,(start+4*3600)*1000).warning,false)
  assert.match(health(quiet,(start+4*3600+1)*1000).notes.join(' '),/four hours/)
  assert.match(health({status:'rejected',sample:null}).notes.join(' '),/rejected.*No verified/)
  assert.match(health({status:'quota',sample},start*1000).notes.join(' '),/limit.*last successful/)
})

test('local board dates follow midnight and distinguish the repeated autumn hour',()=>{
  for (const {zone} of Object.values(boards)) {
    assert.match(local(Date.parse('2026-12-19T23:30:00Z'),zone,true),/20 Dec 2026.*00:30:00/)
    const times=['00','01'].map(h=>local(Date.parse('2026-10-25T'+h+':45:00Z'),zone,true))
    assert.ok(times.every(t=>t.includes('02:45:00')))
    assert.notEqual(times[0],times[1])
  }
})
