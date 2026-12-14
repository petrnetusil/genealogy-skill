// Ancestor timeline – lifespan bars (adapted from xsigik/rodokmen-skill 0.11.3, MIT).
// Reads birth/death years from life() (* and † facts and years field). Missing endpoints are estimated from the
// nearest generation (a child is born when the parent is ~30, lifespan ~60 years) and rendered with faded ends.
import { people, lines, life, APPROX_RE } from './data.js';

export const NOW = new Date().getFullYear();
const L = new Map(Object.values(people).map((p) => [p.slug, life(p)]));
const approx = (p) => APPROX_RE.test(p.years || '') || /\?/.test(p.years || '');

/** Living person: note starts with "Living", or born fewer than 110 years ago with no recorded death. */
export const isLiving = (p) => {
  if (!p) return false;
  if (/^living\b/i.test(p.note || '')) return true;
  const info = L.get(p.slug) ?? life(p);
  return Boolean(!info.dy && info.by && NOW - info.by < 110);
};

function estimate() {
  const est = new Map(); // slug -> { b, d, eb, ed }
  // nearest generations first so children are estimated before their parents
  const list = [...Object.values(people)].sort((a, b) => Number(a.gen) - Number(b.gen));
  for (const p of list) {
    const l = L.get(p.slug) ?? life(p);
    let b = l.by, d = l.dy, eb = !b || approx(p), ed = !d || approx(p);
    const child = p.child && est.get(p.child);
    if (!b && d) b = child ? Math.min(child.b - 20, d - 20) : d - 60;
    if (!b && child) b = child.b - 30;
    if (!b) continue;
    if (!d) d = Math.min(NOW, Math.max(b + 60, child ? child.b + 1 : 0));
    if (d < b) d = b;
    est.set(p.slug, { b, d, eb, ed });
  }
  return est;
}

/** Timeline rows (excluding living people), sorted by birth year. */
export function timelineRows() {
  const est = estimate();
  return Object.values(people)
    .filter((p) => !isLiving(p) && est.has(p.slug))
    .map((p) => {
      const e = est.get(p.slug), ln = lines[p.lineSlug] ?? null;
      return {
        slug: p.slug,
        name: p.name,
        sex: p.sex,
        k: Number(p.k),
        ...e,
        line: ln?.slug ?? '',
        color: ln?.color ?? '#A8A29E',
      };
    })
    .sort((a, b) => a.b - b.b || a.k - b.k);
}
