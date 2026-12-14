import {test} from 'node:test';
import assert from 'node:assert/strict';
import {pairedVisits, distribution} from '../web/errors-model.mjs';

function receipt(id, seconds, lead, timetable = 600) {
  return {id, entity:'stop', captured_at:new Date(seconds*1000).toISOString(),
    items:[{target:'trip', sequence:1, value:seconds+lead, schedule:timetable == null ? null : {value:timetable}}]};
}
const observations = {'stop|trip':{value:550}};

test('latest eligible estimate wins independent of input order, ties use ID, no hindsight', () => {
  const rows = [receipt('a',100,301), receipt('b',100,310), receipt('c',180,200),
    receipt('d',80,300), receipt('e',550,350), receipt('f',600,420)];
  for (const list of [rows, [...rows].reverse()]) {
    const {counts,pairs} = pairedVisits(list,observations,300);
    assert.deepEqual(counts,{total:1,missing:0,outside:0,unpaired:0,rows:3});
    assert.equal(pairs.length,1);
    const [v] = pairs;
    assert.equal(v.receipt.id,'b');
    assert.equal(v.prediction,140);
    assert.equal(v.timetable,-50);
    assert.equal(v.margin,-90);
    assert.ok(v.start);
  }
});

test('bands are disjoint up to and including 30 minutes', () => {
  for (const [seconds,band] of [[299,0],[300,300],[599,300],[600,600],[899,600],[900,900],[1800,900],[1801,null]]) {
    const included = [0,300,600,900].filter(b => pairedVisits([receipt('a',20,seconds)],observations,b).pairs.length);
    assert.deepEqual(included,band === null ? [] : [band]);
  }
});

test('a later sighting and a consistent schedule on the chosen row are required', () => {
  const a = receipt('a',1,400);
  assert.equal(pairedVisits([a],{},300).counts.missing,1);
  assert.equal(pairedVisits([a],observations,600).counts.outside,1);
  for (const value of [null,601]) {
    const result = pairedVisits([a,receipt('b',5,400,value)],observations,300);
    assert.equal(result.counts.unpaired,1);
    assert.deepEqual(result.pairs,[]);
  }
});

test('signed thresholds, interpolated percentiles and paired wins stay distinct', () => {
  const rows = [-181,-180,-179,-60,-59,0,59,60,179,180].map(prediction =>
    ({prediction,timetable:60,margin:60 - Math.abs(prediction),start:prediction===180}));
  const d = distribution(rows,'prediction');
  assert.deepEqual(d.bins.map(b=>b.visits.length),[2,2,1,1,1,2,1]);
  assert.equal(d.bins[6].starts,1);
  assert.deepEqual(d.closer,{prediction:3,timetable:5,tie:2});
  assert.equal(d.median,-29.5);
  assert.equal(d.q1,-149.25);
  assert.equal(d.q3,59.75);
  const timetable = distribution(rows,'timetable');
  assert.deepEqual(timetable.closer,d.closer);
  assert.equal(timetable.bins[5].visits.length,10);
  assert.equal(distribution([],'timetable').median,null);
});
