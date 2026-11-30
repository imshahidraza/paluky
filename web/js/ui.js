// Small helpers shared by the screens. Text from videos and files is only ever put on screen as text, never as HTML.

export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith('on')) el.addEventListener(key.slice(2).toLowerCase(), value);
    else if (key === 'class') el.className = value;
    else if (key === 'style') el.style.cssText = value;
    else if (['value', 'checked', 'disabled', 'hidden', 'selected', 'open'].includes(key)) el[key] = value;
    else el.setAttribute(key, value === true ? '' : value);
  }
  el.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

const SVG = 'http://www.w3.org/2000/svg';
const PATHS = {
  play: 'M8 5v14l11-7z',
  pause: 'M6 5h4v14H6zM14 5h4v14h-4z',
  sound: 'M3 9v6h4l5 5V4L7 9H3zm13.5 3a4.5 4.5 0 0 0-2.5-4v8a4.5 4.5 0 0 0 2.5-4zM14 3.2v2.1a7 7 0 0 1 0 13.4v2.1a9 9 0 0 0 0-17.6z',
  muted: 'M3 9v6h4l5 5V4L7 9H3zm18.3.1-1.4-1.4L17.5 10l-2.4-2.3-1.4 1.4 2.4 2.4-2.4 2.4 1.4 1.4 2.4-2.4 2.4 2.4 1.4-1.4-2.4-2.4z',
};

export function icon(name) {
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(SVG, 'path');
  path.setAttribute('d', PATHS[name]);
  svg.append(path);
  return svg;
}

export async function api(method, url, body) {
  let response;
  try {
    response = await fetch(url, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw Object.assign(new Error('Paluky isn’t answering. Check that its window is still running.'), { status: 0 });
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof data.detail === 'string' ? data.detail : `The request failed (${response.status}).`;
    throw Object.assign(new Error(detail), { status: response.status });
  }
  return data;
}

let toastTimer;
export function toast(message, bad = false) {
  const box = document.getElementById('toast');
  box.textContent = message;
  box.className = `toast show${bad ? ' bad' : ''}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.className = 'toast'; }, bad ? 6000 : 3200);
}

export const store = {
  get(key, otherwise) {
    try { return JSON.parse(localStorage.getItem(`paluky.${key}`)) ?? otherwise; } catch { return otherwise; }
  },
  set(key, value) {
    try { localStorage.setItem(`paluky.${key}`, JSON.stringify(value)); } catch { /* only a convenience */ }
  },
};

export function clock(seconds, tenths = false) {
  const s = Math.max(0, seconds || 0);
  const hours = Math.floor(s / 3600);
  const minutes = Math.floor((s % 3600) / 60);
  const rest = tenths ? (Math.floor((s % 60) * 10) / 10).toFixed(1).padStart(4, '0') : String(Math.floor(s % 60)).padStart(2, '0');
  return hours ? `${hours}:${String(minutes).padStart(2, '0')}:${rest}` : `${minutes}:${rest}`;
}

export const percent = (v) => `${Math.round((v || 0) * 100)}%`;

export function bar(value = 0) {
  const fill = h('i');
  const box = h('div', { class: 'bar', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100' }, fill);
  box.set = (v) => {
    fill.style.width = percent(v);
    box.setAttribute('aria-valuenow', Math.round((v || 0) * 100));
  };
  box.set(value);
  return box;
}

/** The questions asked before captions are written: what is spoken, how to write it, and who does the writing. */
export function languagePicker(config, initial, onChange = () => {}) {
  const name = Math.random().toString(36).slice(2, 8);
  let speech = config.languages.some((l) => l.key === initial.speech) ? initial.speech : 'hinglish';
  const find = () => config.languages.find((l) => l.key === speech);
  let script = find().scripts.some((s) => s.key === initial.script) ? initial.script : find().scripts[0].key;
  let wanted = initial.engine === 'groq' ? 'groq' : 'local';
  const cloudCan = () => config.groq.supports.some(([a, b]) => a === speech && b === script);
  const engine = () => (wanted === 'groq' && cloudCan() ? 'groq' : 'local');
  const scripts = h('div', { class: 'row' });
  const scriptSet = h('fieldset', { class: 'choices' }, h('legend', {}, 'How should the captions be written?'), scripts);
  const engines = h('div', { class: 'row' });
  const keyArea = h('div', { class: 'key-area' });
  const engineSet = h('fieldset', { class: 'choices' }, h('legend', {}, 'Who should write them?'), engines, keyArea);

  const radio = (group, value, checked, label, sample, change, disabled = false) => h('label', { class: 'choice' },
    h('input', { type: 'radio', name: `${group}-${name}`, value, checked, disabled, onChange: change }),
    h('span', {}, label, sample ? h('small', {}, sample) : null));

  const told = () => onChange(picker.value());

  function drawKey() {
    keyArea.replaceChildren();
    if (!cloudCan()) {
      keyArea.append(h('p', { class: 'fine' }, 'This choice is written on your computer, where a model trained for it is used.'));
      return;
    }
    if (engine() !== 'groq') return;
    keyArea.append(h('p', { class: 'fine' }, 'The sound of your video is sent to Groq and counts against your key’s limits.'));
    if (config.groq.ready) {
      const forget = h('button', { type: 'button', class: 'link-button', onClick: async () => {
        try { Object.assign(config.groq, await api('DELETE', '/api/settings/groq')); } catch (e) { toast(e.message, true); }
        drawKey();
        told();
      } }, 'Remove key');
      keyArea.append(h('p', { class: 'fine' }, `Using your key ending ${config.groq.ends}. `, config.groq.saved ? forget : null));
      return;
    }
    const box = h('input', { class: 'field', type: 'password', placeholder: 'Paste your Groq API key', 'aria-label': 'Groq API key', autocomplete: 'off' });
    const save = h('button', { type: 'button', class: 'btn', onClick: () => keep() }, 'Save key');
    async function keep() {
      if (!box.value.trim()) { box.focus(); return; }
      save.disabled = true;
      try {
        const now = await api('PUT', '/api/settings/groq', { key: box.value });
        Object.assign(config.groq, now);
        toast(now.note || 'Key saved on this computer.');
        drawKey();
        told();
      } catch (e) {
        toast(e.message, true);
        save.disabled = false;
      }
    }
    box.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); keep(); } });
    keyArea.append(h('div', { class: 'link-row' }, box, save), h('p', { class: 'fine' }, 'Make a key at ',
      h('a', { href: 'https://console.groq.com/keys', target: '_blank', rel: 'noopener noreferrer' }, 'console.groq.com/keys'),
      '. It is stored only on this computer.'));
  }

  function drawEngines() {
    const now = engine();
    engines.replaceChildren(
      radio('engine', 'local', now === 'local', 'This computer', 'Private and free', () => { wanted = 'local'; drawKey(); told(); }),
      radio('engine', 'groq', now === 'groq', 'Groq', 'Your own API key', () => { wanted = 'groq'; drawKey(); told(); }, !cloudCan()));
    drawKey();
  }

  function drawScripts() {
    const options = find().scripts;
    scripts.replaceChildren(...options.map((s) => radio('script', s.key, s.key === script, s.label, s.sample, () => {
      script = s.key;
      drawEngines();
      told();
    })));
  }

  const speechSet = h('fieldset', { class: 'choices' }, h('legend', {}, 'What is spoken in the video?'),
    h('div', { class: 'row' }, config.languages.map((l) => radio('speech', l.key, l.key === speech, l.label, null, () => {
      speech = l.key;
      script = find().scripts[0].key;
      drawScripts();
      drawEngines();
      told();
    }))));

  drawScripts();
  drawEngines();
  const picker = {
    parts: [speechSet, scriptSet, engineSet],
    value: () => ({ speech, script, engine: engine(), wanted, model: find().scripts.find((s) => s.key === script).model }),
    /** True when Groq is chosen but there is no key yet. */
    needsKey: () => engine() === 'groq' && !config.groq.ready,
  };
  return picker;
}
