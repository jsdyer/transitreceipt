import test from 'node:test';
import assert from 'node:assert/strict';
import {networkSummary} from '../web/network-samples.mjs';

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
