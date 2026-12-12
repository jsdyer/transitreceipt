import {test} from 'node:test';
import assert from 'node:assert/strict';
import {routes,feeds,files,nearest,series,fold,regionalCounts} from '../web/world-model.mjs';

test('reported vehicles and scheduled service are different filters',()=>{
  const d={rows:[{route:'10',n:null,name:'Métro',scheduled:3},{route:'71',name:'Regional',n:2,arrivals:[{name:'Métro',stop:'55'}]}]};
  assert.deepEqual(routes(d,'metro','seen','n').map(r=>r.route),['71']);
  assert.deepEqual(routes(d,'metro','planned','n').map(r=>r.route),['10']);
  assert.equal(routes(d,'55','','name').length,1);
});
test('timetable search treats a known name as exact, avoiding Ely in unrelated names',()=>{
  const data=[{places:['cambridge','ely']},{places:['cambridge','elyville']}];
  assert.equal(files(data,'Cambridge','Ely','',new Set(['ely'])).length,1);
  assert.equal(files(data,'cam','el','').length,2);
});
test('country comparison uses Transitland labels and never infers feed count',()=>{
  const rows=[{country:'CA',key:fold('Montréal'),type:'gtfs',status:'active'},{country:'CA',key:'montreal',type:'gtfs_rt',status:'inactive'}];
  assert.equal(feeds(rows,'montreal','CA','',false).length,1);
  assert.equal(feeds(rows,'Montréal','CA','gtfs_rt',true).length,1);
  assert.equal(regionalCounts({'United States of America':17},'US'),17);
  assert.equal(regionalCounts({},'CA'),undefined);
});
test('map chooses closest centre across the date line, skipping unknown coordinates',()=>{
  const rows=[{}, {coords:[0,179]}, {coords:[0,-167]}];
  assert.equal(nearest(rows,0,-179),rows[1]);
});
test('a missing line is never interpreted as Good Service',()=>{
  const d={metric:'notices',samples:[['t1',{},['a']],['t2',{},[]],['t3',{a:'Delay'},['a']]]};
  assert.deepEqual(series(d,'a').map(s=>s.value),[0,null,1]);
  assert.equal(series({samples:[['t1',{}]]},'a')[0].value,null);
});
