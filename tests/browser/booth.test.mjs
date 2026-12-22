// The booth as passengers and drivers use it, in a real browser.
//
//   node --test tests/browser/*.test.mjs

import assert from 'node:assert/strict';
import { readdirSync } from 'node:fs';
import { join } from 'node:path';
import { describe, it } from 'node:test';
import { startBooth } from './helpers.mjs';

const files = (folder) => { try { return readdirSync(folder); } catch { return []; } };

function booth(name, options, steps) {
  it(name, { timeout: 60_000 }, async () => {
    const under = await startBooth(options);
    try {
      await steps(under, under.page);
      assert.deepEqual(under.errors, []);
    } finally {
      await under.stop();
    }
  });
}

describe('passengers', { concurrency: 3 }, () => {
  booth('take photos, retake one, choose a look and take two prints home', {}, async (under, page) => {
    await under.takePhotos('Photo strips');
    const thumbnails = () => page.locator('.shot img').evaluateAll((images) => images.map((image) => image.src));
    const before = await thumbnails();
    assert.equal(before.length, 3);

    await page.getByRole('button', { name: 'Retake photo 2' }).click();
    await page.getByRole('button', { name: 'Retake this photo' }).click();
    await page.locator('.review').waitFor();
    const after = await thumbnails();
    assert.deepEqual(after.map((address, i) => address === before[i]), [true, false, true]);

    await page.getByRole('button', { name: 'Black & white' }).click();
    await page.getByRole('button', { name: 'More copies' }).click();
    await under.print();
    await page.getByText('Print 1 of 2').waitFor();
    await page.getByText('Print 2 of 2').waitFor({ timeout: 15_000 });
    await page.getByText('Your print is ready').waitFor({ timeout: 15_000 });
    assert.equal(files(join(under.folder, 'data/prints')).length, 2);
    assert.deepEqual(files(join(under.folder, 'photos/session')), [], 'the photos themselves are gone');
    await page.getByRole('button', { name: 'Done' }).click();
    await page.getByRole('button', { name: 'Start', exact: true }).waitFor();
  });

  booth('only have the camera on while they are using the booth', {}, async (under, page) => {
    await page.evaluate(() => {
      const real = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
      window.streams = [];
      navigator.mediaDevices.getUserMedia = async (wanted) => {
        const stream = await real(wanted);
        window.streams.push(stream);
        return stream;
      };
    });
    const live = () => page.evaluate(() => window.streams.flatMap((stream) => stream.getTracks()).filter((track) => track.readyState === 'live').length);
    assert.equal(await live(), 0);
    await under.takePhotos('Postcard');
    assert.equal(await live(), 1);
    await under.print();
    assert.equal(await live(), 0);
  });

  booth('are asked whether they are still there, and then erased', { idleSeconds: 5 }, async (under, page) => {
    await under.takePhotos('Four-up');  // which takes longer than the booth's patience
    assert.equal(files(join(under.folder, 'photos/session')).length, 1);
    await page.getByText('Still there?').waitFor();
    await page.getByRole('button', { name: 'Start', exact: true }).waitFor({ timeout: 15_000 });
    assert.deepEqual(files(join(under.folder, 'photos/session')), []);
  });

  booth('keep their print when the paper jams, and can go on taking photos', {}, async (under, page) => {
    await under.takePhotos('Postcard');
    await under.print();
    await page.locator('.steps .now', { hasText: 'Yellow' }).waitFor();
    await under.printer('paper_jam');
    await page.getByText('Your photo is safe').waitFor();

    await page.getByRole('button', { name: 'Take more photos' }).click();
    await page.getByRole('heading', { name: 'The paper is stuck' }).waitFor();
    await page.getByRole('button', { name: 'Driver' }).click();
    await under.enterPin('2468');
    await page.getByRole('button', { name: "It's fixed" }).click();
    await page.getByText('Open for photos').waitFor();
    await page.getByRole('button', { name: 'Back to the booth' }).click();
    await page.getByText('Your print is ready. Take it from the printer.').waitFor({ timeout: 15_000 });
    assert.equal(files(join(under.folder, 'data/prints')).length, 1);
  });

  booth('are told when the camera is unplugged', { camera: false }, async (under, page) => {
    await page.getByRole('heading', { name: 'The camera is unplugged' }).waitFor();
    assert.equal(await page.locator('#sign-text').textContent(), 'Off duty');
  });
});

describe('the driver', { concurrency: 3 }, () => {
  booth('refills the paper and the booth opens again', {}, async (under, page) => {
    await under.printer('no_paper');
    await page.getByRole('heading', { name: 'The booth is out of paper' }).waitFor();
    await under.openDriverPanel();
    await page.getByText('0 of 18').waitFor();
    await page.getByRole('button', { name: 'I refilled the paper' }).click();
    await page.getByText('18 of 18').waitFor();
    await page.getByRole('button', { name: 'Back to the booth' }).click();
    await page.getByRole('button', { name: 'Start', exact: true }).waitFor();
  });

  booth('closes the booth, prints a test sheet and cancels it', {}, async (under, page) => {
    await page.locator('.start').waitFor();
    await under.openDriverPanel();
    await page.getByRole('button', { name: 'Close the booth' }).click();
    await page.getByText('Closed for now').waitFor();
    await page.getByRole('button', { name: 'Print a test sheet' }).click();
    await page.getByRole('button', { name: 'Cancel' }).click();
    await page.getByText('Cancelled').waitFor();
    await page.getByRole('button', { name: 'Back to the booth' }).click();
    await page.getByRole('heading', { name: 'The booth is taking a break' }).waitFor();
  });

  booth('is the only one who gets past the PIN', {}, async (under, page) => {
    await page.locator('.start').waitFor();
    await under.openDriverPanel('1111');
    await page.getByText('That is not the PIN.').waitFor();
    for (let tries = 0; tries < 4; tries++) {
      await under.enterPin('1111');
      await page.waitForTimeout(150);
    }
    await under.enterPin('2468');
    await page.getByText('Too many tries.').waitFor();
    under.errors.length = 0;  // the browser logs each refusal
  });
});
