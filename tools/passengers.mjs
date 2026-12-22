// Draws two illustrated passengers in a back seat, in four poses.
//
// They stand in for real people in the sample prints on the start screen and
// in front of the fake camera in the browser tests.
//
//   node tools/passengers.mjs samples booth/samples        four sample photos
//   node tools/passengers.mjs camera /tmp/passengers.mjpeg a looping camera feed

import { createRequire } from 'node:module';
import { writeFile, mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const NIGHT = '#15161A';

const eyes = {
  open: (x) => `<ellipse cx="${x}" cy="0" rx="13" ry="16" fill="${NIGHT}"/><circle cx="${x + 5}" cy="-6" r="4.5" fill="#fff"/>`,
  wide: (x) => `<circle cx="${x}" cy="0" r="25" fill="#fff"/><circle cx="${x}" cy="1" r="13" fill="${NIGHT}"/><circle cx="${x + 5}" cy="-5" r="4.5" fill="#fff"/>`,
  shut: (x) => `<path d="M${x - 22} 6 Q${x} -20 ${x + 22} 6" fill="none" stroke="${NIGHT}" stroke-width="9" stroke-linecap="round"/>`,
};

const mouths = {
  grin: `<path d="M-58 0 Q0 16 58 0 Q50 74 0 74 Q-50 74 -58 0Z" fill="#5A1E24"/><path d="M-50 5 Q0 19 50 5 L44 24 Q0 34 -44 24Z" fill="#fff"/><path d="M-30 58 Q0 38 30 58 Q16 74 0 74 Q-16 74 -30 58Z" fill="#E8636B"/>`,
  tongue: `<path d="M-52 0 Q0 14 52 0 Q44 52 0 52 Q-44 52 -52 0Z" fill="#5A1E24"/><path d="M-24 26 H24 V66 Q24 92 0 92 Q-24 92 -24 66Z" fill="#F0737B"/><path d="M0 32 V66" stroke="#CF525C" stroke-width="5" stroke-linecap="round"/>`,
  gasp: `<ellipse cx="0" cy="34" rx="27" ry="37" fill="#5A1E24"/><ellipse cx="0" cy="54" rx="17" ry="14" fill="#E8636B"/>`,
  smirk: `<path d="M-40 14 Q6 40 48 0" fill="none" stroke="#5A1E24" stroke-width="10" stroke-linecap="round"/>`,
  kiss: `<path d="M-16 14 Q0 4 16 14 Q28 26 14 34 Q26 46 8 54 Q-14 58 -16 40 Q-30 28 -16 14Z" fill="#D9505A"/>`,
};

const shades = `<path d="M-120 -30 H120 L112 10 Q104 44 62 42 Q24 40 14 4 Q0 -8 -14 4 Q-24 40 -62 42 Q-104 44 -112 10Z" fill="${NIGHT}"/><path d="M-92 -16 L-60 -16 L-84 22Z M34 -16 L66 -16 L42 22Z" fill="#fff" opacity=".22"/>`;

const hand = (skin, line) => `<g stroke="${line}" stroke-width="5" stroke-linejoin="round" fill="${skin}">
  <rect x="-60" y="-190" width="44" height="150" rx="22" transform="rotate(-12 -38 -60)"/>
  <rect x="8" y="-196" width="44" height="156" rx="22" transform="rotate(12 30 -60)"/>
  <path d="M-64 -66 Q-66 -92 -40 -92 H40 Q70 -92 70 -60 V10 Q66 64 40 74 V420 H-40 V74 Q-64 54 -64 10Z"/>
  <rect x="-54" y="-58" width="82" height="42" rx="21"/>
</g>`;

function face({ eye, mouth, brow = 0, glasses }) {
  const [left, right] = Array.isArray(eye) ? eye : [eye, eye];
  return `<g transform="translate(0 -6)">${glasses ? shades : eyes[left](-54) + eyes[right](54)}</g>
    <g stroke="${NIGHT}" stroke-width="10" stroke-linecap="round" fill="none" transform="translate(0 ${-56 - brow})">
      <path d="M-82 8 Q-56 -10 -30 4"/><path d="M82 8 Q56 -10 30 4"/></g>
    <g transform="translate(0 62)">${mouths[mouth]}</g>`;
}

function ana(pose) {
  const skin = '#8A573A', shadow = '#6E4229', hair = '#1D171B';
  const curls = [[-128, -40, 62], [-138, -116, 66], [-92, -186, 72], [-14, -216, 76], [68, -196, 72], [126, -126, 66], [128, -46, 60]];
  return `<g transform="translate(${705 + pose.x} ${530 + pose.y}) rotate(${pose.tilt})">
    ${curls.map(([x, y, r]) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${hair}"/>`).join('')}
  </g>
  <path d="M430 1100 Q440 850 610 806 H800 Q960 850 976 1100Z" fill="#FFC52E"/>
  <path d="M640 806 Q705 900 770 806 L752 690 H658Z" fill="${shadow}"/>
  <path d="M452 846 L512 822 L900 1100 H800Z" fill="#2A2C34"/>
  <g transform="translate(${705 + pose.x} ${530 + pose.y}) rotate(${pose.tilt})">
    <circle cx="-124" cy="14" r="26" fill="${skin}"/><circle cx="124" cy="14" r="26" fill="${skin}"/>
    <path d="M-124 -70 Q-120 -180 0 -184 Q120 -180 124 -70 V40 Q118 176 0 184 Q-118 176 -124 40Z" fill="${skin}"/>
    <path d="M-128 -64 Q-116 -150 -30 -142 Q50 -130 128 -64 Q120 -196 0 -200 Q-122 -196 -128 -64Z" fill="${hair}"/>
    <circle cx="-126" cy="66" r="19" fill="none" stroke="#FFC52E" stroke-width="8"/><circle cx="126" cy="66" r="19" fill="none" stroke="#FFC52E" stroke-width="8"/>
    <ellipse cx="-80" cy="46" rx="26" ry="16" fill="#C2603F" opacity=".45"/><ellipse cx="80" cy="46" rx="26" ry="16" fill="#C2603F" opacity=".45"/>
    <path d="M-13 34 Q0 46 13 34" fill="none" stroke="${shadow}" stroke-width="8" stroke-linecap="round"/>
    ${face(pose)}
  </g>
  ${pose.hand ? `<g transform="translate(470 850) rotate(-10)">${hand(skin, shadow)}</g>` : ''}`;
}

function ben(pose) {
  const skin = '#E9B48C', shadow = '#CB8F68', hair = '#B4532A';
  return `<path d="M950 1100 Q962 846 1130 800 H1330 Q1494 846 1510 1100Z" fill="#23857E"/>
  <path d="M1164 800 Q1230 886 1296 800 L1280 690 H1180Z" fill="${shadow}"/>
  <path d="M1130 800 L1230 902 L1330 800 L1372 826 L1230 980 L1088 826Z" fill="#F3EBDD"/>
  <path d="M1486 846 L1424 820 L1040 1100 H1140Z" fill="#2A2C34"/>
  <g transform="translate(${1230 + pose.x} ${520 + pose.y}) rotate(${pose.tilt})">
    <circle cx="-126" cy="12" r="27" fill="${skin}"/><circle cx="126" cy="12" r="27" fill="${skin}"/>
    <path d="M-126 -70 Q-122 -186 0 -190 Q122 -186 126 -70 V30 Q120 186 0 194 Q-120 186 -126 30Z" fill="${skin}"/>
    <path d="M-126 16 Q-112 60 -74 56 Q0 34 74 56 Q112 60 126 16 V40 Q118 200 0 206 Q-118 200 -126 40Z" fill="${hair}"/>
    <path d="M-138 -30 Q-150 -210 -20 -232 Q150 -246 140 -30 Q124 -60 118 -98 Q40 -92 -34 -142 Q-70 -96 -118 -94 Q-122 -60 -138 -30Z" fill="${hair}"/>
    <path d="M-15 26 Q0 40 15 26" fill="none" stroke="${shadow}" stroke-width="8" stroke-linecap="round"/>
    ${face(pose)}
  </g>
  ${pose.hand ? `<g transform="translate(1486 840) rotate(10)">${hand(skin, shadow)}</g>` : ''}`;
}

const still = { x: 0, y: 0, tilt: 0 };
export const POSES = [
  [{ ...still, tilt: 7, eye: 'open', mouth: 'grin' }, { ...still, tilt: -7, eye: 'open', mouth: 'grin' }],
  [{ ...still, tilt: -9, eye: ['open', 'shut'], mouth: 'tongue', brow: 4 }, { ...still, tilt: 6, eye: 'wide', mouth: 'gasp', brow: 26 }],
  [{ ...still, tilt: 5, glasses: true, mouth: 'smirk', brow: 10 }, { ...still, tilt: -5, glasses: true, mouth: 'smirk', brow: 10, hand: true }],
  [{ ...still, x: 14, tilt: 12, eye: 'shut', mouth: 'grin', hand: true }, { ...still, x: -18, tilt: -13, eye: 'shut', mouth: 'kiss' }],
];

const skyline = [[130, 330, 110], [250, 250, 90], [350, 360, 120], [480, 200, 100], [590, 300, 130], [730, 240, 90], [830, 340, 150], [990, 210, 110],
  [1110, 320, 120], [1240, 260, 100], [1350, 350, 130], [1490, 230, 90], [1590, 310, 120], [1720, 270, 100]];
const lights = [[210, 470, 34, '#FFC52E'], [330, 420, 20, '#FF4B33'], [420, 505, 40, '#FFE2A0'], [560, 450, 24, '#FFC52E'], [905, 470, 30, '#FF4B33'],
  [1000, 420, 22, '#FFE2A0'], [1050, 505, 36, '#FFC52E'], [1420, 440, 26, '#FFE2A0'], [1520, 500, 40, '#FF4B33'], [1630, 440, 24, '#FFC52E'], [1700, 510, 32, '#FFE2A0']];

export function scene([left, right], { shift = 0 } = {}) {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1920 1080" width="1920" height="1080">
  <defs>
    <linearGradient id="dusk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2B3A67"/><stop offset=".6" stop-color="#C8667A"/><stop offset="1" stop-color="#FFB068"/></linearGradient>
    <linearGradient id="seat" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7C4A34"/><stop offset="1" stop-color="#54301F"/></linearGradient>
    <clipPath id="window"><path d="M300 60 H1620 Q1680 60 1700 110 L1836 540 Q1850 600 1790 600 H130 Q70 600 84 540 L220 110 Q240 60 300 60Z"/></clipPath>
  </defs>
  <rect width="1920" height="1080" fill="#2A2C34"/>
  <g clip-path="url(#window)">
    <rect width="1920" height="620" fill="url(#dusk)"/>
    <g fill="#3A3558" transform="translate(${-shift * 0.4} 0)">${[...skyline, [1860, 300, 120]].map(([x, y, w]) => `<rect x="${x}" y="${y}" width="${w}" height="400"/>`).join('')}</g>
    <g transform="translate(${-shift} 0)">${lights.map(([x, y, r, c]) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}" opacity=".8"/>`).join('')}</g>
  </g>
  <path d="M0 640 Q960 560 1920 640 V1080 H0Z" fill="url(#seat)"/>
  <g fill="#8C563D"><rect x="560" y="470" width="290" height="190" rx="54"/><rect x="1086" y="470" width="290" height="190" rx="54"/></g>
  <path d="M960 620 V1080" stroke="#45271A" stroke-width="8"/>
  ${ana(left)}${ben(right)}
  </svg>`;
}

async function draw(pages) {
  const { chromium } = createRequire(import.meta.url)('playwright');
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  const pictures = [];
  for (const { svg, width = 1920, quality } of pages) {
    await page.setContent(`<body style="margin:0;background:#000">${svg.replace('width="1920" height="1080"', `width="${width}" height="${width * 9 / 16}"`)}`);
    pictures.push(await page.screenshot({ type: 'jpeg', quality, clip: { x: 0, y: 0, width, height: width * 9 / 16 } }));
  }
  await browser.close();
  return pictures;
}

async function main([what, where]) {
  if (what === 'samples') {
    await mkdir(where, { recursive: true });
    const pictures = await draw(POSES.map((pose) => ({ svg: scene(pose), quality: 82 })));
    await Promise.all(pictures.map((picture, i) => writeFile(join(where, `${i + 1}.jpg`), picture)));
  } else if (what === 'camera') {
    // Ten frames a second; each pose holds for two seconds with a little sway.
    const frames = [];
    for (let i = 0; i < 80; i++) {
      const sway = Math.sin((i / 20) * 2 * Math.PI) * 5;
      const pose = POSES[Math.floor(i / 20)].map((p, side) => ({ ...p, x: p.x + sway * (side ? -1 : 1), y: p.y + Math.abs(sway) }));
      frames.push({ svg: scene(pose, { shift: i * 6 }), quality: 85 });
    }
    await writeFile(where, Buffer.concat(await draw(frames)));
  } else {
    console.error('usage: node tools/passengers.mjs samples <folder> | camera <file.mjpeg>');
    process.exitCode = 1;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await main(process.argv.slice(2));
