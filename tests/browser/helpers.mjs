// Starts a booth and a browser whose camera sees two illustrated passengers.

import { execFileSync, spawn } from 'node:child_process';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { createRequire } from 'node:module';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';

const { chromium } = createRequire(import.meta.url)('playwright');
const ROOT = fileURLToPath(new URL('../../', import.meta.url));
export const PYTHON = existsSync(join(ROOT, '.venv/bin/python')) ? join(ROOT, '.venv/bin/python') : 'python3';

export const PIN = '2468';

const scratch = mkdtempSync(join(tmpdir(), 'booth-browser-'));
const feed = join(scratch, 'passengers.mjpeg');
execFileSync(process.execPath, [join(ROOT, 'tools/passengers.mjs'), 'camera', feed]);
process.on('exit', () => rmSync(scratch, { recursive: true, force: true }));

const freePort = () => new Promise((resolve) => {
  const probe = createServer().listen(0, '127.0.0.1', () => {
    const { port } = probe.address();
    probe.close(() => resolve(port));
  });
});

export async function startBooth({ camera = true, idleSeconds = 60, sheetSeconds = 5, viewport = { width: 1280, height: 800 }, scale = 1 } = {}) {
  const folder = mkdtempSync(join(scratch, 'booth-'));
  const port = await freePort();
  const server = spawn(PYTHON, [join(ROOT, 'tests/browser/serve_booth.py'), folder, port, idleSeconds, sheetSeconds],
    { cwd: ROOT, env: { ...process.env, PYTHONPATH: ROOT }, stdio: ['pipe', 'pipe', 'inherit'] });
  const answers = createInterface({ input: server.stdout })[Symbol.asyncIterator]();
  await answers.next();

  const browser = await chromium.launch({
    args: camera ? ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', `--use-file-for-fake-video-capture=${feed}`] : [],
  });
  const page = await browser.newPage({ viewport, deviceScaleFactor: scale });
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => { if (message.type() === 'error') errors.push(message.text()); });
  await page.goto(`http://localhost:${port}/`);

  return {
    page,
    folder,
    errors,
    // Breaks or mends the printer; see serve_booth.py.
    async printer(command) {
      server.stdin.write(`${command}\n`);
      await answers.next();
    },
    async takePhotos(layout) {
      await page.getByRole('button', { name: 'Start', exact: true }).click();
      await page.getByRole('button', { name: layout }).click();
      await page.locator('.capture .go:enabled').click();
      await page.locator('.review .proof .print[src]').waitFor({ timeout: 25_000 });
    },
    async print() {
      await page.getByRole('button', { name: /^Print/ }).click();
      await page.locator('.printing').waitFor();
    },
    async openDriverPanel(pin = PIN) {
      const sign = await page.locator('#sign').boundingBox();
      await page.mouse.move(sign.x + sign.width / 2, sign.y + sign.height / 2);
      await page.mouse.down();
      await page.locator('.pinpad').waitFor();
      await page.mouse.up();
      await this.enterPin(pin);
    },
    async enterPin(pin) {
      for (const digit of pin) await page.getByRole('button', { name: digit, exact: true }).click();
      await page.getByRole('button', { name: 'Enter' }).click();
    },
    async stop() {
      await browser.close();
      server.stdin.end();
      server.kill();
    },
  };
}
