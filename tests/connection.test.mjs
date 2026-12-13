import {test} from 'node:test';
import assert from 'node:assert/strict';
import {clock,fromReceipt,transfer,examples} from '../web/connection-model.mjs';
const late=examples[0][1];
test('miss separates actual waiting from departure delay',()=>{
 const x=transfer(late);
 assert.equal(x.wait,780);assert.equal(x.slack,120);assert.equal(x.extra,660);
 assert.equal(x.margin,-120);assert.equal(x.delay,900);
 assert.equal(x.cutoff,8*3600+120);
});
test('a held bus and exact catches do not imply missing the bus',()=>{
 const x=transfer(examples[1][1]);
 assert.equal(x.extra,-60);assert.equal(x.delay,180);assert.equal(x.missed,false);
 assert.equal(transfer({...late,actual:'08:02:00'}).margin,0);
 assert.equal(transfer({...late,actual:'08:02:01'}).missed,true);
});
test('overnight, early and long service gaps',()=>{
 const t=transfer(examples[2][1]);assert.equal(t.gap,1800);assert.equal(t.wait,1620);
 assert.equal(clock(t.boarded),'00:28:00');
 assert.equal(transfer({...late,actual:'07:59',left:'08:03'}).delay,-120);
 assert.equal(transfer({...late,next:'08:56'}).delay,51*60);
});
test('no misleading result for missing, inconsistent or impossible times',()=>{
 for(const row of [{walk:''},{actual:'08:75'},{scheduled:''},{next:'08:04'},{actual:'08:24'},{walk:'6'},{left:'08:20'}])
   assert.throws(()=>transfer({...late,...row}));
});
test('arbitrary service interval, receipt time across midnight, seconds preserved',()=>{
 const t=transfer(fromReceipt({due:86345,seen:120},1,1,27));
 assert.equal(t.delay,27*60);assert.equal(t.margin,-115);assert.equal(t.wait,1505);
});
