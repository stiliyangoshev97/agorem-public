/** @fileoverview Brand 404 — a calm dark statement band with a single "Back home" action. */
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Heading, Section, Text, buttonVariants } from '@/shared/components/ui';
import { PageTransition } from '@/shared/components/motion';
import { cn } from '@/shared/lib/cn';

export function NotFoundPage() {
  const { t } = useTranslation();

  return (
    <PageTransition>
      <Section surface="ink" className="flex min-h-[72vh] items-center">
        <div className="mx-auto max-w-xl text-center">
          <div className="flex items-center justify-center gap-3.5">
            <span aria-hidden className="h-px w-8 bg-cream/25" />
            <span className="font-sans text-sm uppercase tracking-[0.2em] text-cream/60">404</span>
            <span aria-hidden className="h-px w-8 bg-cream/25" />
          </div>
          <Heading as="h1" level={1} className="mt-6 text-cream">
            {t('notFound.title')}
          </Heading>
          <Text className="mt-5 leading-relaxed text-cream/75">{t('notFound.body')}</Text>
          <Link to="/" className={cn(buttonVariants({ variant: 'inverse', size: 'lg' }), 'mt-10')}>
            {t('common.backHome')}
          </Link>
        </div>
      </Section>
    </PageTransition>
  );
}
