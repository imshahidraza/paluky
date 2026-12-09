// The home screen: add a video, see your videos, and what Paluky does.
import { h, api, toast, store, clock, percent, bar, languagePicker } from './ui.js';
import { addDepth } from './depth.js';

const VIDEO = /\.(mp4|mov|mkv|webm|avi|m4v|flv|wmv|mpg|mpeg|3gp|ts|mts)$/i;
const WORDS = [['English', 'en'], ['हिन्दी', 'hi'], ['తెలుగు', 'te'], ['Hinglish', 'en']];

function headline() {
  const word = h('b', { lang: 'te' }, 'తెలుగు');
  const box = h('span', { class: 'pick', 'aria-hidden': 'true' }, word, h('i'), h('i'), h('i'), h('i'));
  const title = h('h1', { class: 'headline' },
    h('span', { class: 'sr' }, 'Captions in English, Hindi, Telugu and Hinglish that look great'),
    h('span', { class: 'line', 'aria-hidden': 'true' }, 'Captions In ', box),
    h('span', { class: 'line', 'aria-hidden': 'true' }, 'That Look Great'));
  let at = 2;
  let timer = null;
  const fit = () => { box.style.width = `${word.offsetWidth + 2}px`; };
  const next = () => {
    at = (at + 1) % WORDS.length;
    [word.textContent, word.lang] = WORDS[at];
    document.fonts.ready.then(fit);
    fit();
  };
  document.fonts.ready.then(() => { if (box.isConnected) fit(); });
  window.addEventListener('resize', fit);
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) timer = setInterval(next, 2400);
  return { title, stop: () => { clearInterval(timer); window.removeEventListener('resize', fit); } };
}

function maker(config, onAdded) {
  const note = h('p', { class: 'fine' });
  const problem = h('p', { class: 'form-error', role: 'alert' });
  const picker = languagePicker(config, store.get('language', { speech: 'hinglish', script: 'latin' }), (value) => {
    store.set('language', { speech: value.speech, script: value.script, picks: value.picks });
    problem.textContent = '';
    describe();
  });

  function describe() {
    const needed = picker.value().needs.map((k) => config.models[k]);
    const missing = needed.filter((m) => !m.ready);
    const size = Math.round(missing.reduce((n, m) => n + m.download_gb, 0) * 10) / 10;
    if (config.fake) note.textContent = 'Test mode: captions are made-up sample text.';
    else if (!missing.length) {
      note.textContent = needed.length > 1 ? 'The speech models for this choice are already on this computer.'
        : 'The speech model for this choice is already on this computer.';
    } else {
      const what = missing.length > 1 ? 'its speech models' : 'its speech model';
      note.textContent = `The first video in this choice prepares ${what} once${size ? ` (about ${size} GB to download)` : ''}.`;
    }
  }

  const chooser = h('input', { type: 'file', accept: 'video/*,.mkv,.avi,.flv,.wmv,.ts,.mts', class: 'sr', tabindex: '-1', onChange: () => {
    if (chooser.files[0]) send(chooser.files[0]);
    chooser.value = '';
  } });
  const choose = h('button', { type: 'button', class: 'btn main', onClick: () => chooser.click() }, 'Choose a video');
  const drop = h('div', { class: 'drop' });
  let request = null;

  function idle() {
    drop.replaceChildren(h('strong', {}, 'Drop your video here'), h('p', {}, 'MP4, MOV, MKV, WebM and more'), choose, chooser);
  }

  function send(file) {
    if (request) return;
    problem.textContent = '';
    if (picker.unfinished()) {
      problem.textContent = 'Press Add model first, or choose the suggested speech model.';
      return;
    }
    if (!VIDEO.test(file.name)) {
      problem.textContent = 'That isn’t a video file. Use MP4, MOV, MKV, WebM or similar.';
      return;
    }
    const progress = bar(0);
    const label = h('p', {}, 'Copying the video into Paluky');
    drop.replaceChildren(h('strong', {}, file.name), label, progress,
      h('button', { type: 'button', class: 'btn small', onClick: () => request.abort() }, 'Cancel'));
    const { speech, script, model } = picker.value();
    const form = new FormData();
    form.append('speech', speech);
    form.append('script', script);
    form.append('model', model);
    form.append('file', file);
    request = new XMLHttpRequest();
    request.open('POST', '/api/projects/upload');
    request.upload.onprogress = (e) => {
      if (!e.lengthComputable) return;
      progress.set(e.loaded / e.total);
      label.textContent = `Copying the video into Paluky: ${percent(e.loaded / e.total)}`;
    };
    request.onloadend = () => {
      const done = request;
      request = null;
      let data = {};
      try { data = JSON.parse(done.responseText); } catch { /* shown below */ }
      if (done.status === 200) { onAdded(data.id); return; }
      idle();
      if (done.status) problem.textContent = typeof data.detail === 'string' ? data.detail : `The video couldn’t be added (${done.status}).`;
    };
    request.send(form);
  }

  const link = h('input', { class: 'field', type: 'text', inputmode: 'url', placeholder: 'Paste a YouTube link', 'aria-label': 'YouTube link', autocomplete: 'off' });
  const go = h('button', { type: 'submit', class: 'btn' }, 'Caption this link');
  const linkForm = h('form', { class: 'link-row', onSubmit: async (e) => {
    e.preventDefault();
    problem.textContent = '';
    if (!link.value.trim()) { link.focus(); return; }
    if (picker.unfinished()) { problem.textContent = 'Press Add model first, or choose the suggested speech model.'; return; }
    go.disabled = true;
    try {
      const { speech, script, model } = picker.value();
      const made = await api('POST', '/api/projects/youtube', { url: link.value, speech, script, model });
      onAdded(made.id);
    } catch (error) {
      problem.textContent = error.message;
    } finally {
      go.disabled = false;
    }
  } }, link, go);

  let inside = 0;
  const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes('Files');
  const drag = {
    dragenter: (e) => { if (hasFiles(e)) { e.preventDefault(); inside += 1; drop.classList.add('over'); } },
    dragover: (e) => { if (hasFiles(e)) e.preventDefault(); },
    dragleave: (e) => { if (hasFiles(e) && --inside <= 0) { inside = 0; drop.classList.remove('over'); } },
    drop: (e) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      inside = 0;
      drop.classList.remove('over');
      if (e.dataTransfer.files[0]) send(e.dataTransfer.files[0]);
    },
  };
  Object.entries(drag).forEach(([type, fn]) => window.addEventListener(type, fn));

  idle();
  describe();
  const box = h('div', { class: 'maker' }, picker.parts, drop, h('div', { class: 'or' }, 'or'), linkForm, problem, note,
    h('p', { class: 'fine' }, 'Only use videos you made or have permission to use.'));
  return {
    box,
    stop: () => {
      Object.entries(drag).forEach(([type, fn]) => window.removeEventListener(type, fn));
      request?.abort();
    },
  };
}

function videoList() {
  const grid = h('div', { class: 'videos' });
  const empty = h('p', { class: 'empty' }, 'Loading your videos');
  const board = h('div', { class: 'board' }, empty, grid);
  const asking = new Set();
  let timer = null;
  let alive = true;
  let last = '';

  async function refresh() {
    clearTimeout(timer);
    let list;
    try {
      list = (await api('GET', '/api/projects')).projects;
    } catch (error) {
      if (!alive) return;
      empty.hidden = false;
      empty.textContent = error.message;
      timer = setTimeout(refresh, 4000);
      return;
    }
    if (!alive) return;
    const now = JSON.stringify([list, [...asking]]);
    if (now !== last) {
      last = now;
      empty.hidden = list.length > 0;
      empty.textContent = 'No videos yet. Add one above and it will wait for you here.';
      grid.replaceChildren(...list.map(card));
    }
    if (list.some((p) => p.job)) timer = setTimeout(refresh, 1500);
  }

  function card(p) {
    const state = h('div', { class: 'state' });
    if (asking.has(p.id)) {
      state.append(h('span', {}, 'Delete this video and its captions?'), h('span', { class: 'buttons' },
        h('button', { class: 'btn small main', onClick: async () => {
          try { await api('DELETE', `/api/projects/${p.id}`); } catch (error) { toast(error.message, true); }
          asking.delete(p.id);
          refresh();
        } }, 'Delete'),
        h('button', { class: 'btn small', onClick: () => { asking.delete(p.id); refresh(); } }, 'Keep')));
    } else {
      let text = 'Ready';
      if (p.job) text = p.job.state === 'queued' ? 'Waiting its turn' : `${p.job.stage.split('.')[0]} (${percent(p.job.progress)})`;
      else if (p.status === 'error') text = 'Needs attention';
      state.append(h('span', { class: p.status === 'error' ? 'error-text' : '' }, text),
        h('button', { class: 'btn small quiet', 'aria-label': `Delete ${p.name}`, onClick: () => { asking.add(p.id); refresh(); } }, 'Delete'));
      if (p.job) {
        const progress = bar(p.job.progress);
        state.append(progress);
      }
    }
    return h('article', { class: 'video-card' },
      h('a', { href: `#/p/${p.id}` },
        h('div', { class: 'thumb' }, p.has_poster ? h('img', { src: `/api/projects/${p.id}/poster.jpg`, alt: '', loading: 'lazy' }) : 'No picture yet'),
        h('div', { class: 'meta' }, h('h3', { title: p.name }, p.name),
          h('p', { class: 'sub' }, p.duration ? `${p.label}, ${clock(p.duration)}` : p.label))),
      state);
  }

  refresh();
  return { board, stop: () => { alive = false; clearTimeout(timer); } };
}

export function homeView(root, { config }) {
  const title = headline();
  const make = maker(config, (id) => { location.hash = `#/p/${id}`; });
  const videos = videoList();
  const ways = config.languages.reduce((n, l) => n + l.scripts.length, 0);
  const fact = (number, text) => h('div', { class: 'fact' }, h('b', {}, String(number)), h('p', {}, text));
  const step = (name, text) => h('li', {}, h('h3', {}, name), h('p', {}, text));

  root.replaceChildren(
    h('section', { class: 'hero' },
      h('p', { class: 'kicker' }, 'Speak. Caption. Post.'),
      title.title,
      h('p', { class: 'lede' }, 'Drop in a video or paste a YouTube link. Paluky writes the captions on your own computer, then you fix any word, choose a style and export.'),
      make.box),
    h('section', { class: 'section', id: 'videos' }, h('h2', {}, 'Your videos'), videos.board),
    h('section', { class: 'section' }, h('h2', {}, 'Made for the way India talks'),
      h('div', { class: 'facts' },
        fact(ways, 'ways to write captions across English, Hindi, Telugu and Hinglish.'),
        fact(config.styles.presets.length, 'ready-made styles. Change the font, colour, size and place of any of them.'),
        fact(config.styles.fonts.length, 'fonts included, with ones that draw Hindi and Telugu letters properly.'),
        fact(0, 'videos leave your computer. Speech models and the AI helper all run on it.'))),
    h('section', { class: 'section', id: 'how' }, h('h2', {}, 'How it works'),
      h('ol', { class: 'steps' },
        step('Add your video', 'Say what is spoken and how to write it, and keep or change the speech model. The video does not need existing captions.'),
        step('Fix and style', 'Click a line to correct words. Pick a look and drag the captions where you want them.'),
        step('Export', 'Save the video with captions drawn on it, or download SRT, VTT or ASS files.'))),
    h('footer', { class: 'foot' },
      h('span', {}, 'Paluky comes from పలుకు (paluku), Telugu for speaking.'),
      h('span', {}, `Version ${config.version}`)));

  const depth = addDepth(root);

  return () => { depth(); title.stop(); make.stop(); videos.stop(); };
}
