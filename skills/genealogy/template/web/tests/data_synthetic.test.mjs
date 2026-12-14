// Synthetic unit tests for every check in checks.mjs: both a failing case (bug caught) and a passing case.
// Deterministic, requires no site.json and no build. The final meta-test guarantees every check has a test here.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as C from './checks.mjs';
import { milestonesFromFacts, formatMilestoneText } from '../src/lib/milestones.js';

const person = (k, o = {}) => ({ k, slug: `p${k}`, name: `Person ${k}`, st: 'doc', records: ['r1'], facts: [], ...o });

test('badOccupations: non-occupations and overly long strings are caught, real trades pass', () => {
  assert.equal(C.badOccupations([person(1, { occupation: 'siblings John and Anna' }), person(2, { occupation: 'x'.repeat(41) })]).length, 2);
  assert.deepEqual(C.badOccupations([person(1, { occupation: 'blacksmith' }), person(2, {})]), []);
});

test('duplicateFacts: exact duplicates and shorter vital duplicates are caught, distinct facts pass', () => {
  assert.equal(C.duplicateFacts([person(1, { facts: ['farmer', 'farmer'] })]).length, 1);
  assert.equal(C.duplicateFacts([person(1, { facts: ['* 1850 Holice', '* 1 Jan 1850 Holice no. 5'] })]).length, 1);
  assert.deepEqual(C.duplicateFacts([person(1, { facts: ['* 1 Jan 1850 Holice', '† 2 Feb 1900 Holice'] })]), []);
});

test('badSubtitles: stray phrase in subtitle is caught, occupation passes', () => {
  assert.deepEqual(C.badSubtitles('<p>lived to 70 · siblings John and Anna</p>'), ['siblings John and Anna']);
  assert.deepEqual(C.badSubtitles('<p>lived to 70 · blacksmith</p>'), []);
});

test('illegitimateWithoutFather: missing father on illegitimate birth is caught, fatherUnknown passes', () => {
  const child = (o) => person(1, { facts: ['* 1 Jan 1850 Holice, illegitimate'], ...o });
  assert.equal(C.illegitimateWithoutFather([child({})]).length, 1);
  assert.deepEqual(C.illegitimateWithoutFather([child({ father: 'p2' }), person(2, { name: 'father unknown' })]), []);
  assert.deepEqual(C.illegitimateWithoutFather([child({ fatherUnknown: true })]), []);
});

test('ancestorsWithoutRecord: doc/prob without record is caught, with record or withoutRecord passes', () => {
  assert.equal(C.ancestorsWithoutRecord([person(1, { records: [] }), person(2, { st: 'prob', records: [] })]).length, 2);
  assert.deepEqual(
    C.ancestorsWithoutRecord([person(1, {}), person(2, { records: [], withoutRecord: 'register destroyed' }), person(3, { st: 'fam', records: [] })]),
    [],
  );
});

test('implausibleAges: child marriage and implausible parent ages are caught, normal family passes', () => {
  assert.equal(C.implausibleAges([person(14, { facts: ['* 10 Feb 1722 Holice', '× Anna (by 1735)'] })]).length, 1);
  assert.equal(C.implausibleAges([person(1, { father: 'p2', facts: ['* 1850'] }), person(2, { facts: ['* 1838'] })]).length, 1);
  assert.equal(C.implausibleAges([person(1, { mother: 'p3', facts: ['* 1850'] }), person(3, { facts: ['* 1790'] })]).length, 1);
  assert.deepEqual(
    C.implausibleAges([
      person(1, { father: 'p2', mother: 'p3', facts: ['* 1850'] }),
      person(2, { facts: ['* 1820', '× 1848 Holice, Anna'] }),
      person(3, { facts: ['* 1825'] }),
    ]),
    [],
  );
});

test('mapOrigins and missingFromCsp: missing map tile origin in CSP is caught, complete CSP passes', () => {
  const origins = C.mapOrigins("L.tileLayer('https://a.example.org/{z}') url: 'https://b.example.net/wms'");
  assert.deepEqual([...origins], ['https://a.example.org', 'https://b.example.net']);
  assert.deepEqual(C.missingFromCsp(origins, '"img-src \'self\' https://a.example.org"'), ['https://b.example.net']);
  assert.deepEqual(C.missingFromCsp(origins, '"img-src \'self\' https://a.example.org https://b.example.net"'), []);
});

test('badRefererForOsm: same-origin, no-referrer, or missing policy are caught, strict-origin-when-cross-origin passes', () => {
  const osm = "L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { referrerPolicy: 'strict-origin-when-cross-origin' })";
  assert.equal(C.badRefererForOsm("'Referrer-Policy': 'same-origin'", osm).length, 1);
  assert.equal(C.badRefererForOsm("'Referrer-Policy': 'no-referrer'", osm).length, 1);
  assert.equal(C.badRefererForOsm("'X-Frame-Options': 'DENY'", osm).length, 1);
  assert.equal(C.badRefererForOsm("'Referrer-Policy': 'strict-origin-when-cross-origin'", "L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png')").length, 1);
  assert.deepEqual(C.badRefererForOsm("'Referrer-Policy': 'strict-origin-when-cross-origin'", osm), []);
});

test('unclassifiedCauses: unknown cause is caught, recognised English causes pass', () => {
  assert.equal(C.unclassifiedCauses([person(1, { deathCause: 'xyzzy qwerty' }), person(2, { deathCause: 'pneumonia' })]).length, 1);
  assert.deepEqual(
    C.unclassifiedCauses([
      person(1, { deathCause: 'Asiatic cholera' }),
      person(2, { deathCause: 'old age' }),
      person(3, { deathCause: 'consumption' }),
      person(4, {}),
    ]),
    [],
  );
});

test('brokenLinks: link to missing page is caught, existing page (even with anchor) passes', () => {
  const pages = new Map([
    ['/person/john-smith-1762/', 'x'],
    ['/open-questions/', '<a href="/person/john-smith/">a</a> <a href="/person/john-smith-1762/#story">b</a> <a href="/ancestors/">c</a>'],
  ]);
  assert.deepEqual(C.brokenLinks(pages), ['/open-questions/ → /person/john-smith/']);
  pages.set('/open-questions/', '<a href="/person/john-smith-1762/">a</a>');
  assert.deepEqual(C.brokenLinks(pages), []);
});

test('brokenAnchors: non-existent anchor is caught, valid anchor and state hash pass', () => {
  const customs = '<h2 id="winter-weddings">Winter weddings</h2>';
  assert.deepEqual(
    C.brokenAnchors(new Map([['/customs/', customs], ['/statistics/', '<a href="/customs/#wrong-id">x</a>']])),
    ['/statistics/ → /customs/#wrong-id'],
  );
  assert.deepEqual(
    C.brokenAnchors(new Map([
      ['/customs/', customs],
      ['/statistics/', '<a href="/customs/#winter-weddings">x</a><a href="/missing/#a">z</a><a href="/map/#house=holice-112">m</a>'],
    ])),
    [],
  );
});

test('signaturesMissingFromProfile: orphan signature is caught, linked signature passes', () => {
  const sig = { img: 'sig_a', person: 'p1' };
  assert.deepEqual(C.signaturesMissingFromProfile([sig], { p1: person(1, { signatures: [{ img: 'sig_a' }] }) }), []);
  assert.equal(C.signaturesMissingFromProfile([sig], { p1: person(1, {}) }).length, 1);
  assert.equal(C.signaturesMissingFromProfile([{ ...sig, person: 'x' }], {}).length, 1);
});

test('groupSiblings: group and couple SIDE entries are caught, single sibling passes', () => {
  const bad = [
    person(6, { sib: [{ name: 'Siblings of Jane Smith', year: 1901, sex: 'F', text: 'Eldest sister Mary' }] }),
    person(3, { side: [{ name: 'Siblings of Jane Smith (1901)', text: 'Eldest sister Mary...' }] }),
    person(12, { side: [{ name: 'Charles Smith (* 1691) and Rose Miller († 1772)', text: 'Older brother of John Smith' }] }),
  ];
  assert.equal(C.groupSiblings(bad).length, 3);
  const clean = [
    person(6, { sib: [{ name: 'Mary Smith', year: 1901, sex: 'F', text: 'Eldest sister of Jane (3)' }] }),
    person(3, {
      side: [
        { name: 'Mary Smith (* 1901)', text: 'Eldest sister of Jane (3)...' },
        { name: 'The Smiths in Holice', text: 'The family lived in Holice...' },
      ],
    }),
  ];
  assert.deepEqual(C.groupSiblings(clean), []);
});

test('milestonesFromFacts: single years, pairs, and ranges become milestones while keeping pairs/ranges in text', () => {
  const { milestones, other } = milestonesFromFacts([
    'coal miner at Albrecht Pit (1914 and 1921)',
    'cottager in Holice no. 73 (1861–1884)',
    'retired blacksmith (1939)',
    'lived in Holice from 1918 (census 1921, daughter wedding 1926)',
  ]);
  assert.deepEqual(milestones, [
    { text: 'coal miner at Albrecht Pit (1914 and 1921)', year: 1914 },
    { text: 'cottager in Holice no. 73 (1861–1884)', year: 1861 },
    { text: 'retired blacksmith (1939)', year: 1939 },
  ]);
  assert.deepEqual(other, ['lived in Holice from 1918 (census 1921, daughter wedding 1926)']);
  assert.equal(formatMilestoneText('retired blacksmith (1939)'), 'retired blacksmith');
  assert.equal(formatMilestoneText('coal miner at Albrecht Pit (1914 and 1921)'), 'coal miner at Albrecht Pit (1914 and 1921)');
});

test('every exported check in checks.mjs has a test in this file', () => {
  const src = fs.readFileSync(new URL(import.meta.url), 'utf8');
  const untested = Object.keys(C).filter((name) => typeof C[name] === 'function' && !src.includes(`C.${name}(`));
  assert.deepEqual(untested, []);
});
