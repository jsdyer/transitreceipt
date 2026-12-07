import test from 'node:test';
import assert from 'node:assert/strict';
import {matchRows,statistics,csv} from '../web/model.mjs';
const receipt={entity:'x',captured_at:'2026-11-22T00:00:00Z',items:[{target:'2026-11-22T01:00:00Z',value:3}]};
test('missing and suspect gauge observations never become zero errors',()=>{assert.equal(matchRows(receipt,{},'tide')[0].error,null);assert.equal(matchRows(receipt,{'x|2026-11-22T01:00:00Z':{value:2,quality:'3'}},'tide')[0].error,null);});
test('exact station and timestamp matching with forecast-minus-observation sign',()=>{const rows=matchRows(receipt,{'x|2026-11-22T01:00:00Z':{value:2,quality:'1'},'y|2026-11-22T01:00:00Z':{value:100,quality:'1'}},'tide');assert.equal(rows[0].error,1);assert.equal(rows[0].lead,1);assert.equal(statistics(rows).mae,1);});
test('transit requires later sightings and reports minutes after prediction',()=>{const r={entity:'bus',captured_at:'2026-11-22T00:00:00Z',items:[{target:'trip|date|stop',target_time:'2026-11-22T00:05:00Z',value:Date.parse('2026-11-22T00:05:00Z')/1000}]};assert.equal(matchRows(r,{'bus|trip|date|stop':{value:Date.parse('2026-11-21T23:59:00Z')/1000}},'transit')[0].error,null);assert.equal(matchRows(r,{'bus|trip|date|stop':{value:Date.parse('2026-11-22T00:07:00Z')/1000}},'transit')[0].error,2);});
test('scores exclude unmatched points and keep signed bias distinct from MAE',()=>{assert.deepEqual(statistics([{error:2},{error:-4},{error:null}]),{count:2,total:3,mae:3,bias:-1});assert.equal(statistics([]).mae,null);});
test('historical issues use source issue time, never a negative retrieval lead',()=>{const r={...receipt,issued_at:'2026-11-21T01:00:00Z',captured_at:'2026-11-23T00:00:00Z',provenance:'published_archive'};assert.equal(matchRows(r,{},'grid')[0].lead,24);});
test('CSV escapes source labels and keeps missing observations empty',()=>{const value=csv([{target:'x',label:'a,"b"',value:3,observed:null}]);assert.match(value,/"a,""b"""/);assert.ok(!value.includes('undefined'));});

import {comparisons} from '../web/model.mjs';
test('a perfect forecast can still be late against the timetable',()=>{
  const p={value:422,schedule:{value:300}};
  const history=[{s:{captured_at:'1970-01-01T00:01:00Z'},p}];
  assert.deepEqual(comparisons(history,p,422).map(r=>r.seconds),[122,0]);
  assert.deepEqual(comparisons(history,p,null).map(r=>r.seconds),[122]);
  assert.deepEqual(comparisons(history,p,240).map(r=>r.seconds),[-60,-182]);
  assert.deepEqual(comparisons([{...history[0],p:{value:422}}],{},null),[]);
});
test('a missing sighting leaves the timetable outcome empty in CSV',()=>{
  const result=csv([{value:390,observed:null,schedule:{value:300,approximate:false,source:{}}}],'transit');
  assert.ok(result.includes('sighting_minus_timetable_min'));
  assert.ok(result.includes('"1.5","","false"'));
});

import {timing,observedVisits} from '../web/model.mjs';
test('zero is evidence of an exact match only when timing is known',()=>{
  assert.equal(timing(null),'Unknown');
  assert.equal(timing(0),'Exact match (0 min)');
  assert.equal(timing(24),'24 sec late');
  assert.equal(timing(-63),'1 min 3 sec early');
});
test('one observed visit per trip, excluding missing and conflicting schedules',()=>{
  const t=Date.parse('2026-11-22T12:00:00Z')/1000;
  const row={entity:'a',captured_at:'2026-11-22T11:58:00Z',items:[{target:'trip',schedule:{value:t}}]};
  const evidence={'a|trip':{value:t}};
  assert.deepEqual(observedVisits([row],{}),[]);
  assert.deepEqual(observedVisits([row,row],evidence).map(v=>v.seconds),[0]);
  assert.deepEqual(observedVisits([row,{...row,items:[{target:'trip',schedule:{value:t+30}}]}],evidence),[]);
});

import {visitClocks,visitSummary,relativeTime} from '../web/model.mjs';
test('a terminal sighting can precede schedule while the arrival forecast follows it',()=>{
  const p={schedule:{value:372},value:424};
  assert.deepEqual(visitClocks(p,0).map(r=>r.offset),[0,52,-372]);
  assert.equal(relativeTime(-372),'6 min 12 sec before schedule');
  assert.equal(relativeTime(52),'52 sec after schedule');
  assert.match(visitSummary(p,0),/sighting before.*arrival after/);
  assert.equal(visitClocks(p,null)[2].offset,null);
  assert.match(visitSummary(p,null),/No matching sighting/);
  assert.match(visitSummary(p,372),/at the scheduled time/);
  assert.deepEqual(visitClocks({value:424},0).map(r=>r.offset),[null,null,null]);
  assert.match(visitSummary({value:424},0),/no matching timetable/);
});

import {sightingBand} from '../web/model.mjs';
test('personal windows include both boundaries',()=>{
  assert.deepEqual([-301,-300,0,300,301].map(s=>sightingBand(s,5)),['early','within','within','within','late']);
  assert.equal(sightingBand(-1,0),'early');
});
