// The video with its captions on top. The captions are drawn by libass (through JASSUB), the same engine that draws
// them into the exported video, from the same caption file, so what is seen here is what gets exported.
import { h, clock, icon, store } from './ui.js';
import JASSUB from '/static/vendor/jassub/jassub.js';

const BASE = '/static/vendor/jassub/';

export function createStage(ed, ass) {
  const video = h('video', { playsinline: true, preload: 'auto' });
  const mover = h('div', { class: 'mover', title: 'Drag to move the captions. Click to play or pause.' }, h('div', { class: 'guide' }));
  const frame = h('div', { class: 'frame' }, video, mover);
  const viewport = h('div', { class: 'viewport' }, frame);
  const note = h('p', { class: 'preview-note', hidden: true });
  const playButton = h('button', { type: 'button', class: 'icon-btn play', 'aria-label': 'Play' }, icon('play'));
  const muteButton = h('button', { type: 'button', class: 'icon-btn', 'aria-label': 'Mute' }, icon('sound'));
  const seekBar = h('input', { type: 'range', min: '0', max: String(ed.duration), step: '0.01', value: '0', 'aria-label': 'Position in the video' });
  const time = h('span', { class: 'time' });
  const level = h('p', { class: 'level', role: 'status', hidden: true });
  const element = h('div', { class: 'screen' }, viewport, level, note, h('div', { class: 'transport' }, playButton, time, seekBar, muteButton));

  // fit the picture into the space, keeping its shape
  const size = new ResizeObserver(() => {
    const wide = viewport.clientWidth - 28;
    const tall = viewport.clientHeight - 28;
    if (wide <= 0 || tall <= 0) return;
    const scale = Math.min(wide / ed.width, tall / ed.height);
    frame.style.width = `${Math.floor(ed.width * scale)}px`;
    frame.style.height = `${Math.floor(ed.height * scale)}px`;
  });
  size.observe(viewport);

  function show() {
    const t = video.currentTime;
    seekBar.value = t;
    seekBar.style.setProperty('--fill', `${(t / ed.duration) * 100}%`);
    time.textContent = `${clock(t)} / ${clock(ed.duration)}`;
    ed.onTime(t, !video.paused);
  }
  let loop = 0;
  const run = () => { show(); if (!video.paused) loop = requestAnimationFrame(run); };
  const toggle = () => { if (video.paused) video.play().catch(() => {}); else video.pause(); };
  const face = () => {
    playButton.replaceChildren(icon(video.paused ? 'play' : 'pause'));
    playButton.setAttribute('aria-label', video.paused ? 'Play' : 'Pause');
  };
  video.addEventListener('play', () => { face(); run(); });
  video.addEventListener('pause', () => { face(); cancelAnimationFrame(loop); show(); });
  video.addEventListener('seeked', show);
  video.addEventListener('timeupdate', show);
  video.addEventListener('error', () => {
    note.hidden = false;
    note.textContent = 'This browser couldn’t play the video. Try Chrome or Edge. Exporting still works.';
  });
  video.addEventListener('loadedmetadata', () => {
    // start on the first caption, so the chosen style is visible straight away (a special word takes a moment to arrive)
    const first = ed.captions[0];
    if (first && video.currentTime === 0) video.currentTime = Math.min(first.s + 0.85, first.e - 0.05);
    show();
  }, { once: true });
  playButton.addEventListener('click', toggle);

  // ---------- sound ----------
  const within = (v) => Math.min(1, Math.max(0, v));
  const silent = () => video.muted || video.volume === 0;
  video.volume = within(Number(store.get('volume', 1)) || 1);
  video.addEventListener('volumechange', () => {
    muteButton.replaceChildren(icon(silent() ? 'muted' : 'sound'));
    muteButton.setAttribute('aria-label', silent() ? 'Turn sound on' : 'Mute');
  });
  muteButton.addEventListener('click', () => {
    if (!silent()) { video.muted = true; return; }
    video.muted = false;
    if (video.volume === 0) video.volume = 0.5;
  });
  let levelTimer = null;
  /** Louder or quieter by one step, and say how loud it is now. */
  function volume(step) {
    if (step > 0) video.muted = false;
    video.volume = within(Math.round((video.volume + step) * 10) / 10);
    store.set('volume', video.volume);
    level.textContent = silent() ? 'Sound off' : `Volume ${Math.round(video.volume * 100)}%`;
    level.hidden = false;
    clearTimeout(levelTimer);
    levelTimer = setTimeout(() => { level.hidden = true; }, 1100);
  }
  seekBar.addEventListener('input', () => { video.currentTime = Number(seekBar.value); });

  // drag the picture to move the captions
  let drag = null;
  mover.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    mover.setPointerCapture(e.pointerId);
    drag = { x: e.clientX, y: e.clientY, fromX: ed.style.x, fromY: ed.style.y, moved: false };
  });
  mover.addEventListener('pointermove', (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x;
    const dy = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < 5) return;
    drag.moved = true;
    mover.classList.add('dragging');
    let x = Math.round(Math.min(95, Math.max(5, drag.fromX + (dx / frame.clientWidth) * 100)));
    const y = Math.round(Math.min(96, Math.max(4, drag.fromY + (dy / frame.clientHeight) * 100)));
    if (Math.abs(x - 50) <= 2) x = 50;               // settles in the middle
    mover.firstChild.style.top = `${y}%`;
    ed.apply('drag', 'style', () => Object.assign(ed.style, { x, y, preset: 'custom' }));
  });
  const drop = (e) => {
    if (!drag) return;
    const { moved } = drag;
    drag = null;
    mover.classList.remove('dragging');
    if (moved) { ed.settle(); ed.styleChanged(); } else if (e.type === 'pointerup') toggle();
  };
  mover.addEventListener('pointerup', drop);
  mover.addEventListener('pointercancel', drop);

  let engine = null;
  let latest = ass;
  function failed(error) {
    console.error(error);
    note.hidden = false;
    note.textContent = 'The live caption preview couldn’t start in this browser. Try Chrome or Edge. Exporting still works.';
  }

  // The captions are drawn when the video shows a new frame. A paused video shows none until it is nudged.
  function redraw() {
    if (video.paused && video.readyState >= 1) video.currentTime += 0.001;
  }

  function start() {
    const all = ed.config.styles.fonts;
    const fallback = ed.config.styles.presets[0].styles[ed.writing].font;
    try {
      engine = new JASSUB({
        video,
        subContent: latest,
        workerUrl: `${BASE}worker.js`,
        wasmUrl: `${BASE}jassub-worker.wasm`,
        modernWasmUrl: `${BASE}jassub-worker-modern.wasm`,
        wasmWorkerUrl: `${BASE}jassub-worker.js`,
        modernWasmWorkerUrl: `${BASE}jassub-worker-modern.js`,
        fonts: all.map((f) => `/fonts/${f.file}`),       // a special word may use any of them
        availableFonts: Object.fromEntries(all.map((f) => [f.ass.toLowerCase(), `/fonts/${f.file}`])),
        defaultFont: all.find((f) => f.key === fallback).ass.toLowerCase(),
        queryFonts: false,
      });
      const started = latest;
      engine.ready.then(async () => {
        if (latest !== started) await engine.renderer.setTrack(latest);
        redraw();
      }).catch(failed);
    } catch (error) {
      failed(error);
    }
    video.src = `/api/projects/${ed.id}/video`;
  }

  return {
    element,
    start,
    toggle,
    volume,
    video,
    seek(t) { video.currentTime = Math.min(Math.max(0, t), ed.duration); },
    async captions(content) {
      latest = content;
      if (!engine) return;
      try {
        await engine.ready;
        await engine.renderer.setTrack(latest);
        redraw();
      } catch (error) {
        failed(error);
      }
    },
    close() {
      clearTimeout(levelTimer);
      cancelAnimationFrame(loop);
      size.disconnect();
      video.pause();
      engine?.destroy().catch(() => {});
      video.removeAttribute('src');
      video.load();
    },
  };
}
