// The editor: holds the captions and style being worked on, saves them as they change, keeps undo history, and runs
// the export.
import { h, api, toast, bar, percent, languagePicker } from './ui.js';
import { createStage } from './stage.js';
import { linesPane } from './lines.js';
import { looksPane } from './looks.js';
import { timelinePane } from './timeline.js';

const SAVE_AFTER = 200;   // milliseconds; changes made in that time are sent together

export function openEditor(root, project, { config, reload }) {
  const url = `/api/projects/${project.id}`;
  let captions = project.captions;
  const style = { ...project.style };
  let rev = project.rev;
  let exported = project.export;
  let job = project.job;
  let open = true;

  const past = [];
  const future = [];
  let lastTag = null;

  let waiting = {};            // what changed since the last save: captions, style, resplit
  let saving = null;
  let saveTimer = null;
  let edits = 0;
  let pollTimer = null;
  let picking = false;

  const saved = h('span', { class: 'saved', role: 'status' });
  const exportArea = h('div', { class: 'actions' });
  const notice = h('p', { class: 'notice', hidden: !project.notice }, project.notice);

  const ed = {
    id: project.id,
    config,
    style,
    duration: project.duration,
    width: project.width,
    height: project.height,
    writing: project.writing,
    script: project.script,
    sample: config.languages.find((l) => l.key === project.speech).scripts.find((s) => s.key === project.script).sample,
    get captions() { return captions; },

    keyed: () => captions.some((c) => c.words.some((w) => w.key)),
    /** Ask which words should be special (by Paluky's rules, or the person's AI helper) and mark them. */
    async pick() {
      if (picking) return;
      picking = true;
      saved.textContent = 'Choosing words';
      try {
        if (!(await save())) return;
        const asked = edits;
        const answer = await api('POST', `${url}/pick`);
        if (!open) return;
        if (edits !== asked) { toast('The captions changed while words were being chosen. Press Pick again.'); return; }
        const chosen = new Map(answer.keys);
        ed.apply(null, 'captions', () => captions.forEach((c) => c.words.forEach((w, i) => {
          if (chosen.get(c.id) === i) w.key = true; else delete w.key;
        })));
        ed.settle();
        lines.draw();
        looks.draw();
        if (answer.note) toast(answer.note, true);
        else toast(`Special words set on ${answer.keys.length} of ${captions.length} lines. Undo brings the old ones back.`);
      } catch (error) {
        toast(error.message, true);
      } finally {
        picking = false;
        if (saved.textContent === 'Choosing words') saved.textContent = 'Saved';
      }
    },
    /** Make a change. `tag` groups a run of small changes (typing, dragging) into one undo step. `what` is
     *  "captions", "style", "resplit", or a list of them. */
    apply(tag, what, change) {
      if (!tag || tag !== lastTag) {
        past.push(snapshot());
        if (past.length > 100) past.shift();
        future.length = 0;
      }
      lastTag = tag;
      change();
      [what].flat().forEach(changed);
      lines.history(past.length > 0, future.length > 0);
      timeline.draw();
    },
    settle() { lastTag = null; },
    undo() { step(past, future); },
    redo() { step(future, past); },
    seek(t) { stage.seek(t); },
    time() { return stage.video.currentTime; },
    playing() { return !stage.video.paused; },
    pause() { stage.video.pause(); },
    onTime(t, playing) { lines.tick(t, playing); timeline.tick(t, playing); },
    captionsMoved() { lines.draw(); },                  // words changed somewhere other than the Words tab
    styleChanged() { looks.draw(); },
    impactChanged() { lines.draw(); },
  };

  const stage = createStage(ed, project.ass);
  const lines = linesPane(ed);
  const looks = looksPane(ed);
  const timeline = timelinePane(ed);

  const snapshot = () => JSON.stringify({ captions, style });

  function step(from, to) {
    if (!from.length) return;
    to.push(snapshot());
    const then = JSON.parse(from.pop());
    captions = then.captions;
    Object.assign(style, then.style);
    lastTag = null;
    document.activeElement?.blur?.();
    changed('captions');
    changed('style');
    lines.draw();
    looks.draw();
    timeline.reset();
    lines.history(past.length > 0, future.length > 0);
  }

  // ---------- saving ----------
  function changed(what) {
    waiting[what] = true;
    edits += 1;
    saved.className = 'saved';
    saved.textContent = 'Saving';
    drawExport();
    if (!saveTimer) saveTimer = setTimeout(save, SAVE_AFTER);
  }

  const unsaved = () => Boolean(saving) || Object.keys(waiting).length > 0;

  /** Send what changed. Resolves true once nothing is left unsent. */
  async function save() {
    clearTimeout(saveTimer);
    saveTimer = null;
    while (saving) await saving;
    if (!Object.keys(waiting).length) return true;
    const sent = waiting;
    waiting = {};
    const at = edits;
    const body = {};
    if (sent.captions || sent.resplit) body.captions = captions.filter((c) => c.words.length);
    if (sent.style || sent.resplit) body.style = style;
    if (sent.resplit) body.resplit = true;
    let ok = true;
    saving = api('PUT', url, body).then((result) => {
      rev = result.rev;
      if (!open) return;
      stage.captions(result.ass);
      if (sent.resplit) {
        if (edits === at) {
          captions = result.captions;
          lines.draw();
          timeline.reset();
        } else {
          waiting.resplit = true;                  // changed while it was being re-cut: cut it again
        }
      }
      if (!Object.keys(waiting).length) saved.textContent = 'Saved';
    }).catch((error) => {
      ok = false;
      waiting = { ...sent, ...waiting };
      saved.className = 'saved bad';
      saved.textContent = 'Not saved';
      toast(`Your last change isn’t saved. ${error.message}`, true);
    }).finally(() => { saving = null; });
    await saving;
    drawExport();
    if (ok && Object.keys(waiting).length) return save();
    return ok;
  }

  // ---------- export ----------
  let drawn = '';
  function drawExport() {
    const fresh = exported && exported.rev === rev && !unsaved();
    const key = JSON.stringify([job?.state, job?.stage, Math.round((job?.progress || 0) * 100), fresh, Boolean(exported)]);
    if (key === drawn) return;
    drawn = key;
    if (job?.kind === 'export') {
      const progress = bar(job.progress);
      exportArea.replaceChildren(downloads,
        h('div', { class: 'export-progress' }, h('span', {}, job.state === 'queued' ? 'Waiting its turn' : `Writing your video: ${percent(job.progress)}`), progress),
        h('button', { type: 'button', class: 'btn small', onClick: () => api('POST', `${url}/cancel`).catch((e) => toast(e.message, true)) }, 'Cancel'));
      return;
    }
    const video = (text, kind) => h('a', { class: `btn ${kind}`, href: `${url}/export.mp4`, download: '' }, text);
    if (fresh) exportArea.replaceChildren(downloads, video('Download video', 'main'));
    else {
      exportArea.replaceChildren(downloads, exported ? video('Last export', 'quiet') : '',
        h('button', { type: 'button', class: 'btn main', onClick: startExport }, exported ? 'Export again' : 'Export video'));
    }
  }

  async function startExport(e) {
    e.target.disabled = true;
    notice.hidden = true;
    try {
      if (!(await save())) return;
      await api('POST', `${url}/export`);
      job = { kind: 'export', state: 'queued', progress: 0 };
      drawExport();
      poll();
    } catch (error) {
      toast(error.message, true);
    } finally {
      e.target.disabled = false;
    }
  }

  function poll() {
    clearTimeout(pollTimer);
    pollTimer = setTimeout(async () => {
      let now;
      try { now = await api('GET', url); } catch { if (open) poll(); return; }
      if (!open) return;
      job = now.job;
      if (job) { drawExport(); poll(); return; }
      const before = exported?.created;
      exported = now.export;
      notice.hidden = !now.notice;
      notice.textContent = now.notice;
      if (exported && exported.created !== before) toast('Your video is ready.');
      drawExport();
    }, 800);
  }

  // ---------- downloads ----------
  const fileLink = (kind, text) => h('a', { href: `${url}/captions.${kind}`, onClick: async (e) => {
    e.preventDefault();
    downloads.open = false;
    if (await save()) {
      const link = h('a', { href: `${url}/captions.${kind}`, download: '' });
      link.click();
    }
  } }, text);
  const downloads = h('details', { class: 'menu-drop' },
    h('summary', { class: 'btn' }, 'Caption files'),
    h('div', { class: 'items' },
      fileLink('srt', 'SRT (YouTube and most players)'),
      fileLink('vtt', 'VTT (websites)'),
      fileLink('ass', 'ASS (keeps the style)')));

  // ---------- change language ----------
  function changeLanguage() {
    const picker = languagePicker(config, project);
    const dialog = h('dialog', { 'aria-label': 'Write the captions again' });
    const go = h('button', { type: 'submit', class: 'btn main' }, 'Write captions again');
    dialog.append(h('form', { onSubmit: async (e) => {
      e.preventDefault();
      go.disabled = true;
      try {
        if (picker.unfinished()) throw new Error('Press Add model first, or choose the suggested speech model.');
        await save();
        const { speech, script, model } = picker.value();
        await api('POST', `${url}/redo`, { speech, script, model });
        dialog.close();
        reload();
      } catch (error) {
        toast(error.message, true);
        go.disabled = false;
      }
    } },
    h('h2', {}, 'Write the captions again'), picker.parts,
    h('p', { class: 'fine' }, 'The captions are made afresh from the sound. Fixes you made to them are replaced.'),
    h('div', { class: 'buttons' }, h('button', { type: 'button', class: 'btn', onClick: () => dialog.close() }, 'Keep these'), go)));
    dialog.addEventListener('close', () => dialog.remove());
    element.append(dialog);
    dialog.showModal();
  }

  // ---------- layout ----------
  const tabs = [['Words', lines], ['Style', looks]];
  const tabButtons = tabs.map(([name], i) => h('button', { type: 'button', role: 'tab', onClick: () => showTab(i) }, name));
  function showTab(n) {
    tabs.forEach(([, pane], i) => {
      pane.element.hidden = i !== n;
      tabButtons[i].setAttribute('aria-selected', String(i === n));
    });
  }

  const element = h('div', { class: 'editor' },
    h('div', { class: 'editor-bar' },
      h('a', { class: 'btn small', href: '#/videos' }, 'All videos'),
      h('div', { class: 'name' }, h('h1', { title: project.name }, project.name),
        h('p', { class: 'sub' }, h('span', {}, project.label),
          h('button', { type: 'button', class: 'link-button', onClick: changeLanguage }, 'Change language'))),
      exportArea),
    notice,
    h('div', { class: 'work' }, h('div', { class: 'left' }, stage.element, timeline.element),
      h('div', { class: 'panel' }, h('div', { class: 'tabs', role: 'tablist' }, tabButtons, saved), lines.element, looks.element)));

  // ---------- keys ----------
  // Space and the arrow keys work the video. A text box keeps them for typing (Esc leaves it). A button or slider
  // reached with the Tab key keeps them too; one that was only clicked passes them on.
  const TYPING = 'textarea, input:not([type="range"], [type="checkbox"], [type="radio"], [type="color"])';
  const CONTROL = 'button, a, summary, select, input';
  const STEP = 2;                 // seconds the left and right arrows move
  let pressed = -Infinity;
  let clicked = null;
  const pointed = () => { pressed = performance.now(); };
  const focused = (e) => {
    clicked = performance.now() - pressed < 700 ? e.target : null;
    // typing elsewhere: let go of the timeline's word, so the Delete key can't remove it by surprise
    if (e.target.matches(TYPING) && !timeline.element.contains(e.target)) timeline.deselect();
  };
  const actions = {
    ' ': (e) => { if (!e.repeat) stage.toggle(); },
    arrowleft: () => stage.seek(ed.time() - STEP),
    arrowright: () => stage.seek(ed.time() + STEP),
    arrowup: () => stage.volume(0.1),
    arrowdown: () => stage.volume(-0.1),
    delete: () => timeline.remove(),
    backspace: () => timeline.remove(),
    escape: () => { downloads.open = false; timeline.deselect(); },
  };

  function keys(e) {
    if (e.key === 'Tab') pressed = -Infinity;           // focus moved by keyboard, even straight after a click
    if (element.querySelector('dialog')) return;
    const key = e.key.toLowerCase();
    const typing = e.target.closest?.(TYPING);
    if ((e.ctrlKey || e.metaKey) && (key === 'z' || key === 'y') && !e.target.closest?.('.find, .tl-input')) {
      e.preventDefault();
      if (key === 'y' || e.shiftKey) ed.redo(); else ed.undo();
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (typing) {
      if (key === 'escape' && !e.isComposing) typing.blur();
      return;
    }
    const control = e.target.closest?.(CONTROL);
    if (!actions[key] || (control && control !== clicked)) return;
    e.preventDefault();
    control?.blur();
    actions[key](e);
  }
  const outside = (e) => { if (downloads.open && !downloads.contains(e.target)) downloads.open = false; };
  const leaving = (e) => { if (unsaved()) e.preventDefault(); };
  document.addEventListener('keydown', keys);
  element.addEventListener('pointerdown', pointed, true);
  element.addEventListener('focusin', focused);
  document.addEventListener('click', outside);
  window.addEventListener('beforeunload', leaving);

  document.body.classList.add('editing');
  root.replaceChildren(element);
  lines.draw();
  lines.history(false, false);
  looks.draw();
  showTab(0);
  stage.start();
  drawExport();
  if (job) poll();

  return {
    close() {
      save();
      open = false;
      clearTimeout(pollTimer);
      document.removeEventListener('keydown', keys);
      document.removeEventListener('click', outside);
      window.removeEventListener('beforeunload', leaving);
      timeline.close();
      stage.close();
    },
  };
}
