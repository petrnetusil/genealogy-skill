// Unit tests for the Cloudflare Worker sign-in gate (cloudflare/worker.template.js).
import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const WEB = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const TPL = fs.readFileSync(path.join(WEB, 'cloudflare/worker.template.js'), 'utf8');

const sha256 = (s) => crypto.createHash('sha256').update(s, 'utf8').digest('hex');
const H1 = sha256('genealogy:blacksmith');
const H2 = sha256('genealogy:smith');
const WRONG = sha256('genealogy:wronganswer');
const SECRET = 'a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90';

async function loadWorker({ hashes = [H1, H2], secret = SECRET, open = false } = {}) {
  const src = TPL
    .replace('{{HASHES}}', JSON.stringify(hashes))
    .replace('{{WORKER_SECRET}}', secret)
    .replace('{{OPEN}}', String(open));
  const url = `data:text/javascript;base64,${Buffer.from(src, 'utf8').toString('base64')}`;
  return (await import(url)).default;
}

function makeEnv({ limitRemaining = 10, sessionSecret } = {}) {
  let left = limitRemaining;
  const limitCalls = [];
  const env = {
    ASSETS: {
      async fetch(req) {
        const p = new URL(req.url).pathname;
        if (p === '/login' || p === '/login.html') {
          return new Response('<html><body>Sign in</body></html>', {
            status: 200,
            headers: { 'content-type': 'text/html; charset=utf-8' },
          });
        }
        if (p.startsWith('/_astro/')) {
          return new Response('console.log(1);', {
            status: 200,
            headers: { 'content-type': 'application/javascript; charset=utf-8' },
          });
        }
        if (p.startsWith('/img/')) {
          return new Response(new Uint8Array([0xff, 0xd8, 0xff]), {
            status: 200,
            headers: { 'content-type': 'image/jpeg' },
          });
        }
        return new Response('<html><body>Family Tree</body></html>', {
          status: 200,
          headers: { 'content-type': 'text/html; charset=utf-8' },
        });
      },
    },
    LOGIN_ATTEMPTS: {
      async limit({ key }) {
        limitCalls.push(key);
        if (left <= 0) return { success: false };
        left -= 1;
        return { success: true };
      },
    },
  };
  if (sessionSecret !== undefined) env.SESSION_SECRET = sessionSecret;
  return { env, limitCalls };
}

function extractCookieValue(setCookie) {
  assert.ok(setCookie, 'missing Set-Cookie header');
  const m = setCookie.match(/^genealogy=([^;]+)/);
  assert.ok(m, `unexpected Set-Cookie format: ${setCookie}`);
  return m[1];
}

test('GET / without cookie -> 401 login page, no-store, and security headers', async () => {
  const worker = await loadWorker();
  const { env, limitCalls } = makeEnv();
  const res = await worker.fetch(new Request('https://family.example.org/'), env);
  assert.equal(res.status, 401);
  assert.equal(res.headers.get('cache-control'), 'no-store');
  assert.equal(res.headers.get('x-frame-options'), 'DENY');
  assert.equal(res.headers.get('x-content-type-options'), 'nosniff');
  assert.equal(res.headers.get('referrer-policy'), 'strict-origin-when-cross-origin');
  assert.equal(res.headers.get('cross-origin-opener-policy'), 'same-origin');
  assert.ok((res.headers.get('strict-transport-security') || '').includes('max-age=31536000'));
  assert.ok((res.headers.get('content-security-policy') || '').includes('wasm-unsafe-eval'));
  assert.equal(res.headers.get('x-robots-tag'), 'noindex, nofollow');
  assert.ok((await res.text()).includes('Sign in'));
  assert.equal(limitCalls.length, 0);
});

test('GET and HEAD /login return 200 no-store; DELETE returns 405', async () => {
  const worker = await loadWorker();
  const { env } = makeEnv();
  for (const method of ['GET', 'HEAD']) {
    const res = await worker.fetch(new Request('https://family.example.org/login', { method }), env);
    assert.equal(res.status, 200, method);
    assert.equal(res.headers.get('cache-control'), 'no-store');
  }
  const del = await worker.fetch(new Request('https://family.example.org/login', { method: 'DELETE' }), env);
  assert.equal(del.status, 405);
});

test('POST /login with foreign Origin -> 403 (CSRF protection)', async () => {
  const worker = await loadWorker();
  const { env, limitCalls } = makeEnv();
  const res = await worker.fetch(new Request('https://family.example.org/login', {
    method: 'POST',
    headers: { 'content-type': 'application/json', origin: 'https://attacker.example' },
    body: JSON.stringify({ hash: H1 }),
  }), env);
  assert.equal(res.status, 403);
  assert.equal(res.headers.get('cache-control'), 'no-store');
  assert.equal(limitCalls.length, 0);
});

test('POST /login with wrong hash -> 401 and counts against LOGIN_ATTEMPTS', async () => {
  const worker = await loadWorker();
  const { env, limitCalls } = makeEnv();
  const res = await worker.fetch(new Request('https://family.example.org/login', {
    method: 'POST',
    headers: { 'content-type': 'application/json', origin: 'https://family.example.org', 'cf-connecting-ip': '1.2.3.4' },
    body: JSON.stringify({ hash: WRONG }),
  }), env);
  assert.equal(res.status, 401);
  assert.equal(res.headers.get('cache-control'), 'no-store');
  assert.equal(res.headers.get('set-cookie'), null);
  assert.deepEqual(limitCalls, ['1.2.3.4']);
});

test('POST /login when LOGIN_ATTEMPTS exhausted -> 429 even for a VALID hash', async () => {
  const worker = await loadWorker();
  const { env, limitCalls } = makeEnv({ limitRemaining: 0 });
  const res = await worker.fetch(new Request('https://family.example.org/login', {
    method: 'POST',
    headers: { 'content-type': 'application/json', origin: 'https://family.example.org', 'cf-connecting-ip': '5.6.7.8' },
    body: JSON.stringify({ hash: H1 }),
  }), env);
  assert.equal(res.status, 429);
  assert.equal(res.headers.get('retry-after'), '60');
  assert.equal(res.headers.get('cache-control'), 'no-store');
  assert.equal(res.headers.get('set-cookie'), null);
  assert.deepEqual(limitCalls, ['5.6.7.8']);
});

test('POST /login with valid hash (both answers) -> 204 + HttpOnly HMAC cookie', async () => {
  const worker = await loadWorker();
  for (const [label, hash, proto] of [['1st answer https', H1, 'https'], ['2nd answer http', H2, 'http']]) {
    const { env } = makeEnv();
    const res = await worker.fetch(new Request(`${proto}://family.example.org/login`, {
      method: 'POST',
      headers: { 'content-type': 'application/json', origin: `${proto}://family.example.org` },
      body: JSON.stringify({ hash }),
    }), env);
    assert.equal(res.status, 204, label);
    assert.equal(res.headers.get('cache-control'), 'no-store');
    const sc = res.headers.get('set-cookie');
    assert.ok(sc, label);
    assert.match(sc, /^genealogy=\d+\.[0-9a-f]{64};/);
    assert.ok(sc.includes('HttpOnly'), sc);
    assert.ok(sc.includes('SameSite=Lax'), sc);
    assert.ok(sc.includes('Path=/'), sc);
    assert.ok(sc.includes('Max-Age=31536000'), sc);
    assert.equal(sc.includes('Secure'), proto === 'https', sc);
  }
});

test('GET / and static assets with valid HMAC cookie -> 200 (0 rate-limit calls) and private Cache-Control', async () => {
  const worker = await loadWorker();
  const { env, limitCalls } = makeEnv();
  const loginRes = await worker.fetch(new Request('https://family.example.org/login', {
    method: 'POST',
    headers: { 'content-type': 'application/json', origin: 'https://family.example.org' },
    body: JSON.stringify({ hash: H2 }),
  }), env);
  assert.equal(loginRes.status, 204);
  const token = extractCookieValue(loginRes.headers.get('set-cookie'));
  limitCalls.length = 0;

  const htmlRes = await worker.fetch(new Request('https://family.example.org/', {
    headers: { cookie: `genealogy=${token}` },
  }), env);
  assert.equal(htmlRes.status, 200);
  assert.equal(htmlRes.headers.get('cache-control'), 'private, no-cache');
  assert.equal(limitCalls.length, 0);

  const astroRes = await worker.fetch(new Request('https://family.example.org/_astro/app.js', {
    headers: { cookie: `genealogy=${token}` },
  }), env);
  assert.equal(astroRes.status, 200);
  assert.equal(astroRes.headers.get('cache-control'), 'private, max-age=31536000, immutable');

  const imgRes = await worker.fetch(new Request('https://family.example.org/img/a.jpg', {
    headers: { cookie: `genealogy=${token}` },
  }), env);
  assert.equal(imgRes.status, 200);
  assert.equal(imgRes.headers.get('cache-control'), 'private, max-age=3600');
  assert.equal(limitCalls.length, 0);
});

test('GET / with invalid or expired HMAC cookie -> rate limit, 401, and clears cookie', async () => {
  const worker = await loadWorker();
  const { env, limitCalls } = makeEnv();
  const pastExp = Math.floor(Date.now() / 1000) - 10;
  const expired = `${pastExp}.${'0'.repeat(64)}`;
  const res = await worker.fetch(new Request('https://family.example.org/', {
    headers: { cookie: `genealogy=${expired}` },
  }), env);
  assert.equal(res.status, 401);
  assert.equal(limitCalls.length, 1);
  const sc = res.headers.get('set-cookie');
  assert.ok(sc && sc.includes('genealogy=;') && sc.includes('Max-Age=0') && sc.includes('HttpOnly') && sc.includes('SameSite=Lax'), sc);
});

test('silent migration of legacy 64-hex cookie: rate-limited -> 200 + HttpOnly upgrade; next GET skips rate limit', async () => {
  const worker = await loadWorker();
  const { env, limitCalls } = makeEnv();
  const res1 = await worker.fetch(new Request('https://family.example.org/', {
    headers: { cookie: `genealogy=${H1}`, 'cf-connecting-ip': '9.9.9.9' },
  }), env);
  assert.equal(res1.status, 200);
  assert.equal(res1.headers.get('cache-control'), 'private, no-cache');
  assert.deepEqual(limitCalls, ['9.9.9.9']);
  const upgraded = extractCookieValue(res1.headers.get('set-cookie'));
  assert.match(upgraded, /^\d+\.[0-9a-f]{64}$/);
  assert.ok(res1.headers.get('set-cookie').includes('HttpOnly'));

  const res2 = await worker.fetch(new Request('https://family.example.org/', {
    headers: { cookie: `genealogy=${upgraded}`, 'cf-connecting-ip': '9.9.9.9' },
  }), env);
  assert.equal(res2.status, 200);
  assert.equal(res2.headers.get('set-cookie'), null);
  assert.equal(limitCalls.length, 1);
});

test('legacy 64-hex cookie brute-force is blocked with 429 after LOGIN_ATTEMPTS exhausted', async () => {
  const worker = await loadWorker();
  const { env, limitCalls } = makeEnv({ limitRemaining: 1 });

  const bad = await worker.fetch(new Request('https://family.example.org/', {
    headers: { cookie: `genealogy=${WRONG}`, 'cf-connecting-ip': '10.0.0.1' },
  }), env);
  assert.equal(bad.status, 401);
  assert.ok(bad.headers.get('set-cookie')?.includes('Max-Age=0'));

  const blocked = await worker.fetch(new Request('https://family.example.org/', {
    headers: { cookie: `genealogy=${H1}`, 'cf-connecting-ip': '10.0.0.1' },
  }), env);
  assert.equal(blocked.status, 429);
  assert.equal(blocked.headers.get('retry-after'), '60');
  assert.equal(limitCalls.length, 2);
});

test('env.SESSION_SECRET overrides WORKER_SECRET and OPEN=true allows unauthenticated access', async () => {
  const worker = await loadWorker();
  const { env: envA } = makeEnv({ sessionSecret: 'secret-from-env-override-1234567890' });
  const loginRes = await worker.fetch(new Request('https://family.example.org/login', {
    method: 'POST',
    headers: { 'content-type': 'application/json', origin: 'https://family.example.org' },
    body: JSON.stringify({ hash: H1 }),
  }), envA);
  const tokenA = extractCookieValue(loginRes.headers.get('set-cookie'));

  const ok = await worker.fetch(new Request('https://family.example.org/', { headers: { cookie: `genealogy=${tokenA}` } }), envA);
  assert.equal(ok.status, 200);
  const { env: envB } = makeEnv();
  const fail = await worker.fetch(new Request('https://family.example.org/', { headers: { cookie: `genealogy=${tokenA}` } }), envB);
  assert.equal(fail.status, 401);

  const openWorker = await loadWorker({ hashes: [], secret: '', open: true });
  const openRes = await openWorker.fetch(new Request('https://family.example.org/'), envB);
  assert.equal(openRes.status, 200);
  assert.equal(openRes.headers.get('cache-control'), 'private, no-cache');
});
