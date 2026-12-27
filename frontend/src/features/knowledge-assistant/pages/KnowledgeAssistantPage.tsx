/** @fileoverview Knowledge Assistant owner page: drop in sources, see suggested questions, share the link,
 *  set the room password. Browsing is open; configuring requires sign-in. The product is reachable only
 *  when its lifecycle is runnable for the owner (a 409 shows the calm "not available yet" state). */
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Button, Card, Container, FileField, Heading, PageHeader, PageLoader, Section, Spinner, Text } from '@/shared/components/ui';
import { PageTransition, FadeIn } from '@/shared/components/motion';
import { ApiError } from '@/shared/api/client';
import { useMe } from '@/features/auth/hooks/useAuth';
import { FeedbackModal } from '@/features/feedback/components/FeedbackModal';
import { ReportProblemModal } from '@/features/feedback/components/ReportProblemModal';
import { ProductHowItWorks } from '@/features/products/components/ProductHowItWorks';
import { useProduct } from '@/features/products/hooks/useProducts';
import { useAssistant } from '../hooks/useKnowledgeAssistant';
import { SourcePanel } from '../components/SourcePanel';
import { SuggestedQuestionsEditor } from '../components/SuggestedQuestionsEditor';
import { RoomControls } from '../components/RoomControls';

const KNOWLEDGE_ASSISTANT_SLUG = 'knowledge-assistant';

const KA_ACCEPT =
  '.pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document';

export function KnowledgeAssistantPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const me = useMe();
  const isSignedIn = Boolean(me.data?.user);
  const product = useProduct(KNOWLEDGE_ASSISTANT_SLUG);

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

  return (
    <PageTransition>
      <Section surface="ink" className="py-12 sm:py-16" containerClassName="max-w-3xl">
        <FadeIn>
          <Link to="/products" className="text-sm text-cream/70 underline-offset-4 hover:text-cream hover:underline">
            {t('products.back')}
          </Link>
          <PageHeader onDark className="mt-5" title={p.title} lede={p.what} />
        </FadeIn>
      </Section>

      <Section surface="cream" className="py-14 sm:py-20" containerClassName="max-w-3xl">
        {!isSignedIn ? (
          // The product surface is open to anyone; setting it up (adding sources) routes to sign-in.
          <div className="space-y-10">
            <FadeIn>
              <KaHowItWorks />
            </FadeIn>
            <FadeIn>
              <GatedSourcePreview onSignIn={() => navigate('/login')} />
            </FadeIn>
          </div>
        ) : (
          <Body />
        )}
      </Section>
    </PageTransition>
  );
}

function GatedSourcePreview({ onSignIn }: { onSignIn: () => void }) {
  const { t } = useTranslation();
  const [file, setFile] = useState<File | null>(null);
  return (
    <Card padding="lg" bleed className="sm:shadow-soft">
      <Heading as="h2" level={4}>
        {t('ka.sources.title')}
      </Heading>
      <div className="mt-6 space-y-4">
        <FileField
          id="ka-source-file"
          accept={KA_ACCEPT}
          hint={t('ka.sources.dropHint', { mb: 5 })}
          selectedName={file?.name ?? null}
          onSelect={setFile}
        />
        <div className="space-y-3">
          <Button className="w-full" size="lg" onClick={onSignIn}>
            {t('ka.sources.add')}
          </Button>
          <Text variant="muted" size="sm" className="text-center">
            {t('ka.sources.costNote')}
          </Text>
        </div>
      </div>
    </Card>
  );
}

function KaHowItWorks() {
  const { t } = useTranslation();
  return (
    <ProductHowItWorks
      className="border-b border-ink/10 pb-8"
      title={t('ka.how.title')}
      steps={[t('ka.how.step1'), t('ka.how.step2'), t('ka.how.step3')]}
      notes={[t('ka.how.note1'), t('ka.how.note2'), t('ka.how.charge')]}
    />
  );
}

function Body() {
  const { t } = useTranslation();
  const assistant = useAssistant();

  if (assistant.isLoading) {
    return <Spinner size="lg" />;
  }
  if (assistant.isError) {
    const code = assistant.error instanceof ApiError ? assistant.error.code : undefined;
    const notLive = code === 'product_not_live' || code === 'product_maintenance';
    return (
      <Card padding="lg" className="shadow-soft">
        <Text>{notLive ? t('ka.notLive.body') : t('ka.errors.generic')}</Text>
      </Card>
    );
  }

  const view = assistant.data!.assistant;
  return (
    <div className="space-y-10">
      <FadeIn>
        <KaHowItWorks />
      </FadeIn>

      <FadeIn>
        <SourcePanel caps={assistant.data!.caps} costs={assistant.data!.costs} />
      </FadeIn>

      <FadeIn>
        <div>
          <SuggestedQuestionsEditor value={view.suggested_questions} />
          <RoomControls assistant={view} />
        </div>
      </FadeIn>

      <div className="flex justify-end gap-6">
        <FeedbackModal slug={KNOWLEDGE_ASSISTANT_SLUG} />
        <ReportProblemModal slug={KNOWLEDGE_ASSISTANT_SLUG} />
      </div>
    </div>
  );
}
