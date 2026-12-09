// One video: shows the progress while captions are written, what went wrong if they couldn't be, or the editor.
import { h, api, toast, bar, percent, languagePicker } from './ui.js';
import { openEditor } from './editor.js';

export function projectView(root, id, { config }) {
  const url = `/api/projects/${id}`;
  let alive = true;
  let timer = null;
  let editor = null;
  let waiting = null;          // the progress card, kept while it only needs updating

  const back = () => h('a', { class: 'btn', href: '#/videos' }, 'All videos');

  function message(title, text, ...buttons) {
    waiting = null;
    root.replaceChildren(h('div', { class: 'stage-card' }, h('h1', {}, title), h('p', { class: 'stage' }, text),
      h('div', { class: 'buttons' }, back(), buttons)));
  }

  function progress(p) {
    if (!waiting) {
      const picture = h('img', { alt: '', hidden: true });
      const title = h('h1', {});
      const stage = h('p', { class: 'stage', role: 'status' });
      const line = bar(0);
      const note = h('p', { class: 'fine' }, 'You can leave this page. The work carries on while Paluky is running.');
      const cancel = h('button', { type: 'button', class: 'btn', onClick: async () => {
        cancel.disabled = true;
        try { await api('POST', `${url}/cancel`); } catch (error) { toast(error.message, true); }
      } }, 'Stop');
      root.replaceChildren(h('div', { class: 'stage-card' }, picture, title, stage, line, note, h('div', { class: 'buttons' }, back(), cancel)));
      waiting = { picture, title, stage, line };
    }
    const { picture, title, stage, line } = waiting;
    if (p.has_poster && picture.hidden) { picture.src = `${url}/poster.jpg`; picture.hidden = false; }
    title.textContent = p.name;
    const job = p.job;
    if (!job) stage.textContent = 'Finishing';
    else if (job.state === 'queued') stage.textContent = 'Waiting for the video before this one';
    else stage.textContent = job.progress > 0 ? `${job.stage.replace(/\.$/, '')} (${percent(job.progress)})` : job.stage;
    line.set(job?.progress || 0);
  }

  function failed(p) {
    waiting = null;
    const picker = languagePicker(config, p);
    const again = h('button', { type: 'button', class: 'btn main', onClick: async () => {
      again.disabled = true;
      try {
        if (picker.unfinished()) throw new Error('Press Add model first, or choose the suggested speech model.');
        const { speech, script, model } = picker.value();
        await api('POST', `${url}/redo`, { speech, script, model });
        load();
      } catch (error) {
        toast(error.message, true);
        again.disabled = false;
      }
    } }, 'Try again');
    let sure = false;
    const remove = h('button', { type: 'button', class: 'btn quiet', onClick: async () => {
      if (!sure) { sure = true; remove.textContent = 'Press again to delete'; return; }
      try { await api('DELETE', url); location.hash = '#/videos'; } catch (error) { toast(error.message, true); }
    } }, 'Delete video');
    root.replaceChildren(h('div', { class: 'stage-card' },
      h('h1', {}, p.name), h('p', { class: 'error-text', role: 'alert' }, p.error || 'The captions weren’t written.'),
      h('div', { class: 'redo' }, picker.parts),
      h('div', { class: 'buttons' }, back(), again, remove)));
  }

  async function load() {
    clearTimeout(timer);
    let p;
    try {
      p = await api('GET', url);
    } catch (error) {
      if (!alive) return;
      if (error.status === 404) message('That video isn’t here', 'It may have been deleted.');
      else {
        message('Waiting for Paluky', error.message);
        timer = setTimeout(load, 3000);
      }
      return;
    }
    if (!alive) return;
    if (p.status === 'ready') {
      waiting = null;
      editor = openEditor(root, p, { config, reload });
    } else if (p.status === 'error' && !p.job) {
      failed(p);
    } else {
      progress(p);
      timer = setTimeout(load, 900);
    }
  }

  function reload() {
    editor?.close();
    editor = null;
    document.body.classList.remove('editing');
    root.replaceChildren();
    load();
  }

  load();
  return () => {
    alive = false;
    clearTimeout(timer);
    editor?.close();
    document.body.classList.remove('editing');
  };
}
