// Sign-in gate for Cloudflare (a Worker with static assets). tools/export_web.py builds cloudflare/worker.js from this
// template – do not edit by hand. The answer to the family question is not here, only a list of SHA-256 fingerprints
// of the accepted answers. The login page sends the fingerprint via POST /login and the gate issues a signed HttpOnly
// cookie (HMAC-SHA256 with expiry). wrangler.jsonc has run_worker_first: true, so the gate stands in front of every
// file of the website (without it Cloudflare would serve pages and images past the gate).
const HASHES = {{HASHES}};
const WORKER_SECRET = '{{WORKER_SECRET}}';
const OPEN = {{OPEN}};
const ROBOTS = 'noindex, nofollow';
const SESSION_TTL = 31536000;
const ENC = new TextEncoder();

// Security headers for every response. CSP allows scripts, styles, fonts, and images only from the site itself,
// plus map tile origins (OpenStreetMap, Esri ArcGIS Online, and optional Czech layers CENIA/CUZK), data:/blob:
// (inline icon/grain/canvas), and WebAssembly search (Pagefind). 'unsafe-inline' is needed for Astro inline scripts
// and the login page.
const SECURITY_HEADERS = {
  'Content-Security-Policy': [
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob: https://tile.openstreetmap.org https://gis.cenia.cz https://ags.cuzk.gov.cz https://services.cuzk.gov.cz https://server.arcgisonline.com",
    "font-src 'self' data:",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join('; '),
  'Strict-Transport-Security': 'max-age=31536000; includeSubDomains',
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'strict-origin-when-cross-origin',   // OSM requires origin as Referer; full page path is not leaked
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=(), usb=()',
  'Cross-Origin-Opener-Policy': 'same-origin',
};

function cookie(request, name) {
  for (const part of (request.headers.get('cookie') || '').split(';')) {
    const i = part.indexOf('=');
    if (i > 0 && part.slice(0, i).trim() === name) return part.slice(i + 1).trim();
  }
  return null;
}

function ctEqual(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string') return false;
  const ab = ENC.encode(a);
  const bb = ENC.encode(b);
  if (ab.byteLength !== bb.byteLength) return false;
  if (typeof crypto.subtle?.timingSafeEqual === 'function') {
    return crypto.subtle.timingSafeEqual(ab, bb);
  }
  let diff = 0;
  for (let i = 0; i < ab.length; i++) diff |= ab[i] ^ bb[i];
  return diff === 0;
}

function matchHash(candidate) {
  if (typeof candidate !== 'string' || !/^[0-9a-f]{64}$/i.test(candidate)) return null;
  const norm = candidate.toLowerCase();
  let matched = null;
  for (const h of HASHES) {
    if (ctEqual(norm, h)) matched = h;
  }
  return matched;
}

function toHex(buf) {
  return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, '0')).join('');
}

async function signSession(secret, exp, hash) {
  const key = await crypto.subtle.importKey(
    'raw',
    ENC.encode(secret),
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    ['sign'],
  );
  const sig = await crypto.subtle.sign('HMAC', key, ENC.encode(`v1:${exp}:${hash}`));
  return toHex(sig);
}

async function verifySession(secret, token) {
  if (!secret || typeof token !== 'string' || !HASHES.length) return false;
  const parts = token.split('.');
  if (parts.length !== 2) return false;
  const [expStr, hmac] = parts;
  if (!/^\d+$/.test(expStr) || !/^[0-9a-f]{64}$/i.test(hmac)) return false;
  const exp = Number(expStr);
  if (!Number.isSafeInteger(exp) || exp <= Math.floor(Date.now() / 1000)) return false;
  const normHmac = hmac.toLowerCase();
  let ok = false;
  for (const h of HASHES) {
    const expected = await signSession(secret, expStr, h);
    if (ctEqual(normHmac, expected)) ok = true;
  }
  return ok;
}

function buildSetCookie(token, isHttps) {
  return `genealogy=${token}; HttpOnly; SameSite=Lax; Path=/; Max-Age=${SESSION_TTL}${isHttps ? '; Secure' : ''}`;
}

function buildClearCookie(isHttps) {
  return `genealogy=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax${isHttps ? '; Secure' : ''}`;
}

async function checkRateLimit(request, env) {
  if (!env?.LOGIN_ATTEMPTS) return true;
  const ip = request.headers.get('cf-connecting-ip') || 'unknown';
  const { success } = await env.LOGIN_ATTEMPTS.limit({ key: ip });
  return Boolean(success);
}

function rateLimitedResponse() {
  return new Response('Too many sign-in attempts. Please try again in a minute.', {
    status: 429,
    headers: {
      ...SECURITY_HEADERS,
      'content-type': 'text/plain; charset=utf-8',
      'cache-control': 'no-store',
      'retry-after': '60',
      'x-robots-tag': ROBOTS,
    },
  });
}

async function loginPageResponse(url, env, extraHeaders = {}) {
  // Cloudflare serves /login.html as /login (redirect) – fetch the page directly.
  const login = await env.ASSETS.fetch(new Request(new URL('/login', url)));
  return new Response(await login.text(), {
    status: 401,
    headers: {
      ...SECURITY_HEADERS,
      'content-type': 'text/html; charset=utf-8',
      'cache-control': 'no-store',
      'x-robots-tag': ROBOTS,
      ...extraHeaders,
    },
  });
}

async function asset(request, env, extra = {}) {
  const res = await env.ASSETS.fetch(request);
  const out = new Response(res.body, res);
  out.headers.set('X-Robots-Tag', ROBOTS);
  for (const [k, v] of Object.entries(SECURITY_HEADERS)) out.headers.set(k, v);
  const hasCacheControl = Object.keys(extra).some((k) => k.toLowerCase() === 'cache-control');
  if (!hasCacheControl) {
    const pathname = new URL(request.url).pathname;
    const ct = (out.headers.get('content-type') || '').toLowerCase();
    if (ct.includes('text/html')) {
      out.headers.set('Cache-Control', 'private, no-cache');
    } else if (pathname.startsWith('/_astro/')) {
      out.headers.set('Cache-Control', 'private, max-age=31536000, immutable');
    } else {
      out.headers.set('Cache-Control', 'private, max-age=3600');
    }
  }
  for (const [k, v] of Object.entries(extra)) out.headers.set(k, v);
  return out;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const isHttps = url.protocol === 'https:';
    const secret = (env && env.SESSION_SECRET) || WORKER_SECRET;

    if (url.pathname === '/login' && request.method === 'POST') {
      const origin = request.headers.get('origin');
      if (origin && origin !== url.origin) {
        return new Response('Forbidden', {
          status: 403,
          headers: { ...SECURITY_HEADERS, 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store', 'x-robots-tag': ROBOTS },
        });
      }
      // Cloudflare rate limiter (wrangler.jsonc -> ratelimits) always runs BEFORE password verification,
      // so even a valid guess is rejected once the limit is exceeded.
      if (!(await checkRateLimit(request, env))) return rateLimitedResponse();
      let body = null;
      try {
        body = await request.json();
      } catch {
        body = null;
      }
      const matched = matchHash(body?.hash);
      if (!matched || !secret) {
        return new Response('Unauthorized', {
          status: 401,
          headers: { ...SECURITY_HEADERS, 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store', 'x-robots-tag': ROBOTS },
        });
      }
      const exp = Math.floor(Date.now() / 1000) + SESSION_TTL;
      const sig = await signSession(secret, String(exp), matched);
      const token = `${exp}.${sig}`;
      return new Response(null, {
        status: 204,
        headers: {
          ...SECURITY_HEADERS,
          'cache-control': 'no-store',
          'x-robots-tag': ROBOTS,
          'set-cookie': buildSetCookie(token, isHttps),
        },
      });
    }

    if (url.pathname === '/login' || url.pathname === '/login.html') {
      if (request.method === 'GET' || request.method === 'HEAD') {
        return asset(request, env, { 'Cache-Control': 'no-store' });
      }
      return new Response('Method Not Allowed', {
        status: 405,
        headers: {
          ...SECURITY_HEADERS,
          'allow': url.pathname === '/login' ? 'GET, HEAD, POST' : 'GET, HEAD',
          'content-type': 'text/plain; charset=utf-8',
          'cache-control': 'no-store',
          'x-robots-tag': ROBOTS,
        },
      });
    }

    if (OPEN) return asset(request, env);

    const c = cookie(request, 'genealogy');
    if (c) {
      if (c.includes('.')) {
        if (await verifySession(secret, c)) return asset(request, env);
        if (!(await checkRateLimit(request, env))) return rateLimitedResponse();
        return loginPageResponse(url, env, { 'set-cookie': buildClearCookie(isHttps) });
      }
      // Legacy unsigned cookie (64 hex chars): rate-limit first (against brute-force over GET),
      // then silently migrate to a signed HttpOnly cookie on match.
      if (!(await checkRateLimit(request, env))) return rateLimitedResponse();
      const matched = matchHash(c);
      if (matched && secret) {
        const exp = Math.floor(Date.now() / 1000) + SESSION_TTL;
        const sig = await signSession(secret, String(exp), matched);
        const token = `${exp}.${sig}`;
        return asset(request, env, { 'Set-Cookie': buildSetCookie(token, isHttps) });
      }
      return loginPageResponse(url, env, { 'set-cookie': buildClearCookie(isHttps) });
    }

    return loginPageResponse(url, env);
  },
};
