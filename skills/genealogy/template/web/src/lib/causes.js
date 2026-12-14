// Cause-of-death groups for the Statistics page. Pure module without site.json – checked by web/tests/checks.mjs
// (every deathCause in the data must match a group; add keywords here when new causes appear in records).
// Order matters: the first matching group wins ("sudden cerebral stroke" -> Stroke & heart, not Sudden death).

export const GROUPS = [
  {
    id: 'stroke',
    name: 'Stroke & heart',
    desc: 'stroke, apoplexy, cerebral haemorrhage, heart failure, heart disease',
    re: /stroke|apoplex|cerebral|haemorrhag|hemorrhag|heart|cardiac|aneurysm/i,
  },
  {
    id: 'consumption',
    name: 'Consumption (tuberculosis)',
    desc: 'consumption, tuberculosis, phthisis, hectic fever',
    re: /consumpt|tubercul|phthisis|hectic|\btb\b/i,
  },
  {
    id: 'epidemic',
    name: 'Infectious diseases & fevers',
    desc: 'cholera, typhus, typhoid, dysentery, smallpox, diphtheria, scarlet fever, influenza, fever',
    re: /choler|typh|dysenter|smallpox|diphther|scarlet|measles|influenza|\bflu\b|fever|plague|sepsis|septic|blood poisoning/i,
  },
  {
    id: 'pneumonia',
    name: 'Pneumonia & lung disease',
    desc: 'pneumonia, inflammation of the lungs, pleurisy, bronchitis',
    re: /pneumon|lung|pleuris|bronchit/i,
  },
  {
    id: 'old_age',
    name: 'Old age & debility',
    desc: 'old age, marasmus, senility, frailty, debility, exhaustion',
    re: /old age|marasmus|senil|frailt|debilit|exhaust|weakness|\bage\b/i,
  },
  {
    id: 'sudden',
    name: 'Sudden death & accidents',
    desc: 'sudden death, accident, fall, drowning, injury',
    re: /sudden|accident|fall|fell|drown|injur|killed|struck|burn|\bwar\b|battle/i,
  },
  {
    id: 'other',
    name: 'Other diseases',
    desc: 'inflammations, dropsy, gangrene, cancer, asthma, childbirth, convulsions',
    re: /inflammat|dropsy|oedema|edema|gangren|ulcer|cancer|tumo[u]?r|asthma|childbirth|puerper|convuls|cramp|kidney|liver|stomach|bowel|hernia|diabetes/i,
  },
  {
    id: 'illness',
    name: 'Unspecified illness',
    desc: 'after a long or brief illness, unspecified sickness',
    re: /illness|sick|disease|malady/i,
  },
];

/** Match a deathCause string ("Asiatic cholera" -> Infectious diseases & fevers), or null if unmatched. */
export const causeGroup = (text) => GROUPS.find((g) => g.re.test(text ?? '')) ?? null;
