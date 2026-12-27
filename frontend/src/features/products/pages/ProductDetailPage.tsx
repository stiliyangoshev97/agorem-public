/** @fileoverview Product detail + use: what/who/cost, the run form, the result as a finished document, and recent own runs.
 *
 * Browsing is open; running requires sign-in (credits need an account). Crediting is server-authoritative;
 * a failed run stays charged (no auto-refund), so the page shows a calm note with a report-a-problem path.
 * Insufficient credits routes to top-up (handled in useRunProduct).
 */
import { useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, Card, Container, Heading, PageHeader, Spinner, Text } from '@/shared/components/ui';
import { PageTransition, FadeIn } from '@/shared/components/motion';
import { useMe } from '@/features/auth/hooks/useAuth';
import { useRunGate } from '@/features/credits/hooks/useCredits';
import { RunGate } from '@/features/credits/components/RunGate';
import { ProductBalanceNote } from '@/features/credits/components/ProductBalanceNote';
import { FeedbackModal } from '@/features/feedback/components/FeedbackModal';
import { ReportProblemModal } from '@/features/feedback/components/ReportProblemModal';
import {
  INVOICES_TO_SPREADSHEET_PATH,
  INVOICES_TO_SPREADSHEET_SLUG,
  KNOWLEDGE_ASSISTANT_PATH,
  KNOWLEDGE_ASSISTANT_SLUG,
  UNDERSTAND_AND_SIGN_PATH,
  UNDERSTAND_AND_SIGN_SLUG,
} from '@/shared/lib/products';
import { useProduct, useRunProduct, useRuns } from '../hooks/useProducts';
import { RunForm } from '../components/RunForm';
import { ResultDocument } from '../components/ResultDocument';
import { CostChip } from '../components/CostChip';
import type { RunResponse } from '../schemas/products';

/** Understand and Sign is a product but a two-step flow, not a generic single-action run, so it has its own
 *  route; its slug redirects there. Every other product uses the generic detail + run form. */
export function ProductDetailPage() {
  const { slug = '' } = useParams();
  if (slug === UNDERSTAND_AND_SIGN_SLUG) return <Navigate to={UNDERSTAND_AND_SIGN_PATH} replace />;
  if (slug === KNOWLEDGE_ASSISTANT_SLUG) return <Navigate to={KNOWLEDGE_ASSISTANT_PATH} replace />;
  if (slug === INVOICES_TO_SPREADSHEET_SLUG) return <Navigate to={INVOICES_TO_SPREADSHEET_PATH} replace />;
  return <GenericProductDetail slug={slug} />;
}

function GenericProductDetail({ slug }: { slug: string }) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();

  const me = useMe();
  const isSignedIn = Boolean(me.data?.user);
  const product = useProduct(slug);
  const run = useRunProduct(slug);
  const runs = useRuns(isSignedIn);
  const gate = useRunGate(product.data?.cost_credits ?? 0, isSignedIn);
  const [result, setResult] = useState<RunResponse | null>(null);
  const [openRun, setOpenRun] = useState<string | null>(null);

  const handleRun = (input: Record<string, string>) =>
    run.mutate(input, {
      onSuccess: (res) => {
        if (res.status === 'succeeded') {
          setResult(res);
        } else {
          toast.error(t('products.run.failed'));
        }
      },
    });

  const copy = (text: string) => {
    void navigator.clipboard?.writeText(text).then(() => toast.success(t('products.result.copied')));
  };

  if (product.isLoading) {
    return (
      <Container className="py-24">
        <Spinner size="lg" />
      </Container>
    );
  }
  if (product.isError || !product.data) {
    return (
      <Container className="max-w-2xl py-24 text-center">
        <Heading as="h1" level={2}>
          {t('products.notFound')}
        </Heading>
        <Button variant="secondary" className="mt-6" onClick={() => navigate('/products')}>
          {t('products.back')}
        </Button>
      </Container>
    );
  }

  const p = product.data;
  const myRuns = (runs.data?.runs ?? []).filter((r) => r.product_slug === slug);

  return (
    <PageTransition>
      <Container className="max-w-3xl py-16 sm:py-20">
        <FadeIn>
          <Link to="/products" className="text-sm text-muted underline-offset-4 hover:text-ink hover:underline">
            {t('products.back')}
          </Link>
          <PageHeader className="mt-5" title={p.title} lede={p.what} />
          <div className="mt-5 flex flex-wrap items-center gap-3">
            <CostChip credits={p.cost_credits} />
            {p.who && (
              <Text variant="muted" size="sm">
                {p.who}
              </Text>
            )}
          </div>
          {isSignedIn && <ProductBalanceNote cost={p.cost_credits} className="mt-3" />}
        </FadeIn>

        <div className="mt-10 border-t border-ink/10 pt-10">
          {!p.runnable ? (
            <FadeIn>
              <Card padding="lg" className="shadow-soft">
                <Text>
                  {p.notice ??
                    t(p.status === 'maintenance' ? 'products.maintenance.body' : 'products.comingSoon.body')}
                </Text>
              </Card>
            </FadeIn>
          ) : !isSignedIn ? (
            <FadeIn>
              <Card padding="lg" className="shadow-soft">
                <Text>{t('products.signin')}</Text>
                <Button className="mt-5" onClick={() => navigate('/login')}>
                  {t('products.signin.cta')}
                </Button>
              </Card>
            </FadeIn>
          ) : gate.canRun ? (
            <FadeIn>
              <RunForm fields={p.input_schema.fields} onSubmit={handleRun} isPending={run.isPending} />
            </FadeIn>
          ) : (
            gate.needs && (
              <FadeIn>
                <RunGate needs={gate.needs} />
              </FadeIn>
            )
          )}
        </div>

        {result?.output?.post_md && (
          <FadeIn>
            <div className="mt-12">
              <ResultDocument
                md={result.output.post_md}
                costCredits={result.cost_credits}
                onCopy={() => copy(result.output!.post_md)}
              />
            </div>
          </FadeIn>
        )}

        {isSignedIn && (
          <div className="mt-10 flex justify-end gap-6">
            <FeedbackModal slug={slug} />
            <ReportProblemModal slug={slug} />
          </div>
        )}

        {isSignedIn && myRuns.length > 0 && (
          <FadeIn>
            <div className="mt-14 border-t border-ink/10 pt-10">
              <Heading as="h2" level={4}>
                {t('products.history.title')}
              </Heading>
              <ul className="mt-4 divide-y divide-ink/10">
                {myRuns.map((r) => (
                  <li key={r.run_id} className="py-4">
                    <div className="flex items-center justify-between gap-4">
                      <Text size="sm" variant="muted">
                        {new Date(r.created_at).toLocaleDateString(i18n.language, {
                          year: 'numeric',
                          month: 'short',
                          day: 'numeric',
                        })}
                        {' · '}
                        {t(`products.status.${r.status}`, r.status)}
                      </Text>
                      {r.output?.post_md && (
                        <button
                          onClick={() => setOpenRun((id) => (id === r.run_id ? null : r.run_id))}
                          className="text-xs text-muted underline-offset-4 hover:text-ink hover:underline"
                        >
                          {openRun === r.run_id ? t('products.history.hide') : t('products.history.view')}
                        </button>
                      )}
                    </div>
                    {openRun === r.run_id && r.output?.post_md && (
                      <div className="mt-4">
                        <ResultDocument bare md={r.output.post_md} onCopy={() => copy(r.output!.post_md)} />
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          </FadeIn>
        )}
      </Container>
    </PageTransition>
  );
}
