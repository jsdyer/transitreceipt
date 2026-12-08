import test from 'node:test';
import assert from 'node:assert/strict';
import {applies} from '../web/alerts.mjs';
const point={target:'t|20261208||42|3',route:'1',direction_id:'0'};
const hit=(selectors,at=100,periods=[[100,200]])=>applies({selectors,periods},'halifax:42',point,at);
test('requires every restriction on one selector and a half-open active period',()=>{
 const s=[{route_id:'2'},{route_id:'1',stop_id:'42','trip.trip_id':'t',direction_id:'0'}];
 assert.ok(hit(s));assert.ok(!hit(s,200));assert.ok(hit(s,220,[[100,200],[220,null]]));
 assert.ok(!hit([{route_id:'1',stop_id:'11'},{route_id:'2',stop_id:'42'}]));
 assert.ok(!hit([{}]));assert.ok(!hit([{route_id:'1',agency_id:'unknown'}]));
 assert.ok(hit([{stop_id:'42'}],10,[]));
 assert.ok(!hit([{'trip.start_date':'20261207'}]));
});
