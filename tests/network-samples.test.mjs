import test from 'node:test';
import assert from 'node:assert/strict';
import {networkSummary,routeDays} from '../web/network-samples.mjs';

test('route comparisons preserve frequency of windows across days and normalize GTFS numbers', () => {
  const data = {days:{
    '2026-12-15':{'99':[2,2,8,1]},
    '2026-12-13':{'99':[1,1,2,3],R5:[1,0,1,1]},
    '2026-12-12':{R5:[3,0,4,0]}
  }};
  assert.deepEqual(networkSummary(data,'099'),
    {windows:3,earlier:3,steady:10,later:4,total:17,from:'2026-12-13',to:'2026-12-15'});
  assert.deepEqual(networkSummary(data,'R5'),
    {windows:4,earlier:0,steady:5,later:1,total:6,from:'2026-12-12',to:'2026-12-13'});
});

test('no comparisons are shown when unavailable, corrupt or unrelated', () => {
  assert.equal(networkSummary(null, '99'),null);
  assert.equal(networkSummary({days:{}},'555'),null);
  for (const row of [[1,1,-1,2],[1,2],[1,2,3,'1'],[3,1,0,0]]) {
    const data={days:{'2026-12-15':{'99':row}}};
    assert.equal(networkSummary(data,'99'),null);
    assert.equal(networkSummary(data,'555'),null);
  }
});

test('newest checks use the selected route’s local date, even if another route was checked later', () => {
  const data={days:{
    '2026-12-14':{'99':[22,57,1880,459]},
    '2026-12-16':{R5:[1,0,1,0]},
    '2026-12-15':{'99':[4,0,65,36]}
  }};
  assert.deepEqual(routeDays(data,'099'),[
    {date:'2026-12-15',windows:4,earlier:0,steady:65,later:36,total:101},
    {date:'2026-12-14',windows:22,earlier:57,steady:1880,later:459,total:2396}
  ]);
  assert.equal(networkSummary(data,'99').total,2497);
  assert.deepEqual(routeDays(data,'999'),[]);
  for (const date of ['2026-12-32','2026-02-30','yesterday']) {
    assert.deepEqual(routeDays({days:{[date]:{'99':[1,1,0,0]}}},'99'),[]);
  }
  data.days['2026-12-15']['99']=[3,0,0,1];
  assert.equal(networkSummary(data,'99'),null);
});
