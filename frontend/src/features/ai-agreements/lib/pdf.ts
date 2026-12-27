/** @fileoverview Configure pdf.js (via react-pdf) to load its worker from a same-origin, Vite-bundled
 * asset. A CDN worker would be blocked by the strict CSP (script/worker-src is 'self' only); the
 * `?url` import makes Vite emit the worker as an asset and hand back a same-origin URL, which
 * `default-src 'self'` allows. Imported for its side effect by the signing view. */
import { pdfjs } from 'react-pdf';
// eslint-disable-next-line import/no-unresolved -- Vite resolves the ?url asset import at build time
import workerSrc from 'pdfjs-dist/build/pdf.worker.min.mjs?url';

pdfjs.GlobalWorkerOptions.workerSrc = workerSrc;

export { pdfjs };
