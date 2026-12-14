import test from 'node:test';
import assert from 'node:assert/strict';
import {networkGroups,publicCode,selectGroup,searchNetwork} from '../web/translink.mjs';
import {readFileSync} from 'node:fs';
const data=JSON.parse(readFileSync(new URL('../web/data/world/translink-network.json',import.meta.url)));
const lines=Object.keys(data.routes);
const groups=route=>networkGroups(data,{route,ways:data.routes[route][1],sha256:data.sha256});
test('find network routes and exact stop numbers including leading zero route codes',()=>{
  const index={stops:data.stops,routes:Object.fromEntries(lines.map(c=>[c,data.routes[c][0]]))};
  assert.equal(publicCode(' 099 '),'99');
  assert.equal(searchNetwork(index,'route 099')[0].code,'99');
  assert.equal(searchNetwork(index,'r1')[0].code,'R1');
  assert.equal(searchNetwork(index,'#61717')[0].number,'61717');
  assert.ok(searchNetwork(index,'Commercial Broadway').find(h=>h.id==='11606'));
  assert.equal(searchNetwork(index,'no such station').length,0);
});
test('scheduled trips stay within the release window and keep the selected boarding stop',()=>{
  const options=groups('555');
  const a=selectGroup(options,'translink:11799'), b=selectGroup(options,'translink:8656');
  assert.equal(a.bearing,'WEST');
  assert.equal(b.bearing,'EAST');
  assert.ok(a.trips.length&&b.trips.length);
  assert.throws(()=>networkGroups(data,{sha256:'bad'}));
  const overnight=selectGroup(groups('N19'),'translink:5262');
  assert.ok(overnight.trips.every(t=>data.days.includes(t.day)));
});
test('the full bus network resolves to boarding stops without unbounded time expansion',()=>{
  assert.ok(lines.length>200&&Object.keys(data.stops).length>8000);
  for(const route of lines){
    const list=groups(route);
    const selected=selectGroup(list);
    assert.ok(selected.name&&selected.code&&selected.trips.length,route);
    for(const t of selected.trips)assert.ok(t.at>=data.bounds[0]&&t.at<data.bounds[1]&&data.days.includes(t.day));
  }
});
