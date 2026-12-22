import { request } from '../api.js';
import * as camera from '../camera.js';
import { duration, h } from '../dom.js';

export function review(booth) {
  const { session, about } = booth;
  let picture = null;  // the preview on screen, as a file
  let asked = 0;

  const preview = h(`img.print.${session.layout.landscape ? 'wide' : 'tall'}`, { alt: 'Your print' });
  const problem = h('p.problem', { role: 'alert' });
  const count = h('output');
  const copies = h('small');
  const fewer = h('button.step', { 'aria-label': 'Fewer copies', onclick: () => setCopies(booth.copies - 1) }, '−');
  const more = h('button.step', { 'aria-label': 'More copies', onclick: () => setCopies(booth.copies + 1) }, '+');
  const time = h('small');
  const print = h('button.go', { onclick: sendToPrinter }, 'Print', time);

  const choices = (name, options) => h('div.options', { role: 'group' }, options.map((option) =>
    h(`button.option.${name}-${option.id}`, {
      'aria-pressed': String(booth[name] === option.id),
      onclick(event) {
        booth[name] = option.id;
        for (const each of event.currentTarget.parentNode.children) each.setAttribute('aria-pressed', String(each === event.currentTarget));
        refresh();
      },
    }, option.name)));

  const brighter = h('button.option', {
    'aria-pressed': String(booth.brighter),
    onclick() {
      booth.brighter = !booth.brighter;
      brighter.setAttribute('aria-pressed', String(booth.brighter));
      refresh();
    },
  }, 'Brighter');

  async function refresh() {
    const mine = ++asked;
    try {
      const file = await request('GET', `sessions/${session.id}/preview.jpg?look=${booth.look}&card=${booth.card}&brighter=${booth.brighter}`);
      if (mine !== asked) return;  // another choice was made meanwhile
      URL.revokeObjectURL(preview.src);
      picture = file;
      preview.src = URL.createObjectURL(file);
      problem.textContent = '';
    } catch (error) {
      if (mine === asked) problem.textContent = error.message;
    }
  }

  function setCopies(wanted) {
    const most = Math.max(Math.min(about.max_copies, booth.status?.free ?? 1), 1);
    booth.copies = Math.min(Math.max(wanted, 1), most);
    count.textContent = String(booth.copies);
    copies.textContent = booth.copies === 1 ? 'copy' : 'copies';
    fewer.disabled = booth.copies === 1;
    more.disabled = booth.copies === most;
    const waiting = Math.max(0, ...(booth.status?.jobs ?? []).map((job) => job.seconds ?? 0));
    time.textContent = duration(waiting + booth.copies * (booth.status?.sheet_seconds ?? 60));
  }

  async function sendToPrinter() {
    print.disabled = true;
    try {
      const { job } = await request('POST', `sessions/${session.id}/print`, { look: booth.look, card: booth.card, brighter: booth.brighter, copies: booth.copies });
      camera.close();
      for (const address of session.photos.values()) URL.revokeObjectURL(address);
      booth.session = null;
      booth.job = { id: job, picture, landscape: session.layout.landscape };
      booth.go('printing');
    } catch (error) {
      problem.textContent = error.message;
      print.disabled = false;
    }
  }

  refresh();
  setCopies(booth.copies);

  return {
    sign: 'Looking good',
    element: h('section.review', {},
      h('div.proof', {}, preview),
      h('div.panel', {},
        h('div.row', {}, h('h2', {}, session.layout.shots > 1 ? 'Tap a photo to retake it' : 'Not quite right?'),
          h('button.quiet.slim', { onclick: booth.leave }, 'Start over')),
        h('div.shots', {}, [...session.photos].sort(([a], [b]) => a - b).map(([number, address]) =>
          h('button.shot', { 'aria-label': `Retake photo ${number}`, onclick: () => booth.go('capture', { only: [number] }) },
            h('img', { src: address, alt: '' }), h('span', {}, 'Retake')))),
        h('h2', {}, 'Look'), choices('look', about.looks),
        h('div.row', {},
          h('div', {}, h('h2', {}, 'Card'), choices('card', about.cards)),
          h('div', {}, h('h2', {}, 'Faces too dark?'), brighter)),
        h('div.order', {},
          h('div.copies', {}, fewer, h('span', {}, count, copies), more),
          print),
        problem)),
    update: () => setCopies(booth.copies),
    close: () => URL.revokeObjectURL(preview.src),
  };
}
