import test from 'node:test';
import assert from 'node:assert/strict';
import {availableMonths,departureResult,estimatedGap,reportMeaning} from '../web/rider-model.mjs';

const winnipeg={
  days:[[1,3,2],[0,1,1],[0,0,0]],
  routes:{22:['Portage',[1,3,0]],28:['Stafford',[0,1,3]]}
};
const data={rows:[
  {month:'2024-01',edmonton:0},
  {month:'2024-02',edmonton:81.37,winnipeg},
  {month:'2024-03',edmonton:null,winnipeg:{days:[[0,0,0]],routes:{}}}
]};

test('only months with usable records for this city appear, including a published 0%',()=>{
  assert.deepEqual(availableMonths(data,'winnipeg').map(r=>r.month),['2024-02']);
  const edmonton=availableMonths(data,'edmonton');
  assert.deepEqual(edmonton.map(r=>r.month),['2024-02','2024-01']);
  assert.deepEqual(departureResult(edmonton[0],'edmonton'),{rate:81.37,split:null});
  assert.equal(departureResult(edmonton[1],'edmonton').rate,0);
  for(const agency of ['halifax','translink']){
    assert.deepEqual(availableMonths(data,agency),[]);
    assert.equal(departureResult(edmonton[0],agency),null);
  }
});

test('Winnipeg counts departures, filters routes, flags partial months and never guesses a missing route',()=>{
  const [row]=availableMonths(data,'winnipeg');
  const v=departureResult(row,'winnipeg');
  assert.equal(v.rate,50);
  assert.equal(v.split.total,8);
  assert.deepEqual(v.split.counts,[1,4,3]);
  assert.equal(v.days,2);
  assert.equal(v.monthDays,29);
  assert.equal(departureResult(row,'winnipeg','22').rate,75);
  assert.equal(departureResult(row,'winnipeg','555'),null);
  assert.equal(departureResult(row,'winnipeg','toString'),null);
});

test('the estimate gap is independent of vehicle reports and never claims an arrival',()=>{
  const gap=n=>estimatedGap({value:100+n,schedule:{value:100}});
  assert.match(gap(21),/estimate was 21 seconds later than the timetable/);
  assert.match(gap(21),/don’t know when the bus actually arrived/);
  assert.match(gap(-61),/1 minute and 1 second earlier/);
  assert.match(gap(0),/does not confirm/);
  assert.equal(estimatedGap({value:100}),null);
  assert.equal(estimatedGap({value:null,schedule:{value:100}}),null);
});

test('only later reports can say the bus was nearby or stopped',()=>{
  const saved={captured_at:'2026-12-10T13:58:14Z'};
  const when=Date.parse(saved.captured_at)/1000;
  const kind=(method,dt=1)=>reportMeaning({method,value:when+dt},saved);
  assert.equal(reportMeaning(undefined,saved),'unknown');
  assert.equal(kind('Reported at stop',-1),'unknown');
  assert.equal(kind('Reported at stop',0),'unknown');
  assert.equal(kind('Reported at stop'),'stopped');
  assert.equal(kind('GPS encounter'),'near');
  assert.equal(kind('Future observation type'),'unknown');
});
