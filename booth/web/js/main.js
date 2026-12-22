// Moves between screens, and keeps everyone told what the booth is doing.

import { request, watch } from './api.js';
import * as camera from './camera.js';
import { duration, h } from './dom.js';
import { capture } from './screens/capture.js';
import { closed } from './screens/closed.js';
import { driver } from './screens/driver.js';
import { pick } from './screens/pick.js';
import { printing } from './screens/printing.js';
import { ready } from './screens/ready.js';
import { review } from './screens/review.js';
import { start } from './screens/start.js';

const screens = { start, pick, capture, review, printing, ready, closed, driver };
const stage = document.getElementById('stage');
const over = document.getElementById('over');
const sign = document.getElementById('sign');
const signText = document.getElementById('sign-text');
const chip = document.getElementById('chip');

const booth = {
  about: null,    // what never changes: the name, the layouts and so on
  status: null,   // what the printer is up to; null while the server is away
  session: null,  // { id, layout, photos: Map of number to picture address }
  look: 'colour',
  card: 'white',
  brighter: false,
  copies: 1,
  job: null,      // the print these passengers are waiting for: { id, picture }
  go,
  leave,
  setSign,
  stillHere: () => restartIdleClock(),
  driverToken: null,
};

let current = { name: null, screen: null };

function go(name, options = {}) {
  current.screen?.close?.();
  over.replaceChildren();
  const screen = screens[name](booth, options);
  current = { name, screen };
  document.body.dataset.screen = name;
  stage.replaceChildren(screen.element);
  setSign(screen.sign ?? booth.about?.name ?? '');
  update();
  restartIdleClock();
}

// Everyone has gone, or wants to start afresh. Their photos go too.
function leave() {
  camera.close();
  if (booth.session) {
    request('DELETE', `sessions/${booth.session.id}`).catch(() => {});
    for (const address of booth.session.photos.values()) URL.revokeObjectURL(address);
  }
  Object.assign(booth, { session: null, look: 'colour', card: 'white', brighter: false, copies: 1 });
  go('start');
}

function setSign(text, { big = false } = {}) {
  signText.textContent = text;
  sign.classList.toggle('sign-long', text.length > 16);
  sign.classList.toggle('sign-big', big);
}

// -- What the booth is doing ------------------------------------------------

function closedBecause() {
  if (!booth.status) return { title: 'The booth is waking up', detail: 'This takes a few seconds.' };
  return booth.status.closed ?? booth.cameraProblem;
}

function update() {
  const reason = closedBecause();
  if (current.name === 'start' && reason) return go('closed');
  if (current.name === 'closed' && !reason) return go('start');
  sign.classList.toggle('sign-off', current.name === 'closed');
  current.screen?.update?.(booth.status, reason);
  updateChip();
}

// While someone takes more photos, a corner of the screen follows their last print.
function updateChip() {
  const job = booth.job && booth.status?.jobs.find((each) => each.id === booth.job.id);
  chip.hidden = !['waiting', 'done'].includes(job?.state) || ['printing', 'ready', 'driver'].includes(current.name);
  if (chip.hidden) return;
  if (job.state === 'waiting') {
    chip.textContent = booth.status.trouble ? 'Your photo is safe and will print once the booth is fixed'
      : `Printing: ${duration(job.seconds)} to go`;
  }
  if (job.state === 'done') chip.textContent = 'Your print is ready. Take it from the printer.';
}

async function checkCamera() {
  booth.cameraProblem = await camera.isPresent() ? null
    : { title: 'The camera is unplugged', detail: 'Your driver can sort this out at the next stop.' };
  update();
}

// -- Nobody there? -----------------------------------------------------------

const LAST_CALL = 10;
const TELL_SERVER = 20_000;
let idleTimer = null;
let toldServer = 0;

function restartIdleClock() {
  clearTimeout(idleTimer);
  if (booth.session && Date.now() - toldServer > TELL_SERVER) {
    toldServer = Date.now();
    request('POST', `sessions/${booth.session.id}/touch`).catch(() => {});
  }
  const seconds = current.screen?.idleSeconds ?? booth.about?.idle_seconds;
  if (!seconds || ['start', 'closed'].includes(current.name)) return;
  idleTimer = setTimeout(() => (current.screen.quietExit ? leave() : askIfThere()), seconds * 1000);
}

function askIfThere() {
  let left = LAST_CALL;
  const count = h('strong', {}, String(left));
  const tick = setInterval(() => {
    left -= 1;
    count.textContent = String(left);
    if (left <= 0) {
      clearInterval(tick);
      leave();
    }
  }, 1000);
  const stay = () => { clearInterval(tick); over.replaceChildren(); };
  over.replaceChildren(h('div.curtain', { onclick: stay },
    h('div.dialog', { role: 'alertdialog', 'aria-label': 'Still there?' },
      h('h2', {}, 'Still there?'),
      h('p', {}, 'Your photos will be erased in ', count, ' seconds.'),
      h('button.go', { onclick: stay }, 'Keep going'))));
}

document.addEventListener('pointerdown', restartIdleClock, { capture: true });

// -- The way in for the driver: hold the sign for two seconds ----------------

let holding = null;
sign.addEventListener('pointerdown', () => { holding = setTimeout(() => go('driver'), 2000); });
for (const type of ['pointerup', 'pointercancel', 'pointerleave']) sign.addEventListener(type, () => clearTimeout(holding));
document.addEventListener('contextmenu', (event) => event.preventDefault());

// -- Off we go ----------------------------------------------------------------

// The booth's own screen has no mouse, so it needs no pointer.
document.documentElement.classList.toggle('kiosk', location.search === '?kiosk');

async function open() {
  while (!booth.about) {
    booth.about = await request('GET', 'booth').catch(() => new Promise((done) => setTimeout(done, 1000)));
  }
  document.title = booth.about.name;
  go('closed');
  watch((status) => { booth.status = status; update(); });
  camera.onPlugged(checkCamera);
  await checkCamera();
}

open();
