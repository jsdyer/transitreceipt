import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {byDay, disruptions, duration, trip} from '../web/gaps/model.mjs';

const source = name => JSON.parse(readFileSync(new URL('../web/gaps/' + name + '.json', import.meta.url)));
const halifax = source('halifax');
const toronto = source('toronto');

test('the paired example is surrounded by a complete denominator of scheduled calls', () => {
  const days = byDay(halifax);
  assert.equal(days.size, 9);
  const pairs = [...days.values()].flatMap(d => d.pairs);
  assert.equal(pairs.length, 637);
  assert.equal(pairs.filter(p => p.first.seen).length, 14);
  assert.equal(pairs.filter(p => p.planned).length, 628);
  assert.equal(pairs.filter(p => p.observed).length, 1);
  const p = pairs.find(pair => pair.observed);
  assert.equal(trip(p.first), '4702825');
  assert.equal(trip(p.next), '4702826');
  assert.equal(p.planned, 600);
  assert.equal(p.observed, 416);
  assert.equal(duration(p.planned - p.observed), '3 min 4 sec');
  assert.equal(days.get('20261210').unmatched, 70);
});

test('suppress comparisons over a missing poll, separate run, reversed reading or day boundary', () => {
  const first = {target:'1|20260102', planned:1, seen:20, captured:22, window:'a'};
  const next = {target:'2|20260102', planned:150, seen:180, captured:185, window:'a'};
  const gap = (overrides, polls=[100]) => byDay({
    rows:[first, {...next, ...overrides}], polls:{a:polls}
  }).get('20260102').pairs[0];
  assert.equal(gap({}).observed, 160);
  for (const changes of [{window:'b'}, {seen:19}, {captured:22}, {target:'2|20260103'}]) {
    assert.equal(gap(changes).observed, undefined);
  }
  assert.equal(gap({}, [94]).observed, undefined);
  assert.equal(gap({}, [95]).observed, 160);
  assert.match(gap({}, []).reason, /Collection gap/);
  const missed = {target:'3|20260102', planned:90};
  const day = byDay({rows:[first, missed, next], polls:{a:[100]}}).get('20260102');
  assert.equal(day.eligible, 0);
  assert.equal(day.pairs[0].planned, 89);
  assert.equal(day.pairs[2].planned, undefined);
});

test('TTC totals include zero delays, blank lines and codes absent from the key', () => {
  const all = disruptions(toronto);
  assert.equal(all.total, 112771);
  assert.equal(all.positive, 98214);
  assert.equal(all.reasons.reduce((sum, r) => sum+r.count, 0), all.total);
  assert.match(all.reasons.find(r => r.code === 'MFGD').label, /No published/);
  assert.equal(disruptions(toronto, '', '0').total, 1383);
  assert.equal(disruptions(toronto, '2024-01').total, 0);
  assert.equal(Object.keys(toronto.months).length, 22);
  for (const rows of Object.values(toronto.months)) {
    for (const [line, code, total, positive, longer] of rows) {
      assert.ok(toronto.lines[line] !== undefined && code && total >= positive && positive >= longer && longer >= 0);
    }
  }
});
