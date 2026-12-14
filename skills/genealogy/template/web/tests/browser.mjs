// Safe Chromium launcher for browser tests so a sandbox failure never hangs the test runner.
// Always launch Chromium BEFORE starting the local HTTP server, and abort after LIMIT_MS with a clear error.

export const LIMIT_MS = 30000;
export const ERROR_MSG = 'Chromium failed to launch – browser tests cannot run inside a restricted sandbox; run them outside the sandbox or in a local terminal';

export async function launchChromium(chromium, { limitMs = LIMIT_MS } = {}) {
  let timer;
  const limit = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(`${ERROR_MSG} (did not start within ${limitMs / 1000} s)`)), limitMs);
  });
  try {
    return await Promise.race([chromium.launch({ headless: true, timeout: limitMs }), limit]);
  } catch (e) {
    if (e.message.startsWith(ERROR_MSG)) throw e;
    throw new Error(`${ERROR_MSG}: ${e.message.split('\n')[0]}`);
  } finally {
    clearTimeout(timer);
  }
}
