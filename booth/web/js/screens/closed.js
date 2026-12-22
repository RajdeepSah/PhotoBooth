import { h } from '../dom.js';

export function closed(booth) {
  const title = h('h1');
  const detail = h('p.lead');
  return {
    sign: 'Off duty',
    element: h('section.closed', {}, title, detail,
      h('button.quiet.corner', { onclick: () => booth.go('driver') }, 'Driver')),
    update(status, reason) {
      title.textContent = reason?.title ?? '';
      detail.textContent = reason?.detail ?? '';
    },
  };
}
