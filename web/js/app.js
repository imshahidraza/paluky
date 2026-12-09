// Starts Paluky's screens and moves between them. Addresses: #/ (home), #/videos, #/how, #/p/<video id>.
import { h, api } from './ui.js';
import { homeView } from './home.js';
import { projectView } from './project.js';

const view = document.getElementById('view');
let config = null;
let showing = '';
let leave = null;

function route() {
  const hash = location.hash || '#/';
  const project = hash.match(/^#\/p\/([0-9a-f]{12})$/);
  const wanted = project ? `p${project[1]}` : 'home';
  const section = !project && hash.slice(2);
  document.querySelectorAll('[data-nav]').forEach((a) => {
    const here = !project && a.dataset.nav === (section || 'home');
    if (here) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
  if (wanted !== showing) {
    leave?.();
    showing = wanted;
    view.replaceChildren();
    document.body.classList.remove('editing');
    window.scrollTo({ top: 0, behavior: 'instant' });
    leave = project ? projectView(view, project[1], { config }) : homeView(view, { config });
  }
  if (!project) {
    const target = section && document.getElementById(section);
    if (target) target.scrollIntoView();
    else if (!section) window.scrollTo({ top: 0 });
  }
}

document.querySelector('[data-skip]').addEventListener('click', (e) => { e.preventDefault(); view.focus(); });

async function start() {
  try {
    config = await api('GET', '/api/config');
  } catch (error) {
    view.replaceChildren(h('div', { class: 'stage-card' }, h('h1', {}, 'Paluky didn’t start properly'), h('p', {}, error.message),
      h('button', { class: 'btn main', onClick: () => location.reload() }, 'Try again')));
    return;
  }
  window.addEventListener('hashchange', route);
  route();
}

start();
