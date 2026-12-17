import test from 'node:test';
import assert from 'node:assert/strict';
import {services,localClock,direction,scheduleWindow,transferScenario,timeLabel,changeSummary,duration} from '../web/board-model.mjs';
const clock=localClock('Etc/GMT+7');
const day='2026-12-10';
const start=Date.parse(day+'T06:59:00-07:00')/1000;
const data={stops:{
 't:9':{name:'Bay 9',days:{[day]:[
   [start+600,'555','Lougheed',0],[start+600,'555','Lougheed',0],
   [start,'555','Lougheed',0],[start+120,'555','Express',0],
   [start+180,'1','Town',1]],'2026-12-11':[[start+86400,'555','Lougheed',0]]}},
 't:2':{name:'Bay 2',days:{[day]:[[start+60,'555','Other way',0]]}}
}};
const groups=services(data),{trips}=direction(groups,'555','t:9');
test('separate bays and headsigns, sort and deduplicate scheduled times',()=>{
  assert.equal(groups.length,4);
  assert.deepEqual(trips.map(t=>t.at),[start,start+600,start+86400]);
  assert.equal(direction(groups,'555','t:9','Express').trips.length,1);
  assert.equal(direction(groups,'555','t:2').name,'Bay 2');
  assert.equal(direction(groups,'888'),undefined);
});
test('the scheduled gap is independent of predictions and actuals',()=>{
  const {shown,gap,daily}=scheduleWindow(trips,day,'06:59',clock);
  assert.equal(daily.length,2);
  assert.equal(gap,600);
  assert.equal(duration(gap),'10 min');
  assert.equal(timeLabel(clock(shown[1].at).clock),'7:09 am');
  assert.deepEqual(transferScenario(shown[0],shown[1],clock),{
    scheduled:'06:54',actual:'06:57',walk:'3',planned:'06:59',left:'06:59',next:'07:09'});
  assert.equal(transferScenario({...shown[0],approximate:true},shown[1],clock),null);
});
test('do not silently reuse a past bus or assume service after the final date',()=>{
  assert.equal(scheduleWindow(trips,day,'06:59',clock,start+1).shown[0].at,start+600);
  const {shown,gap}=scheduleWindow(trips,day,'07:00',clock);
  assert.equal(duration(gap),'23 hr 50 min');
  assert.equal(transferScenario(shown[0],shown[1],clock),null);
  assert.equal(scheduleWindow(trips,day,'23:59',clock).shown[0].day,'2026-12-11');
  assert.equal(scheduleWindow(trips,'2026-12-11','08:00',clock).shown.length,0);
  assert.equal(timeLabel('00:01'),'12:01 am');
  assert.equal(timeLabel('12:45'),'12:45 pm');
});
test('count a change only once per repeated estimate and handle no sample',()=>{
  assert.deepEqual(changeSummary({total:152,earlier:3,later:1}),{total:152,earlier:3,later:1,changed:4,steady:148});
  assert.equal(changeSummary({total:0}),null);
  assert.equal(changeSummary(),null);
});

test('board links use public route and the right agency stop namespace',async()=>{
  const {boardLink}=await import('../web/board-model.mjs');
  const service={entity:'halifax:7777',code:'8888',route:'9B'};
  assert.equal(boardLink('halifax',service,day).href,'https://coolcode.ca/halifaxnext/?stop=7777&route=9B&date=2026-12-10#board');
  assert.equal(boardLink('translink',{route:'R1',entity:'translink:99'},day).href,'https://coolcode.ca/translink/#R1');
  assert.equal(boardLink('halifax',{...service,entity:'translink:1'},day),null);
  assert.equal(boardLink('halifax',{...service,route:'9B&foo=0'},day),null);
});
