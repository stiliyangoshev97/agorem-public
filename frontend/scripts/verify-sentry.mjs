/**
 * @fileoverview Regression harness: Sentry can actually send under the REAL production CSP, and what it sends
 * carries no credential and no identity.
 *
 * Two silent failures are guarded here, and both were real.
 *
 * 1. Nothing arrives. `Sentry.init()` succeeds, the app looks fine, and the browser drops every event because
 *    `connect-src` in `vercel.json` does not name the ingest host. The dashboard just stays empty for a month.
 *
 * 2. Too much arrives. The browser SDK puts the page URL in `request.url`, in the transaction name, and in
 *    every xhr breadcrumb, verbatim, query string included. `/ask/<token>` is a bearer credential for a
 *    Knowledge Assistant room, so a crash on a room page would hand that credential to a third party.
 *    `dataCollection.queryParams` does not touch any of it; `beforeSend` in `src/instrument.ts` does.
 *    (Session Replay could not be scrubbed at all, which is why the app no longer loads it. A `replay_event`
 *    envelope reaching ingest is therefore a regression in its own right, and is checked below.)
 *
 * So this loads the real app in a real browser at a URL that carries a fake credential, stamps the CSP
 * straight out of `vercel.json` onto the document response (the preview server sends none), triggers an
 * uncaught error, and asserts on the exact bytes addressed to ingest. Run `--legacy-csp` to prove the harness
 * catches the pre-Sentry policy: it must fail there, or it is testing nothing.
 *
 * It runs against the BUILT app, not the dev server: `@vitejs/plugin-react` injects an inline react-refresh
 * preamble in dev, which trips `script-src` and would make the "nothing else was blocked" check meaningless.
 * The production HTML has no inline script (the two `application/ld+json` blocks are data, not script).
 *
 * Usage (the DSN below is a dummy key against a placeholder ingest host. Swap in your own host here and in
 * `vercel.json` together, so the CSP host is exercised exactly):
 *   VITE_SENTRY_DSN="https://probe0000000000000000000000000000@o0000000000000000.ingest.de.sentry.io/1" \
 *     npm run build && npm run preview
 *   node scripts/verify-sentry.mjs [--legacy-csp]
 */
import { chromium } from 'playwright';
import { readFileSync } from 'node:fs';

const BASE = process.env.SHOT_BASE ?? 'http://localhost:4173';
const LEGACY = process.argv.includes('--legacy-csp');

/** The ingest host (a placeholder in this copy). The CSP allows exactly this, not a wildcard, so the harness
 * must probe exactly this. The build under test uses a DUMMY public key, and the requests are intercepted below
 * and never leave the machine. */
const INGEST_HOST = 'o0000000000000000.ingest.de.sentry.io';
const PROBE_DSN = `https://probe0000000000000000000000000000@${INGEST_HOST}/1`;

/** A stand-in for a Knowledge Assistant room token and for anything riding in a query string. Neither string
 * may appear in a single byte sent to Sentry. */
const PROBE_TOKEN = 'ROOMTOKENMUSTNOTLEAK';
const PROBE_QUERY = 'QUERYMUSTNOTLEAK';
const PROBE_PATH = `/ask/${PROBE_TOKEN}?t=${PROBE_QUERY}`;

/** The live policy, read from the file that ships it, so this test cannot drift from production. */
const vercel = JSON.parse(readFileSync(new URL('../vercel.json', import.meta.url), 'utf8'));
const LIVE_CSP = vercel.headers[0].headers.find((h) => h.key === 'Content-Security-Policy').value;

/** The policy as it stood before Sentry: no ingest host in connect-src. Used only to falsify the harness. */
const LEGACY_CSP = LIVE_CSP.replace(` https://${INGEST_HOST}`, '');
if (LEGACY_CSP.includes(INGEST_HOST)) throw new Error('the legacy CSP still names the ingest host: it would falsify nothing');

const CSP = LEGACY ? LEGACY_CSP : LIVE_CSP;

const failures = [];
const check = (name, ok, detail = '') => {
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? `  ${detail}` : ''}`);
  if (!ok) failures.push(name);
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

console.log(`CSP under test: ${LEGACY ? 'LEGACY (pre-Sentry, must fail)' : 'LIVE (vercel.json)'}`);
console.log(`  connect-src names the ingest host : ${CSP.includes(INGEST_HOST)}`);
console.log(`  probe URL                         : ${PROBE_PATH}`);
console.log(`  probe DSN                         : ${PROBE_DSN.replace(/\/\/[^@]+@/, '//<key>@')}\n`);

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });

  // Collect CSP violations the way the browser reports them to the page.
  await page.addInitScript(() => {
    window.__cspViolations = [];
    document.addEventListener('securitypolicyviolation', (e) => {
      window.__cspViolations.push({ directive: e.effectiveDirective || e.violatedDirective, blocked: e.blockedURI });
    });
    localStorage.setItem('agorem_locale', 'en');
    localStorage.setItem('agorem_cookie_notice_v1', '1');
  });

  // The preview server sends no CSP. Stamp the production one onto the document so the browser enforces it.
  await page.route(`${BASE}/**`, async (route) => {
    if (route.request().resourceType() !== 'document') return route.fallback();
    const response = await route.fetch();
    await route.fulfill({ response, headers: { ...response.headers(), 'content-security-policy': CSP } });
  });

  // Stand in for Sentry's ingest so nothing leaves the machine. A request reaching here proves CSP allowed it.
  // Bodies are kept: the Privacy Policy makes a promise about what an event may carry, so assert on the bytes.
  const envelopes = [];
  const bodies = [];
  await page.route(`**://${INGEST_HOST}/**`, async (route) => {
    const request = route.request();
    envelopes.push(new URL(request.url()).pathname);
    let body = request.postData();
    if (body == null) {
      const buffer = request.postDataBuffer();
      body = buffer ? buffer.toString('latin1') : ''; // replay envelopes are binary; latin1 keeps bytes searchable
    }
    if (body) bodies.push(body);
    await route.fulfill({ status: 200, contentType: 'application/json', body: '{}' });
  });

  await page.goto(`${BASE}${PROBE_PATH}`, { waitUntil: 'load', timeout: 20000 });
  await sleep(1500); // page-load transaction

  // An uncaught error is what the SDK's global handler exists for.
  await page.evaluate(() => setTimeout(() => { throw new Error('sentry-verify-probe'); }, 0));
  await sleep(4000); // envelopes are batched, not synchronous

  const violations = await page.evaluate(() => window.__cspViolations);
  const connectBlocked = violations.filter((v) => v.directive === 'connect-src' && v.blocked.includes('sentry'));
  const sent = bodies.join('\n');

  if (LEGACY) {
    check('LEGACY: the old CSP blocks Sentry entirely (no envelope reaches ingest)', envelopes.length === 0, `${envelopes.length} envelope(s)`);
    check('LEGACY: the browser reports a connect-src violation for sentry', connectBlocked.length > 0, `${connectBlocked.length} violation(s)`);
  } else {
    check('an envelope reached the Sentry ingest host', envelopes.length > 0, `${envelopes.length} request(s): ${envelopes.join(', ')}`);
    check('no connect-src violation for the ingest host', connectBlocked.length === 0, connectBlocked.map((v) => v.blocked).join(', '));
    check('nothing else in the page was blocked by the CSP', violations.length === 0, violations.map((v) => `${v.directive}:${v.blocked}`).join(' | '));

    // The room token is a bearer credential. Not one byte of it may reach a third party, from any envelope.
    check('no room token in anything sent to Sentry', !sent.includes(PROBE_TOKEN), sent.includes(PROBE_TOKEN) ? 'LEAKED the room token' : `${bodies.length} envelope body/bodies scanned`);
    check('no query string in anything sent to Sentry', !sent.includes(PROBE_QUERY), sent.includes(PROBE_QUERY) ? 'LEAKED the query string' : '');

    // Session Replay is deliberately absent: its envelope carries the URL and no hook can rewrite it.
    check('no Session Replay envelope was sent', !sent.includes('replay_event'), sent.includes('replay_event') ? 'a replay envelope reached ingest' : '');

    // `userInfo: false` must reach ingest as an explicit instruction, not merely as an omission.
    check('the event tells ingest never to infer the IP', sent.includes('"infer_ip":"never"'), sent.includes('"infer_ip":"auto"') ? 'LEAKED: infer_ip is "auto"' : '');

    // Identity, cookies, and the bearer token must never appear.
    const leaks = ['ip_address', '{{auto}}', 'Cookie', 'Authorization'].filter((token) => sent.includes(token));
    check('no identity, cookie, or auth header in the event', leaks.length === 0, leaks.length ? `LEAKED: ${leaks.join(', ')}` : '');
  }

  await page.close();
} finally {
  await browser.close();
}

console.log(failures.length ? `\n${failures.length} FAILED: ${failures.join(', ')}` : '\nall checks passed');
process.exit(failures.length ? 1 : 0);
