import {test} from 'node:test';
import assert from 'node:assert/strict';
import {validate,selectRows,stale,stations} from '../web/facilities/model.mjs';

const now=Date.UTC(2026,11,19,12);
const data={
  station:1071,name:'Berlin Hbf',fetchedAt:new Date(now).toISOString(),truncated:false,
  results:[
    {id:24,type:'ESCALATOR',state:'ACTIVE'},
    {id:29,type:'ELEVATOR',state:'UNKNOWN',description:'Gleis 2'},
    {id:28,type:'ELEVATOR',state:'INACTIVE',description:'Gleis 3',plannedReturn:'2026-12-20'}
  ]
};

test('Checks bind each DB report to a known station and a complete retrieval',()=>{
  assert.equal(stations.size,12);
  assert.equal(validate(data,'1071',now),data);
  assert.throws(()=>validate(data,'2514',now));
  assert.throws(()=>validate({...data,station:111},'111',now));
  for (const fields of [{truncated:true},{name:''},{results:[]},
      {results:[...data.results,data.results[0]]},{fetchedAt:'bad'},
      {fetchedAt:new Date(now+100000).toISOString()}]){
    assert.throws(()=>validate({...data,...fields},'1071',now));
  }
  assert.equal(stale(data,now+300000),false);
  assert.equal(stale(data,now+300001),true);
});

test('Unknown status stays distinct and invalid equipment and estimated returns are rejected',()=>{
  for (const replacement of [{type:'constructor'},{state:'UNAVAILABLE'},{state:'ACTIVE'},
       {plannedReturn:'2026-02-30'},{id:0},{id:'1'},{description:['bad']}]){
    const results=[{...data.results[2],...replacement}];
    assert.throws(()=>validate({...data,results},'1071',now));
  }
  assert.equal(validate({...data,results:[data.results[1]]},'1071',now).results[0].state,'UNKNOWN');
});

test('Filters preserve source order outside the view and show outages first',()=>{
  const view=(kind='',state='',q='')=>selectRows(data.results,kind,state,q).map(r=>r.id);
  assert.deepEqual(view(),[28,29,24]);
  assert.deepEqual(view('ELEVATOR','UNKNOWN'),[29]);
  assert.deepEqual(view('ELEVATOR','','3   GLEIS'),[28]);
  assert.deepEqual(view('ESCALATOR','UNKNOWN'),[]);
  assert.deepEqual(view('','','24'),[24]);
  assert.deepEqual(data.results.map(r=>r.id),[24,29,28]);
});
