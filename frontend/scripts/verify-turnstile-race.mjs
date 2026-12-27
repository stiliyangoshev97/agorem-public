/**
 * @fileoverview Regression harness for the Turnstile token race (fixed in 0.150.11).
 *
 * The bug: every `useTurnstile` surface read `turnstile.token` synchronously at submit time. Cloudflare's
 * script loads and solves asynchronously, so a submit that beat it sent `turnstile_token: null`, and
 * `core/turnstile.py:verify_turnstile` answers 403 "Bot check required" when (and only when) the token is
 * absent. A real person saw a bot-check rejection with no challenge ever shown, and it "started working"
 * a few seconds later once the widget had solved.
 *
 * The fix: `useTurnstile().getToken()` resolves once the widget has solved (or null after a timeout), so
 * the action WAITS instead of sending a token-less request.
 *
 * This harness drives the real login form in a real browser against a stubbed API whose /login/request
 * mirrors the backend contract exactly (403 iff the token is absent). It asserts:
 *   1. A submit 150ms after load still sends a token and succeeds (the race is gone).
 *   2. The submit button is disabled while the check resolves (no double-send).
 *   3. With Cloudflare unreachable, NO request is sent, a calm toast appears, and the typed email survives.
 *
 * Requires the dev server on :5173 and a site key. Cloudflare's public always-pass test key works:
 *   cd frontend
 *   echo 'VITE_TURNSTILE_SITE_KEY=1x00000000000000000000AA' > .env.local   # gitignored
 *   npm run dev
 *   node scripts/verify-turnstile-race.mjs
 *   rm .env.local                                                          # restore your real key
 *
 * Exits non-zero on any failure.
 */
import { chromium } from 'playwright';

const BASE = process.env.SHOT_BASE ?? 'http://localhost:5173';
const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
const SITE = {
  is_operator: false,
  announcement: { active: false, message: '' },
  maintenance: { active: false, message: '' },
  social: { facebook: null, x: null, linkedin: null },
};

const failures = [];
const check = (name, ok, detail) => {
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? `  (${detail})` : ''}`);
  if (!ok) failures.push(name);
};

/** Drive the login form once. `cfBlocked` simulates Cloudflare being unreachable. */
async function login(browser, { cfBlocked = false, clickAfterMs }) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await page.addInitScript(() => localStorage.setItem('agorem_cookie_notice_v1', '1'));

  let sent = null;
  await page.route(/^https?:\/\/[^/]+\/api\//, (route) => {
    const { pathname } = new URL(route.request().url());
    if (pathname.endsWith('/api/site/config')) return route.fulfill(json(SITE));
    if (pathname.endsWith('/api/account/me'))
      return route.fulfill({ status: 401, contentType: 'application/json', body: JSON.stringify({ error: 'not_authenticated', detail: 'No session' }) });
    if (pathname.endsWith('/api/auth/login/request')) {
      sent = JSON.parse(route.request().postData() ?? '{}');
      // Exactly what core/turnstile.py does: a missing token is 403 "Bot check required".
      if (!sent.turnstile_token)
        return route.fulfill({ status: 403, contentType: 'application/json', body: JSON.stringify({ error: 'forbidden', detail: 'Bot check required' }) });
      return route.fulfill({ status: 204, body: '' });
    }
    return route.fulfill(json({}));
  });
  if (cfBlocked) await page.route(/challenges\.cloudflare\.com/, (route) => route.abort());

  await page.goto(`${BASE}/login`, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await page.fill('#email', 'marco@example.com');
  await page.waitForTimeout(clickAfterMs);

  const button = page.getByRole('button', { name: 'Send the code' });
  await button.click();
  await page.waitForTimeout(300);
  const disabledWhileWaiting = await button.isDisabled().catch(() => false);

  return { page, button, disabledWhileWaiting, sent: () => sent };
}

const browser = await chromium.launch();
try {
  // 1. The race itself: submit before the widget has solved.
  {
    const r = await login(browser, { clickAfterMs: 150 });
    await r.page.locator('input[inputmode="numeric"]').first().waitFor({ state: 'visible', timeout: 20000 }).catch(() => {});
    const body = r.sent();
    check('early submit still sends a token', Boolean(body?.turnstile_token), body ? `token_sent=${body.turnstile_token ? 'present' : 'NULL'}` : 'no request');
    check('early submit reaches the code step', (await r.page.locator('input[inputmode="numeric"]').count()) > 0);
    check('button is disabled while the check resolves', r.disabledWhileWaiting === true);
    await r.page.close();
  }

  // 2. Cloudflare unreachable: refuse locally, never send a request the server would reject.
  {
    const r = await login(browser, { cfBlocked: true, clickAfterMs: 150 });
    await r.page.locator('[data-sonner-toast]').first().waitFor({ state: 'visible', timeout: 20000 }).catch(() => {});
    const toast = await r.page.locator('[data-sonner-toast]').first().innerText().catch(() => '');
    check('no request is sent when the check cannot run', r.sent() === null, r.sent() ? 'a request went out' : 'held back');
    check('a calm failure toast is shown', toast.includes('We could not finish the security check'), JSON.stringify(toast.trim()));
    check('the typed email survives the failure', (await r.page.inputValue('#email')) === 'marco@example.com');
    await r.page.close();
  }
} finally {
  await browser.close();
}

if (failures.length) {
  console.error(`\n${failures.length} check(s) failed: ${failures.join(', ')}`);
  process.exit(1);
}
console.log('\nAll checks passed.');
