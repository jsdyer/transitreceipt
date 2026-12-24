import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync as read} from 'node:fs';
import {compare,links,rowsCSV} from '../web/via/model.mjs';
const dir=new URL('../web/via/',import.meta.url);
const v=JSON.parse(read(new URL('status.json',dir))).history[0];
const dataset=JSON.parse(read(new URL('archive/'+v.sha256+'.json',dir)));
const get=(year,q)=>dataset.rows.find(r=>r.q===q&&r.year===year);
test('network results use matched quarters and percentage points',()=>{
 const delta=compare(get(2026,3),get(2025,3),'quarter');
 assert.equal(delta.growth.toFixed(1),'3.7');
 assert.equal(delta.points,-8);
 assert.equal(compare(get(2026,3),get(2025,3),'ytd').points,-2);
 assert.equal(compare(get(2026,3),get(2026,2),'quarter').points,null);
 assert.equal(compare(get(2026,3),get(2018,3),'quarter').p0,1275.6);
});
test('references and missing early quarters',()=>{
 assert.equal(compare(get(2017,4),get(2016,4),'quarter').growth,null);
 assert.equal(links(get(2019,4),'quarter',dataset.sources).length,2);
 assert.equal(links(get(2026,3),'quarter',dataset.sources)[0].page,4);
 assert.equal(rowsCSV(dataset,v.captured).trim().split('\r\n').length,1+dataset.rows.length*2);
});
