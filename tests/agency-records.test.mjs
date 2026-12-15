import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {routeRecord} from '../web/agency-records.mjs';

const data = JSON.parse(readFileSync(new URL('../web/data/agency-records.json',import.meta.url)));

test('whole-route TransLink rates are annual percentages, independent of regional and stop figures',()=>{
  const bLine = routeRecord(data,'translink','99');
  assert.equal(bLine.measure,'annual');
  assert.equal(bLine.period,'2025');
  assert.deepEqual(bLine.rows.slice(0,3),[['2025',81.9],['2024',78.6],['2023',80]]);
  const route = routeRecord(data,'translink','555');
  assert.equal(route.rate,91.5);
  assert.match(route.scope,/Route 555 · Whole route/);
  assert.deepEqual(route.rows,[['2025',91.5],['2024',91.7],['2023',94.3]]);
  assert.match(route.url,/tspr2025_bus_yearline\.csv$/);
  assert.equal(routeRecord(data,'translink','501').rate,77.8);
  assert.equal(data.translink.regional.rate,77.1);
  assert.equal(routeRecord(data,'translink','562'),null);
  assert.equal(routeRecord(data,'translink','constructor'),null);
  assert.equal(routeRecord(data,'winnipeg','555'),null);
});

test('one published category per agency row, including combined branches and no invented scores',()=>{
  assert.equal(Object.keys(data.translink.routes).length,199);
  assert.equal(Object.keys(data.halifax.historical.routes).length,68);
  assert.equal(routeRecord(data,'translink','005/006').rate,79.6);
  for(const key of Object.keys(data.translink.routes)) {
    const values=data.translink.routes[key];
    assert.equal(values.length,data.translink.years.length);
    assert.ok(Number.isFinite(values.at(-1)));
    assert.equal(routeRecord(data,'translink',key).rows.length,values.filter(Number.isFinite).length);
    for (const n of values) assert.ok(n === null || Number.isFinite(n) && n>=0 && n<=100);
  }
  for(const key of Object.keys(data.halifax.historical.routes)) {
    const record=routeRecord(data,'halifax',key);
    assert.ok(record.rows.every(([,value])=>Number.isFinite(value)&&value>0&&value<=100));
    assert.match(record.url,/\.pdf#page=(26|27|30)$/);
    if(record.measure==='weekday')assert.match(record.peakURL,/#page=2[89]$/);
  }
});

test('Halifax uses weekday timepoint arrivals and labels peak hours and newer network reports separately',()=>{
  const route=routeRecord(data,'halifax','1');
  assert.equal(route.measure,'weekday');
  assert.deepEqual(route.rows,[['Jan–Mar 2025',67],['Jan–Mar 2024',71],['Peak · Jan–Mar 2025',60]]);
  assert.equal(data.halifax.network.at(-1).rate,73);
  assert.ok(data.halifax.recent.improved.includes('1'));
  assert.equal(routeRecord(data,'halifax','55').rate,89);
  assert.equal(routeRecord(data,'halifax','555'),null);
  assert.equal(routeRecord(data,'halifax','toString'),null);
});

test('only branches explicitly named in Halifax groups inherit the group score',()=>{
  assert.equal(routeRecord(data,'halifax','9A').code,'9A/B');
  assert.equal(routeRecord(data,'halifax','9B').code,'9A/B');
  assert.equal(routeRecord(data,'halifax','9C'),null);
  assert.equal(routeRecord(data,'halifax','10'),null);
  assert.equal(routeRecord(data,'halifax','57'),null);
  assert.equal(routeRecord(data,'halifax','10C').rows.length,2);
  const express=routeRecord(data,'halifax','168B');
  assert.equal(express.measure,'express');
  assert.equal(express.code,'168A/B');
  assert.deepEqual(routeRecord(data,'halifax','192').rows,[['Jan–Mar 2025',58]]);
});

test('new source editions may extend history and report an actual zero, but cannot imply a missing year is zero',()=>{
  const extended={translink:{routes:{1:[75,null,80,0]},years:[2024,2025,2026,2027]}};
  assert.deepEqual(routeRecord(extended,'translink','1').rows,[['2027',0],['2026',80],['2024',75]]);
  extended.translink.routes[1][3]=null;
  assert.equal(routeRecord(extended,'translink','1'),null);
});

test('TransLink distinguishes padded regular line numbers, pairs, RapidBus and NightBus',()=>{
  const report=code=>routeRecord(data,'translink',code);
  assert.equal(report('099').rate,81.9);
  assert.deepEqual(report('099'),report('99'));
  assert.equal(report('R1').rate,84.1);
  assert.equal(report('R6').rate,93.2);
  assert.equal(report('N9'),null);
  assert.equal(report('N19'),null);
  assert.equal(report('N10'),null);
  assert.equal(report('001'),null);
  assert.equal(report('0005'),null);
  assert.equal(report('5A'),null);
  for (const key of Object.keys(data.translink.routes).filter(k=>k.includes('/'))) {
    const group=report(key);
    assert.match(group.scope,/Combined/);
    for (const member of key.split('/')) {
      assert.deepEqual(report(member),group);
      assert.deepEqual(report(String(Number(member))),group);
    }
  }
  assert.equal(report('5').scope,'TransLink · Routes 5 and 6 · Combined');
  const conflict={translink:{years:[2027],routes:{'005/006':[75],'005/009':[80]}}};
  assert.equal(routeRecord(conflict,'translink','5'),null);
  conflict.translink.routes['5']=[93];
  assert.equal(routeRecord(conflict,'translink','5').rate,93);
});
