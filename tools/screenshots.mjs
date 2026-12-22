// Takes the pictures in the guide by walking through the real booth.
//
//   node tools/screenshots.mjs docs/images
//
// It uses the same stand-in camera and printer as the browser tests.

import { execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { PYTHON, startBooth } from '../tests/browser/helpers.mjs';

const folder = resolve(process.argv[2] ?? 'docs/images');
const reel = mkdtempSync(join(tmpdir(), 'booth-reel-'));
const frames = [];  // [file, milliseconds] for the moving picture
mkdirSync(folder, { recursive: true });

const booth = await startBooth({ scale: 2, sheetSeconds: 45 });
const { page } = booth;

const settle = () => page.waitForTimeout(350);  // let buttons finish moving
const still = (name) => page.screenshot({ path: join(folder, `${name}.jpg`), type: 'jpeg', quality: 82 });
async function frame(milliseconds) {
  const file = join(reel, `${frames.length}.png`);
  await page.screenshot({ path: file, scale: 'css' });
  frames.push([file, milliseconds]);
}
const button = (name) => page.getByRole('button', { name });
const sign = (text) => page.locator('#sign-text', { hasText: text }).waitFor();

try {
  await page.locator('.start').waitFor();
  await page.waitForLoadState('networkidle');
  await still('start');
  await frame(2200);
  for (const layout of ['strip', 'postcard', 'grid']) {
    const print = await page.request.get(new URL(`/api/samples/${layout}.jpg`, page.url()).href);
    writeFileSync(join(reel, `${layout}.jpg`), await print.body());
  }

  await button('Start').click();
  await settle();
  await still('pick');
  await frame(1800);

  await button('Photo strips').click();
  await page.locator('.capture .go:enabled').waitFor();
  await settle();
  await still('camera');
  await frame(1800);
  await page.locator('.capture .go').click();
  for (const shot of [1, 2, 3]) {
    await sign('1');
    await settle();
    if (shot === 1) await still('countdown');
    await frame(700);
    await page.locator('.frozen:not([hidden])').waitFor();
    await frame(900);
    if (shot < 3) await page.locator('.frozen').waitFor({ state: 'hidden' });
  }

  await page.locator('.review .proof .print[src]').waitFor();
  await settle();
  await still('review');
  await frame(2200);
  await button('Black & white').click();
  await settle();
  await frame(1200);
  await button('Color').click();
  await button('More copies').click();
  await settle();
  await frame(1400);

  await booth.printer('speed 20');  // faster than the screen expects, to save time
  await button(/^Print/).click();
  for (const pass of ['Yellow', 'Magenta', 'Cyan', 'Gloss coat']) {
    await page.locator('.steps .now', { hasText: pass }).waitFor();
    await page.waitForTimeout(pass === 'Cyan' ? 3500 : 1500);
    if (pass === 'Cyan') await still('printing');
    await frame(1200);
  }
  await booth.printer('paper_jam');
  await page.getByText('Your photo is safe').waitFor();
  await settle();
  await still('trouble');
  await booth.openDriverPanel();
  await page.getByText('Needs you').waitFor();
  await settle();
  await still('driver');

  await booth.printer('mend');
  await booth.printer('speed 1');
  await button("It's fixed").click();
  await page.getByText('Open for photos').waitFor();
  await button('Back to the booth').click();
  await button('Start').click();
  await button('Postcard').click();
  await page.locator('.capture .go:enabled').click();
  await page.locator('.review .proof .print[src]').waitFor();
  await button(/^Print/).click();
  await page.getByRole('heading', { name: 'Your print is ready' }).waitFor();
  await settle();
  await still('ready');
  await frame(2600);
} finally {
  await booth.stop();
}

// The prints, small enough for a page, and the walk through the screens as one moving picture.
execFileSync(PYTHON, ['-c', `
import sys, json
from PIL import Image
reel, folder, frames = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
for name in ("strip", "postcard", "grid"):
    print_ = Image.open(f"{reel}/{name}.jpg")
    print_.thumbnail((900, 900), Image.Resampling.LANCZOS)
    print_.save(f"{folder}/print-{name}.jpg", quality=86)
pictures = [Image.open(file).convert("RGB").resize((960, 600), Image.Resampling.LANCZOS) for file, _ in frames]
pictures = [picture.quantize(160, dither=Image.Dither.NONE) for picture in pictures]
pictures[0].save(f"{folder}/walkthrough.gif", save_all=True, append_images=pictures[1:],
                 duration=[length for _, length in frames], loop=0, optimize=True)
`, reel, folder, JSON.stringify(frames)]);
rmSync(reel, { recursive: true });
console.log(`Saved to ${folder}`);
process.exit(0);
