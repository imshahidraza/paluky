// The small pieces at the sides of the home screen and the depth they have as the pointer or the page moves, the
// playhead over "How it works", and the light that follows the pointer over the cards. All of it is decoration: hidden
// from screen readers, kept clear of the controls, and still for people who ask for less motion.
import { h } from './ui.js';

const BARS = [8, 14, 24, 17, 30, 38, 22, 12, 27, 34, 19, 9, 15, 26, 11];
const clamp = (n) => Math.min(1, Math.max(0, n));

/** One piece: which side, what it is, how far down, and how near it seems (a bigger number moves more). */
const bit = (side, kind, top, near, ...inside) => h('div', { class: `bit ${side} ${kind}`, style: `top:${top}px; --d:${near}` },
  h('div', {}, ...inside));

function pieces() {
  const handles = () => [h('s'), h('s'), h('s'), h('s')];
  return h('div', { class: 'depth', 'aria-hidden': 'true' },
    bit('left', 'cue', 28, 20, h('span', {}, '00:12.40'), h('b'), h('b'), h('b')),
    bit('left', 'tile', 320, 13, h('span', { lang: 'te' }, 'అ'), ...handles()),
    bit('left', 'wave', 590, 34, ...BARS.map((n) => h('i', { style: `height:${n}px` }))),
    bit('right', 'words', 296, 22, h('span', {}, 'this is the'), h('em', {}, 'secret')),
    bit('right', 'tile', 520, 31, h('span', { lang: 'hi' }, 'क'), ...handles()),
    bit('right', 'go', 760, 17, h('i')));
}

export function addDepth(root) {
  const hero = root.querySelector('.hero');
  const steps = root.querySelector('.steps');
  const cards = [...root.querySelectorAll('.steps li')];
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const undo = [];
  const on = (target, type, fn) => {
    target.addEventListener(type, fn, { passive: true });
    undo.push(() => target.removeEventListener(type, fn));
  };

  hero.prepend(pieces());
  const track = h('div', { class: 'track', 'aria-hidden': 'true' }, h('i'));
  steps.before(track);

  // a warm light under the pointer, on the cards
  on(root, 'pointermove', (e) => {
    const card = e.target.closest?.('.fact, .steps li');
    if (!card) return;
    const box = card.getBoundingClientRect();
    card.style.setProperty('--mx', `${e.clientX - box.left}px`);
    card.style.setProperty('--my', `${e.clientY - box.top}px`);
  });
  on(root, 'pointerout', (e) => {
    const card = e.target.closest?.('.fact, .steps li');
    if (card && !card.contains(e.relatedTarget)) { card.style.removeProperty('--mx'); card.style.removeProperty('--my'); }
  });

  // the pointer: pieces drift towards it, nearer ones further
  let wanted = [0, 0];
  let now = [0, 0];
  let frame = 0;
  function glide() {
    now = now.map((n, i) => n + (wanted[i] - n) * 0.08);
    hero.style.setProperty('--px', now[0].toFixed(3));
    hero.style.setProperty('--py', now[1].toFixed(3));
    frame = Math.abs(wanted[0] - now[0]) + Math.abs(wanted[1] - now[1]) > 0.004 ? requestAnimationFrame(glide) : 0;
  }
  if (!still) {
    on(window, 'pointermove', (e) => {
      if (e.pointerType === 'touch' || window.scrollY > hero.offsetHeight) return;
      wanted = [(e.clientX / window.innerWidth) * 2 - 1, (e.clientY / window.innerHeight) * 2 - 1];
      if (!frame) frame = requestAnimationFrame(glide);
    });
  }

  // the page: pieces pass at their own speeds, and the playhead runs across the steps
  function moved() {
    if (!still) hero.style.setProperty('--sy', String(Math.round(Math.min(window.scrollY, hero.offsetHeight))));
    const end = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 4;
    const at = end ? 1 : clamp((window.innerHeight * 0.92 - steps.getBoundingClientRect().top) / (window.innerHeight * 0.5));
    track.style.setProperty('--at', at.toFixed(3));
    cards.forEach((card, i) => card.classList.toggle('reached', at > i / cards.length + 0.02));
  }
  on(window, 'scroll', moved);
  on(window, 'resize', moved);
  const first = requestAnimationFrame(moved);

  return () => {
    cancelAnimationFrame(first);
    cancelAnimationFrame(frame);
    undo.forEach((fn) => fn());
  };
}
