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

/** The choice of AI helper: a model the person has in Ollama on this computer, or none. Used by the home screen and
 *  the editor; they share `config.helper`. */
export function helperPicker(config, onChange = () => {}) {
  const box = h('div', { class: 'model-area' });

  async function choose(model) {
    try { config.helper = await api('PUT', '/api/settings/helper', { model }); } catch (e) { toast(e.message, true); }
    draw();
    onChange();
  }

  async function again() {
    try { config.helper = await api('GET', '/api/helper'); } catch (e) { toast(e.message, true); }
    draw();
    onChange();
  }

  function draw() {
    const { running, models, chosen } = config.helper;
    const check = h('button', { type: 'button', class: 'link-button', onClick: again }, 'Check again');
    const missing = chosen && !models.some((m) => m.name === chosen);
    if (!running && !chosen) {
      box.replaceChildren(h('p', { class: 'fine' }, 'Paluky uses its own rules. To use your own AI model, start ',
        h('a', { href: 'https://ollama.com', target: '_blank', rel: 'noopener noreferrer' }, 'Ollama'),
        ' with a model downloaded, then ', check, '.'));
      return;
    }
    const select = h('select', { class: 'field', 'aria-label': 'AI helper' },
      h('option', { value: '' }, 'None: Paluky’s own rules'),
      models.map((m) => h('option', { value: m.name }, m.gb ? `${m.name} (${m.gb} GB)` : m.name)),
      missing ? h('option', { value: chosen }, `${chosen} (not available now)`) : null);
    select.value = chosen;
    select.addEventListener('change', () => choose(select.value));
    let note = chosen ? 'Your model picks the special words, and checks the letters in తెలుగు + English. It runs on this computer.'
      : 'Choose one of your Ollama models to pick the special words and to check the letters in తెలుగు + English.';
    if (!running) note = 'Ollama isn’t answering, so Paluky’s own rules are used.';
    else if (!models.length) note = 'Ollama has no models yet. Download one in Ollama first.';
    box.replaceChildren(select, h('p', { class: 'fine' }, `${note} `, check));
  }

  draw();
  return box;
}

/** The questions asked before captions are written: what is spoken, how to write it, and which speech model on this
 *  computer does the writing. `initial.picks` remembers a model for each language choice. */
export function languagePicker(config, initial, onChange = () => {}) {
  const name = Math.random().toString(36).slice(2, 8);
  let speech = config.languages.some((l) => l.key === initial.speech) ? initial.speech : 'hinglish';
  const find = () => config.languages.find((l) => l.key === speech);
  let script = find().scripts.some((s) => s.key === initial.script) ? initial.script : find().scripts[0].key;
  const picks = { ...(initial.picks || {}) };
  if (initial.model) picks[`${speech}/${script}`] = initial.model;
  let adding = false;
  const choice = () => find().scripts.find((s) => s.key === script);
  const chosen = () => (config.models[picks[`${speech}/${script}`]] ? picks[`${speech}/${script}`] : '');

  const scripts = h('div', { class: 'row' });
  const scriptSet = h('fieldset', { class: 'choices' }, h('legend', {}, 'How should the captions be written?'), scripts);
  const modelArea = h('div', { class: 'model-area' });
  const modelSet = h('fieldset', { class: 'choices' }, h('legend', {}, 'Which speech model should listen?'), modelArea);
  const helperSet = h('fieldset', { class: 'choices' }, h('legend', {}, 'AI helper (optional)'),
    helperPicker(config, () => told()));

  const radio = (group, value, checked, label, sample, change) => h('label', { class: 'choice' },
    h('input', { type: 'radio', name: `${group}-${name}`, value, checked, onChange: change }),
    h('span', {}, label, sample ? h('small', {}, sample) : null));

  const told = () => onChange(picker.value());

  function addBox() {
    const box = h('input', { class: 'field', type: 'text', placeholder: 'maker/model-name, or a folder path', 'aria-label': 'Your speech model', autocomplete: 'off', spellcheck: 'false' });
    const save = h('button', { type: 'button', class: 'btn', onClick: () => keep() }, 'Add model');
    async function keep() {
      if (!box.value.trim()) { box.focus(); return; }
      save.disabled = true;
      save.textContent = 'Checking';
      try {
        const now = await api('POST', '/api/settings/models', { source: box.value });
        config.models = now.models;
        picks[`${speech}/${script}`] = now.key;
        adding = false;
        toast('Model added. It runs on this computer.');
        drawModels();
        told();
      } catch (e) {
        toast(e.message, true);
        save.disabled = false;
        save.textContent = 'Add model';
      }
    }
    box.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); keep(); } });
    return [h('div', { class: 'link-row' }, box, save), h('p', { class: 'fine' },
      'Any Whisper speech model: its name on huggingface.co (like openai/whisper-large-v3), or the full path of a model folder on this computer.')];
  }

  function drawModels() {
    const suggested = choice().models;
    const named = (key) => config.models[key].name;
    const others = Object.keys(config.models).filter((k) => !(suggested.length === 1 && suggested[0] === k));
    const select = h('select', { class: 'field', 'aria-label': 'Speech model' },
      h('option', { value: '' }, suggested.length > 1 ? 'Suggested: two models taking turns' : `Suggested: ${named(suggested[0])}`),
      others.map((k) => h('option', { value: k }, config.models[k].own ? `${named(k)} (yours)` : named(k))),
      h('option', { value: '+' }, 'Use your own model…'));
    const key = chosen();
    select.value = adding ? '+' : key;
    select.addEventListener('change', () => {
      adding = select.value === '+';
      if (!adding) picks[`${speech}/${script}`] = select.value;
      drawModels();
      told();
    });
    const extra = [];
    if (adding) extra.push(...addBox());
    else if (key) {
      const model = config.models[key];
      const forget = h('button', { type: 'button', class: 'link-button', onClick: async () => {
        try { config.models = (await api('DELETE', `/api/settings/models/${key}`)).models; } catch (e) { toast(e.message, true); }
        drawModels();
        told();
      } }, 'Remove this model');
      extra.push(h('p', { class: 'fine' }, 'Paluky suggests another model for this choice. If captions come out wrong, switch back. ',
        model.own ? forget : null));
    } else if (suggested.length > 1) {
      extra.push(h('p', { class: 'fine' }, `${suggested.map(named).join(' and ')} each write the stretches spoken in their own language.`));
    }
    modelArea.replaceChildren(select, ...extra);
  }

  function drawScripts() {
    const options = find().scripts;
    scripts.replaceChildren(...options.map((s) => radio('script', s.key, s.key === script, s.label, s.sample, () => {
      script = s.key;
      adding = false;
      drawModels();
      told();
    })));
  }

  const speechSet = h('fieldset', { class: 'choices' }, h('legend', {}, 'What is spoken in the video?'),
    h('div', { class: 'row' }, config.languages.map((l) => radio('speech', l.key, l.key === speech, l.label, null, () => {
      speech = l.key;
      script = find().scripts[0].key;
      adding = false;
      drawScripts();
      drawModels();
      told();
    }))));

  drawScripts();
  drawModels();
  const picker = {
    parts: [speechSet, scriptSet, modelSet, helperSet],
    value: () => ({ speech, script, model: chosen(), picks, needs: chosen() ? [chosen()] : choice().models }),
    /** True while "your own model" is open and nothing has been added yet. */
    unfinished: () => adding,
  };
  return picker;
}
