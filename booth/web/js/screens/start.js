import * as camera from '../camera.js';
import { duration, h } from '../dom.js';

export function start(booth) {
  const { about } = booth;
  const promise = h('p.price', {}, about.price);
  const left = h('p.left');
  const begin = () => {
    camera.open().catch(() => {});  // the photo screen reports any problem
    booth.go('pick');
  };
  return {
    element: h('section.start', {},
      h('div.pitch', {},
        h('h1', {}, 'Take a photo. ', h('span', {}, 'Keep the print.')),
        h('button.go.huge', { onclick: begin }, 'Start'),
        promise,
        left),
      h('div.fan', { 'aria-hidden': 'true' }, about.layouts.map((layout) =>
        h(`img.print.fan-${layout.id}`, { src: `/api/samples/${layout.id}.jpg`, alt: '' }))),
      h('ul.promises', {},
        h('li', {}, 'The camera is off until you tap Start'),
        h('li', {}, about.keep_minutes ? `Your photos are erased ${about.keep_minutes} minutes after printing`
          : 'Your photos are erased as soon as they are printed'),
        h('li', {}, 'Stay buckled and just lean in'))),
    update(status) {
      if (!about.price && status) promise.textContent = `Real photo paper, ready in ${duration(status.sheet_seconds)}`;
      left.textContent = status?.low ? `Only ${status.free} print${status.free === 1 ? '' : 's'} left` : '';
    },
  };
}
