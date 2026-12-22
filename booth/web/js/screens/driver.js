// The driver's side of the booth: supplies, faults, recent prints and switching off.

import { request } from '../api.js';
import { fill, h } from '../dom.js';

const REFRESH = 2000;
const LAYOUTS = { strip: 'Strips', postcard: 'Postcard', grid: 'Four-up', test: 'Test sheet' };
const STATES = { waiting: 'Printing', done: 'Printed', canceled: 'Canceled', lost: 'Lost when the power went' };

export function driver(booth) {
  const element = h('section.driver');
  let timer = null;

  const ask = (method, path, body) => request(method, path, body, { Authorization: `Bearer ${booth.driverToken}` });

  function showPinPad() {
    let pin = '';
    const typed = h('output.pin', { 'aria-label': 'PIN' });
    const problem = h('p.problem', { role: 'alert' });
    const show = () => { typed.textContent = '●'.repeat(pin.length) || 'PIN'; };
    const press = (digit) => { pin = (pin + digit).slice(0, 8); problem.textContent = ''; show(); };
    const enter = async () => {
      try {
        booth.driverToken = (await request('POST', 'driver/login', { pin })).token;
        refresh();
      } catch (error) {
        problem.textContent = error.message;
        pin = '';
        show();
      }
    };
    show();
    fill(element, h('div.pinpad', {},
      typed,
      h('div.keys', {},
        [1, 2, 3, 4, 5, 6, 7, 8, 9].map((digit) => h('button.key', { onclick: () => press(digit) }, String(digit))),
        h('button.key.word', { onclick: () => { pin = pin.slice(0, -1); show(); } }, 'Delete'),
        h('button.key', { onclick: () => press(0) }, '0'),
        h('button.key.word.enter', { onclick: enter }, 'Enter')),
      problem,
      h('button.quiet', { onclick: booth.leave }, 'Back to the booth')));
  }

  async function act(method, path, body) {
    try {
      showPanel(await ask(method, path, body));
    } catch (error) {
      if (error.status === 401) {
        booth.driverToken = null;
        showPinPad();
      } else {
        element.querySelector('.problem')?.replaceChildren(error.message);
      }
    }
  }

  const refresh = () => act('GET', 'driver');

  function showPanel(now) {
    const clock = new Date(now.time * 1000);
    fill(element,
      h('div.panel-head', {},
        h('h1', {}, now.paused ? 'Closed for now' : now.fault ? 'Needs you' : 'Open for photos'),
        h('button.quiet', { onclick: () => act('POST', 'driver/pause', { paused: !now.paused }) },
          now.paused ? 'Open the booth' : 'Close the booth'),
        h('button.quiet', { onclick: booth.leave }, 'Back to the booth')),
      h('p.problem', { role: 'alert' }, booth.cameraProblem ? `${booth.cameraProblem.title}. Check its USB cable.` : ''),
      now.fault && h('div.fault', {},
        h('div', {}, h('h2', {}, now.fault.title), h('p', {}, now.fault.fix)),
        now.fault.heals_itself ? null
          : h('button.go', { onclick: () => act('POST', 'driver/fixed') }, "It's fixed")),
      h('div.cells', {},
        now.supplies.map((supply) => supplyCell(supply, now.low)),
        h('div.cell', {}, h('h2', {}, 'Prints today'), h('p.figure', {}, String(now.today)),
          h('p.small', {}, `${now.total} since the booth was set up`)),
        h('div.cell', {}, h('h2', {}, 'Clock'),
          h('p.figure', {}, clock.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })),
          h('p.small', {}, `${clock.toLocaleDateString([], { dateStyle: 'medium' })}. This date goes on every print.`))),
      h('div.tools', {},
        h('h2', {}, 'Recent prints'),
        h('button.quiet', { onclick: () => act('POST', 'driver/test-sheet') }, 'Print a test sheet'),
        booth.about.can_shut_down && h('button.quiet', { onclick: confirmShutdown }, 'Shut down')),
      h('ul.jobs', {}, now.jobs.slice(0, 6).map(jobRow),
        now.jobs.length ? null : h('li', {}, 'Nothing printed yet')));
  }

  function supplyCell(supply, low) {
    const bar = h('span.level');
    bar.style.setProperty('--level', supply.left / supply.full);
    return h(`div.cell${supply.left <= low ? '.low' : ''}`, {},
      h('h2', {}, supply.name),
      h('p.figure', {}, String(supply.left), h('small', {}, ` of ${supply.full}`)), bar,
      h('button.quiet', { onclick: () => act('POST', 'driver/supplies', { supply: supply.id }) },
        supply.id === 'paper' ? 'I refilled the paper' : 'I changed the ink'));
  }

  function jobRow(job) {
    const time = new Date(job.created * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    const copies = job.copies > 1 ? `, ${job.printed} of ${job.copies}` : '';
    return h('li', {}, h('span', {}, time), h('span', {}, LAYOUTS[job.layout]), h('span', {}, STATES[job.state] + copies),
      job.state === 'waiting'
        ? h('button.quiet', { onclick: () => act('POST', `driver/jobs/${job.id}/cancel`) }, 'Cancel')
        : job.can_reprint && h('button.quiet', { onclick: () => act('POST', `driver/jobs/${job.id}/reprint`) }, 'Print again'));
  }

  function confirmShutdown() {
    clearInterval(timer);
    fill(element, h('div.dialog', {},
      h('h1', {}, 'Shut the booth down?'),
      h('p', {}, 'Wait until the screen is dark before switching the power off.'),
      h('button.go', { onclick: () => act('POST', 'driver/shutdown') }, 'Shut down'),
      h('button.quiet', { onclick: () => { timer = setInterval(refresh, REFRESH); refresh(); } }, 'Not yet')));
  }

  if (booth.driverToken) refresh();
  else showPinPad();
  timer = setInterval(() => booth.driverToken && refresh(), REFRESH);

  return {
    sign: 'Driver',
    idleSeconds: 180,
    quietExit: true,
    element,
    close() {
      clearInterval(timer);
      booth.driverToken = null;  // ask for the PIN again next time
    },
  };
}
