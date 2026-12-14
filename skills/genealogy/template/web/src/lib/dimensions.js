// Image dimensions from public/img at build time -> width/height attributes on <img>.
// Allows the browser to reserve space upfront and prevents layout shift (CLS) while loading.
import fs from 'node:fs';
import path from 'node:path';

const IMG_DIR = path.join(process.cwd(), 'public', 'img');
const cache = new Map();

/** Width and height of a JPEG from its header (SOFn segment); null if file missing or not JPEG. */
function jpegSize(file) {
  let buf;
  try { buf = fs.readFileSync(file); } catch { return null; }
  if (buf[0] !== 0xff || buf[1] !== 0xd8) return null;
  let i = 2;
  while (i + 9 < buf.length) {
    if (buf[i] !== 0xff) { i++; continue; }
    const marker = buf[i + 1];
    if (marker === 0xd8 || marker === 0x01 || (marker >= 0xd0 && marker <= 0xd7)) { i += 2; continue; }
    const len = buf.readUInt16BE(i + 2);
    const isSof = marker >= 0xc0 && marker <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(marker);
    if (isSof) return { height: buf.readUInt16BE(i + 5), width: buf.readUInt16BE(i + 7) };
    i += 2 + len;
  }
  return null;
}

/** Attributes { width, height } for /img/<name>.jpg (spread into <img {...dimensions(x)} />); empty object when unknown. */
export function dimensions(name) {
  if (!name) return {};
  if (!cache.has(name)) cache.set(name, jpegSize(path.join(IMG_DIR, `${name}.jpg`)));
  return cache.get(name) ?? {};
}
