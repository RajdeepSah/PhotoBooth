import { h } from '../dom.js';

export function ready(booth) {
  const address = URL.createObjectURL(booth.job.picture);
  const finish = () => { booth.job = null; booth.leave(); };
  return {
    sign: 'All yours',
    idleSeconds: 60,
    quietExit: true,
    element: h('section.ready', {},
      h('div.proof', {}, h(`img.print.${booth.job.landscape ? 'wide' : 'tall'}`, { src: address, alt: 'Your print' })),
      h('div.panel', {},
        h('h1', {}, 'Your print is ready'),
        h('p.lead', {}, 'Take it from the printer between the front seats, then snap off the two paper tabs at its ends.'),
        booth.job.landscape ? null : h('p', {}, 'It is two strips side by side. Cut between the marks at home and share.'),
        booth.about.pay_label && h('div.pay', {},
          h('img', { src: '/api/pay.svg', alt: 'Code to scan with your phone' }),
          h('strong', {}, booth.about.pay_label)),
        h('button.go', { onclick: finish }, 'Done'))),
    close() {
      URL.revokeObjectURL(address);
      booth.job = null;
    },
  };
}
