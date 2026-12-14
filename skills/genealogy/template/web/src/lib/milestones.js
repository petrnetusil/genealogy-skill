// Recognition of dated life milestones from a person's `facts` (outside *, †, ×).
// Supports both a single year "(1939)" and a pair or range "(1914 and 1921)", "(1861–1884)".

export const MILESTONE_YEAR_RE = /\((\d{4})(?:\s*(?:and|&|[–-])\s*\d{4})?\)\s*$/i;

/** Split non-vital facts into dated milestones for the Life Story and other notes. */
export function milestonesFromFacts(rest = []) {
  const milestones = [];
  const other = [];
  for (const text of rest ?? []) {
    const m = String(text).match(MILESTONE_YEAR_RE);
    if (m) milestones.push({ text, year: Number(m[1]) });
    else other.push(text);
  }
  return { milestones, other };
}

/** Strip a trailing single year "(1939)" (already shown in the left column); keep pairs or ranges. */
export const formatMilestoneText = (text = '') => String(text).replace(/\s*\(\d{4}\)\s*$/, '');
