import test from 'node:test'
import assert from 'node:assert/strict'
import {overlap,change,difference,dates,check} from '../web/networks/model.mjs'

test('overlap counts shared IDs from either perspective and leaves zero unmeasured',()=>{
  const data={gpsTrips:4,updateTrips:3,shared:2}
  assert.equal(overlap(data,'gps').width,'50%')
  assert.equal(overlap(data,'updates').width,'66.7%')
  assert.match(overlap(data,'updates').details,/^1 ID was/)
  assert.match(overlap({gpsTrips:0,updateTrips:3,shared:0},'gps').title,/No distinct/)
})
test('service date labels span a new year and use Monday at index zero',()=>{
  assert.equal(dates('2026-12-28')[6],'2027-01-03')
  assert.match(difference([4,6],0,1),/2 fewer trip entries \(33.3%\)/)
  assert.equal(difference([0,4],1,0),'Tuesday lists 4 more trip entries than Monday.')
  assert.match(difference([4,4],1,0),/Both days/)
  assert.match(difference([5],0,0),/different days/)
})
test('cached counts never hide a rejected key or an overdue collector',()=>{
  const item={data:{},checkedAt:'2026-12-19T00:00:00Z',status:'ok'}
  const now = Date.parse('2026-12-19T05:00:00Z')
  assert.equal(check(item,false,now),'')
  assert.match(check(item,true,now),/overdue/)
  assert.match(check({...item,status:'rejected'},false,now),/access rejected.+last successful/)
  assert.match(check({...item,status:'quota',data:null},false,now),/No verified snapshot/)
  assert.match(check(null,false),/could not be loaded/)
})

test('monthly comparisons use the earlier week as the baseline',()=>{
  const data={monday:'2026-11-09',days:[4,0,3],previous:{monday:'2026-10-12',days:[0,4,3]}}
  assert.match(change(data,0),/4 more trip entries compared with 2026-10/)
  assert.match(change(data,1),/4 fewer trip entries \(100%\)/)
  assert.match(change(data,2),/same count/)
})
