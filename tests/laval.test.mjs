import test from 'node:test';
import assert from 'node:assert/strict';
import {matchedSample} from '../web/laval.mjs';
import {networkGroups,searchNetwork} from '../web/translink.mjs';

test('Laval samples and alert selectors require exact direction and stop',()=>{
  const notice={selectors:[{route_id:'151N',stop_id:'CP40151'}],periods:[]};
  const index={sources:{alerts:{captured:'2026-12-17T20:00:00Z'}},alerts:[
    notice,
    {...notice,periods:[[1,2]]},
    {...notice,selectors:[{route_id:'151S',stop_id:'CP40151'}]},
    {...notice,selectors:[{route_id:'151N',stop_id:'40151'}]},
    {...notice,selectors:[{route_id:'151N','trip.trip_id':'unknown'}]}
  ]};
  const group={entity:'laval:CP40151',route:'151',did:'N'};
  const events=[['N','CP40151',10,'gps'],['S','CP40151',10,'arrival'],['N','40151',10,'departure']];
  assert.deepEqual(matchedSample(index,group,events),{sample:[events[0]],alerts:[notice]});
});

test('Laval uses its own stop IDs, accent-insensitive search and local day at the spring clock change',()=>{
  const lo=Date.parse('2027-03-14T05:00:00Z')/1000;
  const index={agency:'laval',timezone:'America/Montreal',bounds:[lo,lo+47*3600],sha256:'a',
    days:['2027-03-14','2027-03-15'],bases:{night:[lo-3600]},routes:{151:'Sainte-Rose'},
    stops:{CP40151:['40151','Terminus Côte-Vertu',['151']]}};
  const raw={route:'151',sha256:'a',ways:[['N','North','Sainte-Rose',[['CP40151',{night:[2*24*3600]}]]]]};
  const [group]=networkGroups(index,raw);
  assert.equal(group.entity,'laval:CP40151');
  assert.equal(group.trips[0].day,'2027-03-15');
  assert.equal(searchNetwork(index,'cote vertu')[0].id,'CP40151');
});
