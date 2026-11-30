// The "Style" tab: ready-made looks, then every setting on its own.
import { h, toast } from './ui.js';

const faces = new Set();

/** Make a caption font usable in the page, under the name pk-<key>. */
function family(font) {
  if (!faces.has(font.key)) {
    faces.add(font.key);
    document.fonts.add(new FontFace(`pk-${font.key}`, `url(/fonts/${font.file})`));
  }
  return `pk-${font.key}`;
}

export function looksPane(ed) {
  const element = h('div', { class: 'pane style-pane', role: 'tabpanel' });
  const { presets, fonts, animations } = ed.config.styles;
  const usable = fonts.filter((f) => f.scripts.includes(ed.writing));

  function set(tag, patch, what = 'style') {
    ed.apply(tag, what, () => Object.assign(ed.style, { preset: 'custom' }, patch));
    element.querySelectorAll('.preset').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.key === ed.style.preset)));
  }

  function sample(style) {
    const box = h('span', { class: 'look' });
    const font = fonts.find((f) => f.key === style.font);
    const words = ed.sample.split(' ').slice(0, 2);
    const first = h('span', {}, words[0]);
    const second = h('em', {}, words[1] || '');
    const line = h('span', {}, first, ' ', second);
    box.append(line);
    box.style.fontFamily = `${family(font)}, var(--ui)`;
    box.style.color = style.color;
    if (style.uppercase) box.style.textTransform = 'uppercase';
    if (style.outline) {
      box.style.webkitTextStroke = `${Math.max(1, style.outline / 12)}px ${style.outline_color}`;
      box.style.paintOrder = 'stroke fill';
    }
    if (style.animation === 'box') second.style.background = style.highlight;
    else if (style.animation !== 'none') second.style.color = style.highlight;
    if (style.background) Object.assign(line.style, { background: `${style.bg_color}cc`, padding: '0 6px' });
    return box;
  }

  function slider(label, key, min, max, step, show = (v) => v, what = 'style') {
    const output = h('output', {}, String(show(ed.style[key])));
    const input = h('input', { type: 'range', min: String(min), max: String(max), step: String(step), value: String(ed.style[key]), 'aria-label': label });
    const paint = () => input.style.setProperty('--fill', `${((input.value - min) / (max - min)) * 100}%`);
    paint();
    input.addEventListener('input', () => {
      output.textContent = show(Number(input.value));
      paint();
      if (what === 'style') set(key, { [key]: Number(input.value) });
    });
    input.addEventListener('change', () => {
      // lines are re-cut once, when the slider is let go
      if (what === 'resplit') set(null, { [key]: Number(input.value) }, 'resplit');
      ed.settle();
    });
    return h('label', { class: 'control' }, h('span', {}, label), input, output);
  }

  function pick(label, key, options) {
    const select = h('select', { class: 'field', 'aria-label': label }, options.map(([value, text]) => h('option', { value }, text)));
    select.value = ed.style[key];
    select.addEventListener('change', () => { set(null, { [key]: select.value }); ed.settle(); });
    return h('label', { class: 'control' }, h('span', {}, label), select);
  }

  function colour(label, key) {
    const input = h('input', { type: 'color', value: ed.style[key].toLowerCase() });
    input.addEventListener('input', () => set(key, { [key]: input.value.toUpperCase() }));
    input.addEventListener('change', () => ed.settle());
    return h('label', { class: 'swatch' }, input, label);
  }

  function toggle(label, key) {
    const input = h('input', { type: 'checkbox', checked: ed.style[key], role: 'switch' });
    input.addEventListener('change', () => { set(null, { [key]: input.checked }); ed.settle(); draw(); });
    return h('label', { class: 'switch' }, h('span', {}, label), input);
  }

  function choose(preset) {
    const style = { ...preset.styles[ed.writing] };
    const recut = style.max_words !== ed.style.max_words;
    ed.apply(null, recut ? 'resplit' : 'style', () => Object.assign(ed.style, style));
    ed.settle();
    draw();
    if (recut) toast('Lines were re-cut to suit this look. Undo brings them back.');
  }

  const group = (title, ...children) => h('section', { class: 'group' }, h('h2', {}, title), ...children);

  function draw() {
    const scroll = element.scrollTop;
    const capitals = ed.writing === 'latin' || ed.script === 'mixed';
    element.replaceChildren(
      group('Ready-made looks', h('div', { class: 'presets' }, presets.map((p) => h('button', {
        type: 'button', class: 'preset', 'data-key': p.key, 'aria-pressed': String(p.key === ed.style.preset), onClick: () => choose(p),
      }, sample(p.styles[ed.writing]), h('small', {}, p.label))))),
      group('Text',
        pick('Font', 'font', usable.map((f) => [f.key, f.name])),
        slider('Size', 'size', 2.5, 18, 0.5),
        slider('Words per line', 'max_words', 1, 12, 1, (v) => v, 'resplit'),
        pick('Movement', 'animation', animations.map((a) => [a.key, a.label])),
        capitals ? toggle('Capital letters', 'uppercase') : null),
      group('Colours',
        h('div', { class: 'swatches' }, colour('Text', 'color'), colour('Spoken word', 'highlight'), colour('Outline', 'outline_color')),
        slider('Outline', 'outline', 0, 100, 1),
        slider('Shadow', 'shadow', 0, 100, 1),
        toggle('Strip behind the text', 'background'),
        ed.style.background ? h('div', { class: 'swatches' }, colour('Strip', 'bg_color')) : null,
        ed.style.background ? slider('Strip strength', 'bg_opacity', 0, 100, 1) : null),
      group('Place',
        slider('Up or down', 'y', 4, 96, 1),
        slider('Left or right', 'x', 5, 95, 1),
        h('p', { class: 'fine' }, 'You can also drag the captions on the video.')));
    element.scrollTop = scroll;
  }

  return { element, draw };
}
