// Family tree statistics for the page /statistics/ – computed at build time from site.json.
// Idea and list of occupations adapted (MIT) from zbysekvoda/rodokmen-plus, template/web/src/lib/statistiky.js,
// itself a rewrite of tools/statistiky.py from hnizdiljan/rodokmen-skill@d172316 (Jan Hnízdil):
// https://github.com/hnizdiljan/rodokmen-skill/blob/d172316bc190d0f44894fa67115505729d587c6a/skills/rodokmen/tools/statistiky.py
// Rewritten for this data model (Kekulé numbers, person facts, pedigree collapse via `also`, side relatives from SIDE).
import site from '../data/site.json';
import { people, recordList, lines, life, dateKey, parseDate, href, marriageYear, APPROX_PREFIX, DATE_PREFIX } from './data.js';
import { buildKinData } from './relationship.js';
import { GROUPS, causeGroup } from './causes.js';

// EDITABLE: keyword (start of a word, lower case – "Smith" with a capital is a surname) → occupation; first match wins.
// Facts are written in English; add words from your own records (or other languages) as needed.
const OCCUPATIONS = [
  ['weaver', 'weaver'], ['clothier', 'clothier'], ['cloth-maker', 'clothier'], ['shoemaker', 'shoemaker'], ['cobbler', 'shoemaker'],
  ['tailor', 'tailor'], ['seamstress', 'seamstress'], ['blacksmith', 'blacksmith'], ['smith', 'blacksmith'], ['wheelwright', 'wheelwright'],
  ['mason', 'mason'], ['bricklayer', 'mason'], ['carpenter', 'carpenter'], ['joiner', 'joiner'], ['cabinet', 'joiner'],
  ['cooper', 'cooper'], ['glazier', 'glazier'], ['potter', 'potter'], ['tanner', 'tanner'], ['dyer', 'dyer'], ['tinsmith', 'tinsmith'],
  ['locksmith', 'locksmith'], ['turner', 'turner'], ['miller', 'miller'], ['baker', 'baker'], ['butcher', 'butcher'], ['brewer', 'brewer'],
  ['maltster', 'maltster'], ['farmer', 'farmer'], ['peasant', 'farmer'], ['husbandman', 'farmer'], ['yeoman', 'farmer'],
  ['cottager', 'cottager'], ['smallholder', 'smallholder'], ['crofter', 'smallholder'], ['retired farmer', 'retired farmer'],
  ['lodger', 'lodger'], ['farmhand', 'farmhand'], ['farm servant', 'farmhand'], ['servant', 'servant'], ['maid(?!en)', 'maid'],
  ['gardener', 'gardener'], ['shepherd', 'shepherd'], ['gamekeeper', 'gamekeeper'], ['forester', 'forester'], ['huntsman', 'gamekeeper'],
  ['engine driver', 'engine driver'], ['railway', 'railwayman'], ['coachman', 'coachman'], ['carter', 'carter'], ['merchant', 'merchant'],
  ['shopkeeper', 'shopkeeper'], ['grocer', 'shopkeeper'], ['innkeeper', 'innkeeper'], ['publican', 'innkeeper'], ['teacher', 'teacher'],
  ['schoolmaster', 'teacher'], ['clerk', 'clerk'], ['official', 'official'], ['gendarme', 'gendarme'], ['policeman', 'policeman'],
  ['mayor', 'mayor'], ['reeve', 'reeve'], ['soldier', 'soldier'], ['veteran', 'soldier'], ['miner', 'miner'],
  ['day labourer', 'day labourer'], ['day laborer', 'day labourer'], ['labourer', 'labourer'], ['laborer', 'labourer'],
  ['factory worker', 'factory worker'], ['worker', 'worker'], ['foreman', 'foreman'], ['lacemaker', 'lacemaker'], ['spinner', 'spinner'],
  ['flax', 'flax worker'], ['linen', 'linen weaver'], ['sexton', 'sexton'], ['sacristan', 'sexton'], ['midwife', 'midwife'],
].map(([kw, name]) => [new RegExp(`(?<![\\p{L}\\p{N}])${kw}`, 'u'), name]);

const NOW = new Date().getFullYear();
const avg = (xs) => (xs.length ? Math.round((xs.reduce((a, b) => a + b, 0) / xs.length) * 10) / 10 : null);
const med = (xs) => { const s = [...xs].sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)] : null; };
const counts = (xs) => [...xs.reduce((m, x) => m.set(x, (m.get(x) ?? 0) + 1), new Map())]
  .map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count || String(a.name).localeCompare(String(b.name), 'en'));
const gen = (k) => Math.floor(Math.log2(k));
const ref = (p, extra = {}) => ({ slug: p.slug, name: p.name, years: p.years, href: href.person(p.slug), ...extra });
const century = (y) => Math.floor((y - 1) / 100) + 1;   // 1701–1800 = 18th century

const anc = Object.values(people).filter((p) => p.k > 1);
const L = new Map(Object.values(people).map((p) => [p.slug, life(p)]));
const isLiving = (p) => {
  const l = L.get(p.slug) ?? life(p);
  return /^Living\b/i.test(p.note || '') || (!l.dy && l.by && NOW - l.by < 110);
};

// ——— ancestors by generation (pedigree collapse: a person appearing several times fills several slots) ———
const slots = anc.flatMap((p) => [p.k, ...(p.also ?? []).map((a) => a.k)].map((k) => ({ k, p })));
const maxGen = slots.length ? Math.max(...slots.map((s) => gen(s.k))) : 0;
export const generations = Array.from({ length: maxGen }, (_, i) => i + 1).map((g) => {
  const here = slots.filter((s) => gen(s.k) === g);
  return {
    g,
    known: here.length,
    doc: here.filter((s) => s.p.st === 'doc').length,
    certain: here.filter((s) => s.p.st === 'doc' || s.p.st === 'fam').length,
    total: 2 ** g,
    pct: Math.round((here.length / 2 ** g) * 1000) / 10,
  };
});

// ——— how well documented ———
const ST = [['doc', 'documented in registers'], ['prob', 'probable'], ['fam', 'from the family'], ['mh', 'from an online tree'], ['unk', 'unknown']];
export const status = ST.map(([st, label]) => ({ st, label, count: anc.filter((p) => p.st === st).length })).filter((x) => x.count);

// ——— family lines ———
export const lineStats = Object.values(lines).sort((a, b) => a.k - b.k).map((l) => {
  const ms = l.people.map((s) => people[s]).filter(Boolean);
  const ys = ms.map((p) => L.get(p.slug)?.by ?? L.get(p.slug)?.dy).filter(Boolean);
  const gvals = Object.values(l.gens ?? {});
  return {
    name: l.name,
    slug: l.slug,
    color: l.color,
    href: href.line(l.slug),
    count: ms.length,
    doc: ms.filter((p) => p.st === 'doc').length,
    oldest: ys.length ? Math.min(...ys) : null,
    gens: gvals.length ? Math.max(...gvals) + 1 : 0,
  };
});

// ——— oldest ———
const recs = recordList.filter((r) => /\d{4}/.test(r.date)).sort((a, b) => dateKey(a.date) - dateKey(b.date));
export const oldestRecord = recs[0] ? { title: recs[0].title, date: recs[0].date, href: href.record(recs[0].key), kind: recs[0].kindName } : null;
const withBirth = anc.filter((p) => L.get(p.slug).by).sort((a, b) => L.get(a.slug).by - L.get(b.slug).by);
export const oldestPerson = withBirth[0] ? ref(withBirth[0], { year: L.get(withBirth[0].slug).by }) : null;
export const recordKinds = counts(recordList.map((r) => r.kindName));

// ——— age at death (adults only – ancestors at least lived to marry) ———
const lifespans = anc.map((p) => ({ p, l: L.get(p.slug) })).filter(({ l }) => l.age != null && l.age >= 15 && l.age < 110);
const cents = [...new Set(lifespans.map(({ l }) => century(l.by ?? l.dy - l.age)))].sort((a, b) => a - b);
export const lifeByCentury = cents.map((c) => {
  const here = lifespans.filter(({ l }) => century(l.by ?? l.dy - l.age) === c);
  const m = here.filter(({ p }) => p.sex === 'M').map(({ l }) => l.age);
  const f = here.filter(({ p }) => p.sex === 'F').map(({ l }) => l.age);
  return { century: c, men: avg(m), menN: m.length, women: avg(f), womenN: f.length };
}).filter((r) => r.menN + r.womenN >= 3);
export const lifeAll = {
  men: avg(lifespans.filter(({ p }) => p.sex === 'M').map(({ l }) => l.age)),
  menN: lifespans.filter(({ p }) => p.sex === 'M').length,
  women: avg(lifespans.filter(({ p }) => p.sex === 'F').map(({ l }) => l.age)),
  womenN: lifespans.filter(({ p }) => p.sex === 'F').length,
};
const byAge = [...lifespans].sort((a, b) => b.l.age - a.l.age);
export const oldestLived = byAge.slice(0, 5).map(({ p, l }) => ref(p, { age: l.age }));

// ——— causes of death (from "† …, cause: …" → deathCause; groups in causes.js) ———
const matchedCauses = anc.filter((p) => p.deathCause).map((p) => ({ p, g: causeGroup(p.deathCause) })).filter((x) => x.g);
export const deathCauses = GROUPS.map((g) => ({
  ...g,
  people: matchedCauses.filter((x) => x.g.id === g.id)
    .map(({ p }) => ref(p, { cause: p.deathCause, dy: L.get(p.slug)?.dy ?? null }))
    .sort((a, b) => (a.dy ?? 9999) - (b.dy ?? 9999)),
})).filter((g) => g.people.length).sort((a, b) => b.people.length - a.people.length);
export const deathCausesN = matchedCauses.length;
export const deathsKnown = anc.filter((p) => L.get(p.slug)?.dy || (p.facts ?? []).some((f) => f.startsWith('†'))).length;

// ——— age at (first) marriage ———
const MARR = new RegExp(`^(?:\\d\\.\\s*)?×\\s*(?:${APPROX_PREFIX}\\s*)?(?:${DATE_PREFIX})?(1[5-9]\\d{2}|20\\d{2})\\b`, 'i');
const marriages = anc.map((p) => {
  const ys = (p.facts ?? []).map((f) => (f.match(MARR) || [])[1]).filter(Boolean).map(Number);
  const by = L.get(p.slug).by;
  if (!ys.length || !by) return null;
  const age = Math.min(...ys) - by;
  return age >= 14 && age <= 70 ? { p, age, year: Math.min(...ys) } : null;
}).filter(Boolean);
export const marriageAge = ['M', 'F'].map((sex) => {
  const xs = marriages.filter((m) => m.p.sex === sex).map((m) => m.age);
  return {
    sex,
    avg: avg(xs),
    median: med(xs),
    n: xs.length,
    min: xs.length ? Math.min(...xs) : null,
    max: xs.length ? Math.max(...xs) : null,
  };
}).filter((m) => m.n > 0);
export const marriageByCentury = [...new Set(marriages.map((m) => century(m.year)))].sort((a, b) => a - b).map((c) => {
  const here = marriages.filter((m) => century(m.year) === c);
  const m = here.filter((x) => x.p.sex === 'M').map((x) => x.age);
  const f = here.filter((x) => x.p.sex === 'F').map((x) => x.age);
  return { century: c, men: avg(m), menN: m.length, women: avg(f), womenN: f.length };
}).filter((r) => r.menN + r.womenN >= 3);
export const youngest = [...marriages].sort((a, b) => a.age - b.age).slice(0, 3).map((m) => ref(m.p, { age: m.age, year: m.year }));

// ——— wedding months ———
const MARR_FACT_RE = new RegExp(`^(?:\\d\\.\\s*)?×\\s*(?:${APPROX_PREFIX}\\s*)?(.+)$`, 'i');
const MONTHS_EN = [
  ['Jan', 'January'], ['Feb', 'February'], ['Mar', 'March'], ['Apr', 'April'],
  ['May', 'May'], ['Jun', 'June'], ['Jul', 'July'], ['Aug', 'August'],
  ['Sep', 'September'], ['Oct', 'October'], ['Nov', 'November'], ['Dec', 'December'],
];
const monthCounts = Array(12).fill(0);
const seenMarriages = new Set();
for (const p of anc) {
  for (const f of p.facts ?? []) {
    const m = f.match(MARR_FACT_RE);
    if (!m) continue;
    const head = m[1].split(/[,;(]/)[0];
    const parsed = parseDate(head);
    if (parsed && parsed.m >= 1 && parsed.m <= 12) {
      const key = `${Math.floor(p.k / 2)}|${parsed.d}|${parsed.m}|${parsed.y}`;
      if (!seenMarriages.has(key)) {
        seenMarriages.add(key);
        monthCounts[parsed.m - 1] += 1;
      }
    }
  }
}
export const marriageMonths = MONTHS_EN.map(([short, full], i) => ({
  m: i + 1,
  short,
  full,
  count: monthCounts[i],
  winter: i === 0 || i === 1 || i === 10,
}));
export const marriageMonthsTotal = monthCounts.reduce((s, x) => s + x, 0);
export const marriageMonthsTop = [...marriageMonths].sort((a, b) => b.count - a.count || a.m - b.m).slice(0, 2);

// ——— parent age at childbirth + by century ———
const seenParentChild = new Set();
const parentAgeRows = [];
for (const c of Object.values(people)) {
  const cb = L.get(c.slug)?.by;
  if (!cb) continue;
  for (const [role, sex, maxAge] of [['father', 'M', 70], ['mother', 'F', 52]]) {
    const par = people[c[role]];
    if (!par || isLiving(par)) continue;
    const key = `${par.slug}|${c.slug}`;
    if (seenParentChild.has(key)) continue;
    seenParentChild.add(key);
    const pb = L.get(par.slug)?.by;
    if (!pb) continue;
    const a = cb - pb;
    if (a >= 14 && a <= maxAge) parentAgeRows.push({ sex, age: a, cb, cent: century(cb), p: ref(par) });
  }
}
export const parentAge = ['M', 'F'].map((sex) => {
  const xs = parentAgeRows.filter((r) => r.sex === sex).map((r) => r.age);
  return {
    sex,
    avg: avg(xs),
    median: med(xs),
    n: xs.length,
    min: xs.length ? Math.min(...xs) : null,
    max: xs.length ? Math.max(...xs) : null,
  };
});
export const parentAgeByCentury = [...new Set(parentAgeRows.map((r) => r.cent))].sort((a, b) => a - b).map((c) => {
  const here = parentAgeRows.filter((r) => r.cent === c);
  const m = here.filter((r) => r.sex === 'M').map((r) => r.age);
  const f = here.filter((r) => r.sex === 'F').map((r) => r.age);
  return { century: c, men: m.length >= 3 ? avg(m) : null, menN: m.length, women: f.length >= 3 ? avg(f) : null, womenN: f.length };
}).filter((r) => r.menN + r.womenN >= 3);
const uniqBySlug = (xs) => {
  const seen = new Set();
  return xs.filter((x) => !seen.has(x.p.slug) && seen.add(x.p.slug));
};
export const parentYoungest = uniqBySlug([...parentAgeRows].sort((a, b) => a.age - b.age)).slice(0, 3).map((r) => ({ ...r.p, age: r.age }));
export const parentOldest = uniqBySlug([...parentAgeRows].sort((a, b) => b.age - a.age)).slice(0, 3).map((r) => ({ ...r.p, age: r.age }));

// ——— age gap between spouses ———
export const spouseGaps = Object.values(site.families).map((f) => {
  const father = people[f.father], mother = people[f.mother];
  if (!father || !mother || isLiving(father) || isLiving(mother)) return null;
  const fb = L.get(father.slug)?.by;
  const mb = L.get(mother.slug)?.by;
  if (!fb || !mb) return null;
  const gap = mb - fb;   // positive = husband older, negative = wife older
  if (Math.abs(gap) > 45) return null;
  return { gap, father: ref(father, { by: fb }), mother: ref(mother, { by: mb }), href: href.family(f.id) };
}).filter(Boolean);
const gapMode = (() => {
  const c = new Map();
  for (const g of spouseGaps) c.set(g.gap, (c.get(g.gap) ?? 0) + 1);
  return [...c.entries()].sort((a, b) => b[1] - a[1] || a[0] - b[0])[0] ?? null;
})();
export const spouseGapStats = {
  count: spouseGaps.length,
  avg: avg(spouseGaps.map((g) => g.gap)),
  median: med(spouseGaps.map((g) => g.gap)),
  wifeOlderCount: spouseGaps.filter((g) => g.gap < 0).length,
  wifeOlderPct: spouseGaps.length ? Math.round((spouseGaps.filter((g) => g.gap < 0).length / spouseGaps.length) * 100) : 0,
  modeGap: gapMode?.[0] ?? null,
  modeCount: gapMode?.[1] ?? 0,
};
export const spouseGapBuckets = (() => {
  const out = [];
  for (let a = -10; a <= 20; a += 2) {
    const count = spouseGaps.filter((g) => Math.max(-10, Math.min(20, g.gap)) >= a && Math.max(-10, Math.min(20, g.gap)) < a + 2).length;
    out.push({ a, label: a === -10 ? '−10 or less' : a === 20 ? '20 or more' : `${a < 0 ? '−' + Math.abs(a) : a}`, count });
  }
  return out;
})();

// ——— Haversine distance between birthplaces of groom and bride ———
const PLACES_WITH_COORDS = (site.places ?? []).filter((pl) => !pl.hypothesis && pl.lat != null && pl.lon != null);
const ADJ_PLACE = new Set([
  'upper', 'lower', 'old', 'new', 'great', 'little', 'north', 'south', 'east', 'west', 'saint',
  'horni', 'dolni', 'stara', 'stare', 'stary', 'nova', 'nove', 'novy',
  'velka', 'velke', 'velky', 'mala', 'male', 'maly', 'ceska', 'ceske', 'cesky',
  'moravska', 'moravske', 'predni', 'zadni', 'prostredni', 'slezska', 'slezske',
  'ober', 'unter', 'alt', 'neu', 'gross', 'klein',
]);
const normPlace = (t = '') => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').trim();
const placesByPerson = new Map();
for (const pl of PLACES_WITH_COORDS) {
  for (const l of pl.lines ?? []) {
    for (const sl of l.people ?? []) {
      if (!placesByPerson.has(sl)) placesByPerson.set(sl, []);
      placesByPerson.get(sl).push(pl);
    }
  }
}
const matchPlacePool = (bp, pool) => {
  const nbp = normPlace(bp);
  if (!nbp || bp.startsWith('(') || !/^\p{Lu}/u.test(bp)) return null;
  for (const pl of pool) if (normPlace(pl.name) === nbp) return pl;
  const allBp = nbp.split(/\s+/).filter((w) => w.length >= 4);
  const wordsBp = allBp.filter((w) => !ADJ_PLACE.has(w));
  const wbList = wordsBp.length ? wordsBp : allBp;
  for (const pl of pool) {
    const allPl = normPlace(pl.name).split(/\s+/).filter((w) => w.length >= 4);
    const wordsPl = allPl.filter((w) => !ADJ_PLACE.has(w));
    const wpList = wordsPl.length ? wordsPl : allPl;
    for (const wb of wbList) {
      for (const wp of wpList) {
        const k = wb.length >= 6 || wp.length >= 6 ? 5 : 4;
        if (wb.slice(0, k) === wp.slice(0, k)) return pl;
      }
    }
  }
  return null;
};
const birthPlaceCoord = (p) => {
  const bp = L.get(p.slug)?.place ?? '';
  if (!bp) return null;
  return matchPlacePool(bp, placesByPerson.get(p.slug) ?? []) ?? matchPlacePool(bp, PLACES_WITH_COORDS);
};
const haversineKm = (a, b) => {
  const R = 6371, rad = (x) => (x * Math.PI) / 180;
  const dLa = rad(b.lat - a.lat), dLo = rad(b.lon - a.lon);
  const h = Math.sin(dLa / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLo / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
};
export const marriageDistances = Object.values(site.families).map((f) => {
  const father = people[f.father], mother = people[f.mother];
  if (!father || !mother || isLiving(father) || isLiving(mother)) return null;
  const a = birthPlaceCoord(father), b = birthPlaceCoord(mother);
  if (!a || !b) return null;
  const mf = (f.marriage ?? [])[0] ?? '';
  const my = Number((mf.match(/\b(1[5-9]\d{2}|20\d{2})\b/) || [])[1])
    || (f.children?.[0] && people[f.children[0]] ? marriageYear(people[f.children[0]].k) : null)
    || ((L.get(father.slug)?.by ?? 0) ? L.get(father.slug).by + 27 : null);
  return {
    km: a === b ? 0 : haversineKm(a, b),
    same: a === b,
    cent: my ? century(my) : null,
    father: ref(father),
    mother: ref(mother),
    a: a.name,
    b: b.name,
  };
}).filter(Boolean);
export const marriageDistStats = {
  count: marriageDistances.length,
  medianKm: (() => { const m = med(marriageDistances.map((d) => d.km)); return m == null ? null : Math.round(m * 10) / 10; })(),
  sameCount: marriageDistances.filter((d) => d.same).length,
  samePct: marriageDistances.length ? Math.round((marriageDistances.filter((d) => d.same).length / marriageDistances.length) * 100) : 0,
};
export const marriageDistBuckets = [
  ['same place', 0, 0],
  ['under 5 km', 0.001, 5],
  ['5–10 km', 5, 10],
  ['10–20 km', 10, 20],
  ['20–50 km', 20, 50],
  ['50–100 km', 50, 100],
  ['over 100 km', 100, 1e9],
].map(([label, lo, hi]) => ({
  label,
  count: marriageDistances.filter((d) => (lo === 0 && hi === 0 ? d.same : !d.same && d.km >= lo && d.km < hi)).length,
}));
export const marriageDistByCentury = [...new Set(marriageDistances.map((d) => d.cent).filter(Boolean))].sort((a, b) => a - b)
  .map((c) => {
    const here = marriageDistances.filter((d) => d.cent === c);
    const m = med(here.map((d) => d.km));
    return { century: c, count: here.length, medianKm: m == null ? null : Math.round(m * 10) / 10 };
  }).filter((r) => r.count >= 3);
export const farthestMarriages = [...marriageDistances].sort((a, b) => b.km - a.km).filter((d) => !d.same).slice(0, 3)
  .map((d) => ({ ...d, kmRound: Math.round(d.km) }));

// ——— first names + breakdown by line (adapted MIT from xsigik/rodokmen-skill 0.11.3) ———
const first = (p) => p.name.replace(/\([^)]*\)/g, '').replace(/^\?\s*/, '').trim().split(/\s+/)[0];
export const namesMen = counts(anc.filter((p) => p.sex === 'M').map(first).filter((n) => /^\p{Lu}/u.test(n))).slice(0, 10);
export const namesWomen = counts(anc.filter((p) => p.sex === 'F').map(first).filter((n) => /^\p{Lu}/u.test(n))).slice(0, 10);
const GREY = { slug: '', name: 'Immediate family', color: '#A8A29E' };
export function namesByLine(sex) {
  const m = new Map();
  for (const p of anc.filter((x) => x.sex === sex)) {
    const n = first(p);
    if (!/^\p{Lu}/u.test(n)) continue;
    if (!m.has(n)) m.set(n, []);
    m.get(n).push(p);
  }
  return [...m.entries()].map(([name, ps]) => {
    const per = new Map();
    for (const p of ps) {
      const l = lines[p.lineSlug] ?? GREY;
      if (!per.has(l.slug)) per.set(l.slug, { line: l, people: [] });
      per.get(l.slug).people.push(ref(p));
    }
    const breakdown = [...per.values()].sort((a, b) => b.people.length - a.people.length || a.line.name.localeCompare(b.line.name, 'en'));
    breakdown.forEach((r) => r.people.sort((a, b) => (parseInt(a.years) || 9999) - (parseInt(b.years) || 9999)));
    return { name, count: ps.length, breakdown };
  }).sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'en'));
}

// ——— trades and occupations (each occupation counted once per person) ———
const NOT_OWN = /^(father|mother|son|daughter|brother|sister|father-in-law|son-in-law|daughter-in-law|grandfather|grandson|godparent|godfather|godmother|witness)\b/i;
const occOf = (p) => {
  const texts = [...(p.occupation ? [p.occupation] : []), ...(p.facts ?? []).filter((f) => !NOT_OWN.test(f))];
  return [...new Set(texts.flatMap((f) => {
    const ownPart = String(f).split(/\s*\((?:son|daughter)|[,;]\s*(?:father|mother|son|daughter)\b/i)[0];
    const hit = OCCUPATIONS.find(([re]) => re.test(ownPart));
    return hit ? [hit[1]] : [];
  }))];
};
export const occupations = counts(anc.flatMap(occOf)).slice(0, 16);
export const occPeople = anc.filter((p) => occOf(p).length).length;
export const occupationsByCentury = (() => {
  const byOcc = new Map();
  const cs = new Set();
  for (const p of anc) {
    if (isLiving(p)) continue;
    const l = L.get(p.slug);
    const y = l?.by ?? l?.dy;
    if (!y) continue;
    const c = century(y);
    for (const name of occOf(p)) {
      if (!byOcc.has(name)) byOcc.set(name, { name, byCent: {}, total: 0 });
      const row = byOcc.get(name);
      row.byCent[c] = (row.byCent[c] ?? 0) + 1;
      row.total += 1;
      cs.add(c);
    }
  }
  const centuries = [...cs].sort((a, b) => a - b);
  const rows = [...byOcc.values()]
    .filter((r) => r.total >= 3)
    .sort((a, b) => b.total - a.total || a.name.localeCompare(b.name, 'en'));
  return { centuries, rows };
})();

// ——— places (from the map: how many ancestors are linked to a place) ———
export const places = (site.places ?? []).filter((pl) => !pl.hypothesis)
  .map((pl) => ({ name: pl.name, count: new Set(pl.lines.flatMap((l) => l.people)).size, years: pl.years }))
  .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'en')).slice(0, 14);
export const placeCount = (site.mapPlaces ?? site.places ?? []).filter((pl) => !pl.hypothesis).length;
export const birthPlaces = counts(anc.map((p) => L.get(p.slug).place).filter((x) => x && /^\p{Lu}/u.test(x) && x.length < 40)).slice(0, 10);

// ——— number of children per family (only children the tree knows: the child in the line + siblings listed with it) ———
const kin = buildKinData(people);
const sibNames = kin.filter((n) => n.side && n.sib).reduce(
  (m, n) => m.set(n.sib, (m.get(n.sib) ?? new Set()).add(n.n.replace(/\s+(?:jr\.?|junior)$/i, '').toLowerCase())),
  new Map(),
);
const sibCount = new Map([...sibNames].map(([k, v]) => [k, v.size]));
const STATED = /\bone of (\d{1,2}) children\b/i;
export const families = Object.values(site.families).map((f) => {
  const kids = f.children.filter((c) => people[c]);
  let n = kids.length + kids.reduce((s, c) => s + (sibCount.get(c) ?? 0), 0);
  const texts = kids.flatMap((c) => people[c].side.map((s) => `${s.name} ${s.text}`));
  for (const t of texts) { const m = t.match(STATED); if (m) n = Math.max(n, Number(m[1])); }
  const par = [f.father, f.mother].filter(Boolean).map((x) => people[x]);
  return { id: f.id, n, href: href.family(f.id), names: par.map((p) => p.name.replace(/\s*\([^)]*\)/g, '')).join(' & ') };
});
export const childHist = [1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => ({ n, count: families.filter((f) => (n === 9 ? f.n >= 9 : f.n === n)).length }));
export const biggestFamilies = [...families].sort((a, b) => b.n - a.n).filter((f) => f.n >= 4).slice(0, 5);
export const bigFamiliesEightPlus = families.filter((f) => f.n >= 8).length;

// ——— summary ———
export const summary = {
  ancestors: anc.length,
  documented: anc.filter((p) => p.st === 'doc').length,
  records: recordList.length,
  generations: Object.keys(people).length ? maxGen + 1 : 0,
  lines: Object.keys(lines).length,
  places: placeCount,
  implex: anc.filter((p) => (p.also ?? []).length).length,
};
