// Editing caption lines without losing their timing. No screen code here, so it can be tested on its own.
// A word is {w, s, e}; a line is {id, s, e, words}.

const round = (n) => Math.round(n * 100) / 100;

export const lineText = (line) => line.words.map((w) => w.w).join(' ');
export const tokens = (text) => text.split(/\s+/).filter(Boolean);
export const newId = () => Math.random().toString(36).slice(2, 12).padEnd(10, '0');

/** Share the time from s to e among the words, longer words getting more of it. */
function spread(texts, s, e) {
  const end = Math.max(e, s + 0.05 * texts.length);
  const total = texts.reduce((n, t) => n + t.length, 0);
  let used = 0;
  return texts.map((w) => {
    const from = s + ((end - s) * used) / total;
    used += w.length;
    return { w, s: round(from), e: round(s + ((end - s) * used) / total) };
  });
}

/** The words for a corrected line. Words that didn't change keep their own timing; changed ones share the time of the
 *  words they replaced; added ones share time with a neighbour. `start` and `end` are the line's own times. */
export function retime(old, text, start, end) {
  const now = tokens(text);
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

export const joinLines = (a, b) => ({ id: a.id, s: a.s, e: Math.max(a.e, b.e), words: [...a.words, ...b.words] });

/** Give a line new start and end times, moving its words with it. */
export function moveLine(line, s, e) {
  const old = Math.max(line.e - line.s, 0.01);
  const to = (t) => round(s + ((Math.min(Math.max(t, line.s), line.e) - line.s) / old) * (e - s));
  line.words = line.words.map((w) => ({ w: w.w, s: to(w.s), e: to(w.e) }));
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
