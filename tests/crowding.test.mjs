import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {annualPassengerView,crowdingView} from '../web/crowding.mjs';

const published=JSON.parse(readFileSync(new URL('../web/data/crowding.json',import.meta.url)));

test('2025 passenger loads include 10,344 measured groups, excluding missing data',()=>{
  assert.equal(published.year,2025);
  assert.equal(Object.keys(published.routes).length,196);
  let count=0;
  for (const [route,byDirection] of Object.entries(published.routes)){
    for (const [direction,byDay] of Object.entries(byDirection)){
      for (const [day,bySeason] of Object.entries(byDay)){
        for (const [season,hours] of Object.entries(bySeason)){
          const v=crowdingView(published,route,{direction,day,season});
          assert.equal(v.rows.length,Object.keys(hours).length);
          assert.equal(v.peak,Math.max(...Object.values(hours)));
          assert.equal(v.direction,direction);
          assert.equal(v.day,day);
          assert.equal(v.season,season);
          assert.ok(v.rows.every(r=>Number.isFinite(r.share) && r.share>=0));
          count+=v.rows.length;
        }
      }
    }
  }
  assert.equal(count,10344);
});

test('555 weekday morning and afternoon peaks are passengers, not capacity or total boardings',()=>{
  const west=crowdingView(published,'555');
  assert.equal(west.direction,'WEST');
  assert.equal(west.day,'MF');
  assert.equal(west.season,'Fall');
  assert.equal(west.peak.toFixed(1),'70.8');
  assert.deepEqual(west.busiest,['6–9 am']);
  const east=crowdingView(published,'555',{direction:'EAST'});
  assert.equal(east.peak.toFixed(1),'81.3');
  assert.deepEqual(east.busiest,['3–6 pm']);
  assert.equal(crowdingView(published,'555',{season:'Summer'}).peak.toFixed(1),'55.4');
});

test('weekend controls reflect the reported route and missing routes yield no panel',()=>{
  assert.deepEqual(crowdingView(published,'388').options.day,['MF']);
  assert.deepEqual(crowdingView(published,'562').options.day,['MF','Sat','Sun/Hol']);
  assert.ok(crowdingView(published,'562',{day:'Sun/Hol'}));
  assert.equal(crowdingView(published,'999'),null);
  assert.equal(crowdingView(published,'constructor'),null);
});

test('use the published service day, preserve ties and leave gaps out',()=>{
  const held={routes:{test:{WEST:{MF:{Fall:{4:0,6:null,9:2,15:3,18:-1,21:4,24:4}}}}}};
  const view=crowdingView(held,'test');
  assert.deepEqual(view.busiest,['9 pm–midnight','Midnight–4 am']);
  assert.deepEqual(view.rows.map(r=>r.value),[0,2,3,4,4]);
});

test('Vancouver, RapidBus and the six initial routes use unscaled passenger counts and actual capacity percentages',()=>{
  const bLine=crowdingView(published,'099',{direction:'EAST'});
  assert.deepEqual(bLine.busiest,['3–6 pm']);
  assert.equal(bLine.peak.toFixed(1),'75.2');
  assert.equal(bLine.rows.find(r=>r.value===bLine.peak).share.toFixed(1),'100.2');
  assert.equal(crowdingView(published,'99').rows.find(r=>r.label==='6–9 am').share.toFixed(1),'104.2');
  assert.equal(crowdingView(published,'R1').peak.toFixed(1),'56.8');
  assert.equal(crowdingView(published,'N19'),null);
  assert.ok(crowdingView(published,'019'));
  for(const route of ['388','501','509','555','562','595']) assert.ok(crowdingView(published,route));
});

test('paired routes use the combined annual count without individual or directional claims',()=>{
  assert.equal(Object.keys(published.annual).length,11);
  for (const [group,values] of Object.entries(published.annual)) {
    for(const route of group.split('/')) {
      const v=annualPassengerView(published,route);
      assert.equal(v.code,group);
      assert.equal(v.rows[0].value,values.at(-1));
      assert.equal(crowdingView(published,route),null);
    }
  }
  assert.equal(annualPassengerView(published,'5').rows[0].value.toFixed(1),'20.2');
  assert.equal(annualPassengerView(published,'560').code,'560/561');
  assert.equal(annualPassengerView(published,'N19'),null);
  assert.equal(annualPassengerView(published,'constructor'),null);
});
