// Open questions page (/open-questions/): warm family callout and up to 3 curated questions per side (data/family_questions.json).
import site from '../data/site.json';
import { lines } from './data.js';

const cfg = site.family_questions ?? {};
export const callout = cfg.callout ?? { heading: '', paragraphs: [] };

export const questionSides = Object.entries(cfg.sides ?? {})
  .map(([slug, s]) => ({
    slug,
    name: s.name ?? slug,
    questions: (s.questions ?? []).map((q) => ({
      ...q,
      lines: (q.lines ?? []).filter((r) => Boolean(lines[r])),
    })),
  }))
  .filter((s) => s.questions.length > 0);

export const allQuestions = questionSides.flatMap((s) =>
  s.questions.map((q) => ({ ...q, side: s.slug, sideName: s.name })),
);

export const hasFamilyQuestions = allQuestions.length > 0;

/** Number of main family questions concerning a line (for linking from /line/<slug>/). */
export const questionsForLine = (slug) => allQuestions.filter((q) => q.lines.includes(slug)).length;
