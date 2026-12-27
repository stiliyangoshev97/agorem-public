/**
 * @fileoverview Design visual loop. Screenshots one or more routes at desktop (1440)
 * and mobile (390) so a design can be self-critiqued against DESIGN.md, never from imagination.
 * Frontend design work only. Usage:
 *   npm run design:shots                 # shoots "/"
 *   npm run design:shots -- / /products  # shoots several routes
 *   SHOT_BASE=http://localhost:4173 npm run design:shots -- /
 * Output (git-ignored): frontend/.design-shots/<route>-<desktop|mobile>.png
 */
import { chromium } from 'playwright';
import { mkdir } from 'node:fs/promises';

const BASE = process.env.SHOT_BASE ?? 'http://localhost:5173';
const argRoutes = process.argv.slice(2);
const routes = argRoutes.length ? argRoutes : ['/'];
const VIEWPORTS = [
  ['desktop', 1440],
  ['mobile', 390],
];

const slugify = (route) =>
  route === '/' ? 'home' : route.replace(/[^a-z0-9]+/gi, '-').replace(/(^-|-$)/g, '').toLowerCase();

/** Scroll the whole page so every on-scroll reveal (IntersectionObserver / whileInView) fires, then return to top. */
async function revealAll(page) {
  await page.evaluate(async () => {
    const step = Math.round(window.innerHeight * 0.8);
    for (let y = 0; y <= document.body.scrollHeight; y += step) {
      window.scrollTo(0, y);
      await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 60)));
    }
    window.scrollTo(0, 0);
    await new Promise((r) => setTimeout(r, 150));
  });
}

await mkdir('.design-shots', { recursive: true });
const browser = await chromium.launch();
try {
  for (const route of routes) {
    for (const [name, width] of VIEWPORTS) {
      // Reduced motion so reveals land instantly and nothing is captured mid-animation.
      const page = await browser.newPage({
        viewport: { width, height: 900 },
        deviceScaleFactor: 2,
        reducedMotion: 'reduce',
      });
      try {
        await page.goto(BASE + route, { waitUntil: 'networkidle', timeout: 20000 });
      } catch {
        await page.goto(BASE + route, { waitUntil: 'load', timeout: 20000 });
      }
      await page.waitForTimeout(300);
      await revealAll(page);
      const out = `.design-shots/${slugify(route)}-${name}.png`;
      await page.screenshot({ path: out, fullPage: true });
      console.log('shot', out);
      await page.close();
    }
  }
} finally {
  await browser.close();
}
