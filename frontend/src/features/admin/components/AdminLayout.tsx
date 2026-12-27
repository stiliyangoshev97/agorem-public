/** @fileoverview The /admin shell + operator guard. Calm cream/ink chrome, single-language (operator-internal).
 *
 * Lives OUTSIDE the public AppLayout (no brand header/footer/CTA — the operator cockpit is never brand-facing).
 * The guard calls /api/admin/whoami: 200 ⇒ operator (render the shell), 403 ⇒ a constant "not available"
 * screen (no hint an admin surface exists), 401 ⇒ to login. The area is never linked from the public site.
 */
import { Suspense, type ReactNode } from 'react';
import { NavLink, Navigate, Outlet } from 'react-router-dom';
import { ApiError } from '@/shared/api/client';
import { Container, Heading, PageLoader, Spinner, Text } from '@/shared/components/ui';
import { Seo } from '@/shared/components/Seo';
import { ScrollToTop } from '@/router/ScrollToTop';
import { useFeedbackInbox, useWhoami } from '../hooks/useAdmin';

const NAV = [
  { to: '/admin/leads', label: 'Leads' },
  { to: '/admin/products', label: 'Products' },
  { to: '/admin/feedback', label: 'Feedback' },
  { to: '/admin/analytics', label: 'Analytics' },
  { to: '/admin/accounts', label: 'Accounts' },
  { to: '/admin/settings', label: 'Settings' },
];

export function AdminLayout() {
  const whoami = useWhoami();
  const feedback = useFeedbackInbox();
  const unviewed = feedback.data?.pages[0]?.unviewed_count ?? 0;

  let content: ReactNode;
  if (whoami.isPending) {
    content = (
      <Container className="flex min-h-[60vh] items-center justify-center py-24">
        <Spinner />
      </Container>
    );
  } else if (whoami.isError) {
    const status = whoami.error instanceof ApiError ? whoami.error.status : undefined;
    if (status === 401) return <Navigate to="/login" replace />;
    content = (
      <Container className="flex min-h-[60vh] max-w-md flex-col items-center justify-center py-24 text-center">
        <Heading as="h1" level={2}>
          Not available
        </Heading>
        <Text variant="muted" className="mt-4">
          This area is not available for your account.
        </Text>
      </Container>
    );
  } else {
    content = (
      <Container className="py-14 sm:py-16">
        <div className="flex items-baseline justify-between gap-4 border-b border-ink/10 pb-6">
          <Heading as="h1" level={3}>
            Operator
          </Heading>
          <Text variant="muted" size="sm">
            {whoami.data?.email}
          </Text>
        </div>

        <div className="mt-10 flex flex-col gap-10 md:flex-row md:gap-12">
          <nav className="flex flex-wrap gap-1 shrink-0 md:w-48 md:flex-col md:flex-nowrap">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `flex items-center justify-between gap-2 rounded-md px-3.5 py-2 text-sm transition-colors ${
                    isActive ? 'bg-ink/[0.06] font-medium text-ink' : 'text-muted hover:bg-ink/[0.03] hover:text-ink'
                  }`
                }
              >
                <span>{item.label}</span>
                {item.to === '/admin/feedback' && unviewed > 0 && (
                  <span className="inline-flex min-w-5 items-center justify-center rounded-full bg-ink px-1.5 py-0.5 text-[11px] font-medium text-cream">
                    {unviewed}
                  </span>
                )}
              </NavLink>
            ))}
          </nav>
          <div className="min-w-0 flex-1">
            <Suspense fallback={<PageLoader />}>
              <Outlet />
            </Suspense>
          </div>
        </div>
      </Container>
    );
  }

  return (
    <div className="min-h-screen bg-cream text-ink">
      <Seo title="Operator | Agorem" noindex />
      <ScrollToTop />
      {content}
    </div>
  );
}
