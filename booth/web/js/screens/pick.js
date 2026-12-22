import { request } from '../api.js';
import { h } from '../dom.js';

export function pick(booth) {
  const problem = h('p.problem', { role: 'alert' });
  const choose = async (layout) => {
    try {
      const { id } = await request('POST', 'sessions', { layout: layout.id });
      booth.session = { id, layout, photos: new Map() };
      booth.go('capture');
    } catch (error) {
      problem.textContent = error.message;
    }
  };
  return {
    sign: 'Pick a print',
    element: h('section.pick', {},
      h('div.choices', {}, booth.about.layouts.map((layout) =>
        h('button.choice', { onclick: () => choose(layout) },
          h('span.choice-picture', {}, h('img.print', { src: `/api/samples/${layout.id}.jpg`, alt: '' })),
          h('strong', {}, layout.name),
          h('span', {}, layout.about)))),
      problem,
      h('button.quiet', { onclick: booth.leave }, 'Back')),
  };
}
