/**
 * @fileoverview Generates the brand social + favicon assets from the canonical marks, rendered crisply
 * through Chromium with the real Cormorant Garamond loaded (the same font the site uses), so the alpha is
 * the true brand glyph and not a serif fallback. Outputs to public/:
 *   og-image.png (1200x630)        social card (just the wordmark on cream)
 *   favicon-16x16.png / -32x32 / -48x48, apple-touch-icon.png (180), android-chrome-192/512.png
 *   favicon.ico (16/32/48 packed, PNG-embedded), site.webmanifest
 * Run from frontend/: node scripts/gen-brand-assets.mjs
 */
import { chromium } from 'playwright';
import { writeFile, readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const PUBLIC = path.join(ROOT, 'public');

const CREAM = '#F4EEE0';
const INK = '#1C1813';

const wordmark = await readFile(path.join(PUBLIC, 'agorem.svg'), 'utf8');

const FONTS = `
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;1,500;1,600&family=Inter:wght@400;500&display=swap" rel="stylesheet" />`;

const browser = await chromium.launch();

async function render({ html, width, height }) {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  await page.setContent(html, { waitUntil: 'networkidle' });
  await page.evaluate(async () => {
    await document.fonts.load("500 100px 'Cormorant Garamond'");
    await document.fonts.load("italic 100px 'Cormorant Garamond'");
    await document.fonts.ready;
  });
  const buf = await page.screenshot({ type: 'png', clip: { x: 0, y: 0, width, height } });
  await page.close();
  return buf;
}

// --- OG social card: just the wordmark on calm cream, generous whitespace ---
// No descriptor line. og:title is rendered by the platform directly beneath this image, so a tag here
// would say the same thing twice (DESIGN.md "say it once"), and a small line goes illegible wherever a
// client renders the card as a thumbnail. The mark alone reads at every size.
const ogHtml = `<!doctype html><html><head><meta charset="utf-8" />${FONTS}<style>
  html,body{margin:0}
  .card{width:1200px;height:630px;background:${CREAM};display:flex;
    align-items:center;justify-content:center;font-family:'Inter',sans-serif}
  .mark{width:600px}
  .mark svg{width:100%;height:auto;display:block}
</style></head><body>
  <div class="card"><div class="mark">${wordmark}</div></div>
</body></html>`;
await writeFile(path.join(PUBLIC, 'og-image.png'), await render({ html: ogHtml, width: 1200, height: 630 }));

// --- Favicon / app-icon set: the italic Cormorant alpha on cream ---
const alphaHtml = (px) => `<!doctype html><html><head><meta charset="utf-8" />${FONTS}<style>
  html,body{margin:0}
  .f{width:${px}px;height:${px}px;background:${CREAM};display:flex;align-items:center;justify-content:center;overflow:hidden}
  .f span{font-family:'Cormorant Garamond',Georgia,serif;font-style:italic;font-weight:500;color:${INK};
    font-size:${Math.round(px * 0.86)}px;line-height:1;
    transform:translate(${Math.round(px * 0.01)}px,${Math.round(px * -0.05)}px)}
</style></head><body><div class="f"><span>&#945;</span></div></body></html>`;

const ICONS = [
  ['favicon-16x16.png', 16],
  ['favicon-32x32.png', 32],
  ['favicon-48x48.png', 48],
  ['apple-touch-icon.png', 180],
  ['android-chrome-192x192.png', 192],
  ['android-chrome-512x512.png', 512],
];
const pngBySize = {};
for (const [name, size] of ICONS) {
  const buf = await render({ html: alphaHtml(size), width: size, height: size });
  pngBySize[size] = buf;
  await writeFile(path.join(PUBLIC, name), buf);
}

// --- favicon.ico: pack the 16/32/48 PNGs (PNG-embedded ICO, supported by every modern browser) ---
function buildIco(entries) {
  const header = Buffer.alloc(6);
  header.writeUInt16LE(0, 0);
  header.writeUInt16LE(1, 2);
  header.writeUInt16LE(entries.length, 4);
  const dir = Buffer.alloc(16 * entries.length);
  let offset = 6 + 16 * entries.length;
  entries.forEach((e, i) => {
    const o = i * 16;
    dir.writeUInt8(e.size >= 256 ? 0 : e.size, o);
    dir.writeUInt8(e.size >= 256 ? 0 : e.size, o + 1);
    dir.writeUInt8(0, o + 2);
    dir.writeUInt8(0, o + 3);
    dir.writeUInt16LE(1, o + 4);
    dir.writeUInt16LE(32, o + 6);
    dir.writeUInt32LE(e.buf.length, o + 8);
    dir.writeUInt32LE(offset, o + 12);
    offset += e.buf.length;
  });
  return Buffer.concat([header, dir, ...entries.map((e) => e.buf)]);
}
await writeFile(
  path.join(PUBLIC, 'favicon.ico'),
  buildIco([16, 32, 48].map((size) => ({ size, buf: pngBySize[size] }))),
);

// --- web manifest ---
const manifest = {
  name: 'Agorem',
  short_name: 'Agorem',
  description: 'Ready-made automation products, each does a single job well, paid for with credits.',
  icons: [
    { src: '/android-chrome-192x192.png', sizes: '192x192', type: 'image/png' },
    { src: '/android-chrome-512x512.png', sizes: '512x512', type: 'image/png' },
  ],
  theme_color: INK,
  background_color: CREAM,
  display: 'standalone',
  start_url: '/',
};
await writeFile(path.join(PUBLIC, 'site.webmanifest'), JSON.stringify(manifest, null, 2) + '\n');

await browser.close();
console.log('Brand assets written to public/: og-image.png, favicon set, favicon.ico, site.webmanifest');
