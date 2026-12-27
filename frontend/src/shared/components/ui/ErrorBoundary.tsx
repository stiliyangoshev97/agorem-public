/** @fileoverview ErrorBoundary — catches render and chunk-load failures so a broken page reads as a calm,
 *  in-brand moment with one obvious action, never a white screen. `PageErrorBoundary` wraps the routed
 *  subtree and keeps the cream shell (Header/Footer) around the fallback; `RouteErrorBoundary` is the
 *  router-level safety net for a failure in the layout itself. A chunk-load failure (a stale tab after a
 *  deploy) is treated as "a new version is ready" rather than an error. Every action full-reloads, which
 *  also resets the boundary. */
import { Component, type ErrorInfo, type ReactNode } from 'react';
import { useRouteError } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { cn } from '@/shared/lib/cn';
import { Button } from './Button';
import { buttonVariants } from './Button';
import { Container } from './Container';
import { Heading } from './Heading';
import { Text } from './Text';

function isChunkLoadError(error: unknown): boolean {
  if (!(error instanceof Error)) return false;
  const msg = error.message.toLowerCase();
  return (
    msg.includes('loading chunk') ||
    msg.includes('loading css chunk') ||
    msg.includes('dynamically imported module') ||
    msg.includes('failed to fetch') ||
    error.name === 'ChunkLoadError'
  );
}

function VersionFallback() {
  const { t } = useTranslation();
  return (
    <Container className="flex min-h-[60vh] max-w-md flex-col items-center justify-center py-24 text-center">
      <Heading as="h1" level={2}>
        {t('error.version.title')}
      </Heading>
      <Text variant="muted" className="mt-4 leading-relaxed">
        {t('error.version.body')}
      </Text>
      <Button className="mt-10" size="lg" onClick={() => window.location.reload()}>
        {t('error.version.refresh')}
      </Button>
    </Container>
  );
}

function GenericFallback() {
  const { t } = useTranslation();
  return (
    <Container className="flex min-h-[60vh] max-w-md flex-col items-center justify-center py-24 text-center">
      <Heading as="h1" level={2}>
        {t('error.app.title')}
      </Heading>
      <Text variant="muted" className="mt-4 leading-relaxed">
        {t('error.app.body')}
      </Text>
      <div className="mt-10 flex flex-wrap items-center justify-center gap-3">
        <Button size="lg" onClick={() => window.location.reload()}>
          {t('error.app.reload')}
        </Button>
        <a href="/" className={cn(buttonVariants({ variant: 'secondary', size: 'lg' }))}>
          {t('common.backHome')}
        </a>
      </div>
    </Container>
  );
}

interface State {
  error: Error | null;
}

export class PageErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('[ErrorBoundary]', error, info);
  }

  render() {
    if (this.state.error) {
      return isChunkLoadError(this.state.error) ? <VersionFallback /> : <GenericFallback />;
    }
    return this.props.children;
  }
}

export function RouteErrorBoundary() {
  const error = useRouteError();
  return (
    <div className="flex min-h-screen flex-col bg-cream text-ink">
      <div className="flex flex-1 items-center justify-center">
        {isChunkLoadError(error) ? <VersionFallback /> : <GenericFallback />}
      </div>
    </div>
  );
}
