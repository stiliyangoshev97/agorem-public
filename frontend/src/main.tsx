/** Entry point: mount the app with global styles + i18n initialised. */
import './instrument'; // MUST stay first: Sentry has to be armed before any other module can throw

import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { reactErrorHandler } from '@sentry/react';
import './index.css';
import './shared/i18n';
import { App } from './App';

// React 19 reports render errors through these three hooks rather than only through an error boundary.
// `RouteErrorBoundary` still renders what the person sees; these report what the boundary swallows.
createRoot(document.getElementById('root')!, {
  onUncaughtError: reactErrorHandler(),
  onCaughtError: reactErrorHandler(),
  onRecoverableError: reactErrorHandler(),
}).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
