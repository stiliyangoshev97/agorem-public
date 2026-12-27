/** Vite config: React plugin, `@` → src alias, dev proxy to the backend.
 *
 * No source maps are emitted or uploaded. Sentry works fully without them; the only cost is that a production
 * stack trace names the minified bundle rather than the file and line. Turning them on means adding
 * `@sentry/vite-plugin`, `build.sourcemap: 'hidden'`, and three build-time env vars.
 * Note that `hidden` still WRITES `.map` files into `dist/`, which Vercel then serves, so anything that
 * enables them must also delete them after the upload.
 *
 * `VITE_APP_VERSION` is the release name Sentry tags events with. Vercel exposes the commit SHA, but only
 * `VITE_`-prefixed variables reach `import.meta.env`, so it is promoted here before Vite resolves env.
 */
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath, URL } from 'node:url';

const release = process.env.VITE_APP_VERSION ?? process.env.VERCEL_GIT_COMMIT_SHA?.slice(0, 12);
if (release) process.env.VITE_APP_VERSION = release;

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
    },
  },
});
