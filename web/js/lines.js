// The "Words" tab: every caption line, editable like a text editor. Enter cuts a line in two, Backspace at the start
// joins it to the one above.
import { h, toast, clock } from './ui.js';
import { lineText, tokens, retime, splitLine, joinLines, moveLine, lineAt, newId, setKey } from './words.js';

const growsByItself = CSS.supports('field-sizing', 'content');

export function linesPane(ed) {
  const list = h('ol', { class: 'lines' });
  const undo = h('button', { type: 'button', class: 'btn small', title: 'Ctrl+Z', onClick: () => ed.undo() }, 'Undo');
  const redo = h('button', { type: 'button', class: 'btn small', title: 'Ctrl+Y', onClick: () => ed.redo() }, 'Redo');
  const findText = h('input', { class: 'field', placeholder: 'Find', 'aria-label': 'Text to find' });
  const withText = h('input', { class: 'field', placeholder: 'Replace with', 'aria-label': 'Replace with' });
  const found = h('p', { class: 'fine', role: 'status' });
  const findForm = h('form', { class: 'find', hidden: true, onSubmit: (e) => { e.preventDefault(); replaceAll(); } },
    findText, withText, h('button', { type: 'submit', class: 'btn small' }, 'Replace all'), found);
  const findButton = h('button', { type: 'button', class: 'btn small', 'aria-expanded': 'false', onClick: () => {
    findForm.hidden = !findForm.hidden;
    findButton.setAttribute('aria-expanded', String(!findForm.hidden));
    if (!findForm.hidden) findText.focus();
  } }, 'Find and replace');
  const element = h('div', { class: 'pane', role: 'tabpanel' },
    h('div', { class: 'tools' }, undo, redo, h('button', { type: 'button', class: 'btn small', onClick: () => addLine() }, 'Add line'), findButton),
    findForm, list,
    h('p', { class: 'hint' }, 'Type to fix words. Enter cuts a line at the cursor. Backspace at the start joins it to the line above. '
      + 'A word that was missed can also be added on the timeline. Space plays or pauses, ← → move 2 seconds, ↑ ↓ change the volume.'));

  let rows = [];
  let drawing = false;
  let current = -1;

  const indexOf = (line) => ed.captions.indexOf(line);

  function focusLine(index, caret) {
    const area = rows[index]?.querySelector('textarea');
    if (!area) return;
    area.focus();
    const at = caret ?? area.value.length;
    area.setSelectionRange(at, at);
  }

  function cut(line, count) {
    const parts = splitLine(line, count);
    if (!parts) { toast('Put the cursor between two words, then press Enter.'); return; }
    const i = indexOf(line);
    ed.apply(null, 'captions', () => ed.captions.splice(i, 1, ...parts));
    draw();
    focusLine(i + 1, 0);
  }

  function join(i) {
    const a = ed.captions[i];
    const b = ed.captions[i + 1];
    if (!a || !b) return;
    if (a.words.length + b.words.length > 60) { toast('That line would be too long to read.'); return; }
    const caret = lineText(a).length;
    ed.apply(null, 'captions', () => ed.captions.splice(i, 2, joinLines(a, b)));
    draw();
    focusLine(i, caret);
  }

  function remove(line) {
    const i = indexOf(line);
    if (i < 0) return;
    ed.apply(null, 'captions', () => ed.captions.splice(i, 1));
    draw();
  }

  /** The first quiet stretch at or after t that can hold a line, as [position in the list, start, end]. */
  function gapFrom(t) {
    const lines = ed.captions;
    for (let i = 0; i <= lines.length; i += 1) {
      const s = Math.max(t, i ? lines[i - 1].e : 0);
      const e = Math.min(s + 1.5, i < lines.length ? lines[i].s : ed.duration);
      if (e - s >= 0.3) return [i, s, e];
    }
    return null;
  }

  function addLine() {
    const lines = ed.captions;
    const gap = gapFrom(ed.time()) || gapFrom(0);
    if (!gap) { toast('There’s no quiet gap for another line. Cut a line in two instead.'); return; }
    const [i, s, e] = gap;
    const line = { id: newId(), s: Math.round(s * 100) / 100, e: Math.round(e * 100) / 100, words: [] };
    line.words = retime([], 'New caption', line.s, line.e);
    ed.apply(null, 'captions', () => lines.splice(i, 0, line));
    draw();
    ed.seek(line.s + 0.1);
    focusLine(i);
    rows[i].querySelector('textarea').select();
  }

  function replaceAll() {
    const wanted = findText.value;
    if (!wanted.trim()) { findText.focus(); return; }
    const pattern = new RegExp(wanted.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'giu');
    let count = 0;
    const changes = [];
    for (const line of ed.captions) {
      const text = lineText(line);
      const hits = text.match(pattern);
      if (!hits) continue;
      count += hits.length;
      changes.push([line, text.replace(pattern, () => withText.value)]);
    }
    if (count) {
      ed.apply(null, 'captions', () => {
        for (const [line, text] of changes) {
          line.words = retime(line.words, text, line.s, line.e, ed.style.no_punct).slice(0, 60);
        }
        for (let i = ed.captions.length - 1; i >= 0; i -= 1) if (!ed.captions[i].words.length) ed.captions.splice(i, 1);
      });
      draw();
    }
    found.textContent = count ? `Replaced ${count}.` : 'Nothing found.';
  }

  function setTimes(line, start, end) {
    const i = indexOf(line);
    const before = ed.captions[i - 1];
    const after = ed.captions[i + 1];
    let s = Number.isFinite(start) ? start : line.s;
    let e = Number.isFinite(end) ? end : line.e;
    s = Math.min(Math.max(s, before ? before.s + 0.1 : 0), ed.duration - 0.1);
    e = Math.max(Math.min(e, after ? after.e - 0.1 : ed.duration), s + 0.1);
    ed.apply(null, 'captions', () => {
      if (before && before.e > s) moveLine(before, before.s, s);
      if (after && after.s < e) moveLine(after, e, after.e);
      moveLine(line, s, e);
    });
    draw();
    ed.seek(s + 0.01);
  }

  function row(line) {
    // far enough into the line to be inside it, or, with a special word, to see it after it has arrived
    const inside = () => line.s + (ed.style.impact && line.words.some((w) => w.key) ? Math.min(0.85, (line.e - line.s) * 0.8)
      : Math.min(0.25, (line.e - line.s) / 2));
    const jump = h('button', { type: 'button', class: 'jump', title: 'Show this line in the video', onClick: () => ed.seek(inside()) }, clock(line.s, true));
    const area = h('textarea', { rows: '1', maxlength: '400', spellcheck: 'false', 'aria-label': `Caption at ${clock(line.s, true)}`, value: lineText(line) });
    if (growsByItself) area.style.fieldSizing = 'content';
    else area.rows = Math.max(1, Math.ceil(area.value.length / 34));
    let base = line.words;
    // the special word of this line: shown as a small mark, chosen in the row's extra controls
    const mark = h('span', { class: 'key-mark', hidden: true });
    const special = h('select', { 'aria-label': 'Special word in this line' });
    special.addEventListener('change', () => {
      ed.apply(null, 'captions', () => setKey(line.words, Number(special.value)));
      ed.settle();
      base = line.words.map((w) => ({ ...w }));
      showKey();
    });
    function showKey() {
      const at = line.words.findIndex((w) => w.key);
      special.replaceChildren(h('option', { value: '-1' }, 'None'), ...line.words.map((w, i) => h('option', { value: String(i) }, w.w)));
      special.value = String(at);
      mark.hidden = !ed.style.impact || at < 0;
      mark.textContent = at < 0 ? '' : line.words[at].w;
    }
    showKey();
    area.addEventListener('focus', () => {
      showKey();
      base = line.words.map((w) => ({ ...w }));
      const t = ed.time();
      if (!ed.playing() && (t < line.s || t >= line.e)) jump.click();
    });
    area.addEventListener('input', () => {
      if (/\n/.test(area.value)) area.value = area.value.replace(/\n+/g, ' ');
      ed.apply(`text:${line.id}`, 'captions', () => {
        line.words = retime(base, area.value, line.s, line.e, ed.style.no_punct).slice(0, 60);
      });
      showKey();
    });
    area.addEventListener('keydown', (e) => {
      if (e.isComposing) return;                      // typing Hindi or Telugu with an input method
      if (e.key === 'Enter') {
        e.preventDefault();
        cut(line, tokens(area.value.slice(0, area.selectionStart)).length);
      } else if (e.key === 'Backspace' && !area.selectionStart && !area.selectionEnd && indexOf(line) > 0) {
        e.preventDefault();
        join(indexOf(line) - 1);
      } else if (e.key === 'Escape') {
        area.blur();
      }
    });
    area.addEventListener('blur', () => {
      if (drawing) return;
      ed.settle();
      if (!line.words.length) remove(line);
    });

    const timeBox = (label, value, set) => h('label', {}, label,
      h('input', { type: 'number', step: '0.1', min: '0', value: value.toFixed(2), onChange: (e) => set(parseFloat(e.target.value)) }));
    const keep = (e) => e.preventDefault();           // buttons mustn't take the cursor out of the line
    const action = (label, fn) => h('button', { type: 'button', class: 'btn small', onMousedown: keep, onClick: fn }, label);
    return h('li', { class: 'line-row' }, jump, area, mark,
      h('div', { class: 'line-more' },
        ed.style.impact ? h('label', {}, 'Special word', special) : null,
        timeBox('Start', line.s, (v) => setTimes(line, v, NaN)),
        timeBox('End', line.e, (v) => setTimes(line, NaN, v)),
        action('Cut in two', () => cut(line, tokens(area.value.slice(0, area.selectionStart)).length || Math.ceil(line.words.length / 2))),
        indexOf(line) < ed.captions.length - 1 ? action('Join next', () => join(indexOf(line))) : null,
        action('Delete', () => remove(line))));
  }

  function draw() {
    drawing = true;
    const scroll = list.scrollTop;
    rows = ed.captions.map(row);
    if (rows.length) list.replaceChildren(...rows);
    else list.replaceChildren(h('li', { class: 'empty' }, 'No captions yet. Move the video to where someone speaks and press Add line.'));
    list.scrollTop = scroll;
    drawing = false;
    current = -1;
    tick(ed.time(), false);
  }

  function tick(t, playing) {
    const i = lineAt(ed.captions, t);
    if (i === current) return;
    rows[current]?.classList.remove('now');
    current = i;
    const now = rows[i];
    if (!now) return;
    now.classList.add('now');
    if (list.contains(document.activeElement) && !playing) return;
    const top = now.offsetTop;
    if (top < list.scrollTop || top + now.offsetHeight > list.scrollTop + list.clientHeight) {
      list.scrollTop = top - list.clientHeight / 3;
    }
  }

  return {
    element,
    draw,
    tick,
    history(canUndo, canRedo) { undo.disabled = !canUndo; redo.disabled = !canRedo; },
  };
}
