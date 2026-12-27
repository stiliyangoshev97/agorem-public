/** @fileoverview Understand and Sign: two plain steps on a contract you already have.
 * Scan it (a paid, grounded read) at /understand-and-sign, then sign it on the document (free) at
 * /understand-and-sign/sign/:id, then download or send. One linear flow with addressable steps; each step
 * opens on an ink masthead (the product header) over a cream working body, so the page keeps the
 * cream/warm-black band rhythm. Existing primitives only, plus the PDF viewer + the signature modal. */
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Button, Card, Container, Heading, PageHeader, PageLoader, Section, Spinner, Text } from '@/shared/components/ui';
import { PageTransition, FadeIn } from '@/shared/components/motion';
import { UNDERSTAND_AND_SIGN_SLUG, UNDERSTAND_AND_SIGN_PATH } from '@/shared/lib/products';
import { useMe } from '@/features/auth/hooks/useAuth';
import { useProduct } from '@/features/products/hooks/useProducts';
import { ProductHowItWorks } from '@/features/products/components/ProductHowItWorks';
import { useRunGate } from '@/features/credits/hooks/useCredits';
import { RunGate } from '@/features/credits/components/RunGate';
import { FeedbackModal } from '@/features/feedback/components/FeedbackModal';
import { ReportProblemModal } from '@/features/feedback/components/ReportProblemModal';
import { ScanPanel } from '../components/ScanPanel';
import { EvaluationResult } from '../components/EvaluationResult';
import { SignView } from '../components/SignView';
import { DonePanel } from '../components/DonePanel';
import { Documents } from '../components/Documents';
import { useEvaluation } from '../hooks/useAiAgreements';
import type { ScanResponse, SignResponse } from '../schemas/aiAgreements';

export function AiAgreementsPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { id: signEvaluationId } = useParams();

  const me = useMe();
  const isSignedIn = Boolean(me.data?.user);
  const product = useProduct(UNDERSTAND_AND_SIGN_SLUG);
  const gate = useRunGate(product.data?.cost_credits ?? 0, isSignedIn);

  if (product.isLoading) {
    return <PageLoader />;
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
  const isSignStep = Boolean(signEvaluationId);

  return (
    <PageTransition>
      <Section surface="ink" className="py-12 sm:py-16" containerClassName="max-w-3xl">
        <FadeIn>
          <Link
            to={isSignStep ? UNDERSTAND_AND_SIGN_PATH : '/products'}
            className="text-sm text-cream/50 underline-offset-4 transition-colors hover:text-cream hover:underline"
          >
            {isSignStep ? t('aiagreements.sign.back') : t('products.back')}
          </Link>
          <PageHeader
            onDark
            className="mt-5"
            title={p.title}
            lede={isSignStep ? t('aiagreements.sign.title') : p.what}
          />
        </FadeIn>
      </Section>

      <Section surface="cream" className="py-14 sm:py-20" containerClassName="max-w-3xl">
        {isSignStep ? (
          isSignedIn ? (
            <FadeIn>
              <SignStep evaluationId={signEvaluationId as string} />
            </FadeIn>
          ) : (
            // Signing a contract writes a signature to the owner's account, so this step needs sign-in.
            <FadeIn>
              <Card padding="lg" className="shadow-soft">
                <Text>{t('aiagreements.signin')}</Text>
                <Button className="mt-5" onClick={() => navigate('/login')}>
                  {t('products.signin.cta')}
                </Button>
              </Card>
            </FadeIn>
          )
        ) : (
          <FadeIn>
            <ScanStep
              isSignedIn={isSignedIn}
              who={p.who}
              costCredits={p.cost_credits}
              runnable={p.runnable}
              notice={
                p.notice ??
                t(p.status === 'maintenance' ? 'aiagreements.scan.maintenance' : 'aiagreements.scan.comingSoon')
              }
              canRun={gate.canRun}
              needs={gate.needs}
              onSign={(evaluationId) => navigate(`${UNDERSTAND_AND_SIGN_PATH}/sign/${evaluationId}`)}
              onSignIn={() => navigate('/login')}
            />
            {isSignedIn && (
              <div className="mt-10 flex justify-end gap-6">
                <FeedbackModal slug={UNDERSTAND_AND_SIGN_SLUG} />
                <ReportProblemModal slug={UNDERSTAND_AND_SIGN_SLUG} />
              </div>
            )}
          </FadeIn>
        )}
      </Section>
    </PageTransition>
  );
}

function ScanStep({
  isSignedIn,
  who,
  costCredits,
  runnable,
  notice,
  canRun,
  needs,
  onSign,
  onSignIn,
}: {
  isSignedIn: boolean;
  who: string;
  costCredits: number;
  runnable: boolean;
  notice: string;
  canRun: boolean;
  needs: ReturnType<typeof useRunGate>['needs'];
  onSign: (evaluationId: string) => void;
  onSignIn: () => void;
}) {
  const { t } = useTranslation();
  const [fresh, setFresh] = useState<ScanResponse | null>(null);
  const [openedId, setOpenedId] = useState<string | null>(null);
  const opened = useEvaluation(openedId);

  const signable = (declined: boolean | undefined) => !declined;

  const handleResult = (res: ScanResponse) => {
    setFresh(res);
  };

  if (openedId) {
    return (
      <div className="space-y-6">
        {opened.isLoading ? (
          <Spinner />
        ) : opened.data ? (
          <>
            <EvaluationResult
              result={opened.data.evaluation}
              onSignThis={opened.data.can_sign ? () => onSign(openedId) : undefined}
            />
            <Button variant="secondary" onClick={() => setOpenedId(null)}>
              {t('aiagreements.close')}
            </Button>
          </>
        ) : (
          <Text variant="muted">{t('aiagreements.openError')}</Text>
        )}
      </div>
    );
  }

  if (fresh && fresh.status === 'failed') {
    return (
      <div className="space-y-8">
        <Card padding="lg" className="shadow-soft">
          <Text className="leading-relaxed">{t('aiagreements.scan.failed')}</Text>
          <div className="mt-5 flex flex-wrap items-center gap-6">
            <Button variant="secondary" onClick={() => setFresh(null)}>
              {t('aiagreements.scan.another')}
            </Button>
            <ReportProblemModal slug={UNDERSTAND_AND_SIGN_SLUG} />
          </div>
        </Card>
        <Documents onOpenReading={setOpenedId} />
      </div>
    );
  }

  if (fresh) {
    return (
      <div className="space-y-6">
        <EvaluationResult
          result={fresh.result}
          onSignThis={signable(fresh.result.declined) ? () => onSign(fresh.evaluation_id) : undefined}
        />
        <Button variant="secondary" onClick={() => setFresh(null)}>
          {t('aiagreements.scan.another')}
        </Button>
        <Documents onOpenReading={setOpenedId} />
      </div>
    );
  }

  if (!runnable) {
    // coming_soon / beta-as-non-tester / maintenance: no scan + no charge; past readings stay openable + signable.
    return (
      <div className="space-y-8">
        <Card padding="lg" className="shadow-soft">
          <Text>{notice}</Text>
        </Card>
        {isSignedIn && <Documents onOpenReading={setOpenedId} />}
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <ProductHowItWorks
        className="border-b border-ink/10 pb-8"
        title={t('aiagreements.how.title')}
        steps={[t('aiagreements.how.step1'), t('aiagreements.how.step2'), t('aiagreements.how.step3')]}
        notes={[
          t('aiagreements.how.timing'),
          t('aiagreements.how.note1'),
          t('aiagreements.how.note2'),
          t('aiagreements.how.charge'),
        ]}
      />
      {who && (
        <Text variant="muted" size="sm" className="leading-relaxed">
          {who}
        </Text>
      )}
      {!isSignedIn ? (
        // The product surface is open to anyone; using it (scanning) routes to sign-in.
        <ScanPanel costCredits={costCredits} onGate={onSignIn} />
      ) : canRun ? (
        <ScanPanel costCredits={costCredits} onResult={handleResult} />
      ) : needs ? (
        <RunGate needs={needs} />
      ) : null}
      {isSignedIn && <Documents onOpenReading={setOpenedId} />}
    </div>
  );
}

function SignStep({ evaluationId }: { evaluationId: string }) {
  const [done, setDone] = useState<SignResponse | null>(null);
  if (done) {
    return <DonePanel agreementId={done.agreement_id ?? ''} downloadUrl={done.download_url ?? null} />;
  }
  return <SignView evaluationId={evaluationId} onSigned={setDone} />;
}
