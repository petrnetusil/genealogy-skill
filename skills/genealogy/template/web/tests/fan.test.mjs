import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { launchChromium } from './browser.mjs';
import { loadPlaywright, startStaticServer } from './helpers.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DIST_DIR = path.resolve(__dirname, '..', 'dist');
const SITE_PATH = path.resolve(__dirname, '..', 'src', 'data', 'site.json');

async function getViewBox(page) {
  return page.evaluate(() => {
    const raw = document.querySelector('.fan-stage svg')?.getAttribute('viewBox') || '';
    const [x, y, w, h] = raw.trim().split(/\s+/).map(Number);
    return { x, y, w, h };
  });
}

test('Ancestor fan chart – interactive Chromium tests', async (t) => {
  assert.ok(fs.existsSync(path.join(DIST_DIR, 'fan', 'index.html')), 'Missing web/dist/fan/index.html – run npm run build first');
  const site = JSON.parse(fs.readFileSync(SITE_PATH, 'utf8'));
  const people = Object.values(site.people ?? {});
  if (people.length < 2) {
    t.skip('Empty dataset – fan chart interaction tests need ancestors in site.json');
    return;
  }

  const { chromium } = await loadPlaywright();
  const browser = await launchChromium(chromium); // launch BEFORE starting local HTTP server
  const { close, baseUrl } = await startStaticServer(DIST_DIR);

  t.after(async () => {
    await browser.close();
    await close();
  });

  async function openFan() {
    const context = await browser.newContext({ viewport: { width: 1280, height: 860 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));
    page.on('console', (msg) => {
      if (msg.type() === 'error') errors.push(`console.error: ${msg.text()}`);
    });
    await page.goto(`${baseUrl}/fan/`, { waitUntil: 'load' });
    await page.waitForSelector('.fan-stage svg .fan-links a');
    return { context, page, errors };
  }

  await t.test('TC1 – Loads /fan/ with 0 JS errors, valid viewBox, and LOD', async () => {
    const { context, page, errors } = await openFan();
    try {
      const info = await page.evaluate(() => {
        const svg = document.querySelector('.fan-stage svg');
        const links = svg.querySelectorAll('.fan-links a').length;
        const raw = svg.getAttribute('viewBox') || '';
        const nums = raw.trim().split(/\s+/).map(Number);
        return { links, nums, lod: document.querySelector('.fan-stage')?.dataset.lod };
      });
      assert.deepEqual(errors, [], `Console/page errors found: ${errors.join('; ')}`);
      assert.equal(info.nums.length, 4);
      assert.ok(info.nums.every((n) => Number.isFinite(n)));
      assert.ok(info.nums[2] > 500, 'viewBox width should be positive and large');
      assert.ok(info.links >= people.length, `Expected at least ${people.length} fan links, got ${info.links}`);
      assert.ok(['far', 'mid', 'near'].includes(info.lod), `Unexpected data-lod: ${info.lod}`);
    } finally {
      await context.close();
    }
  });

  await t.test('TC2 – No hover <title> tooltips inside SVG; links carry aria-label and data-label', async () => {
    const { context, page } = await openFan();
    try {
      const stats = await page.evaluate(() => {
        const svg = document.querySelector('.fan-stage svg');
        const titles = svg.querySelectorAll('title').length;
        const link = svg.querySelector('.fan-links a');
        return {
          titles,
          hasAria: Boolean(link?.getAttribute('aria-label')),
          hasDataLabel: Boolean(link?.dataset.label),
        };
      });
      assert.equal(stats.titles, 0, 'SVG must not contain <title> tooltip elements');
      assert.ok(stats.hasAria && stats.hasDataLabel);
    } finally {
      await context.close();
    }
  });

  await t.test('TC3 – Mouse wheel zoom in and out', async () => {
    const { context, page, errors } = await openFan();
    try {
      const vb0 = await getViewBox(page);
      const box = await page.locator('.fan-stage').boundingBox();
      await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5);
      for (let i = 0; i < 4; i += 1) {
        await page.mouse.wheel(0, -100);
        await page.waitForTimeout(30);
      }
      await page.waitForTimeout(300); // wait for 200 ms idle commit()
      const vbIn = await getViewBox(page);
      assert.ok(vbIn.w < vb0.w * 0.85, `Wheel up should zoom in (w ${vbIn.w} < ${vb0.w * 0.85})`);

      for (let i = 0; i < 4; i += 1) {
        await page.mouse.wheel(0, 100);
        await page.waitForTimeout(30);
      }
      await page.waitForTimeout(300);
      const vbOut = await getViewBox(page);
      assert.ok(vbOut.w > vbIn.w * 1.15, `Wheel down should zoom out (w ${vbOut.w} > ${vbIn.w * 1.15})`);
      assert.deepEqual(errors, []);
    } finally {
      await context.close();
    }
  });

  await t.test('TC4 – Zoom in (+), Zoom out (−), and Whole fan buttons', async () => {
    const { context, page } = await openFan();
    try {
      const vb0 = await getViewBox(page);
      await page.getByRole('button', { name: 'Zoom in (+)' }).click();
      const vb1 = await getViewBox(page);
      assert.ok(vb1.w < vb0.w * 0.8, 'Zoom in button must shrink viewBox.w');

      await page.getByRole('button', { name: 'Zoom out (−)' }).click();
      const vb2 = await getViewBox(page);
      assert.ok(vb2.w > vb1.w * 1.2, 'Zoom out button must widen viewBox.w');

      await page.getByRole('button', { name: 'Whole fan' }).click();
      const vbReset = await getViewBox(page);
      assert.ok(Math.abs(vbReset.w - vb0.w) < 1, 'Whole fan button must restore initial viewBox.w');
    } finally {
      await context.close();
    }
  });

  await t.test('TC5 – Mouse drag pans without sticking and without accidental link click', async () => {
    const { context, page, errors } = await openFan();
    try {
      await page.getByRole('button', { name: 'Zoom in (+)' }).click();
      await page.getByRole('button', { name: 'Zoom in (+)' }).click();
      const vbBefore = await getViewBox(page);
      const box = await page.locator('.fan-stage').boundingBox();
      const sx = box.x + box.width * 0.45;
      const sy = box.y + box.height * 0.5;

      await page.mouse.move(sx, sy);
      await page.mouse.down();
      await page.mouse.move(sx + 140, sy + 90, { steps: 12 });
      await page.mouse.up();
      await page.waitForTimeout(150);

      const vbAfter = await getViewBox(page);
      assert.ok(Math.abs(vbAfter.x - vbBefore.x) > 30, `Drag should pan viewBox.x (${vbBefore.x} -> ${vbAfter.x})`);
      assert.ok(Math.abs(vbAfter.y - vbBefore.y) > 20, `Drag should pan viewBox.y (${vbBefore.y} -> ${vbAfter.y})`);
      assert.ok(page.url().endsWith('/fan/'), `Dragging over links must not navigate (URL: ${page.url()})`);

      const classes = await page.evaluate(() => {
        const st = document.querySelector('.fan-stage');
        return { dragging: st.classList.contains('dragging'), gesture: st.classList.contains('gesture') };
      });
      assert.equal(classes.dragging, false, 'dragging class must clear after mouseup');
      assert.equal(classes.gesture, false, 'gesture class must clear after commit()');

      // Moving without button pressed must not continue panning
      await page.mouse.move(sx - 60, sy - 40, { steps: 5 });
      await page.waitForTimeout(120);
      const vbStill = await getViewBox(page);
      assert.ok(Math.abs(vbStill.x - vbAfter.x) < 1 && Math.abs(vbStill.y - vbAfter.y) < 1, 'Pan remained stuck after mouseup');
      assert.deepEqual(errors, []);
    } finally {
      await context.close();
    }
  });

  await t.test('TC6 – Clicking an ancestor wedge opens /person/.../', async () => {
    const { context, page } = await openFan();
    try {
      const targetPt = await page.evaluate(() => {
        const a = document.querySelector('.fan-links a[data-k="2"]') ?? document.querySelector('.fan-links a');
        const r = a.getBoundingClientRect();
        return { x: r.left + r.width / 2, y: r.top + r.height / 2, href: a.getAttribute('href') };
      });
      assert.ok(targetPt.href && targetPt.href.startsWith('/person/'));
      await page.mouse.click(targetPt.x, targetPt.y);
      await page.waitForURL((url) => url.pathname.startsWith('/person/'), { timeout: 5000 });
      assert.ok(new URL(page.url()).pathname.startsWith('/person/'));
    } finally {
      await context.close();
    }
  });

  await t.test('TC7 – Search finds an outer-generation ancestor and zooms to it', async () => {
    const { context, page } = await openFan();
    try {
      const target = [...people].filter((p) => p.k > 1).sort((a, b) => b.gen - a.gen || a.k - b.k)[0];
      await page.locator('.fan-search input').fill(target.name);
      await page.getByRole('button', { name: 'Search the family' }).click();
      await page.waitForTimeout(100);
      const res = await page.evaluate(() => {
        const hits = [...document.querySelectorAll('.fan-links a.hit')].map((a) => a.dataset.label);
        const lod = document.querySelector('.fan-stage')?.dataset.lod;
        return { hits, lod };
      });
      assert.ok(res.hits.length >= 1, `${target.name} (gen ${target.gen}) must be found in fan chart`);
      assert.ok(res.lod === 'near' || res.lod === 'mid', `Search should zoom in LOD (got ${res.lod})`);
    } finally {
      await context.close();
    }
  });

  await t.test('TC8 – Consistent paternal-line ordering (fathers stay on the same side)', async () => {
    const { context, page } = await openFan();
    try {
      const chain = await page.evaluate(() => {
        const svg = document.querySelector('.fan-stage svg');
        const center = svg.querySelector('.fan-links a[data-k="1"] circle');
        if (!center) return [];
        const cx = Number(center.getAttribute('cx'));
        const cy = Number(center.getAttribute('cy'));
        const out = [];
        for (let k = 2; k <= 256; k *= 2) {
          const el = svg.querySelector(`.fan-links a[data-k="${k}"]`);
          if (!el) break;
          const bb = el.getBBox();
          let deg = (Math.atan2(bb.x + bb.width / 2 - cx, cy - (bb.y + bb.height / 2)) * 180) / Math.PI;
          if (deg < 0) deg += 360;
          out.push({ k, a: deg });
        }
        return out;
      });
      for (let i = 1; i < chain.length; i += 1) {
        assert.ok(
          chain[i].a <= chain[i - 1].a + 0.01,
          `Paternal wedge k=${chain[i].k} (${chain[i].a}°) flipped above k=${chain[i - 1].k} (${chain[i - 1].a}°)`,
        );
      }
    } finally {
      await context.close();
    }
  });

  await t.test('TC9 – Implex help box stays within viewport and closes on outside click', async () => {
    const { context, page } = await openFan();
    try {
      await page.click('.fan-help summary');
      const box = await page.evaluate(() => {
        const d = document.querySelector('.fan-help');
        const p = d?.querySelector('p');
        const r = p?.getBoundingClientRect();
        return { open: d?.hasAttribute('open'), r: r ? { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height } : null };
      });
      assert.equal(box.open, true, 'Help box should open on summary click');
      assert.ok(box.r && box.r.left >= 0 && box.r.right <= 1280, `Help popup overflows viewport horizontally: ${JSON.stringify(box.r)}`);
      assert.ok(box.r.top >= 0 && box.r.bottom <= 860 && box.r.width >= 150 && box.r.height >= 20, `Unexpected help box dims: ${JSON.stringify(box.r)}`);
      await page.click('h1.title');
      assert.equal(await page.evaluate(() => document.querySelector('.fan-help')?.hasAttribute('open')), false, 'Outside click should close help box');

      // If dataset has pedigree collapse (implex), verify hatched repeat links open "In the tree twice"
      const repeatHref = await page.evaluate(() => document.querySelector('.fan-stage svg .fan-links a.fan-repeat-link')?.getAttribute('href') || '');
      if (repeatHref) {
        assert.ok(repeatHref.startsWith('/person/'));
        await page.goto(`${baseUrl}${repeatHref}`, { waitUntil: 'load' });
        const text = await page.locator('main').innerText();
        assert.ok(text.includes('In the tree twice'), 'Repeated ancestor chapter should note pedigree collapse');
      }
    } finally {
      await context.close();
    }
  });

  await t.test('TC10 – Readable contrast on outer wedges', async () => {
    const { context, page } = await openFan();
    try {
      const stats = await page.evaluate(() => {
        const svg = document.querySelector('.fan-stage svg');
        const shapes = [...svg.querySelectorAll(':scope > path:not(.fan-repeat), :scope > circle')];
        const bg = [247, 244, 239]; // #F7F4EF
        let minDiff = Infinity;
        let washedOut = 0;
        for (const el of shapes) {
          const fill = (el.getAttribute('fill') || '').trim();
          if (!/^#[0-9a-f]{6}$/i.test(fill)) continue;
          const r = parseInt(fill.slice(1, 3), 16);
          const g = parseInt(fill.slice(3, 5), 16);
          const b = parseInt(fill.slice(5, 7), 16);
          const diff = Math.abs(r - bg[0]) + Math.abs(g - bg[1]) + Math.abs(b - bg[2]);
          if (diff < minDiff) minDiff = diff;
          if (diff < 60) washedOut += 1;
        }
        return { minDiff, washedOut };
      });
      assert.equal(stats.washedOut, 0, `All wedges should maintain readable contrast against background (minDiff=${stats.minDiff})`);
    } finally {
      await context.close();
    }
  });

  await t.test('TC Mobile (390×780) – single-finger touch drag across SVG wedge pans full distance', async () => {
    const context = await browser.newContext({ viewport: { width: 390, height: 780 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 });
    const page = await context.newPage();
    try {
      await page.goto(`${baseUrl}/fan/`, { waitUntil: 'load' });
      await page.waitForSelector('.fan-stage svg .fan-links a');
      const pt = await page.evaluate(() => {
        const a = document.querySelector('.fan-links a[data-k="2"] path') ?? document.querySelector('.fan-links a path');
        const r = a.getBoundingClientRect();
        return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
      });
      const before = await getViewBox(page);
      const cdp = await context.newCDPSession(page);
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: pt.x, y: pt.y }] });
      for (let i = 1; i <= 20; i++) {
        await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: pt.x + i * 5, y: pt.y + i * 3 }] });
        await page.waitForTimeout(16);
      }
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
      await page.waitForTimeout(400);
      const after = await getViewBox(page);
      const shift = Math.hypot(after.x - before.x, after.y - before.y);
      assert.ok(shift > 200, `Fan panned only ${Math.round(shift)} units – one-finger drag stopped early`);
      assert.ok(after.x < before.x && after.y < before.y, 'Dragging down-right should shift viewBox up-left');
    } finally {
      await context.close();
    }
  });
});
