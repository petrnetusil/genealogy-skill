// Helper for extracting individual siblings from a child's SIDE entries for a parent's timeline and medals.
// Guards against group or couple entries ("Siblings …", "Children …", "The Smiths", or "A and B")
// being displayed as a single child's birth.

export const SIB_TEXT_RE = /^(?:(?:younger|older|elder|eldest|oldest|youngest|twin)\s+)?(sister|brother)(?!\p{L})/iu;
const SIB_PLURAL_RE = /^(?:(?:younger|older|elder|eldest|oldest|youngest|twin)\s+)?(?:siblings|brothers|sisters)(?!\p{L})/iu;
const GROUP_START_RE = /^(?:siblings|children|kids|family|line|branch|relatives|other|ancestors|descendants|couple|spouses)(?!\p{L})|^the\s+/iu;
const GROUP_WORD_RE = /(?<!\p{L})(?:siblings|children|brothers|sisters|twins|triplets|namesakes|ancestors|relatives|spouses)(?!\p{L})/iu;
const GROUP_PAIR_RE = /×|\s+(?:and|&)\s+\p{Lu}/u;
const MULTI_NAMES_COMMA_RE = /^\s*\p{Lu}\p{Ll}+,\s*\p{Lu}/u;

/** Return true if a SIDE entry describes a group, couple, or multiple people rather than a single sibling. */
export function isGroupSide(name = '', text = '') {
  const nClean = String(name || '').replace(/\s*\([^)]*\)/g, '').trim();
  if (!nClean || !/^\p{Lu}/u.test(nClean)) return true;
  if (
    GROUP_START_RE.test(nClean) ||
    GROUP_WORD_RE.test(nClean) ||
    GROUP_PAIR_RE.test(nClean) ||
    MULTI_NAMES_COMMA_RE.test(nClean)
  ) {
    return true;
  }
  return SIB_PLURAL_RE.test(String(text || '').trim());
}

/** Pick only individual siblings from a line child's SIDE entries for the parent's timeline. */
export function siblingsFromSide(sideItems = []) {
  const out = [];
  for (const s of sideItems ?? []) {
    const name = s?.name ?? s?.n ?? '';
    const text = s?.text ?? s?.t ?? '';
    const m = text.match(SIB_TEXT_RE);
    if (!m || isGroupSide(name, text)) continue;
    const y = Number(
      (name.match(/(?<!\d)(1[5-9]\d{2}|20\d{2})(?!\d)/)
        || text.match(/\*\s*(?:\d{1,2}\.?\s*(?:\d{1,2}\.|[A-Za-z]{3,9}\.?)\s*)?(\d{4})/)
        || [])[1],
    ) || null;
    const nm = name.replace(/\s*\([^)]*\)\s*$/, '').trim();
    out.push({ name: nm, year: y, sex: /sister/i.test(m[1]) ? 'F' : 'M', text });
  }
  return out;
}
