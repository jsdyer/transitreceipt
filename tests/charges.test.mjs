import test from 'node:test';
import assert from 'node:assert/strict';
import {quote,presets} from '../web/development-charges/model.mjs';

test('published examples and threshold use integer cents',()=>{
 assert.deepEqual(quote(...presets.shops),{unit:177400,rate:144,housing:17740000,other:1440000,total:19180000,small:false});
 assert.equal(quote(...presets.small).total,0);
 assert.equal(quote(...presets.larger).total,17740000);
 assert.equal(quote(...presets.industry).total,5100000);
 assert.equal(quote('apt',1,29.01,'office',0).total,177400);
 assert.equal(quote('apt',1,29,'office',1).total,116);
});
test('one dwelling and one square foot, excluding unused fields',()=>{
 for(const [type,fee] of Object.entries({town:283700,duplex:283700,house:341600,lane:0}))
  assert.equal(quote(type,1,NaN,'office',0).total,fee);
 for(const [use,fee] of Object.entries({retail:144,office:116,industry:34,institution:56}))
  assert.equal(quote('apt',0,NaN,use,1).total,fee);
});
test('invalid input cannot become a zero bill',()=>{
 for(const [i,v] of [[0,'unknown'],[1,-1],[1,0.1],[2,NaN],[2,29.001],[3,'constructor'],[4,Infinity]]){
  const args=[...presets.shops];args[i]=v;assert.equal(quote(...args),null);
 }
});
