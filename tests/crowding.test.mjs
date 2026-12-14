import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {crowdingView} from '../web/crowding.mjs';

const published=JSON.parse(readFileSync(new URL('../web/data/crowding.json',import.meta.url)));

test('2025 passenger loads include 290 measured groups, excluding missing data',()=>{
  assert.equal(published.year,2025);
  assert.deepEqual(Object.keys(published.routes),['388','501','509','555','562','595']);
  let count=0;
  for (const [route,byDirection] of Object.entries(published.routes)){
    for (const [direction,byDay] of Object.entries(byDirection)){
      for (const [day,bySeason] of Object.entries(byDay)){
        for (const [season,hours] of Object.entries(bySeason)){
          const v=crowdingView(published,route,{direction,day,season});
          assert.equal(v.rows.length,Object.keys(hours).length);
          assert.equal(v.peak,Math.max(...Object.values(hours)));
          count+=v.rows.length;
        }
      }
    }
  }
  assert.equal(count,290);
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
