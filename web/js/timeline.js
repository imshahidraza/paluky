// The timeline under the video: the sound drawn as a wave, and every word as a block of time. A missed word can be
// added where it was said; any word can be moved, made longer or shorter, retyped or removed.
import { h, toast, clock, store } from './ui.js';
import { retimeWord, findSlot, insertWords, removeWord, editWord, roomFor, tokens } from './words.js';

const PEAKS = 100;                          // values a second in the sound wave (paluky/media.py)
const ZOOMS = [25, 40, 65, 100, 150, 230, 350, 520];       // pixels a second
const PAD = 8;                              // space before the first moment, so its edge can be taken hold of
const RULER = 18;                           // heights, in pixels, matching app.css
const WORDS_AT = 60;
const TALL = 100;
const EDGE = 8;                             // how close to a block's end counts as taking its edge
const NO_ROOM = 'There’s no room here. Make the word beside it shorter first.';
const NO_FIT = 'This word’s time is too short for that many words. Make it longer first.';

export function timelinePane(ed) {
  const usual = 230;
  let zoom = ZOOMS.includes(store.get('zoom', usual)) ? store.get('zoom', usual) : usual;
  let open = store.get('timeline', true) !== false;
  let peaks = null;
  let waveNote = 'Drawing the sound wave';
  let chosen = null;                        // the selected word: {id of its line, place in the line}
  let box = null;                           // the typing box, while one is open
  let drag = null;
  let lastClick = null;
  let frame = 0;
  let shownAt = -1;
  let turned = 0;                           // wheel movement not yet turned into a zoom step
  let closed = false;

  const canvas = h('canvas', { class: 'tl-wave', 'aria-hidden': 'true' });
  const blocks = h('div', {});
  const head = h('div', { class: 'tl-head' });
  const content = h('div', { class: 'tl-content' }, blocks, head);
  const scroller = h('div', { class: 'tl-scroll' }, content);
  const body = h('div', { class: 'tl-body' }, canvas, scroller);

  const add = h('button', { type: 'button', class: 'btn small main', title: 'Add a word where the video is now', onClick: () => startAdd(ed.time()) }, '+ Add word');
  const bin = h('button', { type: 'button', class: 'btn small', title: 'Delete key', disabled: true, onClick: () => remove() }, 'Delete word');
  const info = h('span', { class: 'tl-info', role: 'status' });
  const further = h('button', { type: 'button', class: 'btn small tl-zoom', 'aria-label': 'Zoom out', title: 'Zoom out', onClick: () => zoomBy(-1) }, '−');
  const closer = h('button', { type: 'button', class: 'btn small tl-zoom', 'aria-label': 'Zoom in', title: 'Zoom in', onClick: () => zoomBy(1) }, '+');
  const fold = h('button', { type: 'button', class: 'btn small quiet tl-fold', onClick: () => show(!open) });
  const element = h('section', { class: 'timeline', 'aria-label': 'Timeline' },
    h('div', { class: 'tl-bar' }, h('h2', {}, 'Timeline'), add, bin, info, h('div', { class: 'tl-tools' }, further, closer, fold)), body);

  const toX = (t) => PAD + t * zoom;
  const toT = (x) => Math.min(Math.max((x - PAD) / zoom, 0), ed.duration);

  function selected() {
    const line = chosen && ed.captions.find((l) => l.id === chosen.id);
    const word = line?.words[chosen.at];
    return word ? { line, at: chosen.at, word } : null;
  }

  // ---------- drawing ----------
  function later() {
    if (!frame && !closed) frame = requestAnimationFrame(render);
  }

  const widen = () => { content.style.width = `${Math.max(scroller.clientWidth, Math.ceil(toX(ed.duration)) + PAD)}px`; };

  function render() {
    cancelAnimationFrame(frame);
    frame = 0;
    further.disabled = zoom === ZOOMS[0];
    closer.disabled = zoom === ZOOMS[ZOOMS.length - 1];
    describe();
    if (!open || !scroller.clientWidth) return;
    widen();
    paint();
    place();
    moveHead();
  }

  function describe() {
    const now = selected();
    bin.disabled = !now;
    const text = now ? `“${now.word.w}” ${clock(now.word.s, true)} to ${clock(now.word.e, true)}`
      : 'Click empty space to add a word. Drag words to retime.';
    if (info.textContent !== text) { info.textContent = text; info.title = text; }
  }

  /** The times along the top and the sound wave, for the part in view. */
  function paint() {
    const wide = scroller.clientWidth;
    const sharp = window.devicePixelRatio || 1;
    canvas.width = Math.round(wide * sharp);
    canvas.height = Math.round(TALL * sharp);
    canvas.style.width = `${wide}px`;
    const draw = canvas.getContext('2d');
    draw.setTransform(sharp, 0, 0, sharp, 0, 0);
    const left = scroller.scrollLeft;
    draw.font = '11px Manrope, sans-serif';
    draw.fillStyle = '#8d827c';
    const step = [0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300].find((s) => s * zoom >= 64) || 600;
    for (let k = Math.max(0, Math.floor((left - PAD) / zoom / step) - 1); k * step <= ed.duration; k += 1) {
      const x = toX(k * step) - left;
      if (x > wide) break;
      draw.fillRect(Math.round(x), 0, 1, 6);
      draw.fillText(clock(k * step, step < 1), Math.round(x) + 4, 12);
    }
    const middle = (RULER + WORDS_AT) / 2;
    if (!peaks) {
      draw.fillText(waveNote, 12, middle + 4);
      return;
    }
    draw.fillStyle = '#d0590f';
    const reach = (WORDS_AT - RULER) / 2 - 3;
    for (let x = 0; x < wide; x += 2) {
      const from = (x + left - PAD) / zoom;
      const to = (x + 2 + left - PAD) / zoom;
      if (to < 0 || from > ed.duration) continue;
      let i = Math.max(0, Math.floor(from * PEAKS));
      const end = Math.min(peaks.length, Math.max(i + 1, Math.ceil(to * PEAKS)));
      let loudest = 0;
      for (; i < end; i += 1) if (peaks[i] > loudest) loudest = peaks[i];
      const tall = Math.max(0.5, (loudest / 255) * reach);
      draw.fillRect(x, middle - tall, 1.4, tall * 2);
    }
  }

  /** Blocks for the words in view only: a long video has thousands. */
  function place() {
    const from = (scroller.scrollLeft - 300) / zoom;
    const to = (scroller.scrollLeft + scroller.clientWidth + 300) / zoom;
    const nodes = [];
    for (const line of ed.captions) {
      if (line.e < from || line.s > to) continue;
      nodes.push(h('div', { class: 'tl-line', style: `left:${toX(line.s)}px;width:${Math.max(2, (line.e - line.s) * zoom)}px` }));
      line.words.forEach((word, at) => {
        const on = chosen && chosen.id === line.id && chosen.at === at;
        const wide = Math.max(4, (word.e - word.s) * zoom - 1);
        const node = h('div', {
          class: `tl-word${word.key && ed.style.impact ? ' key' : ''}${on ? ' sel' : ''}${wide < 40 ? ' tiny' : ''}`,
          style: `left:${toX(word.s)}px;width:${wide}px`,
          title: `${word.w}  (${clock(word.s, true)} to ${clock(word.e, true)})`,
        }, h('span', {}, word.w));
        node.found = { line, word };
        nodes.push(node);
      });
    }
    blocks.replaceChildren(...nodes);
  }

  function moveHead() { head.style.left = `${toX(ed.time())}px`; }

  /** The video moved: follow it. */
  function tick(t, playing) {
    moveHead();
    const jumped = Math.abs(t - shownAt) > 0.001;
    shownAt = t;
    if (!jumped || !open || drag || box) return;
    const wide = scroller.clientWidth;
    const x = toX(t) - scroller.scrollLeft;
    if (x < 4 || x > wide * (playing ? 0.85 : 1) - 4) scroller.scrollLeft = toX(t) - wide * (playing ? 0.15 : 0.5);
  }

  function zoomBy(steps, under) {
    const next = ZOOMS[Math.min(ZOOMS.length - 1, Math.max(0, ZOOMS.indexOf(zoom) + steps))];
    if (next === zoom) return;
    // the moment under the pointer (or the playing position, or the middle) stays where it is
    const head_ = toX(ed.time()) - scroller.scrollLeft;
    const at = under ?? (head_ >= 0 && head_ <= scroller.clientWidth ? head_ : scroller.clientWidth / 2);
    const moment = (scroller.scrollLeft + at - PAD) / zoom;
    closeBox(true);
    zoom = next;
    store.set('zoom', zoom);
    widen();
    scroller.scrollLeft = toX(moment) - at;
    render();
  }

  function show(wanted) {
    closeBox(true);
    open = wanted;
    if (!open) chosen = null;                // nothing hidden can be deleted by a key
    store.set('timeline', open);
    element.classList.toggle('closed', !open);
    fold.textContent = open ? 'Hide' : 'Show';
    fold.setAttribute('aria-expanded', String(open));
    later();
  }

  // ---------- typing a word ----------
  function openBox(s, e, value, hint, done) {
    const input = h('input', { class: 'tl-input', type: 'text', maxlength: '200', value, placeholder: hint, 'aria-label': hint, spellcheck: 'false', autocomplete: 'off' });
    const ghost = h('div', { class: 'tl-ghost', style: `left:${toX(s)}px;width:${Math.max(4, (e - s) * zoom)}px` });
    const furthest = scroller.scrollLeft + scroller.clientWidth - 204;
    input.style.left = `${Math.max(scroller.scrollLeft + 4, Math.min(toX(s), furthest))}px`;
    let finished = false;
    const finish = (keep) => {
      if (finished) return;
      finished = true;
      box = null;
      input.remove();
      ghost.remove();
      if (keep) done(input.value);
      later();
    };
    input.addEventListener('keydown', (event) => {
      if (event.isComposing) return;                   // typing Hindi or Telugu with an input method
      if (event.key === 'Enter') { event.preventDefault(); finish(true); }
      if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); finish(false); }
    });
    input.addEventListener('blur', () => finish(true));
    content.append(ghost, input);
    box = { finish };
    input.focus();
    input.select();
  }

  function closeBox(keep) { box?.finish(keep); }

  function startAdd(t) {
    closeBox(true);
    if (!open) show(true);
    if (ed.playing()) ed.pause();
    const slot = findSlot(ed.captions, t, 1, ed.duration);
    if (!slot) { toast(NO_ROOM); return; }
    chosen = null;
    ed.seek(slot.s + 0.02);
    const x = toX(slot.s) - scroller.scrollLeft;
    if (x < 0 || x > scroller.clientWidth - 40) scroller.scrollLeft = toX(slot.s) - scroller.clientWidth / 2;
    render();
    openBox(slot.s, slot.e, '', 'Type the missing word', (text) => {
      if (!tokens(text).length) return;
      if (!findSlot(ed.captions, t, tokens(text).length, ed.duration)) { toast(NO_ROOM); return; }
      let made = null;
      ed.apply(null, 'captions', () => {
        made = insertWords(ed.captions, t, text, { duration: ed.duration, maxWords: ed.style.max_words, keep: ed.style.no_punct });
      });
      ed.settle();
      if (!made) { toast('That line is full. Cut it in two first.'); return; }
      chosen = { id: made.line.id, at: made.at };
      ed.captionsMoved();
      ed.seek(made.line.words[made.at].s + 0.02);
    });
  }

  function startEdit(line, word) {
    openBox(word.s, word.e, word.w, 'Change this word', (text) => {
      const at = line.words.indexOf(word);
      if (at < 0 || text.trim() === word.w) return;
      if (!roomFor(ed.captions, line, at, tokens(text).length, ed.duration)) { toast(NO_FIT); return; }
      ed.apply(null, 'captions', () => editWord(ed.captions, line, at, text, ed.style.no_punct, ed.duration));
      ed.settle();
      ed.captionsMoved();
    });
  }

  function remove() {
    const now = selected();
    if (!now) return false;
    ed.apply(null, 'captions', () => removeWord(ed.captions, now.line, now.at, ed.duration));
    ed.settle();
    chosen = null;
    ed.captionsMoved();
    render();
    return true;
  }

  // ---------- the pointer ----------
  function edgeAt(node, clientX) {
    const r = node.getBoundingClientRect();
    const near = Math.min(EDGE, r.width / 3);
    if (clientX - r.left <= near) return 'start';
    return r.right - clientX <= near ? 'end' : 'move';
  }

  scroller.addEventListener('pointerdown', (e) => {
    if (e.button !== 0 || e.target.closest('.tl-input')) return;
    const r = scroller.getBoundingClientRect();
    if (e.clientY - r.top >= scroller.clientHeight) return;               // the scroll bar
    e.preventDefault();
    const x = e.clientX - r.left + scroller.scrollLeft;
    const node = e.target.closest('.tl-word');
    const found = node?.found;
    const how = node ? edgeAt(node, e.clientX) : null;
    const typing = Boolean(box);
    document.activeElement?.blur?.();                                       // finishes any typing first
    scroller.setPointerCapture(e.pointerId);
    if (found) {
      const at = found.line.words.indexOf(found.word);
      if (at < 0) return;
      chosen = { id: found.line.id, at };
      const i = ed.captions.indexOf(found.line);
      const near = [ed.captions[i - 1], found.line, ed.captions[i + 1]].filter(Boolean);
      drag = { kind: 'word', how, line: found.line, at, word: found.word, x: e.clientX, s: found.word.s, e: found.word.e,
        saved: near.map((line) => [line, JSON.stringify(line)]), moved: false };
      render();
    } else {
      chosen = null;
      const scrub = e.clientY - r.top < WORDS_AT;
      // a click that only closed a typing box doesn't open another
      drag = { kind: scrub ? 'scrub' : 'gap', x: e.clientX, t: toT(x), moved: false, typing };
      if (scrub) ed.seek(drag.t);
      render();
    }
  });

  scroller.addEventListener('pointermove', (e) => {
    if (!drag) {
      const node = e.target.closest?.('.tl-word');
      if (node) node.style.cursor = edgeAt(node, e.clientX) === 'move' ? 'grab' : 'ew-resize';
      return;
    }
    const dx = e.clientX - drag.x;
    if (!drag.moved && Math.abs(dx) < 4) return;
    drag.moved = true;
    if (drag.kind !== 'word') {
      ed.seek(toT(e.clientX - scroller.getBoundingClientRect().left + scroller.scrollLeft));
      return;
    }
    const by = dx / zoom;
    ed.apply('timeline-drag', 'captions', () => {
      for (const [line, was] of drag.saved) Object.assign(line, JSON.parse(was));      // always from where it began
      retimeWord(ed.captions, drag.line, drag.at, drag.s + by, drag.e + by, drag.how, ed.duration);
    });
    const word = drag.line.words[drag.at];
    ed.seek(drag.how === 'end' ? word.e - 0.02 : word.s + 0.02);
    render();
  });

  function drop(e) {
    const was = drag;
    drag = null;
    if (!was) return;
    if (was.kind === 'word') {
      const word = was.line.words[was.at];
      if (was.moved) {
        ed.settle();
        ed.captionsMoved();
        lastClick = null;
      } else if (e.type === 'pointerup') {
        // two quick clicks on a word retype it
        if (lastClick && lastClick.word === word && e.timeStamp - lastClick.at < 450) {
          lastClick = null;
          startEdit(was.line, word);
        } else {
          lastClick = { word, at: e.timeStamp };
          if (!ed.playing()) ed.seek(word.s + 0.02);
        }
      }
    } else if (was.kind === 'gap' && !was.moved && !was.typing && e.type === 'pointerup') {
      startAdd(was.t);
    }
    later();
  }
  scroller.addEventListener('pointerup', drop);
  scroller.addEventListener('pointercancel', drop);

  scroller.addEventListener('scroll', later);
  scroller.addEventListener('wheel', (e) => {
    if (e.ctrlKey || e.metaKey) {                          // zoom, also by pinching a touchpad
      e.preventDefault();
      turned += e.deltaY * (e.deltaMode === 1 ? 30 : 1);
      if (Math.abs(turned) >= 50) {
        zoomBy(turned < 0 ? 1 : -1, e.clientX - scroller.getBoundingClientRect().left);
        turned = 0;
      }
    } else if (!e.shiftKey && Math.abs(e.deltaY) > Math.abs(e.deltaX) && content.offsetWidth > scroller.clientWidth) {
      e.preventDefault();                                   // an ordinary wheel moves along the video
      scroller.scrollLeft += e.deltaY * (e.deltaMode === 1 ? 30 : 1);
    }
  }, { passive: false });

  const size = new ResizeObserver(later);
  size.observe(body);

  fetch(`/api/projects/${ed.id}/wave`).then((r) => {
    if (!r.ok) throw new Error(`wave ${r.status}`);
    return r.arrayBuffer();
  }).then((data) => { peaks = new Uint8Array(data); later(); })
    .catch(() => { waveNote = 'The sound wave couldn’t be drawn. The words still work.'; later(); });

  show(open);

  return {
    element,
    tick,
    /** The captions changed. */
    draw: later,
    /** The captions were replaced (undo, re-cut): forget what was selected or being typed. */
    reset() { closeBox(false); chosen = null; drag = null; later(); },
    remove,
    deselect() {
      if (!chosen) return false;
      chosen = null;
      later();
      return true;
    },
    close() {
      closeBox(false);
      closed = true;
      cancelAnimationFrame(frame);
      size.disconnect();
    },
  };
}
