// Data, HTML, and security checks run against the project's exported site.json and built dist/.
// No browser required: runs fast via `npm run test:data` (after `npm run data` and optionally `npm run build`).
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import * as C from './checks.mjs';

const WEB = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SITE_PATH = path.join(WEB, 'src/data/site.json');
const DIST = path.join(WEB, 'dist');
const hasDist = fs.existsSync(DIST);
const site = fs.existsSync(SITE_PATH) ? JSON.parse(fs.readFileSync(SITE_PATH, 'utf8')) : { people: {}, lines: {}, config: {} };
const people = Object.values(site.people ?? {});

function collectPages() {
  const pages = new Map();
  const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).forEach((e) => {
    const p = path.join(d, e.name);
    if (e.isDirectory()) return walk(p);
    if (e.name === 'index.html') {
      pages.set(`/${path.relative(DIST, d).split(path.sep).join('/')}/`.replace(/^\/\/$/, '/'), fs.readFileSync(p, 'utf8'));
    }
  });
  walk(DIST);
  return pages;
}

test('signatures: every signature appears on its person profile (site.json)', () => {
  assert.deepEqual(C.signaturesMissingFromProfile(site.signatures ?? [], site.people ?? {}), []);
});

test('signatures: /signatures/ (dist) renders every exported signature', {
  skip: (!hasDist || !(site.signatures ?? []).length) && 'no dist or no signatures',
}, () => {
  const html = fs.readFileSync(path.join(DIST, 'signatures/index.html'), 'utf8');
  assert.equal((html.match(/<figure class="signature"/g) ?? []).length, site.signatures.length);
});

test('occupations are genuine occupations (no stray phrases)', () => {
  assert.deepEqual(C.badOccupations(people), []);
});

test('every recorded cause of death matches a group in src/lib/causes.js', () => {
  assert.deepEqual(C.unclassifiedCauses(people), []);
});

test('no duplicate facts or shorter duplicates of vital events', () => {
  assert.deepEqual(C.duplicateFacts(people), []);
});

test('subtitles in built HTML (dist) contain no stray non-occupation phrases', {
  skip: !hasDist && 'no dist – run npm run build first',
}, () => {
  const bad = [];
  const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).forEach((e) => {
    const p = path.join(d, e.name);
    if (e.isDirectory()) return walk(p);
    if (e.name.endsWith('.html')) {
      C.badSubtitles(fs.readFileSync(p, 'utf8')).forEach((t) => bad.push(`${path.relative(WEB, p)}: ${t}`));
    }
  });
  walk(DIST);
  assert.deepEqual(bad.slice(0, 20), []);
});

test('cross-page anchor links (dist) point to existing ids', {
  skip: !hasDist && 'no dist – run npm run build first',
}, () => {
  assert.deepEqual(C.brokenAnchors(collectPages()).slice(0, 20), []);
});

test('internal links to person, source, line, family, house, and village pages (dist) exist', {
  skip: !hasDist && 'no dist – run npm run build first',
}, () => {
  assert.deepEqual(C.brokenLinks(collectPages()).slice(0, 20), []);
});

test('illegitimate births have an unknown-father placeholder', () => {
  assert.deepEqual(C.illegitimateWithoutFather(people), []);
});

test('every documented or probable ancestor cites at least one record (or explains why not)', () => {
  assert.deepEqual(C.ancestorsWithoutRecord(people), []);
});

test('plausible parent and marriage ages', () => {
  assert.deepEqual(C.implausibleAges(people), []);
});

test('Cloudflare Worker CSP img-src permits every map tile origin from cenia50.js', () => {
  const origins = C.mapOrigins(fs.readFileSync(path.join(WEB, 'src/lib/cenia50.js'), 'utf8'));
  assert.ok(origins.size >= 2, `Expected map origins in cenia50.js, found: ${[...origins].join(', ')}`);
  const files = ['cloudflare/worker.template.js', 'cloudflare/worker.js'].filter((rel) => fs.existsSync(path.join(WEB, rel)));
  for (const rel of files) {
    assert.deepEqual(C.missingFromCsp(origins, fs.readFileSync(path.join(WEB, rel), 'utf8')), [], rel);
  }
});

test('Referrer-Policy in Worker and cenia50.js sends origin for OpenStreetMap', () => {
  const mapSrc = fs.readFileSync(path.join(WEB, 'src/lib/cenia50.js'), 'utf8');
  const files = ['cloudflare/worker.template.js', 'cloudflare/worker.js'].filter((rel) => fs.existsSync(path.join(WEB, rel)));
  for (const rel of files) {
    assert.deepEqual(C.badRefererForOsm(fs.readFileSync(path.join(WEB, rel), 'utf8'), mapSrc), [], rel);
  }
});

test('group or couple SIDE entries do not leak into parent sibling lists', () => {
  assert.deepEqual(C.groupSiblings(people), []);
});

test('/timeline/ (dist) has view switcher, metro config matching lines, and excludes living people', {
  skip: (!hasDist || people.length === 0) && 'no dist or empty dataset',
}, () => {
  const html = fs.readFileSync(path.join(DIST, 'timeline/index.html'), 'utf8');
  assert.ok(html.includes('data-view="bars" aria-selected="true"'), 'default view should be Lifespan bars');
  assert.ok(html.includes('data-view="metro"'), 'missing Family tracks (metro) tab');
  const m = html.match(/id="stage"[^>]*data-cfg="([^"]+)"/);
  assert.ok(m, 'missing #stage with data-cfg');
  const cfg = JSON.parse(m[1].replace(/&quot;/g, '"').replace(/&amp;/g, '&'));
  assert.equal(cfg.rods.length, Object.keys(site.lines ?? {}).length, 'metro tracks should match site.lines');
  const livingSlugs = people.filter((p) => /^Living\b/i.test(p.note || '')).map((p) => p.slug);
  const cfgSlugs = new Set(Object.values(cfg.persons).map((x) => x[3]));
  assert.deepEqual(livingSlugs.filter((s) => cfgSlugs.has(s)), [], 'living people must be excluded from metro picker');
});

test('person page (dist) shows timeline ages/record links and feedback mailto when contact email is configured', {
  skip: (!hasDist || people.length === 0) && 'no dist or empty dataset',
}, () => {
  const sample = people.find((p) => p.k > 1 && (p.records ?? []).length > 0 && (p.facts ?? []).some((f) => f.startsWith('*')));
  if (!sample) return;
  const html = fs.readFileSync(path.join(DIST, 'person', sample.slug, 'index.html'), 'utf8');
  assert.ok(html.includes('class="tl-rec"'), `${sample.slug}: missing record link on Life story timeline`);
  const email = site.config?.contact?.email;
  if (email) {
    assert.ok(html.includes('Report a correction or add a memory'), `${sample.slug}: missing feedback button`);
    assert.ok(html.includes(`mailto:${email}?subject=`), `${sample.slug}: missing mailto link`);
  }
});
