import test from 'node:test';
import assert from 'node:assert/strict';
import {summary,splitMonth,monthRows,change,direction,yearBefore,percent,combine} from '../web/compare-model.mjs';

test('weight individual recorded stops, keeping a zero rate distinct from no sample',()=>{
  const total=combine([[0,1,0],[0,0,99]]);
  assert.equal(total.inside,1);
  assert.equal(total.late,99);
  assert.equal(total.early,0);
  assert.equal(percent(total.early),'0.0%');
  assert.equal(summary([0,0,0]).inside,null);
  assert.equal(percent(null),'—');
});

test('route, day group and local clock filters intersect without mixing unknowns',()=>{
  const weekday=new Array(30).fill(0),weekend=[...weekday];
  weekday[3]=1;weekday[4]=3;weekend[20]=12;
  const win={routes:{'9':['North',weekday],'19':['South',weekend]}};
  assert.equal(splitMonth(win,'','both').all.total,16);
  assert.equal(splitMonth(win,'9','0').times[1].inside,75);
  assert.deepEqual(splitMonth(win,'','1').times[1].counts,[0,0,12]);
  assert.equal(splitMonth(win,'9','1').all.inside,null);
  assert.equal(splitMonth(win,'19','both').times[0].late,null);
});

test('missing months stay missing and changes use percentage points',()=>{
  const data={rows:[{month:'2025-11',edmonton:0},{month:'2025-12',edmonton:87,winnipeg:{days:[[20,80,0]]}}]};
  const [a,b]=monthRows(data);
  assert.equal(a.win.inside,80);
  assert.equal(b.win,null);
  assert.equal(change(80,85),-5);
  assert.equal(change(null,85),null);
  assert.match(direction(-5,8),/opposite/);
  assert.equal(yearBefore('2026-02'),'2025-02');
});
