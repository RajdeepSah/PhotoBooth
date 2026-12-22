import { request } from '../api.js';
import * as camera from '../camera.js';
import { h, wait } from '../dom.js';

const SHOW_SHOT = 1400;
const LIGHT_REMINDER = 30_000;

// Takes the photos numbered in `only`, or all of them.
export function capture(booth, { only } = {}) {
  const { session, about } = booth;
  const { layout } = session;
  const numbers = only ?? Array.from({ length: layout.shots }, (_, i) => i + 1);
  let open = true;

  const video = h('video', { autoplay: true, muted: true, playsInline: true });
  const frozen = h('img.frozen', { alt: '', hidden: true });
  const finder = h('div.finder', {}, video, frozen);
  finder.style.setProperty('--ratio', layout.ratio);
  const dots = h('ol.dots', { 'aria-hidden': 'true' }, numbers.map(() => h('li')));
  const hint = h('p.hint', {}, 'Starting the camera');
  const shoot = h('button.go', { disabled: true, onclick: takeAll },
    only ? 'Retake this photo' : layout.shots === 1 ? 'Take the photo' : `Take ${layout.shots} photos`);
  const back = h('button.quiet', { onclick: () => (only ? booth.go('review') : booth.go('pick')) }, 'Back');
  const controls = h('div.controls', {}, back, shoot, dots);

  const light = (on) => request('POST', 'light', { on }).catch(() => {});
  const lightReminder = setInterval(() => light(true), LIGHT_REMINDER);

  camera.open().then(async (stream) => {
    if (!open) return;
    video.srcObject = stream;
    light(true);
    await video.play().catch(() => {});
    hint.textContent = 'Squeeze in. What you see here is what prints.';
    shoot.disabled = false;
  }).catch((error) => {
    if (open) hint.textContent = `${error.message}. Your driver can help.`;
  });

  async function takeAll() {
    controls.classList.add('busy');
    const uploads = [];
    try {
      for (const [index, number] of numbers.entries()) {
        booth.stillHere();  // posing is not idling
        dots.children[index].className = 'now';
        hint.textContent = index === 0 ? 'Look up at the camera' : 'New pose!';
        for (let left = about.countdown; left > 0; left--) {
          booth.setSign(String(left), { big: true });
          await wait(1000);
          if (!open) return;
        }
        booth.setSign('Smile!', { big: true });
        const photo = await camera.photograph(video);
        const address = URL.createObjectURL(photo);
        uploads.push(request('PUT', `sessions/${session.id}/shots/${number}`, photo));
        URL.revokeObjectURL(session.photos.get(number));
        session.photos.set(number, address);
        frozen.src = address;
        frozen.hidden = false;
        dots.children[index].className = 'done';
        hint.textContent = '';
        await wait(SHOW_SHOT);
        if (!open) return;
        frozen.hidden = true;
      }
      booth.setSign('One moment');
      await Promise.all(uploads);
      if (open) booth.go('review');
    } catch (error) {
      if (!open) return;
      controls.classList.remove('busy');
      booth.setSign(about.name);
      hint.textContent = error.message;
    }
  }

  return {
    sign: numbers.length > 1 ? `${numbers.length} photos` : 'One photo',
    element: h('section.capture', {}, finder, hint, controls),
    close() {
      open = false;
      clearInterval(lightReminder);
      light(false);
      video.srcObject = null;
    },
  };
}
