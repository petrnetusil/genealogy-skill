// Count curiosities chapters (`## `) referencing a given line (for the link from /line/[slug]/ to /curiosities/?line=…).
// Uses the same rule as the filter on /curiosities/: checks `/person/<slug>/` and `/source/<key>/` links in each section.
import text from '../generated/curiosities.md?raw';
import { linkLines } from './data.js';

const { people: personMap, records: recordMap } = linkLines();
const sections = text.split(/\n(?=## )/).filter((s) => s.startsWith('## ')).map((s) => {
  const set = new Set();
  for (const [, kind, key] of s.matchAll(/\]\(\/(person|source)\/([^/)\s]+)\/?\)/g)) {
    (kind === 'person' ? personMap[key] : recordMap[key])?.forEach((x) => set.add(x));
  }
  return set;
});

export const lineCuriositiesCount = (slug) => sections.filter((r) => r.has(slug)).length;
