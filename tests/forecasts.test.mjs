import assert from 'node:assert/strict';
import test from 'node:test';
import {csv, difference, readReport, select} from '../web/forecasts/model.mjs';

const at = '2026-12-19T22:48:00Z', now = Date.parse(at), t = now/1000;
const later = '2026-12-19T23:48:00Z';
const rows = [
  {route:'20',stop:'Anbudsvägen',towards:'Åre',scheduled:t+120,forecast:t+71},
  {route:'2',stop:'Harbour',towards:'River',scheduled:t+105,forecast:t+105},
  {route:'30',stop:'Anbudsvägen',towards:'River',scheduled:t+180,forecast:t+325}
];
function sample() {
  const ok = {checkedAt:at,lastSuccessAt:at,status:'ok'};
  return {city:'stockholm',checkedAt:at,issue:null,sources:{static:{...ok},realtime:{...ok}},
    sample:{issuedAt:at,checkedAt:at,rows:structuredClone(rows),total:3}};
}
test('one failed product keeps an earlier sample and identifies the failed source',()=>{
  const doc=sample();
  assert.equal(readReport(doc.city,doc,now).alert,false);
  assert.equal(readReport(doc.city,doc,now+43*3600000).alert,true);
  doc.checkedAt=later;
  doc.sources.static.checkedAt=later;
  doc.sources.static.lastSuccessAt=later;
  doc.sources.realtime.checkedAt=later;
  doc.sources.realtime.status='quota';
  const report=readReport(doc.city,doc,Date.parse(later));
  assert.equal(report.alert,true);
  assert.match(report.notice,/SL trip updates.*limit.*previous sample/);
  doc.sample=null;
  assert.match(readReport(doc.city,doc,Date.parse(later)).notice,/No earlier/);
  doc.sources.realtime={...doc.sources.static};
  doc.issue='quiet';
  assert.match(readReport(doc.city,doc,Date.parse(later)).notice,/no eligible/);
  doc.issue='unmatched';
  assert.match(readReport(doc.city,doc,Date.parse(later)).notice,/could not be matched/);
});
test('city swaps, future data, malformed counts, bad times and false success fail closed',()=>{
  for(const change of [d=>d.city='portland',d=>delete d.sources.static,d=>d.issue='quiet',
      d=>d.sample.rows[0].forecast=t+3601,d=>d.sample.total=4,d=>d.sample=null,
      d=>d.sample.issuedAt='2026-12-19T22:00:00Z', d=>d.sources.static.status='rejected']){
    const doc=sample();
    change(doc);
    assert.throws(()=>readReport('stockholm',doc,now));
  }
  assert.throws(()=>readReport('stockholm',sample(),now-301000));
  const doc=sample();
  doc.sample.rows=Array.from({length:100},()=>rows[0]);
  doc.sample.total=342;
  assert.match(readReport('stockholm',doc,now).notice,/100 of 342/);
});
test('compare exact seconds, accent-insensitive search and numeric ordering without mutating saved data',()=>{
  assert.deepEqual(rows.map(difference),['49s earlier','Same time','2m 25s later']);
  assert.deepEqual(select(rows,{query:'vagen',group:'early'}),{counts:{early:1,same:0,late:1},selected:[rows[0]]});
  assert.deepEqual(select(rows,{query:'are',route:'20'}).selected,[rows[0]]);
  assert.deepEqual(select(rows,{sort:'route'}).selected.map(r=>r.route),['2','20','30']);
  assert.deepEqual(select(rows,{sort:'gap'}).selected.map(r=>r.route),['30','20','2']);
  assert.equal(rows[0].route,'20');
});
test('download limits rows, preserves numeric offsets and credits and quotes spreadsheet text',()=>{
  const doc=sample();
  doc.city='helsinki';
  doc.sources={helsinki:doc.sources.static};
  const result=csv(doc,[{...rows[0],stop:'  =SUM(2,3)',towards:'A "B"'}]);
  assert.equal(result.split('\r\n').length,3);
  assert.ok(result.includes('"\'  =SUM(2,3)"') && result.includes('"A ""B"""'));
  assert.ok(result.includes(',-49,') && result.includes(at));
  assert.match(result,/Digitransit via HSL.*CC BY 4.0.*Retrieved.*Filtered/);
});
