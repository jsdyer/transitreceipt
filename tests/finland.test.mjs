import {test} from 'node:test';
import assert from 'node:assert/strict';
import {passengerStations,stationPath,stationCalls,breakdown,difference,progress} from '../web/finland-model.mjs';

const meta = {countryCode:'FI',stationShortCode:'KÄP',stationName:'Käpylä',passengerTraffic:true};
const stop = {stationShortCode:'KÄP',type:'ARRIVAL',scheduledTime:'2026-12-01T23:58:30Z',trainStopping:true,commercialStop:true};
const service = {trainCategory:'Commuter',trainNumber:100,commuterLineID:'I',timeTableRows:[
  {...stop,stationShortCode:'HKI',type:'DEPARTURE',scheduledTime:'2026-12-01T23:50:00.000Z'},
  {...stop,stationShortCode:'PSL',commercialStop:false},
  {...stop,actualTime:'2026-12-02T00:01:30Z',liveEstimateTime:'2026-12-01T23:59:02Z'},
  {...stop,type:'DEPARTURE',liveEstimateTime:'2026-12-01T23:59:32Z'},
  {...stop,stationShortCode:'TPE',scheduledTime:'2026-12-02T01:45:00Z'}]};
test('only public passenger stations in Finland can become request paths',()=>{
  const names = passengerStations([meta,{...meta,passengerTraffic:false,stationShortCode:'X'},{...meta,countryCode:'SE',stationShortCode:'Y'},{...meta,stationShortCode:'../test'}]);
  assert.deepEqual([...names],[['KÄP','Käpylä']]);
  assert.match(stationPath('KÄP'),/^live-trains\/station\/K%C3%84P\?/);
  assert.throws(()=>stationPath('HKI/../'));
  assert.throws(()=>passengerStations({error:true}));
  assert.throws(()=>stationCalls('error','HKI'));
});
test('actuals take precedence over estimates over midnight and repeated trains count once',()=>{
  const calls=stationCalls([service,service,{...service,trainCategory:'Cargo'},null], 'KÄP');
  assert.equal(calls.length,2);
  assert.equal(calls[0].stops.length,4);
  assert.equal(calls[0].event.kind,'Recorded');
  assert.equal(calls[1].event.kind,'Estimate');
  assert.equal(calls[0].event.seconds,180);
  assert.equal(calls[1].event.seconds,62);
  assert.equal(calls[0].stops.at(-1).kind,'Schedule only');
  assert.deepEqual(breakdown(calls,3),{early:0,late:0,within:1,recorded:1});
  assert.equal(breakdown(calls,1).late,1);
  assert.equal(difference(62),'1m 2s late');
  assert.equal(difference(-9),'9s early');
});
test('partial cancellations, broken timestamps and future trains stay out of performance counts',()=>{
  const data={...service,timeTableRows:[{...stop,actualTime:'2026-12-01T23:57:29Z'},
    {...stop,cancelled:true,scheduledTime:'2026-12-02T00:02:00Z',actualTime:'2026-12-02T00:03:00Z'},
    {...stop,scheduledTime:'2026-12-02T00:03:00Z',actualTime:'no'},
    {...stop,scheduledTime:'bad'}]};
  const calls=stationCalls([data],'KÄP');
  assert.deepEqual(calls.map(t=>t.event.kind),['Recorded','Cancelled','Schedule only']);
  assert.deepEqual(breakdown(calls,1),{early:1,within:0,late:0,recorded:1});
  assert.equal(breakdown(stationCalls([{...service,cancelled:true}],'KÄP'),5).recorded,0);
});

test('time made up is measured only between recorded calls',()=>{
  const events=[{kind:'Recorded',code:'A',seconds:120},{kind:'Recorded',code:'B',seconds:-56},
    {kind:'Estimate',code:'C',seconds:240}];
  assert.equal(progress(events,x=>x),'From A to B, the train made up 2m 56s against its timetable.');
  assert.equal(progress(events.slice(1),x=>x),'');
});
