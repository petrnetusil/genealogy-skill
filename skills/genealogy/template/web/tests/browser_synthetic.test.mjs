// Synthetic test for the launchChromium timeout/crash guard in browser.mjs (runs without a real browser).
import test from 'node:test';
import assert from 'node:assert/strict';
import { launchChromium, ERROR_MSG } from './browser.mjs';

test('browser crash on launch -> immediate clear error without hanging', async () => {
  const crashing = { launch: async () => { throw new Error('Target page, context or browser has been closed\nlog: …'); } };
  const t0 = Date.now();
  await assert.rejects(
    launchChromium(crashing, { limitMs: 5000 }),
    (e) => e.message.startsWith(ERROR_MSG) && /has been closed/.test(e.message),
  );
  assert.ok(Date.now() - t0 < 1000, 'error should arrive immediately');
});

test('browser hangs on launch -> aborts after timeout', async () => {
  const hanging = { launch: () => new Promise(() => {}) };
  const t0 = Date.now();
  await assert.rejects(
    launchChromium(hanging, { limitMs: 200 }),
    (e) => e.message.startsWith(ERROR_MSG) && /0\.2 s/.test(e.message),
  );
  assert.ok(Date.now() - t0 < 2000, 'timeout must abort the launch');
});

test('browser launches cleanly -> returns browser instance immediately', async () => {
  const fakeBrowser = { name: 'mock' };
  let opts;
  const working = { launch: async (o) => { opts = o; return fakeBrowser; } };
  assert.equal(await launchChromium(working, { limitMs: 5000 }), fakeBrowser);
  assert.equal(opts.headless, true);
});
