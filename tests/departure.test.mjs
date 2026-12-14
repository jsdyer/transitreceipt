import test from 'node:test';
import assert from 'node:assert/strict';
import {availableMonths} from '../web/rider-model.mjs';
import {byRoute,byTime,series,monthWindow,baseline} from '../web/departure-model.mjs';

function row(month,name='Portage'){
  const trips=(...values)=>values.concat(Array(30-values.length).fill(0));
  return {month,edmonton:0,winnipeg:{days:[[2,11,3]],routes:{
    '22':[name,trips(1,1,2,0,1,0,0,0,0,0,0,0,0,0,0,0,1,0)],
    'BLUE':['Route BLUE BLUE',trips(1,8,1)],
    'FX3':['Route FX3 Regent - Grant',trips()]
  }}};
}
const data={rows:[row('2025-09','Different'),row('2025-10'),row('2026-09'),row('2026-10')]};
const all=availableMonths(data,'winnipeg'),selected=all[0];

test('histories exclude reassigned numbers, expose partial data and match a year or a month exactly',()=>{
  const rows=series(all,selected,'winnipeg','22');
  assert.deepEqual(rows.map(r=>r.month),['2026-10','2026-09','2025-10']);
  assert.equal(rows[0].partial,true);
  assert.equal(rows[0].total,6);
  assert.equal(baseline(rows,'2026-10').month,'2025-10');
  assert.equal(baseline(rows.slice(0,2),'2026-10').month,'2026-09');
  assert.equal(baseline(rows,'2026-09'),undefined);
  assert.equal(baseline([{month:'2025-12'}],'2026-01').month,'2025-12');
  assert.deepEqual(series(all,selected,'winnipeg','missing'),[]);
});

test('Edmonton keeps zero rates, only compares like months and never borrows the Winnipeg count',()=>{
  const same=series(all,selected,'edmonton','',true);
  assert.deepEqual(same.map(r=>r.month),['2026-10','2025-10']);
  assert.equal(same[0].rate,0);
  assert.equal(same[0].partial,false);
  assert.equal(same[0].total,undefined);
  assert.deepEqual(monthWindow(all,'2025-10',2),all.slice(2));
  assert.deepEqual(monthWindow(all,'2026-09',2),all.slice(1,3));
  assert.deepEqual(monthWindow(all,'2018-02'),[]);
});

test('day filters count actual stop departures and omit empty time bands from peak selection',()=>{
  const {rows,peak}=byTime(selected,'22','both','inside');
  assert.equal(peak,1);
  assert.equal(rows[0].total,5);
  assert.equal(rows[0].late,40);
  assert.equal(rows[2].late,null);
  assert.equal(byTime(selected,'22','0','late').rows[0].late,50);
  assert.equal(byTime(selected,'22','1','late').rows[0].late,0);
  assert.equal(byTime(selected,'BLUE','1','late').peak,-1);
});

test('route comparisons use proportions, not raw event counts, and skip routes with no records',()=>{
  assert.deepEqual(byRoute(selected,'total').map(r=>r.code),['BLUE','22']);
  assert.deepEqual(byRoute(selected,'late').map(r=>r.code),['22','BLUE']);
  assert.equal(byRoute(selected,'total')[0].name,'');
  assert.equal(byRoute(selected,'total')[0].total,10);
  assert.equal(byRoute(selected,'total')[1].name,'Portage');
});
