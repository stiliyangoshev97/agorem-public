/**
 * @fileoverview Sentry initialisation. This file must be the FIRST import in `main.tsx`, before React and
 * before any app code, so the SDK is armed before anything can throw.
 *
 * What Agorem sends to Sentry is deliberately narrow. `dataCollection` is passed in FULL, and that is
 * load-bearing: `resolveDataCollectionOptions` swaps the base from "derive it from sendDefaultPii" to an
 * all-true DEFAULTS object the moment `dataCollection` is present, so any category left unnamed silently
 * opts IN. Naming five of the eight would have been worse than naming none.
 *
 * The category that matters most is `httpBodies`. Left on, it would ship the bodies of `POST
 * /ai-agreements/scan` (a contract), `POST /ai-agreements/evaluations/:id/sign` (a signature PNG and the
 * signer's full name), `POST /diagnostic/answer` (what an owner types about his business), and `POST
 * /knowledge-assistant/ask`. None of that is ours to send to a third party.
 *
 * `userInfo: false` is what keeps the IP out: the browser client only registers `addAutoIpAddressToSession`
 * when `userInfo` is truthy, so the event carries `settings.infer_ip: "never"` and ingest has nothing to fill.
 *
 * There is deliberately NO Session Replay. A replay envelope carries the page URL verbatim, in the replay
 * event and again in the rrweb recording, and no SDK hook can rewrite it (`beforeSend` never sees a replay).
 * `/ask/<token>` is a bearer credential for a Knowledge Assistant room, so any crash on a room page would
 * have handed that credential to a third party. Errors and traces are scrubbed below; a replay could not be.
 *
 * The SDK disables itself when `dsn` is empty, so a missing `VITE_SENTRY_DSN` is a no-op, not a crash. Note
 * the CSP in `vercel.json` must allow the ingest host in `connect-src`, or every event is silently dropped
 * by the browser before it leaves the page. `npm run verify:sentry` proves both halves of that.
 */
import * as Sentry from '@sentry/react';

/** Where the API lives. Trace headers (`sentry-trace`, `baggage`) are attached only to these origins. */
const API_ORIGINS = [
  'localhost',
  /^https:\/\/api\.example\.com/,
];

const isProduction = import.meta.env.PROD;

/** URL segments that are credentials rather than identifiers. `/ask/<token>` is a bearer token for a Knowledge
 * Assistant room: whoever holds it can question the assistant. `/sign/<id>` addresses an agreement awaiting a
 * signature. `dataCollection.queryParams` does NOT reach any of these: the browser SDK reports `request.url`,
 * the transaction name, and every xhr breadcrumb URL verbatim, query string and all. Verified by probe. */
const CREDENTIAL_PATHS: Array<[RegExp, string]> = [
  [/\/ask\/[^/?#]+/g, '/ask/[redacted]'],
  [/\/sign\/[^/?#]+/g, '/sign/[redacted]'],
];

/** Drop the query and hash outright (nothing there helps debugging), then redact credential path segments. */
const scrubUrl = (value: string): string => {
  let out = value.split('#')[0].split('?')[0];
  for (const [pattern, replacement] of CREDENTIAL_PATHS) out = out.replace(pattern, replacement);
  return out;
};

/** Runs on every error and every transaction before it leaves the browser. */
const scrubEvent = <T extends Sentry.Event>(event: T): T => {
  if (event.request?.url) event.request.url = scrubUrl(event.request.url);
  if (event.transaction) event.transaction = scrubUrl(event.transaction);
  for (const crumb of event.breadcrumbs ?? []) {
    if (typeof crumb.data?.url === 'string') crumb.data.url = scrubUrl(crumb.data.url);
  }
  for (const span of event.spans ?? []) {
    if (span.description) span.description = scrubUrl(span.description);
    for (const [key, value] of Object.entries(span.data ?? {})) {
      if (typeof value === 'string' && value.includes('/')) span.data[key] = scrubUrl(value);
    }
  }
  return event;
};

Sentry.init({
  dsn: import.meta.env.VITE_SENTRY_DSN,
  environment: import.meta.env.MODE,
  release: import.meta.env.VITE_APP_VERSION,

  // Every category named, none left to a permissive default. Agorem holds contracts, signatures, and what a
  // business owner says about his business; a crash report is not a reason to hand any of it to a third party.
  dataCollection: {
    userInfo: false, // no user id, email, or IP: login is an email address, so the email IS the identity
    cookies: false,
    httpHeaders: { request: false, response: false }, // the request header is a bearer token
    queryParams: false, // server-side request data only; the browser URL is scrubbed in `scrubEvent` instead
    httpBodies: [], // contract text, signature PNGs, diagnostic answers
    genAI: { inputs: false, outputs: false }, // no consumer in the browser bundle today; false so adding one is safe
    stackFrameVariables: false, // inert here, but a server SDK would attach every local: contract text, tokens
    frameContextLines: 5, // the SDK default, kept: these are lines of OUR minified bundle, not anyone's data
  },

  integrations: [Sentry.browserTracingIntegration()],

  tracesSampleRate: isProduction ? 0.2 : 1.0,
  tracePropagationTargets: API_ORIGINS,

  enableLogs: false, // console output on this app can carry user text

  beforeSend: scrubEvent,
  beforeSendTransaction: scrubEvent,
});
