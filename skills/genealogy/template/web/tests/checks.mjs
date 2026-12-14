// Pure data, HTML, and security checks for the generated website.
// Run on real data in data.test.mjs and on synthetic pass/fail cases in data_synthetic.test.mjs.
// When adding a new check here, add both a failing and passing test in data_synthetic.test.mjs.
import { causeGroup } from '../src/lib/causes.js';
import { SIB_TEXT_RE, isGroupSide } from '../src/lib/sib.js';

export const NOT_OCC_RE = /^(siblings?|children|child|son\b|daughter|brother|sister|father|mother|husband|wife|widow|widower|single|unmarried|catholic|protestant|lutheran|evangelical|reformed|jewish|religion|family|grave|buried|died|death|born|bapti[sz]ed|married|marriage|record|according|perhaps|possibly|probably|resident|subject|serf|illiterate|his\b|her\b|from |in |at |of )/i;

// Occupation displayed below the name must be an actual occupation, not a stray phrase.
export const badOccupations = (people) =>
  people
    .filter((p) => p.occupation && (NOT_OCC_RE.test(p.occupation) || p.occupation.length > 40))
    .map((p) => `${p.k} ${p.name}: ${p.occupation}`);

// No duplicate facts and no shorter duplicate of a birth / death / marriage fact.
export const duplicateFacts = (people) => {
  const words = (s) => s.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
  const errors = [];
  for (const p of people) {
    const f = p.facts ?? [];
    f.forEach((a, i) => {
      if (f.indexOf(a) !== i) errors.push(`${p.k}: duplicate "${a}"`);
      if (!'*†×'.includes(a[0])) return;
      const ta = words(a.slice(1));
      const b = f.find((x) => x !== a && x[0] === a[0] && x.length > a.length && ta.length && ta.every((t) => words(x.slice(1)).includes(t)));
      if (b) errors.push(`${p.k}: "${a}" is already covered by "${b}"`);
    });
  }
  return errors;
};

// Subtitle under a person's name in built HTML must not pull a non-occupation phrase from facts.
export const badSubtitles = (html) =>
  [...html.matchAll(/lived to (?:about )?\d+ · ([^<]+)/g)].map((m) => m[1]).filter((t) => NOT_OCC_RE.test(t));

// Illegitimate child must have an unknown-father placeholder (fatherUnknown or "father unknown").
export const illegitimateWithoutFather = (people) => {
  const bySlug = Object.fromEntries(people.map((p) => [p.slug, p]));
  return people
    .filter((p) => (p.facts ?? []).some((f) => f.startsWith('*') && /\b(?:illegitimate|out of wedlock)\b/i.test(f)))
    .filter((p) => !p.fatherUnknown && !/\b(?:father unknown|father not named|unknown father)\b/i.test(bySlug[p.father]?.name ?? ''))
    .map((p) => `${p.k} ${p.name}: father ${p.father ?? 'missing'}`);
};

// Every documented or probable ancestor must cite at least one record or explain why none exists (`no_record` -> `withoutRecord`).
export const ancestorsWithoutRecord = (people) =>
  people
    .filter((p) => (p.st === 'doc' || p.st === 'prob') && !(p.records ?? []).length && !p.withoutRecord)
    .map((p) => `${p.k} ${p.name}`);

// Plausible ages: parent 14–70 (mother <= 52) at child's birth; marriage at age >= 14.
const birthYear = (p) => {
  const f = (p.facts ?? []).find((x) => x.startsWith('*'));
  const m = f?.match(/^\*\s*(?:(?:~|≈|c\.|ca\.?|abt\.?|about)\s*)?(?:(?:\d{1,2}\.?\s*)?(?:\d{1,2}\.|[A-Za-z]{3,9}\.?)\s*)?(1[4-9]\d\d|20\d\d)\b/i)
    ?? (p.y ?? '').trim().match(/^(?:\*\s*|~|≈|c\.?\s*|about\s*)?(1[4-9]\d\d|20\d\d)\b/i);
  return m ? Number(m[1]) : null;
};
const firstEventYear = (f) => {
  const m = f.replace(/\(\s*\*[^)]*\)|\*\s*(?:~|c\.?\s*|about\s*)?\d{4}|~\s*\d{4}/gi, '').match(/\b(1[4-9]\d\d|20\d\d)\b/);
  return m ? Number(m[1]) : null;
};
export const implausibleAges = (people) => {
  const bySlug = Object.fromEntries(people.map((p) => [p.slug, p]));
  const errors = [];
  for (const p of people) {
    const b = birthYear(p);
    if (!b) continue;
    for (const parent of [bySlug[p.father], bySlug[p.mother]].filter(Boolean)) {
      const pb = birthYear(parent);
      const max = parent === bySlug[p.father] ? 70 : 52;
      if (pb && (b - pb < 14 || b - pb > max)) {
        errors.push(`${parent.k} ${parent.name}: aged ${b - pb} at birth of ${p.name}`);
      }
    }
    for (const f of p.facts ?? []) {
      if (!f.startsWith('×')) continue;
      const y = firstEventYear(f);
      if (y && y - b < 14) errors.push(`${p.k} ${p.name}: marriage ${y} at age ${y - b}`);
    }
  }
  return errors;
};

// Map tile/WMS origins from cenia50.js must all be permitted by worker CSP img-src.
export const mapOrigins = (mapSrc) => new Set(
  [...mapSrc.matchAll(/(?:url:\s*|L\.tileLayer\(|new CadastreLayer\()'((?:https:\/\/)[^']+)'/g)].map((m) => new URL(m[1]).origin),
);
export const missingFromCsp = (origins, workerSrc) => {
  const imgSrc = workerSrc.match(/"img-src[^"]+"/)?.[0] ?? '';
  return [...origins].filter((o) => !imgSrc.includes(o));
};

// OpenStreetMap tile server requires at least origin Referer (never same-origin or no-referrer).
const ALLOWED_REFERER = new Set(['strict-origin-when-cross-origin', 'origin', 'origin-when-cross-origin']);
export const badRefererForOsm = (workerSrc, mapSrc = '') => {
  const errors = [];
  const policy = workerSrc.match(/['"]Referrer-Policy['"]\s*:\s*['"]([^'"]+)['"]/i)?.[1]?.toLowerCase() ?? '';
  if (!ALLOWED_REFERER.has(policy)) {
    errors.push(`Worker Referrer-Policy is "${policy || 'missing'}" – OSM requires at least origin (strict-origin-when-cross-origin)`);
  }
  if (mapSrc.includes('openstreetmap.org')) {
    const layer = mapSrc.match(/referrerPolicy\s*:\s*['"]([^'"]+)['"]/i)?.[1]?.toLowerCase() ?? '';
    if (!ALLOWED_REFERER.has(layer)) {
      errors.push(`OSM layer in cenia50.js has referrerPolicy "${layer || 'missing'}"`);
    }
  }
  return errors;
};

// Every deathCause in the data must match a group in src/lib/causes.js so none is silently dropped from Statistics.
export const unclassifiedCauses = (people) =>
  people.filter((p) => p.deathCause && !causeGroup(p.deathCause)).map((p) => `${p.k} ${p.name}: "${p.deathCause}"`);

// Cross-page anchor links ("/customs/#winter-weddings") must target an existing id on the destination page.
export const brokenAnchors = (pages) => {
  const ids = new Map([...pages].map(([c, h]) => [c, new Set([...h.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]))]));
  const errors = [];
  for (const [c, h] of pages) {
    for (const [, target, anchor] of h.matchAll(/href="(\/[^"#?]*)#([^"]+)"/g)) {
      const t = ids.get(target.endsWith('/') ? target : `${target}/`);
      let k = anchor;
      try { k = decodeURIComponent(anchor); } catch { /* keep raw */ }
      if (anchor.includes('=')) continue;   // script state hashes like /map/#house=…
      if (t && !t.has(k) && !t.has(anchor)) errors.push(`${c} → ${target}#${anchor}`);
    }
  }
  return [...new Set(errors)];
};

// Links to person, source, line, family, house, or village pages must point to an existing built page.
export const brokenLinks = (pages) => {
  const errors = [];
  for (const [c, h] of pages) {
    for (const [, target] of h.matchAll(/href="(\/(?:person|source|line|family|house|villages)\/[^"#?]+?)\/?(?:[#?][^"]*)?"/g)) {
      if (!pages.has(`${target}/`)) errors.push(`${c} → ${target}/`);
    }
  }
  return [...new Set(errors)];
};

// Every signature on /signatures/ must also appear on its person's profile.
export const signaturesMissingFromProfile = (signatures, peopleBySlug) =>
  (signatures ?? [])
    .filter((s) => !(peopleBySlug[s.person]?.signatures ?? []).some((x) => x.img === s.img))
    .map((s) => `${s.img} → ${s.person}`);

// Group or couple SIDE entries must never appear as individual sibling births on a parent's timeline.
export const groupSiblings = (people) => {
  const errors = [];
  for (const p of people) {
    for (const o of p.sib ?? []) {
      if (isGroupSide(o.name, o.text)) errors.push(`${p.k} ${p.name}: sib "${o.name}"`);
    }
    for (const s of p.side ?? []) {
      if (SIB_TEXT_RE.test(s.text ?? '') && isGroupSide(s.name, s.text)) {
        errors.push(`${p.k} ${p.name}: SIDE "${s.name}" (${s.text.slice(0, 40)})`);
      }
    }
  }
  return errors;
};
