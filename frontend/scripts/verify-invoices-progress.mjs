/**
 * @fileoverview Regression harness: the Invoices working bar must never move backwards.
 *
 * The reported bug: on Invoices to Spreadsheet only, the loading bar "starts, then goes to the beginning and
 * starts again". Cause: the page derived `expectedSeconds` from the POLLED batch, so it was `undefined` while
 * the first poll was in flight (WorkingState ran its unpaced trickle) and then became a number (WorkingState
 * switched to its paced clock, which starts at zero). The fill snapped back. It rewound a second time on each
 * later poll, because the estimate was `rows.length * 6` and `rows` grows as multi-row statements finish, so a
 * larger denominator shrank `elapsed / expected` again.
 *
 * This drives the REAL page with a stubbed API, shaped to reproduce exactly that timing: the first GET of the
 * batch is delayed, then successive polls return a growing row set. It samples the rendered width of the bar
 * and asserts the sequence is non-decreasing.
 *
 * Run against a dev server: `npm run dev` then `node scripts/verify-invoices-progress.mjs`.
 * Falsified against the pre-fix code, where it fails on the first rewind.
 */
import { chromium } from 'playwright';

const BASE = process.env.SHOT_BASE ?? 'http://localhost:5173';
const STACK_ID = '22222222-2222-2222-2222-222222222222';
const BATCH_ID = '33333333-3333-3333-3333-333333333333';

const FIRST_POLL_DELAY_MS = 1400; // long enough for the unpaced trickle to be clearly visible
const SAMPLE_MS = 100;
const SAMPLE_FOR_MS = 7000;
const TOLERANCE_PX = 0.75; // sub-pixel layout noise, not a rewind

const ME = {
  user: { id: '11111111-1111-1111-1111-111111111111', name: 'Marco Rossi', email: 'marco@example.com', locale: 'en', created_at: '2026-01-10T10:00:00Z' },
  wallet: { credits_balance: 220, allowance_credits: 320, allowance_period_end: '2026-07-01T00:00:00Z', spendable_credits: 540, subscription: { status: 'active', plan_credits: 1000, current_period_end: '2026-07-01T00:00:00Z', cancel_at_period_end: false } },
  agreements_count: 0,
};
const WALLET = { credits_balance: 220, allowance_credits: 320, allowance_period_end: '2026-07-01T00:00:00Z', spendable_credits: 540, subscription: { status: 'active', plan_credits: 1000, price_cents: 999, current_period_end: '2026-07-01T00:00:00Z', cancel_at_period_end: false } };
const PRODUCT = { slug: 'invoices-to-spreadsheet', title: 'Invoices to Spreadsheet', what: 'Drop in your invoices or receipts and they are read into a table you keep.', who: 'For anyone who turns invoices or receipts into spreadsheet rows by hand.', cost_credits: 3, input_schema: { fields: [] }, status: 'live', runnable: true, notice: null };
const CAPS = { batch_max_documents: 50, stacks_max: 40, rows_max: 20000, columns_max: 30, pdf_max_bytes: 10485760, image_max_bytes: 20971520 };
const COSTS = { read_credits: 3 };
const TEMPLATE = [
  { key: 'invoice_number', label: 'Invoice number', type: 'text' },
  { key: 'date', label: 'Date', type: 'date' },
  { key: 'vendor', label: 'Vendor', type: 'text' },
  { key: 'total', label: 'Total', type: 'currency' },
];
const STACKS = { stacks: [{ id: STACK_ID, name: 'June 2026', columns_count: 4, rows_count: 3, updated_at: '2026-06-20T10:00:00Z' }], caps: CAPS, costs: COSTS };
const BRIEF = { stack: { id: STACK_ID, name: 'June 2026', template: TEMPLATE, rows_count: 3 } };
const STACK_DETAIL = { stack: { id: STACK_ID, name: 'June 2026', template: TEMPLATE, rows: [], rows_total: 0, has_more: false, last_emailed: null } };
const VALIDATE = {
  batch_id: BATCH_ID,
  accepted: [
    { index: 0, filename: 'receipt-acme.jpg', kind: 'image' },
    { index: 1, filename: 'invoice-bolt.pdf', kind: 'pdf' },
  ],
  rejected: [],
  read_credits: 6,
  will_read_count: 2,
};
const READ = { reads: [{ id: 'b-1', filename: 'receipt-acme.jpg', status: 'running' }, { id: 'b-2', filename: 'invoice-bolt.pdf', status: 'running' }], charged_credits: 6, skipped_for_credits: 0 };

const readingRow = (readId, index, filename) => ({ read_id: readId, row_index: index, filename, status: 'running', values: {}, error: null });
/** Poll N of the batch while it reads: the row set GROWS, exactly as `_review_rows` does on the server. */
const readingPoll = (poll) => ({
  status: 'reading',
  candidate_columns: TEMPLATE,
  rows: [
    readingRow('b-1', 0, 'receipt-acme.jpg'),
    readingRow('b-2', 0, 'invoice-bolt.pdf'),
    // a multi-row statement resolves into more and more review lines as it completes
    ...Array.from({ length: poll * 3 }, (_, i) => readingRow('b-2', i + 1, 'invoice-bolt.pdf')),
  ],
  charged_credits: 6,
});

const json = (body) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
const API_RE = /^https?:\/\/[^/]+\/api\//;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let batchPolls = 0;

async function installRoutes(page) {
  await page.route(API_RE, async (route) => {
    const { pathname } = new URL(route.request().url());
    const method = route.request().method();
    if (pathname.endsWith('/me')) return route.fulfill(json(ME));
    if (pathname.endsWith('/api/credits/wallet')) return route.fulfill(json(WALLET));
    if (pathname.endsWith('/api/products/invoices-to-spreadsheet')) return route.fulfill(json(PRODUCT));
    if (pathname.endsWith('/api/invoices-to-spreadsheet/stacks') && method === 'GET') return route.fulfill(json(STACKS));
    if (/\/stacks\/[^/]+\/batches\/[^/]+\/read$/.test(pathname)) return route.fulfill(json(READ));
    if (/\/stacks\/[^/]+\/batches\/[^/]+$/.test(pathname) && method === 'GET') {
      batchPolls += 1;
      // The first poll is slow. Pre-fix, this is the window where `expectedSeconds` is undefined and the bar
      // runs its unpaced trickle; the moment this lands, the paced clock starts from zero and the bar rewinds.
      if (batchPolls === 1) await sleep(FIRST_POLL_DELAY_MS);
      return route.fulfill(json(readingPoll(batchPolls)));
    }
    if (/\/stacks\/[^/]+\/batches$/.test(pathname) && method === 'POST') return route.fulfill(json(VALIDATE));
    if (/\/api\/invoices-to-spreadsheet\/stacks\/[^/]+$/.test(pathname) && method === 'GET') return route.fulfill(json(STACK_DETAIL));
    return route.fulfill(json({}));
  });
}

const tinyJpeg = Buffer.from(
  '/9j/4AAQSkZJRgABAQEAYABgAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////2wBDAf//////////////////////////////////////////////////////////////////////////////////////wAARCAABAAEDASIAAhEBAxEB/8QAFAABAAAAAAAAAAAAAAAAAAAAAv/EABQQAQAAAAAAAAAAAAAAAAAAAAD/xAAUAQEAAAAAAAAAAAAAAAAAAAAA/8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAwDAQACEQMRAD8AvwA//9k=',
  'base64',
);

const failures = [];
const check = (name, ok, detail = '') => {
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? `  ${detail}` : ''}`);
  if (!ok) failures.push(name);
};

const browser = await chromium.launch();
try {
  // reducedMotion must stay default: 'reduce' pins the bar to a static fill and would hide the bug.
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await installRoutes(page);
  await page.addInitScript(() => {
    try {
      localStorage.setItem('agorem_locale', 'en');
      localStorage.setItem('agorem_locale_confirmed', '1');
      localStorage.setItem('agorem_cookie_notice_v1', '1');
    } catch {}
  });

  await page.goto(`${BASE}/invoices-to-spreadsheet`, { waitUntil: 'load', timeout: 20000 });
  await page.getByRole('button', { name: 'Open' }).first().click({ timeout: 15000 });
  await page.locator('#invoices-drop').waitFor({ timeout: 15000 });

  // Two documents -> the pre-read confirm -> Read them. Both paths through `startRead` are exercised by the
  // page; this one carries the confirm card, which is where a batch (the common case) goes.
  await page.setInputFiles('#invoices-drop', [
    { name: 'receipt-acme.jpg', mimeType: 'image/jpeg', buffer: tinyJpeg },
    { name: 'invoice-bolt.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4 test') },
  ]);
  await page.getByRole('button', { name: 'Read them' }).click({ timeout: 15000 });

  const bar = page.locator('[role="status"][aria-busy="true"] .bg-ink.h-full, [role="status"][aria-busy="true"] .h-full.bg-ink');
  await bar.first().waitFor({ timeout: 10000 });

  const samples = [];
  const started = Date.now();
  while (Date.now() - started < SAMPLE_FOR_MS) {
    const box = await bar.first().boundingBox().catch(() => null);
    if (!box) break; // the working state unmounted (batch ready)
    samples.push({ t: Date.now() - started, w: box.width });
    await sleep(SAMPLE_MS);
  }

  check('the working bar rendered and was sampled', samples.length > 20, `${samples.length} samples`);
  check('the first batch poll landed mid-run (the mode-switch window was exercised)', batchPolls >= 1, `${batchPolls} polls`);
  check('the batch polled more than once (the growing-estimate window was exercised)', batchPolls >= 2, `${batchPolls} polls`);

  const rewinds = [];
  for (let i = 1; i < samples.length; i += 1) {
    const drop = samples[i - 1].w - samples[i].w;
    if (drop > TOLERANCE_PX) rewinds.push({ at: samples[i].t, from: samples[i - 1].w, to: samples[i].w, drop });
  }
  check('the bar never moves backwards', rewinds.length === 0, rewinds.length ? `${rewinds.length} rewind(s), worst ${Math.max(...rewinds.map((r) => r.drop)).toFixed(1)}px` : '');
  for (const r of rewinds.slice(0, 5)) {
    console.log(`      rewind at ${r.at}ms: ${r.from.toFixed(1)}px -> ${r.to.toFixed(1)}px  (-${r.drop.toFixed(1)}px)`);
  }

  const grew = samples.at(-1).w - samples[0].w;
  check('the bar made forward progress', grew > 5, `${samples[0].w.toFixed(1)}px -> ${samples.at(-1).w.toFixed(1)}px`);

  await page.close();
} finally {
  await browser.close();
}

console.log(failures.length ? `\n${failures.length} FAILED: ${failures.join(', ')}` : '\nall checks passed');
process.exit(failures.length ? 1 : 0);
