// Editing caption lines without losing their timing. No screen code here, so it can be tested on its own.
// A word is {w, s, e}, with key: true on the special word of a key line (at most one in a line), and typed: true
// when the person typed its punctuation while "Remove punctuation" was on (such a word is shown as written).
// A line is {id, s, e, words}.

const round = (n) => Math.round(n * 100) / 100;
const LEAST = 0.05;                    // seconds: the time each word gets when several share a short stretch

export const lineText = (line) => line.words.map((w) => w.w).join(' ');
export const tokens = (text) => text.split(/\s+/).filter(Boolean);
export const newId = () => Math.random().toString(36).slice(2, 12).padEnd(10, '0');

// the marks "Remove punctuation" hides (the same list as paluky/subtitles.py)
const MARKS = /[,.?!;:"'`´‘’‚‛“”„‟«»‹›()[\]{}…।॥|‐‑‒–—―\-•·¿¡؟،‼⁇⁈⁉]/gu;
const marksIn = (text) => text.match(MARKS) || [];
const bare = (text) => text.replace(MARKS, '');

/** Does `now` have a mark that `was` didn't? */
function gained(was, now) {
  const had = marksIn(was);
  return marksIn(now).some((mark) => {
    const at = had.indexOf(mark);
    if (at < 0) return true;
    had.splice(at, 1);
    return false;
  });
}

/** Carry the "typed" mark across a correction, and give it to words that gained punctuation while `keep` is on. */
export function markTyped(old, now, keep) {
  const left = [...old];
  const take = (test) => { const at = left.findIndex(test); return at < 0 ? null : left.splice(at, 1)[0]; };
  const same = now.map((w) => take((o) => o.w === w.w));              // unchanged words stay as they were
  now.forEach((w, i) => {
    // for a changed word, what it was before: the same letters, or the word in the same place
    const before = same[i] || take((o) => bare(o.w) === bare(w.w))
      || (old.length === now.length ? take((o) => o === old[i]) : null);
    if (marksIn(w.w).length && (before?.typed || (keep && !same[i] && gained(before?.w || '', w.w)))) w.typed = true;
    else delete w.typed;
  });
}

/** Share the time from s to e among the words, longer words getting more of it. */
function spread(texts, s, e) {
  const end = Math.max(e, s + LEAST * texts.length);
  const total = texts.reduce((n, t) => n + t.length, 0);
  const spare = end - s - LEAST * texts.length;
  const edge = (i, letters) => round(s + LEAST * i + (spare * letters) / total);
  let used = 0;
  return texts.map((w, i) => {
    const from = edge(i, used);
    used += w.length;
    return { w, s: from, e: edge(i + 1, used) };
  });
}

/** Give a line one special word (by its place), or none with -1. */
export function setKey(words, at) {
  words.forEach((w, i) => { if (i === at) w.key = true; else delete w.key; });
}

const keyAt = (words) => words.findIndex((w) => w.key);

/** The words for a corrected line. Words that didn't change keep their own timing; changed ones share the time of the
 *  words they replaced; added ones share time with a neighbour. `start` and `end` are the line's own times.
 *  `keep`: "Remove punctuation" is on, so punctuation typed now is meant to be seen. */
export function retime(old, text, start, end, keep = false) {
  const now = tokens(text);
  const out = shareTimes(old, now, start, end);
  markTyped(old, out, keep);
  // the special word stays special: found again by its spelling, or, if it was retyped, by its place
  const was = keyAt(old);
  if (was >= 0 && out.length) {
    let at = -1;
    out.forEach((w, i) => { if (w.w === old[was].w && (at < 0 || Math.abs(i - was) < Math.abs(at - was))) at = i; });
    if (at < 0 && out.length === old.length) at = was;
    setKey(out, at);
  }
  return out;
}

function shareTimes(old, now, start, end) {
  if (!now.length) return [];
  if (!old.length) return spread(now, start, end);
  if (now.length === old.length) return now.map((w, i) => ({ w, s: old[i].s, e: old[i].e }));

  // the longest run of unchanged words, in order
  const n = old.length;
  const m = now.length;
  const best = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i -= 1) {
    for (let j = m - 1; j >= 0; j -= 1) {
      best[i][j] = old[i].w === now[j] ? best[i + 1][j + 1] + 1 : Math.max(best[i + 1][j], best[i][j + 1]);
    }
  }
  const same = [];
  for (let i = 0, j = 0; i < n && j < m;) {
    if (old[i].w === now[j]) { same.push([i, j]); i += 1; j += 1; } else if (best[i + 1][j] >= best[i][j + 1]) i += 1; else j += 1;
  }
  same.push([n, m]);

  const out = [];
  let i0 = 0;
  let j0 = 0;
  for (let k = 0; k < same.length; k += 1) {
    let [i, j] = same[k];
    const added = now.slice(j0, j);
    if (added.length && i > i0) {
      out.push(...spread(added, old[i0].s, old[i - 1].e));
    } else if (added.length && out.length) {
      const before = out.pop();
      const limit = i < n ? old[i].s : Math.max(before.e, end);
      out.push(...spread([before.w, ...added], before.s, Math.max(before.e, limit)));
    } else if (added.length) {                      // added in front: share with the first unchanged word
      if (i < n) {
        out.push(...spread([...added, now[j]], Math.min(start, old[i].s), old[i].e));
        i0 = i + 1;
        j0 = j + 1;
        continue;
      }
      out.push(...spread(added, start, end));
    }
    if (i < n) out.push({ w: now[j], s: old[i].s, e: old[i].e });
    i0 = i + 1;
    j0 = j + 1;
  }
  return out;
}

/** Two lines cut after the first `count` words, or null if that leaves one of them empty. */
export function splitLine(line, count) {
  if (count <= 0 || count >= line.words.length) return null;
  const cut = line.words[count].s;
  const at = Math.min(Math.max(cut, line.s + 0.05), line.e - 0.05);
  return [
    { id: line.id, s: line.s, e: round(at), words: line.words.slice(0, count) },
    { id: newId(), s: round(at), e: line.e, words: line.words.slice(count) },
  ];
}

export function joinLines(a, b) {
  const words = [...a.words, ...b.words].map((w) => ({ ...w }));
  if (keyAt(words) >= 0) setKey(words, keyAt(words));
  return { id: a.id, s: a.s, e: Math.max(a.e, b.e), words };
}

/** Give a line new start and end times, moving its words with it. */
export function moveLine(line, s, e) {
  const old = Math.max(line.e - line.s, 0.01);
  const to = (t) => round(s + ((Math.min(Math.max(t, line.s), line.e) - line.s) / old) * (e - s));
  line.words = line.words.map((w) => ({ ...w, s: to(w.s), e: to(w.e) }));
  line.s = round(s);
  line.e = round(e);
}

/** The line showing at time t, or -1. Lines are in time order. */
export function lineAt(lines, t) {
  let low = 0;
  let high = lines.length - 1;
  while (low <= high) {
    const mid = (low + high) >> 1;
    if (t < lines[mid].s) high = mid - 1;
    else if (t >= lines[mid].e) low = mid + 1;
    else return mid;
  }
  return -1;
}

// ---------- the timeline: words are blocks of time that never overlap ----------
export const SHORTEST = 0.08;          // seconds: a word can't be made shorter than this
export const MOST_WORDS = 60;          // in one line (the app refuses more)
const NEAR = 0.5;                      // a new word this close to a line can join it

const between = (v, low, high) => Math.min(Math.max(v, low), high);

/** Every word in time order, with its line, its place in the line, and its place among all the words. */
export function everyWord(lines) {
  const out = [];
  lines.forEach((line) => line.words.forEach((word, at) => out.push({ line, word, at, n: out.length })));
  return out;
}

/** A line's times as they were, to keep the same lead-in and hold after its words change. */
const shape = (line) => ({ s: line.s, e: line.e, first: line.words[0].s, last: line.words[line.words.length - 1].e });

/** A line starts no later than its first word, ends no earlier than its last, and doesn't run into its neighbours. */
function settle(lines, line, was, duration) {
  const i = lines.indexOf(line);
  if (i < 0) return;
  const first = line.words[0].s;
  const last = line.words[line.words.length - 1].e;
  const before = lines[i - 1];
  const after = lines[i + 1];
  const floor = before ? before.words[before.words.length - 1].e : 0;
  const ceiling = after ? after.words[0].s : Math.max(duration, last);
  line.s = round(between(first - Math.max(0, was.first - was.s), Math.min(floor, first), first));
  line.e = round(between(last + Math.max(0, was.e - was.last), last, Math.max(ceiling, last)));
  if (before && before.e > line.s) before.e = line.s;
  if (after && after.s < line.e) after.s = line.e;
}

/** Move a word, or one of its edges. `how` is "move", "start" or "end". Moving stops at the neighbours; dragging an
 *  edge into a neighbour makes the neighbour shorter, down to the shortest a word can be. */
export function retimeWord(lines, line, at, s, e, how, duration) {
  const all = everyWord(lines);
  const here = all.find((x) => x.line === line && x.at === at);
  if (!here) return;
  const word = here.word;
  const before = all[here.n - 1];
  const after = all[here.n + 1];
  const touched = new Map([[line, shape(line)]]);
  for (const other of [before, after]) if (other && !touched.has(other.line)) touched.set(other.line, shape(other.line));

  if (how === 'move') {
    const length = word.e - word.s;
    const low = before ? before.word.e : 0;
    const high = (after ? after.word.s : Math.max(duration, word.e)) - length;
    if (high < low) return;
    word.s = round(between(s, low, high));
    word.e = round(word.s + length);
  } else if (how === 'start') {
    const low = before ? before.word.s + SHORTEST : 0;
    // (a word already shorter than usual is left as short as it is, not forced to grow into its neighbour)
    word.s = round(between(s, Math.min(low, word.s), Math.max(word.e - SHORTEST, word.s)));
    if (before && before.word.e > word.s) before.word.e = word.s;
  } else {
    const high = after ? after.word.e - SHORTEST : Math.max(duration, word.e);
    word.e = round(between(e, Math.min(word.s + SHORTEST, word.e), Math.max(high, word.e)));
    if (after && after.word.s < word.e) after.word.s = word.e;
  }
  for (const [each, was] of touched) settle(lines, each, was, duration);
}

/** Where a new word at time t would go: {s, e, trim} (trim: a neighbour that gives up some of its time), or null if
 *  there is no room. `count` is how many words are being added. */
export function findSlot(lines, t, count, duration) {
  const all = everyWord(lines);
  const want = Math.max(0.4, 0.25 * count);
  const need = LEAST * count;
  const next = all.findIndex((x) => x.word.s > t);
  const after = next < 0 ? null : all[next];
  const before = all[(next < 0 ? all.length : next) - 1] || null;
  const low = before ? before.word.e : 0;
  const high = after ? after.word.s : duration;
  if (t >= low - 0.001 && high - low >= Math.max(0.15, need)) {  // there is a quiet gap here
    const length = Math.min(want, high - low);
    const s = between(t - 0.05, low, high - length);
    return { s: round(s), e: round(s + length), trim: null };
  }
  // no gap: speech models often stretch a word over the one they missed, so a neighbour gives up some of its time
  const sizeOf = (x) => (x ? x.word.e - x.word.s : 0);
  let giver = before && t < before.word.e ? before : null;
  if (!giver) giver = sizeOf(before) >= sizeOf(after) ? before : after;
  const size = sizeOf(giver);
  if (!giver || size < Math.max(SHORTEST * 2, need + SHORTEST)) return null;
  const { word } = giver;
  const length = Math.max(need, Math.min(want, size / 2));
  const tail = giver === before && (giver !== after) && t >= (word.s + word.e) / 2;
  if (tail) {
    const s = between(t, word.s + SHORTEST, word.e - Math.max(SHORTEST, length));
    return { s: round(s), e: round(word.e), trim: { word, e: round(s) } };
  }
  const e = between(giver === before ? t : word.s + length, word.s + Math.max(SHORTEST, length), word.e - SHORTEST);
  return { s: round(word.s), e: round(e), trim: { word, s: round(e) } };
}

/** Put missed words in at time t. Returns {line, at} of the first one, or null if there is no room. */
export function insertWords(lines, t, text, { duration, maxWords = 4, keep = false } = {}) {
  const said = tokens(text).slice(0, MOST_WORDS);
  if (!said.length) return null;
  const slot = findSlot(lines, t, said.length, duration);
  if (!slot) return null;
  const owner = slot.trim ? lines.find((l) => l.words.includes(slot.trim.word)) : null;
  const ownerWas = owner ? shape(owner) : null;
  const untrimmed = slot.trim ? { s: slot.trim.word.s, e: slot.trim.word.e } : null;
  if (slot.trim) {
    if (slot.trim.s !== undefined) slot.trim.word.s = slot.trim.s;
    if (slot.trim.e !== undefined) slot.trim.word.e = slot.trim.e;
  }
  const words = spread(said, slot.s, slot.e);
  markTyped([], words, keep);

  // which line takes them
  const all = everyWord(lines);
  const next = all.find((x) => x.word.s >= slot.e - 0.001);
  const earlier = all.filter((x) => x.word.s < slot.s);
  const before = earlier[earlier.length - 1];
  const room = (line) => line.words.length + words.length <= maxWords;
  let line = null;
  if (before && next && before.line === next.line) {
    line = before.line;                                   // between two words of one line: it can only go there
    if (line.words.length + words.length > MOST_WORDS) {
      if (untrimmed) Object.assign(slot.trim.word, untrimmed);
      return null;
    }
  } else {
    const finished = before && /[.?!।॥…]$/.test(before.word.w);       // a new sentence doesn't join the old one
    const near = [
      before && !finished && room(before.line) ? { line: before.line, gap: words[0].s - before.word.e } : null,
      next && room(next.line) ? { line: next.line, gap: next.word.s - words[words.length - 1].e } : null,
    ].filter((c) => c && c.gap <= NEAR).sort((a, b) => a.gap - b.gap);
    line = near[0]?.line || null;
  }

  if (line) {
    const was = line === owner ? ownerWas : shape(line);
    const at = line.words.filter((w) => w.s < words[0].s).length;
    line.words.splice(at, 0, ...words);
    // the line stretches to take the new words in
    was.first = Math.min(was.first, words[0].s);
    was.s = Math.min(was.s, words[0].s);
    was.last = Math.max(was.last, words[words.length - 1].e);
    was.e = Math.max(was.e, was.last);
    if (owner && owner !== line) settle(lines, owner, ownerWas, duration);
    settle(lines, line, was, duration);
    return { line, at };
  }

  const first = words[0].s;
  const last = words[words.length - 1].e;
  const fresh = { id: newId(), s: first, e: last, words };
  const place = lines.filter((l) => l.words[0].s < first).length;
  lines.splice(place, 0, fresh);
  if (owner) settle(lines, owner, ownerWas, duration);
  // a very short new line is held a little, so it can be read
  settle(lines, fresh, { s: first, e: Math.max(last, first + 0.5), first, last }, duration);
  return { line: fresh, at: 0 };
}

export function removeWord(lines, line, at, duration) {
  const was = shape(line);
  line.words.splice(at, 1);
  if (!line.words.length) lines.splice(lines.indexOf(line), 1);
  else settle(lines, line, was, duration);
}

/** The time a block can share among `count` words: its own, and quiet time beside it if that's too little.
 *  {s, e}, or null if they don't fit. */
export function roomFor(lines, line, at, count, duration) {
  const all = everyWord(lines);
  const here = all.find((x) => x.line === line && x.at === at);
  if (!here) return null;
  let { s, e } = here.word;
  if (count < 2) return { s, e };
  const need = LEAST * count;
  const after = all[here.n + 1];
  const before = all[here.n - 1];
  if (e - s < need) e = round(Math.max(e, Math.min(s + need, after ? after.word.s : duration)));
  if (e - s < need) s = round(Math.min(s, Math.max(e - need, before ? before.word.e : 0)));
  return e - s >= need - 0.001 ? { s, e } : null;
}

/** Retype one block. Several words share its time; nothing at all removes it. False if the new words don't fit. */
export function editWord(lines, line, at, text, keep, duration) {
  const said = tokens(text);
  const old = line.words[at];
  if (!old) return false;
  if (!said.length) { removeWord(lines, line, at, duration); return true; }
  if (said.length === 1 && said[0] === old.w) return true;
  const some = said.slice(0, MOST_WORDS - line.words.length + 1);
  const time = roomFor(lines, line, at, some.length, duration);
  if (!some.length || !time) return false;
  const words = some.length === 1 ? [{ w: some[0], s: old.s, e: old.e }] : spread(some, time.s, time.e);
  markTyped([old], words, keep);
  if (old.key) {
    const same = words.findIndex((w) => w.w === old.w);
    words[Math.max(same, 0)].key = true;
  }
  const was = shape(line);
  line.words.splice(at, 1, ...words);
  was.first = Math.min(was.first, words[0].s);          // the line stretches if the words took quiet time beside it
  was.s = Math.min(was.s, words[0].s);
  was.last = Math.max(was.last, words[words.length - 1].e);
  was.e = Math.max(was.e, was.last);
  settle(lines, line, was, duration);
  return true;
}
