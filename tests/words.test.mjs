// Editing caption lines in the browser. Run with:  node --test tests/
import test from 'node:test';
import assert from 'node:assert/strict';
import { retime, splitLine, joinLines, moveLine, lineAt } from '../web/js/words.js';

const old = [
  { w: 'aaj', s: 1.0, e: 1.4 },
  { w: 'ka', s: 1.4, e: 1.6 },
  { w: 'plan', s: 1.8, e: 2.4 },
];
const text = (words) => words.map((w) => w.w).join(' ');

function inOrder(words) {
  for (let i = 0; i < words.length; i += 1) {
    assert.ok(words[i].e > words[i].s, `word ${i} has no length`);
    if (i) assert.ok(words[i].s >= words[i - 1].s, `word ${i} is out of order`);
  }
}

test('a corrected word keeps its time', () => {
  const out = retime(old, 'आज ka plan', 1, 2.4);
  assert.equal(text(out), 'आज ka plan');
  assert.deepEqual(out.map((w) => [w.s, w.e]), old.map((w) => [w.s, w.e]));
});

for (const change of [
  'aaj ka naya plan', 'naya aaj ka plan', 'aaj ka plan yaar', 'aaj plan', 'ka plan', 'aaj ka', 'kal',
  'one two three four five', 'x ka y z', 'plan ka aaj ab',
]) {
  test(`editing to "${change}" keeps every word in order`, () => {
    const out = retime(old, change, 1, 2.4);
    assert.equal(text(out), change);
    inOrder(out);
    assert.ok(out[0].s >= 0.99 && out.at(-1).e <= 2.45);
  });
}

test('untouched words stay where they were when one is added', () => {
  const out = retime(old, 'aaj ka naya plan', 1, 2.4);
  assert.deepEqual([out[0].s, out.at(-1).s, out.at(-1).e], [1.0, 1.8, 2.4]);
});

test('clearing a line removes its words; typing in an empty line uses its time', () => {
  assert.deepEqual(retime(old, '   ', 1, 2.4), []);
  const out = retime([], 'do shabd', 3, 4);
  assert.equal(out[0].s, 3);
  assert.equal(out.at(-1).e, 4);
});

test('cutting and joining lines', () => {
  const line = { id: 'a', s: 1, e: 2.4, words: old };
  const [a, b] = splitLine(line, 2);
  assert.equal(text(a.words), 'aaj ka');
  assert.equal(a.e, b.s);
  assert.notEqual(a.id, b.id);
  assert.equal(splitLine(line, 0), null);
  assert.equal(splitLine(line, 3), null);
  const joined = joinLines(a, b);
  assert.deepEqual([joined.s, joined.e, text(joined.words)], [1, 2.4, 'aaj ka plan']);
});

test('moving a line carries its words', () => {
  const line = { id: 'a', s: 1, e: 2.4, words: old.map((w) => ({ ...w })) };
  moveLine(line, 5, 7.8);
  assert.deepEqual([line.words[0].s, line.words.at(-1).e], [5, 7.8]);
  inOrder(line.words);
});

test('finding the line on screen', () => {
  const lines = [{ s: 1, e: 2 }, { s: 3, e: 4 }];
  assert.deepEqual([0.5, 1, 1.99, 2.5, 3.5, 4].map((t) => lineAt(lines, t)), [-1, 0, 0, -1, 1, -1]);
});
