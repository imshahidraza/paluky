// The editor: holds the captions and style being worked on, saves them as they change, keeps undo history, and runs
// the export.
import { h, api, toast, bar, percent, languagePicker } from './ui.js';
import { createStage } from './stage.js';
import { linesPane } from './lines.js';
import { looksPane } from './looks.js';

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

    /** Make a change. `tag` groups a run of small changes (typing, dragging) into one undo step. */
    apply(tag, what, change) {
      if (!tag || tag !== lastTag) {
        past.push(snapshot());
        if (past.length > 100) past.shift();
        future.length = 0;
      }
      lastTag = tag;
      change();
      changed(what);
      lines.history(past.length > 0, future.length > 0);
    },
    settle() { lastTag = null; },
    undo() { step(past, future); },
    redo() { step(future, past); },
    seek(t) { stage.seek(t); },
    time() { return stage.video.currentTime; },
    playing() { return !stage.video.paused; },
    onTime(t, playing) { lines.tick(t, playing); },
    styleChanged() { looks.draw(); },
  };

  const stage = createStage(ed, project.ass);
  const lines = linesPane(ed);
  const looks = looksPane(ed);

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
        await save();
        const { speech, script, engine } = picker.value();
        await api('POST', `${url}/redo`, { speech, script, engine });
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
    h('div', { class: 'work' }, stage.element,
      h('div', { class: 'panel' }, h('div', { class: 'tabs', role: 'tablist' }, tabButtons, saved), lines.element, looks.element)));

  function keys(e) {
    if (element.querySelector('dialog')) return;
    const typing = e.target.closest?.('input, textarea, select');
    const key = e.key.toLowerCase();
    if ((e.ctrlKey || e.metaKey) && (key === 'z' || key === 'y') && !e.target.closest?.('.find')) {
      e.preventDefault();
      if (key === 'y' || e.shiftKey) ed.redo(); else ed.undo();
    } else if (!typing && !e.target.closest?.('button, a, summary') && !e.ctrlKey && !e.metaKey && !e.altKey) {
      if (key === ' ') { e.preventDefault(); stage.toggle(); }
      if (key === 'arrowleft' || key === 'arrowright') { e.preventDefault(); stage.seek(ed.time() + (key === 'arrowleft' ? -2 : 2)); }
    }
  }
  const outside = (e) => { if (downloads.open && !downloads.contains(e.target)) downloads.open = false; };
  const leaving = (e) => { if (unsaved()) e.preventDefault(); };
  document.addEventListener('keydown', keys);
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
      stage.close();
    },
  };
}
