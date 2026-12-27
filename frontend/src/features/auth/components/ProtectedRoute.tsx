/** @fileoverview Guards /account/* — useMe() resolves the session (a bearer token read from localStorage).
 * A 401 means signed-out or expired and redirects to /login; any other error shows a retryable error state. */
import { useEffect } from 'react';
import { Navigate, Outlet } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Container, Heading, PageLoader, Text, Button } from '@/shared/components/ui';
import { ApiError } from '@/shared/api/client';
import { useMe } from '../hooks/useAuth';
import { useAuthStore } from '../store/authStore';

export function ProtectedRoute() {
  const { t } = useTranslation();
  const me = useMe();
  const setUser = useAuthStore((s) => s.setUser);

  useEffect(() => {
    if (me.data) setUser(me.data.user);
  }, [me.data, setUser]);

  if (me.isPending) return <PageLoader />;

  if (me.isError) {
    const status = me.error instanceof ApiError ? me.error.status : undefined;
    if (status === 401) return <Navigate to="/login?session=expired" replace />;
    return (
      <Container className="flex min-h-[60vh] flex-col items-center justify-center py-24 text-center">
        <Heading as="h1" level={3}>
          {t('error.title')}
        </Heading>
        <Text variant="muted" className="mt-3">
          {t('error.body')}
        </Text>
        <Button variant="secondary" className="mt-8" onClick={() => me.refetch()}>
          {t('error.retry')}
        </Button>
      </Container>
    );
  }

  return <Outlet />;
}
