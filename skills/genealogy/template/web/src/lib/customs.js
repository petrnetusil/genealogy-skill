import rawCustoms from '../generated/customs.md?raw';
import { frontmatter, getHeadings } from '../generated/customs.md';
import { config } from './data.js';

function escapeHtml(s) {
  return String(s ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function inlineMdToHtml(s) {
  let t = s
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/\[\^[^\]\s]+\]/g, '');
  t = escapeHtml(t);
  t = t.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  t = t.replace(/(?<![\p{L}\p{N}*])\*([^\s*][^*]*?)\*(?!\*)/gu, '<em>$1</em>');
  return t.replace(/\s+([.,;!?])/g, '$1').trim();
}

export function getCustomsMap() {
  const headings = (getHeadings?.() ?? []).filter((h) => h.depth === 2 && h.slug !== 'footnote-label');
  const slugByTitle = new Map(headings.map((h) => [h.text.trim(), h.slug]));
  const clean = (rawCustoms ?? '')
    .replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n?/, '')
    .replace(/<!--[\s\S]*?-->/g, '');
  const parts = clean.split(/^## /m).slice(1);
  const map = new Map();
  for (const part of parts) {
    const lines = part.trim().split(/\r?\n/);
    if (!lines.length) continue;
    const title = lines[0].trim();
    const body = lines.slice(1).join('\n').trim();
    const paras = [];
    for (const blk of body.split(/\r?\n\s*\r?\n/)) {
      const b = blk.trim();
      if (!b || b.startsWith('[^') || b.startsWith('Sources:') || b.startsWith('**Sources:')) continue;
      paras.push(inlineMdToHtml(b.split(/\r?\n/).join(' ')));
    }
    if (paras.length) {
      map.set(title, {
        title,
        slug: slugByTitle.get(title) || '',
        paras,
      });
    }
  }
  return map;
}

export function getBoxesConfig() {
  return frontmatter?.boxes ?? config.custom_boxes ?? {};
}

export function selectBoxes(sectionOrMapping, targetHeadings = []) {
  const mapping = typeof sectionOrMapping === 'string'
    ? (getBoxesConfig()[sectionOrMapping] ?? {})
    : (sectionOrMapping ?? {});
  if (!mapping || typeof mapping !== 'object') return [];
  const map = getCustomsMap();
  if (!map.size) return [];
  const present = new Set(
    (targetHeadings ?? [])
      .filter((h) => h.depth === 2 && h.slug !== 'footnote-label')
      .map((h) => h.text.trim()),
  );
  const out = [];
  for (const [after, customsTitle] of Object.entries(mapping)) {
    if (!present.has(after)) continue;
    const item = map.get(customsTitle);
    if (item) out.push({ after, ...item });
  }
  return out;
}
