import {test} from 'node:test';
import assert from 'node:assert/strict';
import {validate,warning,bin,delta,select,clock} from '../web/sweden/model.mjs';

const checkedAt='2026-12-19T12:01:00Z',issuedAt='2026-12-19T12:00:00Z';
const source={status:'ok',checkedAt,lastSuccessAt:checkedAt};
const t=Date.parse(issuedAt)/1000;
const rows=[{route:'1',stop:'Årsta',towards:'Uppsala',scheduled:t+300,forecast:t+400,delay:100},
  {route:'12',stop:'Södra',towards:'Gränby',scheduled:t+800,forecast:t+300,delay:-500}];
const sample={operator:'ul',issuedAt,checkedAt,updates:4,cancelled:1,matched:2,rows};
const doc={checkedAt,sources:{static:source,realtime:source},issue:null,sample};

test('Saved UL sample keeps cancellations and unknowns distinct',()=>{
  assert.equal(validate(doc),doc);
  for(const fields of [{matched:1},{cancelled:3},{operator:'sl'},{issuedAt:'2026-02-30T12:00:00Z'},
    {rows:[rows[0],{...rows[1],delay:50}]},{rows:[rows[0],{...rows[1],forecast:t-1,delay:-801}]}]){
    assert.throws(()=>validate({...doc,sample:{...sample,...fields}}));
  }
  assert.throws(()=>validate({...doc,sources:{static:{...source,status:'constructor'},realtime:source}}));
});

test('Retained evidence and stale checks are labelled independently',()=>{
  const now=Date.parse(checkedAt)+42*3600000;
  assert.equal(warning(doc,now),'');
  assert.match(warning(doc,now+1),/over 42 hours/);
  const next='2026-12-20T12:01:00Z';
  const failure=validate({...doc,checkedAt:next,sources:{
    static:{status:'ok',checkedAt:next,lastSuccessAt:next},
    realtime:{status:'rejected',checkedAt:next,lastSuccessAt:checkedAt}
  }});
  assert.throws(()=>validate({...doc,sample:null}));
  assert.throws(()=>validate({...doc,sample:{...sample,issuedAt:'2026-12-19T11:55:59Z'}}));
  assert.match(warning(failure,now),/Trip updates · API access rejected.*earlier verified/);
  assert.match(warning({...doc,issue:'unmatched',sample:null},now),/No usable timetable matches.*No verified sample/);
});

test('Signed differences keep exact minute boundaries',()=>{
  assert.deepEqual([-300,-299,-60,-59,0,59,60,299,300].map(bin),[0,1,1,2,2,2,3,3,4]);
  assert.equal(delta(0),'As scheduled');
  assert.equal(delta(-60),'1m earlier');
  assert.equal(delta(321),'5m 21s later');
});

test('Search, delay ranges and sorting preserve full route counts',()=>{
  assert.deepEqual(select(rows,{search:'sodra granBY'}).ordered,[rows[1]]);
  assert.deepEqual(select(rows,{route:'1'}).ordered,[rows[0]]);
  const {totals,ordered}=select(rows,{bucket:0});
  assert.deepEqual(totals,[1,0,0,1,0]);
  assert.deepEqual(ordered,[rows[1]]);
  assert.deepEqual(select(rows,{sort:'change'}).ordered,[rows[1],rows[0]]);
  assert.equal(rows[0].route,'1');
});

test('Stockholm clocks respect midnight, standard and summer time',()=>{
  assert.equal(clock(t).time,'13:00:00');
  assert.equal(clock(Date.parse('2026-06-19T22:00:00Z')/1000).day,'20 Jun 2026');
});
