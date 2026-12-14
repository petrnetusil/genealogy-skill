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

test('UI layout, navigation, Lightbox, maps, houses, villages, and timeline in Chromium', async (t) => {
  assert.ok(fs.existsSync(path.join(DIST_DIR, 'index.html')), 'Missing web/dist/index.html – run npm run build first');
  const site = JSON.parse(fs.readFileSync(SITE_PATH, 'utf8'));
  const people = Object.values(site.people ?? {});
  const houses = site.houses ?? [];
  const villages = site.villages ?? {};
  const villageSlugs = Object.keys(villages);
  const lineSlugs = Object.keys(site.lines ?? {});
  const isCzech = String(site.config?.country ?? '').toLowerCase().includes('czech')
    || (site.config?.map_layers ?? []).includes('cz');

  const { chromium } = await loadPlaywright();
  const browser = await launchChromium(chromium); // launch BEFORE starting local HTTP server
  const { close, baseUrl } = await startStaticServer(DIST_DIR);

  t.after(async () => {
    await browser.close();
    await close();
  });

  await t.test('Desktop 1280×800: single-row header, More dropdown, optional modules, and PeriodBoxes', async () => {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();
    try {
      await page.goto(`${baseUrl}/`, { waitUntil: 'load' });
      const hdrH = await page.locator('.site-header').evaluate((el) => el.getBoundingClientRect().height);
      assert.ok(hdrH <= 64, `Header should stay single-row (<= 64 px), got ${hdrH} px`);

      await page.locator('.nav-more-btn').click();
      await page.waitForSelector('.nav-more.open .nav-more-panel');
      const moreItems = await page.locator('.nav-more-panel a').allTextContents();
      assert.ok(moreItems.includes('Statistics'), 'More dropdown must include Statistics');
      if (site.config?.hasCustoms) assert.ok(moreItems.includes('Period customs'), 'More dropdown should include Period customs');
      if ((site.signatures ?? []).length > 0) assert.ok(moreItems.includes('Signatures'), 'More dropdown should include Signatures');
      await page.keyboard.press('Escape');
      assert.equal(await page.locator('.nav-more.open').count(), 0, 'Escape should close More dropdown');

      if (site.config?.hasCustoms) {
        await page.goto(`${baseUrl}/customs/`, { waitUntil: 'load' });
        assert.ok((await page.locator('.customs > h2').count()) >= 1, 'Expected chapters on /customs/');
        assert.equal(await page.locator('.customs-nav a[href="#footnote-label"]').count(), 0, 'Customs nav must not include #footnote-label');
      }

      if (people.length > 0) {
        await page.goto(`${baseUrl}/statistics/`, { waitUntil: 'load' });
        const monthCols = await page.locator('.month-hist .col').count();
        if (monthCols > 0) assert.equal(monthCols, 12, 'Wedding month histogram should have 12 columns');
      }

      if (villageSlugs.length > 0) {
        await page.goto(`${baseUrl}/villages/`, { waitUntil: 'load' });
        const count = await page.locator('.village-card:visible').count();
        assert.equal(count, villageSlugs.length, `Expected ${villageSlugs.length} village cards, got ${count}`);
      }
    } finally {
      await context.close();
    }
  });

  await t.test('Person profile: unified Story & Memories, collapsed Research notes & Sources without overlap', async () => {
    const withStory = people.filter((p) => p.summary || (p.memories ?? []).length > 0).slice(0, 3);
    if (!withStory.length) return;
    const page = await browser.newPage();
    try {
      for (const p of withStory) {
        await page.goto(`${baseUrl}/person/${p.slug}/`, { waitUntil: 'load' });
        const r = await page.evaluate((summary) => {
          const story = document.querySelector('#story + .story');
          const paras = story ? [...story.querySelectorAll(':scope > p')].map((e) => e.textContent) : [];
          return {
            paras: paras.length,
            summaryMatches: summary ? paras.filter((t) => t.includes(summary)).length : 0,
            notesOpen: [...document.querySelectorAll('details.research-notes')].map((d) => d.open),
            sourcesOpen: [...document.querySelectorAll('main details.sources')].map((d) => d.open),
            overlaps: [...document.querySelectorAll('main details.sources')].filter((d) => {
              const prev = d.previousElementSibling;
              return prev && d.getBoundingClientRect().top < prev.getBoundingClientRect().bottom - 1;
            }).length,
          };
        }, p.summary || '');
        if ((p.memories ?? []).length > 0) {
          assert.equal(r.paras, p.memories.length, `${p.slug}: Story should render memories without repeating summary`);
        } else if (p.summary) {
          assert.equal(r.summaryMatches, 1, `${p.slug}: summary should render as Story paragraph`);
        }
        if (p.note) assert.deepEqual(r.notesOpen, [false], `${p.slug}: Research notes should be collapsed by default`);
        if (r.sourcesOpen.length) assert.ok(r.sourcesOpen.every((o) => !o), `${p.slug}: Sources should be collapsed by default`);
        assert.equal(r.overlaps, 0, `${p.slug}: collapsible Sources overlaps text above it`);
      }
    } finally {
      await page.close();
    }
  });

  await t.test('Mobile 390×844: zero horizontal overflow across key routes, mobile menu, and compact fan bar', async () => {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
    const page = await context.newPage();
    try {
      const samplePerson = people.find((p) => p.k > 1 && (p.records ?? []).length > 0) ?? people[0];
      const routes = [
        '/', '/open-questions/', '/curiosities/', '/statistics/', '/documents/', '/map/', '/fan/', '/ancestors/', '/timeline/', '/timeline/?view=metro',
        ...(site.config?.hasStory ? ['/stories/'] : []),
        ...(site.config?.hasCustoms ? ['/customs/'] : []),
        ...(houses.length ? ['/houses/', `/house/${houses[0].slug}/`] : []),
        ...(villageSlugs.length ? ['/villages/', `/villages/${villageSlugs[0]}/`] : []),
        ...((site.signatures ?? []).length ? ['/signatures/'] : []),
        ...(samplePerson ? [`/person/${samplePerson.slug}/`] : []),
      ];
      for (const route of routes) {
        await page.goto(`${baseUrl}${route}`, { waitUntil: 'load' });
        const ov = await page.evaluate(() => ({
          scrollW: document.documentElement.scrollWidth,
          innerW: window.innerWidth,
        }));
        assert.ok(ov.scrollW <= ov.innerW, `Route ${route} overflows horizontally (${ov.scrollW} > ${ov.innerW})`);
      }

      // Compact mobile fan bar + collapsible search tools
      await page.goto(`${baseUrl}/fan/`, { waitUntil: 'load' });
      const dims = await page.evaluate(() => ({
        barH: document.querySelector('.fan-bar')?.getBoundingClientRect().height || 0,
        stageH: document.querySelector('.fan-stage')?.getBoundingClientRect().height || 0,
      }));
      assert.ok(dims.barH <= 75, `Mobile fan bar should stay compact (<= 75 px), got ${dims.barH} px`);
      assert.ok(dims.stageH >= 580, `Fan stage should fill viewport (>= 580 px), got ${dims.stageH} px`);
      await page.locator('.fan-tools-btn').click();
      await page.waitForSelector('.fan-bar.tools-open .fan-search input');
      assert.equal(await page.locator('.fan-search input').isVisible(), true);

      // Mobile nav dropdown sits below brand without clipping links
      await page.goto(`${baseUrl}/`, { waitUntil: 'load' });
      await page.locator('.menu-btn').click();
      await page.waitForSelector('body.nav-open #site-nav');
      const m = await page.evaluate(() => {
        const brand = document.querySelector('.site-header .brand').getBoundingClientRect();
        const nav = document.querySelector('#site-nav').getBoundingClientRect();
        const links = [...document.querySelectorAll('#site-nav a')].map((a) => {
          const r = a.getBoundingClientRect();
          return { text: a.textContent.trim(), left: r.left, right: r.right, width: r.width };
        });
        return { scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth, brandBottom: brand.bottom, navTop: nav.top, links };
      });
      assert.ok(m.scrollW <= m.innerW, `Open mobile menu caused horizontal overflow (${m.scrollW} > ${m.innerW})`);
      assert.ok(m.navTop >= m.brandBottom - 2, `Mobile nav should open below brand (${m.navTop} >= ${m.brandBottom})`);
      for (const l of m.links) {
        assert.ok(l.left >= 0 && l.right <= 390 && l.width > 0, `Nav link "${l.text}" clipped: ${JSON.stringify(l)}`);
      }
    } finally {
      await context.close();
    }
  });

  await t.test('Lightbox: opens on record scan / documents, zooms, closes on Escape and mobile Back', async () => {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();
    try {
      const recPerson = people.find((p) => (p.records ?? []).some((k) => site.records.find((r) => r.key === k && r.img)));
      if (recPerson) {
        await page.goto(`${baseUrl}/person/${recPerson.slug}/`, { waitUntil: 'load' });
        await page.locator('.rec a.scan').first().click();
        await page.waitForSelector('dialog#genealogy-lb[open]');
        const z0 = await page.locator('#genealogy-lb .lb-zoom').innerText();
        await page.locator('#genealogy-lb [data-lb-act="in"]').click();
        const z1 = await page.locator('#genealogy-lb .lb-zoom').innerText();
        assert.notEqual(z1, z0, 'Zoom in (+) must change zoom indicator');
        await page.keyboard.press('Escape');
        assert.equal(await page.locator('dialog#genealogy-lb').evaluate((d) => d.hasAttribute('open')), false);
      }
    } finally {
      await context.close();
    }

    if (houses.length && (houses[0].maps ?? []).length >= 2) {
      const mCtx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
      const mPage = await mCtx.newPage();
      try {
        await mPage.goto(`${baseUrl}/house/${houses[0].slug}/`, { waitUntil: 'load' });
        await mPage.locator('.house-maps figure a').first().click();
        await mPage.waitForSelector('dialog#genealogy-lb[open]');
        await mPage.goBack();
        await mPage.waitForTimeout(150);
        assert.equal(await mPage.locator('dialog#genealogy-lb').evaluate((d) => d.hasAttribute('open')), false, 'Browser Back must close Lightbox');
        assert.ok(mPage.url().includes(`/house/${houses[0].slug}/`), `Closing Lightbox via Back should stay on house page (got ${mPage.url()})`);
      } finally {
        await mCtx.close();
      }
    }
  });

  await t.test('Ancestors (/ancestors/): ViewCards above Chronicle/Table switcher and tab switching', async () => {
    const page = await browser.newPage();
    try {
      await page.goto(`${baseUrl}/ancestors/`, { waitUntil: 'load' });
      const orderOk = await page.evaluate(() => {
        const cards = document.querySelector('.view-cards');
        const sw = document.querySelector('.view-switch');
        return !!(cards && sw && (cards.compareDocumentPosition(sw) & Node.DOCUMENT_POSITION_FOLLOWING));
      });
      assert.ok(orderOk, 'ViewCards should appear above Chronicle/Table switcher');
      await page.click('.view-switch [data-view="list"]');
      assert.equal(await page.locator('[data-pane="list"]').isVisible(), true);
      assert.equal(await page.locator('[data-pane="chronicle"]').isHidden(), true);
    } finally {
      await page.close();
    }
  });

  await t.test('Houses, dual-map comparator, and /map/ house layer + optional Czech layers', async () => {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();
    try {
      if (houses.length > 0) {
        await page.goto(`${baseUrl}/houses/`, { waitUntil: 'load' });
        assert.equal(await page.locator('.house-card').count(), houses.length, 'House card count must match verified houses');

        const h = houses.find((x) => (x.maps ?? []).length >= 2) ?? houses[0];
        await page.goto(`${baseUrl}/house/${h.slug}/`, { waitUntil: 'load' });
        if ((h.maps ?? []).length >= 2) {
          assert.equal(await page.locator('[data-house-cmp]').count(), 1, 'House with >= 2 maps should render dual-map comparator');
          const selA = page.locator('[data-house-cmp] [data-cmp-a]');
          const imgA = page.locator('[data-house-cmp] [data-cmp-ia]');
          const src0 = await imgA.getAttribute('src');
          const secondVal = await selA.locator('option').nth(1).getAttribute('value');
          await selA.selectOption(secondVal);
          assert.notEqual(await imgA.getAttribute('src'), src0, 'Changing map selector should swap comparator image');
          if ((h.overlayMaps ?? []).length >= 2) {
            assert.equal(await page.locator('[data-house-cmp] [data-cmp-range-wrap]').isVisible(), true, 'Opacity slider should be visible when overlayMaps match');
          }
        }
      }

      if ((site.mapPlaces ?? site.places ?? []).length > 0) {
        await page.goto(`${baseUrl}/map/`, { waitUntil: 'load' });
        await page.waitForSelector('.leaflet-control-layers');
        const pos = await page.evaluate(() => {
          const bar = document.querySelector('.fmap-bar')?.getBoundingClientRect();
          const mp = document.querySelector('.fmap')?.getBoundingClientRect();
          return { barH: bar?.height ?? 999, barBottom: bar?.bottom ?? 999, mapTop: mp?.top ?? 0 };
        });
        assert.ok(pos.barBottom <= pos.mapTop + 2, 'Filter bar should sit above the map');
        assert.ok(pos.barH <= 58, `Filter bar on desktop should stay compact (<= 58 px), got ${pos.barH} px`);

        if (houses.length > 0) {
          const legendText = await page.locator('.fmap-legend').innerText();
          assert.ok(legendText.includes(`Houses (${houses.length})`), `Expected Houses (${houses.length}) toggle, got: ${legendText}`);
          assert.equal(await page.locator('.fmap-legend input[data-houses]').isChecked(), false, 'Houses layer should be off by default');
          assert.equal(await page.locator('.fmap-house-icon').count(), 0);

          await page.locator('.fmap-pill-houses').click();
          assert.equal(await page.locator('.fmap-house-icon').count(), houses.length);

          if (isCzech) {
            const PNG_1X1 = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=', 'base64');
            const sjtskReqs = [];
            await page.route('https://gis.cenia.cz/**', async (route) => {
              sjtskReqs.push(route.request().url());
              await route.fulfill({ status: 200, contentType: 'image/png', body: PNG_1X1 });
            });
            await page.goto(`${baseUrl}/map/#house=${houses[0].slug}`, { waitUntil: 'load' });
            await page.waitForSelector('.leaflet-control-layers');
            assert.equal(await page.locator('.fmap-legend input[data-houses]').isChecked(), true, '#house= hash must enable Houses layer');
            await page.locator('.leaflet-control-layers').hover();
            await page.locator('.leaflet-control-layers-base label', { hasText: '2nd Military Survey (1836–52)' }).click();
            await page.waitForTimeout(400);
            assert.ok(sjtskReqs.length > 0, 'Switching to CENIA layer should request tiles from gis.cenia.cz');
            assert.ok(sjtskReqs.every((u) => u.includes('SRS=EPSG:5514')), 'CENIA WMS requests must use SRS=EPSG:5514');
          }
        }
      }
    } finally {
      await context.close();
    }
  });

  await t.test('Timeline (/timeline/): lifespan bars default, switches to Family tracks (metro)', async () => {
    if (!people.length) return;
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();
    try {
      await page.goto(`${baseUrl}/timeline/`, { waitUntil: 'load' });
      assert.equal(await page.locator('#view-bars').isVisible(), true);
      assert.equal(await page.locator('#view-metro').isVisible(), false);
      assert.ok((await page.locator('#view-bars .tl-bars li[data-line]').count()) > 0);

      await page.locator('[role="tablist"] button[data-view="metro"]').click();
      await page.waitForSelector('#view-metro:not([hidden])');
      await page.waitForTimeout(100);
      assert.equal(await page.locator('#view-bars').isVisible(), false);
      assert.ok((await page.locator('#net path.tr').count()) >= Math.min(2, lineSlugs.length), 'Metro view must render family tracks');

      if (lineSlugs.length > 0) {
        await page.locator('#tlw .gl[data-line]').first().click();
        assert.equal(await page.locator('#tl-detail').isVisible(), true, 'Clicking a metro line should show detail panel');
      }
    } finally {
      await context.close();
    }
  });

  await t.test('Open questions (/open-questions/): family-friendly content without archive jargon', async () => {
    if (!site.family_questions?.sides) return;
    const page = await browser.newPage();
    try {
      await page.goto(`${baseUrl}/open-questions/`, { waitUntil: 'load' });
      const text = await page.locator('main').innerText();
      assert.ok((await page.locator('.q-card').count()) >= 1, 'Expected family question cards on /open-questions/');
      for (const jargon of ['MCP', 'Radware', 'Chrome DevTools', 'inv. no.']) {
        assert.equal(text.includes(jargon), false, `/open-questions/ must not contain technical jargon "${jargon}"`);
      }
    } finally {
      await page.close();
    }
  });
});
