import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {eventsAt} from '../web/halifax.mjs';
import {coverageWindow} from '../web/gps-coverage.mjs';
import {networkGroups,searchNetwork} from '../web/translink.mjs';

test('one network sample covers Halifax bus pickups beyond the permanent archive',()=>{
  const {network,events}=JSON.parse(readFileSync(new URL('../web/data/world/halifax.json',import.meta.url)));
  const index={...network,agency:'halifax',routes:Object.fromEntries(Object.entries(network.routes).map(([code,[name]])=>[code,name]))};
  assert.ok(Object.keys(network.stops).length>7);
  assert.ok(searchNetwork(index,'Mumford').length>1);
  for(const [route,rows] of Object.entries(events)){
    const groups=networkGroups(index,{route,sha256:index.sha256,ways:network.routes[route][1]});
    for(const event of rows) {
      const match=groups.find(g=>g.entity==='halifax:'+event[1]&&g.did===event[0]);
      assert.ok(match);
      assert.ok(eventsAt(match,rows).includes(event));
    }
  }
});

test('no cross-direction, cross-stop or unrelated GPS evidence',()=>{
  const data=[['0','123',5,'arrival',11],['1','123',2,'gps',8],['0','124',5,'arrival',9],['0','123',5,'gps',6]];
  assert.deepEqual(eventsAt({entity:'halifax:123',did:'0'},data),[data[3],data[0]]);
});

test('zero matches differs from missing coverage and impossible totals',()=>{
  const data={start:1797568178,end:1797568178,eligible:3,matched:0};
  assert.equal(coverageWindow(null,'America/Halifax'),null);
  assert.equal(coverageWindow({...data,matched:4},'America/Halifax'),null);
  assert.equal(coverageWindow({...data,matched:-1},'America/Halifax'),null);
  const item=coverageWindow(data,'America/Halifax');
  assert.equal(item.eligible,3);
  assert.equal(item.matched,0);
  assert.match(item.label,/12:29:38 am/);
});
