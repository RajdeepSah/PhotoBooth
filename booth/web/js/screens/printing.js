import { duration, h } from '../dom.js';
import { Passes } from '../passes.js';

const STEPS = [['feeding', 'Paper in'], ['yellow', 'Yellow'], ['magenta', 'Magenta'], ['cyan', 'Cyan'], ['coating', 'Gloss coat']];

export function printing(booth) {
  const canvas = h(`canvas.print.${booth.job.landscape ? 'wide' : 'tall'}`, { role: 'img', 'aria-label': 'Your print' });
  const passes = new Passes(canvas, booth.job.picture);
  const title = h('h1');
  const detail = h('p.lead');
  const steps = h('ol.steps', {}, STEPS.map(([, name]) => h('li', {}, name)));
  const moving = h('div', {}, steps,
    h('p.small', {}, 'Hands off the paper: it slides in and out four times, once for each colour and once for the gloss.'));

  return {
    sign: 'Printing',
    idleSeconds: 0,
    element: h('section.printing', {},
      h('div.proof', {}, canvas),
      h('div.panel', {}, title, detail, moving,
        h('button.quiet', { onclick: () => { booth.session = null; booth.leave(); } }, 'Take more photos'))),
    update(status) {
      if (!status) return;
      const job = status.jobs.find((each) => each.id === booth.job.id);
      if (job?.state === 'done') return booth.go('ready');
      if (job?.state !== 'waiting') {
        title.textContent = 'This print was stopped';
        detail.textContent = 'Your driver can tell you more.';
        moving.hidden = true;
        return;
      }
      const first = status.jobs.findLast((each) => each.state === 'waiting');
      const mine = first.id === job.id;
      passes.update(mine && !status.trouble ? status.stage : null, status.sheet_seconds);
      const at = mine ? STEPS.findIndex(([stage]) => stage === status.stage) : -1;
      [...steps.children].forEach((step, i) => { step.className = i < at ? 'done' : i === at ? 'now' : ''; });
      moving.hidden = Boolean(status.trouble || status.waiting_for_stop);
      if (status.trouble) {
        title.textContent = status.trouble;
        detail.textContent = 'Your photo is safe. It will print as soon as your driver has sorted this out.';
      } else if (status.waiting_for_stop) {
        title.textContent = 'Ready to print';
        detail.textContent = 'Printing starts the next time the car stops.';
      } else {
        title.textContent = job.copies > 1 ? `Print ${job.printed + 1} of ${job.copies}` : 'Here it comes';
        detail.textContent = `Ready in ${duration(job.seconds)}`;
      }
    },
    close: () => passes.stop(),
  };
}
