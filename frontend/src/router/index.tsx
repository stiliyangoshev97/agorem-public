/** @fileoverview Router: AppLayout shell + lazy-loaded public routes + the guarded /account area.
 *
 * `createBrowserRouter` is wrapped by Sentry so a navigation transaction is named by its ROUTE PATTERN
 * (`/products/:slug`) rather than by the URL. Without the wrap every transaction is `<unknown>` and the
 * traces are unusable. React Router 7 in non-framework mode, so the V7 wrapper is the right one. */
import { lazy, Suspense } from 'react';
import { Navigate, createBrowserRouter } from 'react-router-dom';
import { wrapCreateBrowserRouterV7 } from '@sentry/react';
import { AppLayout } from './AppLayout';
import { PageLoader, RouteErrorBoundary } from '@/shared/components/ui';
import { ProtectedRoute } from '@/features/auth/components/ProtectedRoute';
import { AdminLayout } from '@/features/admin/components/AdminLayout';
import {
  INVOICES_TO_SPREADSHEET_PATH,
  KNOWLEDGE_ASSISTANT_PATH,
  UNDERSTAND_AND_SIGN_PATH,
} from '@/shared/lib/products';

const HomePage = lazy(() => import('@/features/pages/pages/HomePage').then((m) => ({ default: m.HomePage })));
const AboutPage = lazy(() => import('@/features/pages/pages/AboutPage').then((m) => ({ default: m.AboutPage })));
const NotFoundPage = lazy(() =>
  import('@/features/pages/pages/NotFoundPage').then((m) => ({ default: m.NotFoundPage })),
);
const LegalPage = lazy(() =>
  import('@/features/pages/pages/LegalPage').then((m) => ({ default: m.LegalPage })),
);
const ProductsPage = lazy(() =>
  import('@/features/products/pages/ProductsPage').then((m) => ({ default: m.ProductsPage })),
);
const ProductDetailPage = lazy(() =>
  import('@/features/products/pages/ProductDetailPage').then((m) => ({ default: m.ProductDetailPage })),
);
const AiAgreementsPage = lazy(() =>
  import('@/features/ai-agreements/pages/AiAgreementsPage').then((m) => ({ default: m.AiAgreementsPage })),
);
const KnowledgeAssistantPage = lazy(() =>
  import('@/features/knowledge-assistant/pages/KnowledgeAssistantPage').then((m) => ({
    default: m.KnowledgeAssistantPage,
  })),
);
const AskPage = lazy(() =>
  import('@/features/knowledge-assistant/pages/AskPage').then((m) => ({ default: m.AskPage })),
);
const InvoicesToSpreadsheetPage = lazy(() =>
  import('@/features/invoices-to-spreadsheet/pages/InvoicesToSpreadsheetPage').then((m) => ({
    default: m.InvoicesToSpreadsheetPage,
  })),
);
const LoginPage = lazy(() => import('@/features/auth/pages/LoginPage').then((m) => ({ default: m.LoginPage })));
const AccountPage = lazy(() => import('@/features/auth/pages/AccountPage').then((m) => ({ default: m.AccountPage })));
const DiagnosticPage = lazy(() =>
  import('@/features/diagnostic/pages/DiagnosticPage').then((m) => ({ default: m.DiagnosticPage })),
);
const SignPage = lazy(() =>
  import('@/features/agreements/pages/SignPage').then((m) => ({ default: m.SignPage })),
);
const AdminLeadsPage = lazy(() =>
  import('@/features/admin/pages/AdminLeadsPage').then((m) => ({ default: m.AdminLeadsPage })),
);
const AdminLeadDetailPage = lazy(() =>
  import('@/features/admin/pages/AdminLeadDetailPage').then((m) => ({ default: m.AdminLeadDetailPage })),
);
const AdminAnalyticsPage = lazy(() =>
  import('@/features/admin/pages/AdminAnalyticsPage').then((m) => ({ default: m.AdminAnalyticsPage })),
);
const AdminSettingsPage = lazy(() =>
  import('@/features/admin/pages/AdminSettingsPage').then((m) => ({ default: m.AdminSettingsPage })),
);
const AdminProductsPage = lazy(() =>
  import('@/features/admin/pages/AdminProductsPage').then((m) => ({ default: m.AdminProductsPage })),
);
const AdminProductDetailPage = lazy(() =>
  import('@/features/admin/pages/AdminProductDetailPage').then((m) => ({
    default: m.AdminProductDetailPage,
  })),
);
const AdminAccountsPage = lazy(() =>
  import('@/features/admin/pages/AdminAccountsPage').then((m) => ({ default: m.AdminAccountsPage })),
);
const AdminFeedbackPage = lazy(() =>
  import('@/features/admin/pages/AdminFeedbackPage').then((m) => ({ default: m.AdminFeedbackPage })),
);

const sentryCreateBrowserRouter = wrapCreateBrowserRouterV7(createBrowserRouter);

export const router = sentryCreateBrowserRouter([
  {
    element: <AppLayout />,
    errorElement: <RouteErrorBoundary />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/how-it-works', element: <Navigate to={{ pathname: '/', hash: '#how-it-works' }} replace /> },
      { path: '/about', element: <AboutPage /> },
      { path: '/products', element: <ProductsPage /> },
      { path: '/products/:slug', element: <ProductDetailPage /> },
      { path: UNDERSTAND_AND_SIGN_PATH, element: <AiAgreementsPage /> },
      { path: `${UNDERSTAND_AND_SIGN_PATH}/sign/:id`, element: <AiAgreementsPage /> },
      { path: KNOWLEDGE_ASSISTANT_PATH, element: <KnowledgeAssistantPage /> },
      { path: INVOICES_TO_SPREADSHEET_PATH, element: <InvoicesToSpreadsheetPage /> },
      // Redirect the old codename URLs (pre-launch safety; no external links yet).
      { path: '/ai-agreements', element: <Navigate to={UNDERSTAND_AND_SIGN_PATH} replace /> },
      { path: '/ai-agreements/sign/:id', element: <Navigate to={UNDERSTAND_AND_SIGN_PATH} replace /> },
      { path: '/diagnostic', element: <DiagnosticPage /> },
      { path: '/sign', element: <SignPage /> },
      { path: '/login', element: <LoginPage /> },
      {
        element: <ProtectedRoute />,
        children: [{ path: '/account', element: <AccountPage /> }],
      },
      { path: '/legal/:slug', element: <LegalPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  {
    // The public ask surface is standalone (no account, no app chrome); it carries its own minimal layout.
    path: '/ask/:token',
    element: (
      <Suspense fallback={<PageLoader />}>
        <AskPage />
      </Suspense>
    ),
    errorElement: <RouteErrorBoundary />,
  },
  {
    path: '/admin',
    element: <AdminLayout />,
    errorElement: <RouteErrorBoundary />,
    children: [
      { index: true, element: <Navigate to="/admin/leads" replace /> },
      { path: 'leads', element: <AdminLeadsPage /> },
      { path: 'leads/:sessionId', element: <AdminLeadDetailPage /> },
      { path: 'products', element: <AdminProductsPage /> },
      { path: 'products/:slug', element: <AdminProductDetailPage /> },
      { path: 'feedback', element: <AdminFeedbackPage /> },
      { path: 'analytics', element: <AdminAnalyticsPage /> },
      { path: 'accounts', element: <AdminAccountsPage /> },
      { path: 'settings', element: <AdminSettingsPage /> },
    ],
  },
]);
