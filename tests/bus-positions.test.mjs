import test from 'node:test';
import assert from 'node:assert/strict';
import {matchPositions} from '../web/bus-positions.mjs';

const checked='2026-12-15T15:03:00Z';
const now=Date.parse(checked)/1000;
const groups=[
  {route:'555',entity:'translink:11799',code:'61717',did:'1'},
  {route:'555',entity:'translink:12066',code:'61959',did:'1'},
];
function match(...visits){return matchPositions({checked,route:'555',visits},groups);}
test('scheduled origin departures remain separate from approximate intermediate arrivals',()=>{
  const data=match(['11799','61717','1',now+60,now-120,2],
    ['12066','61959','1',now-90,now-10,1],['11799','61717','1',now+500,now,2]);
  const [origin,regular]=[...data.values()];
  assert.equal(origin.group,groups[0]);
  assert.deepEqual(origin.times.map(t=>t.seen),[now,now-120]);
  assert.equal(origin.times[0].origin,true);
  assert.deepEqual(regular.times,[{plan:now-90,seen:now-10,approximate:true,origin:false}]);
});
test('never substitute another route, stop, public code, direction or future GPS report',()=>{
  const good=['11799','61717','1',now-60,now,0];
  assert.equal(matchPositions({checked,route:'99',visits:[good]},groups).size,0);
  for(const [i,v] of ['12066','61959','0',now-7201,now+1,4].entries()){
    const row=good.slice();row[i]=v;
    assert.equal(match(row).size,0);
  }
  assert.equal(match(null,[],[...good,'extra']).size,0);
  assert.equal(matchPositions(null,groups).size,0);
});
