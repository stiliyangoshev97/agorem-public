/** @fileoverview AppLayout — the calm cream shell: Header, routed Outlet, Footer, Info panel. */
import { Suspense } from 'react';
import { Outlet } from 'react-router-dom';
import { PageErrorBoundary, PageLoader } from '@/shared/components/ui';
import { Header } from '@/features/pages/components/Header';
import { Footer } from '@/features/pages/components/Footer';
import { AnnouncementBanner } from '@/features/pages/components/AnnouncementBanner';
import { CookieNotice } from '@/features/pages/components/CookieNotice';
import { MaintenanceModal } from '@/features/pages/components/MaintenanceModal';
import { InfoPanel } from '@/features/info/components/InfoPanel';
import { Seo } from '@/shared/components/Seo';
import { ScrollToTop } from './ScrollToTop';

export function AppLayout() {
  return (
    <div className="flex min-h-screen flex-col bg-cream text-ink">
      <Seo />
      <ScrollToTop />
      <AnnouncementBanner />
      <Header />
      <main className="flex-1">
        <PageErrorBoundary>
          <Suspense fallback={<PageLoader />}>
            <Outlet />
          </Suspense>
        </PageErrorBoundary>
      </main>
      <Footer />
      <MaintenanceModal />
      <InfoPanel />
      <CookieNotice />
    </div>
  );
}
