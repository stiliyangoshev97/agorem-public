/** @fileoverview Legal document page: renders the Terms, Privacy Policy, or Acceptable Use Policy for the
 * route's :slug. Content lives in legalContent.ts. An unknown slug sends the visitor home. */
import { Navigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Container, Markdown, PageHeader } from '@/shared/components/ui';
import { PageTransition } from '@/shared/components/motion';
import { LEGAL, LEGAL_ROUTE_TO_SLUG } from '../legal/legalContent';

export function LegalPage() {
  const { t } = useTranslation();
  const { slug = '' } = useParams();
  const docSlug = LEGAL_ROUTE_TO_SLUG[slug];
  if (!docSlug) return <Navigate to="/" replace />;

  const doc = LEGAL[docSlug];

  return (
    <PageTransition>
      <Container className="max-w-3xl py-24 sm:py-28">
        <PageHeader eyebrow={t('legal.title')} title={doc.title} />
        <div className="mt-10">
          <Markdown>{doc.body}</Markdown>
        </div>
      </Container>
    </PageTransition>
  );
}
