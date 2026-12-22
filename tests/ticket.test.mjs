import test from 'node:test';
import assert from 'node:assert/strict';
import {availableMonths} from '../web/rider-model.mjs';
import {comparisonOptions,comparisonRows,comparisonGap,comparisonCSV} from '../web/ticket-model.mjs';

const sample=first=>[...first,...Array(12).fill(0),0,2,0,...Array(12).fill(0)];
const data={rows:[
  {month:'2026-10',edmonton:84.42,winnipeg:{days:[[2,6,2],[0,4,0]],routes:{
    '22':['Portage',sample([0,2,0])],BLUE:['BLUE',sample([2,4,2])]
  }}},
  {month:'2026-09',edmonton:0},
  {month:'2026-08',edmonton:80}
]};
const win=availableMonths(data,'winnipeg'),edm=availableMonths(data,'edmonton');

test('the comparison starts with another series and never duplicates the selection',()=>{
  const choices=(route,against)=>comparisonOptions(win,win[0],'winnipeg',route,against);
  assert.equal(choices('').value,'BLUE');
  assert.equal(choices('22','22').value,'');
  assert.equal(choices('22','BLUE').value,'BLUE');
  assert.equal(choices('22','BLUE').options.some(([id])=>id==='22'),false);
  assert.equal(choices('22','99').value,'99');
});

test('both rows use the same local time and day group, with exact counts',()=>{
  const get=(days,slot)=>comparisonRows(win,win[0],'winnipeg','22','BLUE',days,slot);
  const rows=get('0','0');
  assert.deepEqual(rows.map(r=>r.rate),[100,50]);
  assert.equal(comparisonGap(rows),50);
  assert.equal(comparisonGap(get('1','0')),0);
  assert.equal(comparisonGap(get('both','3')),null);
  assert.equal(get('both','all')[1].split.total,10);
  assert.match(comparisonCSV(rows),/"Route BLUE","Mon-Fri","00:00–05:59","50.0","2","4","2","8"/);
});

test('absent routes have no rate, and input cannot start a formula in a route label',()=>{
  const rows=comparisonRows(win,win[0],'winnipeg','','=x","y','both','all');
  assert.equal(comparisonGap(rows),null);
  assert.equal(rows[1].rate,null);
  assert.match(comparisonCSV(rows),/"Route =x"",""y"/);
});

test('Edmonton uses separate months with published values, no fabricated counts',()=>{
  const {value}=comparisonOptions(edm,edm[0],'edmonton','','2026-10');
  assert.equal(value,'2026-09');
  const rows=comparisonRows(edm,edm[0],'edmonton','',value);
  assert.equal(comparisonGap(rows),84.4);
  assert.match(comparisonCSV(rows),/"2026-09","All routes","","","0.0","","","",""/);
  assert.equal(comparisonOptions(edm,edm[2],'edmonton','','').value,'2026-10');
});
