// Editing caption lines in the browser. Run with:  node --test tests/
import test from 'node:test';
import assert from 'node:assert/strict';
import { retime, splitLine, joinLines, moveLine, lineAt, setKey } from '../web/js/words.js';
import { everyWord, retimeWord, findSlot, insertWords, removeWord, editWord, roomFor, SHORTEST } from '../web/js/words.js';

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

const keyed = () => old.map((w, i) => (i === 2 ? { ...w, key: true } : { ...w }));
const special = (words) => words.filter((w) => w.key).map((w) => w.w);

test('the special word stays special through edits', () => {
  assert.deepEqual(special(retime(keyed(), 'aaj ka plan yaar', 1, 2.4)), ['plan']);
  assert.deepEqual(special(retime(keyed(), 'naya aaj ka plan', 1, 2.4)), ['plan']);
  assert.deepEqual(special(retime(keyed(), 'aaj ka PLAN', 1, 2.4)), ['PLAN']);
  assert.deepEqual(special(retime(keyed(), 'aaj ka', 1, 2.4)), []);
});

test('joining keeps one special word; cutting and moving keep it', () => {
  const a = { id: 'a', s: 1, e: 2.4, words: keyed() };
  const b = { id: 'b', s: 3, e: 4, words: [{ w: 'abhi', s: 3, e: 4, key: true }] };
  assert.deepEqual(special(joinLines(a, b).words), ['plan']);
  assert.equal(b.words[0].key, true);
  assert.deepEqual(special(splitLine(a, 2)[1].words), ['plan']);
  moveLine(a, 5, 6);
  assert.deepEqual(special(a.words), ['plan']);
});

test('choosing and clearing the special word of a line', () => {
  const words = keyed();
  setKey(words, 0);
  assert.deepEqual(special(words), ['aaj']);
  setKey(words, -1);
  assert.deepEqual(special(words), []);
  assert.ok(words.every((w) => !('key' in w)));
});

// ---------- "Remove punctuation": marks typed while it is on are meant to be seen ----------
const said = [
  { w: 'hello,', s: 1.0, e: 1.4 },
  { w: 'what', s: 1.4, e: 1.8 },
  { w: 'recieve.', s: 1.8, e: 2.4 },
];
const typed = (words) => words.filter((w) => w.typed).map((w) => w.w);
const fix = (line, from = said, keep = true) => retime(from, line, 1, 2.4, keep);

test('a mark typed while the switch is on is kept', () => {
  assert.deepEqual(typed(fix('hello, what? recieve.')), ['what?']);
  assert.deepEqual(typed(fix('hello! what recieve.')), ['hello!']);
  assert.deepEqual(typed(fix('hello, what recieve. now!')), ['now!']);
});

test('fixing a spelling does not bring the old marks back', () => {
  assert.deepEqual(typed(fix('hello, what receive.')), []);
  assert.deepEqual(typed(fix('Hallo, what recieve.')), []);
});

test('nothing is marked while the switch is off', () => {
  assert.deepEqual(typed(fix('hello! what?? recieve.', said, false)), []);
});

test('a typed word stays typed until its marks are gone', () => {
  const once = fix('hello, what? recieve.');
  assert.deepEqual(typed(fix('hello, wait what? recieve.', once, false)), ['what?']);
  assert.deepEqual(typed(fix('hello, whats? recieve.', once, false)), ['whats?']);
  assert.deepEqual(typed(fix('hello, what recieve.', once)), []);
});

test('cutting, joining and moving lines keep the typed mark', () => {
  const line = { id: 'a', s: 1, e: 2.4, words: fix('hello, what? recieve.') };
  const [, second] = splitLine(line, 1);
  assert.deepEqual(typed(second.words), ['what?']);
  assert.deepEqual(typed(joinLines(splitLine(line, 1)[0], second).words), ['what?']);
  moveLine(line, 5, 6);
  assert.deepEqual(typed(line.words), ['what?']);
});

// ---------- the timeline ----------
const LENGTH = 10;
// two lines: a pause between "ka" and "plan", a wider one between the lines, and the last word stretched over a pause
const film = () => [
  { id: 'a', s: 1.0, e: 3.0, words: [{ w: 'aaj', s: 1.0, e: 1.4 }, { w: 'ka', s: 1.4, e: 1.6 }, { w: 'plan', s: 2.2, e: 2.8 }] },
  { id: 'b', s: 4.0, e: 6.5, words: [{ w: 'thoda', s: 4.0, e: 4.4 }, { w: 'alag', s: 4.4, e: 6.4 }] },
];
const spoken = (lines) => everyWord(lines).map((x) => x.word.w).join(' ');

/** What must hold after any change: the app refuses captions that break it. */
function sound(lines) {
  const all = everyWord(lines);
  all.forEach(({ word }, n) => {
    assert.ok(word.e - word.s >= 0.039, `"${word.w}" is too short: ${word.s} to ${word.e}`);
    assert.ok(word.s >= 0 && word.e <= LENGTH + 0.001, `"${word.w}" is outside the video`);
    if (n) assert.ok(word.s >= all[n - 1].word.e - 0.0011, `"${word.w}" starts before the word before it ends`);
  });
  lines.forEach((line, i) => {
    assert.ok(line.words.length, 'an empty line was left');
    assert.ok(line.s <= line.words[0].s + 0.0011 && line.e >= line.words.at(-1).e - 0.0011, 'a word is outside its line');
    if (i) assert.ok(line.s >= lines[i - 1].e - 0.0011, 'lines overlap');
  });
  assert.equal(new Set(lines.map((l) => l.id)).size, lines.length, 'two lines share a name');
}

test('a missed word goes into a quiet gap, without moving the others', () => {
  const lines = film();
  const before = everyWord(lines).map((x) => [x.word.w, x.word.s, x.word.e]);
  const made = insertWords(lines, 1.9, 'naya', { duration: LENGTH, maxWords: 4 });
  assert.equal(made.line.words[made.at].w, 'naya');
  assert.equal(spoken(lines), 'aaj ka naya plan thoda alag');
  assert.deepEqual(everyWord(lines).filter((x) => x.word.w !== 'naya').map((x) => [x.word.w, x.word.s, x.word.e]), before);
  assert.ok(made.line.words[made.at].s >= 1.6 && made.line.words[made.at].e <= 2.2);
  sound(lines);
});

test('a word far from both lines gets a line of its own', () => {
  const lines = film();
  const made = insertWords(lines, 8, 'bas itna hi', { duration: LENGTH, maxWords: 4 });
  assert.equal(lines.length, 3);
  assert.equal(made.line, lines[2]);
  assert.equal(spoken(lines), 'aaj ka plan thoda alag bas itna hi');
  sound(lines);
});

test('with no gap, the stretched word beside it gives up some of its time', () => {
  const lines = film();
  insertWords(lines, 5.8, 'hai', { duration: LENGTH, maxWords: 4 });
  assert.equal(spoken(lines), 'aaj ka plan thoda alag hai');
  assert.ok(lines[1].words[1].e < 6.4);
  assert.equal(lines[1].words[2].e, 6.4);
  sound(lines);
  const early = film();
  insertWords(early, 4.6, 'sa', { duration: LENGTH, maxWords: 4 });
  assert.equal(spoken(early), 'aaj ka plan thoda sa alag');
  sound(early);
});

test('a full line is not made longer than asked', () => {
  const lines = film();
  const made = insertWords(lines, 3.05, 'yaar', { duration: LENGTH, maxWords: 3 });
  assert.equal(made.line.words.length, 1);
  assert.equal(lines.length, 3);
  sound(lines);
});

test('a new sentence does not join the one before it', () => {
  const lines = film();
  lines[0].words[2].w = 'plan.';
  const made = insertWords(lines, 3.1, 'phir', { duration: LENGTH, maxWords: 4 });
  assert.notEqual(made.line.id, 'a');
  sound(lines);
});

test('nothing typed, or no room at all, changes nothing', () => {
  const lines = film();
  assert.equal(insertWords(lines, 1.9, '   ', { duration: LENGTH }), null);
  const packed = [{ id: 'a', s: 0, e: 0.2, words: [{ w: 'a', s: 0, e: 0.1 }, { w: 'b', s: 0.1, e: 0.2 }] }];
  const was = JSON.stringify(packed);
  assert.equal(findSlot(packed, 0.05, 1, 0.2), null);
  assert.equal(insertWords(packed, 0.05, 'c', { duration: 0.2 }), null);
  assert.equal(JSON.stringify(packed), was);
});

test('captions can be started on a video that has none', () => {
  const lines = [];
  insertWords(lines, 9.9, 'the end', { duration: LENGTH });
  assert.equal(spoken(lines), 'the end');
  sound(lines);
});

test('moving a word stops at its neighbours', () => {
  const lines = film();
  retimeWord(lines, lines[0], 2, 0, 0.6, 'move', LENGTH);
  assert.equal(lines[0].words[2].s, 1.6);
  assert.equal(lines[0].words[2].e, 2.2);
  retimeWord(lines, lines[0], 2, 9, 9.6, 'move', LENGTH);
  assert.equal(lines[0].words[2].e, 4.0);
  sound(lines);
});

test('dragging an edge into a neighbour makes the neighbour shorter, but not to nothing', () => {
  const lines = film();
  retimeWord(lines, lines[1], 0, 4.0, 9, 'end', LENGTH);
  assert.ok(Math.abs(lines[1].words[1].e - lines[1].words[1].s - SHORTEST) < 0.002);
  sound(lines);
  retimeWord(lines, lines[1], 0, 0, 0, 'start', LENGTH);                // back across the other line
  assert.ok(lines[0].words[2].e - lines[0].words[2].s >= SHORTEST - 0.002);
  sound(lines);
});

test('any drag leaves the captions in order', () => {
  let seed = 7;
  const random = () => { seed = (seed * 48271) % 2147483647; return seed / 2147483647; };
  const lines = film();
  for (let n = 0; n < 1500; n += 1) {
    const all = everyWord(lines);
    const pick = all[Math.floor(random() * all.length)];
    const how = ['move', 'start', 'end'][Math.floor(random() * 3)];
    const t = random() * 12 - 1;
    retimeWord(lines, pick.line, pick.at, t, t + 0.3, how, LENGTH);
    sound(lines);
  }
});

test('any run of adding, retyping and removing leaves the captions in order', () => {
  let seed = 11;
  const random = () => { seed = (seed * 48271) % 2147483647; return seed / 2147483647; };
  const lines = film();
  for (let n = 0; n < 1500; n += 1) {
    const all = everyWord(lines);
    const pick = all[Math.floor(random() * all.length)];
    const what = random();
    if (what < 0.5 || !pick) insertWords(lines, random() * LENGTH, ['ek', 'do teen', 'x y z w v'][n % 3], { duration: LENGTH, maxWords: 4 });
    else if (what < 0.65) editWord(lines, pick.line, pick.at, ['naya', 'do shabd', ''][n % 3], false, LENGTH);
    else if (what < 0.8) removeWord(lines, pick.line, pick.at, LENGTH);
    else retimeWord(lines, pick.line, pick.at, random() * LENGTH, random() * LENGTH, ['move', 'start', 'end'][n % 3], LENGTH);
    sound(lines);
  }
});

test('removing the last word of a line removes the line', () => {
  const lines = film();
  removeWord(lines, lines[1], 1, LENGTH);
  removeWord(lines, lines[1], 0, LENGTH);
  assert.equal(lines.length, 1);
  sound(lines);
});

test('retyping a block keeps its time, and a special word stays special', () => {
  const lines = film();
  lines[1].words[1].key = true;
  editWord(lines, lines[1], 1, 'bilkul alag', false, LENGTH);
  assert.equal(spoken(lines), 'aaj ka plan thoda bilkul alag');
  assert.equal(lines[1].words[2].key, true);
  assert.equal(lines[1].words[1].s, 4.4);
  assert.equal(lines[1].words[2].e, 6.4);
  sound(lines);
});

test('a mark typed on the timeline while the switch is on is kept', () => {
  const lines = film();
  const made = insertWords(lines, 8, 'sach?', { duration: LENGTH, keep: true });
  assert.equal(made.line.words[made.at].typed, true);
  editWord(lines, lines[0], 0, 'aaj!', true, LENGTH);
  assert.equal(lines[0].words[0].typed, true);
  editWord(lines, lines[0], 1, 'kya', true, LENGTH);
  assert.equal(lines[0].words[1].typed, undefined);
});

test('several words in a tiny block borrow quiet time, or are refused', () => {
  const lines = [{ id: 'a', s: 1, e: 1.2, words: [{ w: 'a', s: 1, e: 1.06 }, { w: 'b', s: 1.06, e: 1.2 }] }];
  const was = JSON.stringify(lines);
  assert.equal(roomFor(lines, lines[0], 0, 3, LENGTH)?.s < 1, true);          // quiet before it
  assert.equal(editWord(lines, lines[0], 0, 'x y z', false, LENGTH), true);
  sound(lines);
  const packed = JSON.parse(was);
  packed[0].words.unshift({ w: 'z', s: 0, e: 1 });
  packed[0].s = 0;
  const before = JSON.stringify(packed);
  assert.equal(editWord(packed, packed[0], 1, 'x y z', false, LENGTH), false);
  assert.equal(JSON.stringify(packed), before);
});

test('many words at the very end of the video stay inside it', () => {
  const lines = film();
  lines[1].words[1].e = 9.99;
  lines[1].e = 10;
  insertWords(lines, 9.95, 'x y z w v', { duration: LENGTH, maxWords: 4 });
  assert.equal(spoken(lines), 'aaj ka plan thoda alag x y z w v');
  sound(lines);
});

test('words refused by a full line leave the others as they were', () => {
  const words = Array.from({ length: 60 }, (_, i) => ({ w: 'k', s: (i * 3) / 10, e: ((i + 1) * 3) / 10 }));
  const lines = [{ id: 'a', s: 0, e: 18, words }];
  const was = JSON.stringify(lines);
  assert.ok(findSlot(lines, 3.15, 2, 20).trim);                          // there is time, but not a place
  assert.equal(insertWords(lines, 3.15, 'one more', { duration: 20, maxWords: 4 }), null);
  assert.equal(JSON.stringify(lines), was);
});
