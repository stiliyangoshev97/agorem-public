/** @fileoverview About — a brief, human read on the engineer behind Agorem, then the single diagnostic CTA.
 *  Two bands carry the home rhythm: a cream introduction, then a warm-black closing band. */
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Heading, PageHeader, Section, Text, buttonVariants } from '@/shared/components/ui';
import { PageTransition, FadeIn } from '@/shared/components/motion';
import { cn } from '@/shared/lib/cn';

export function AboutPage() {
  const { t } = useTranslation();

  return (
    <PageTransition>
      <Section surface="cream" className="pb-20 pt-24 sm:pb-24 sm:pt-32">
        <div className="max-w-2xl">
          <FadeIn>
            <PageHeader eyebrow={t('home.founder.kicker')} title={t('about.title')} />
          </FadeIn>
          <FadeIn delay={0.05}>
            <div className="mt-10 flex items-center gap-4">
              <span
                aria-hidden
                className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-ink font-serif text-xl text-cream"
              >
                SG
              </span>
              <div>
                <p className="font-serif text-lg text-ink">{t('home.founder.title')}</p>
                <p className="text-sm text-muted">{t('home.founder.role')}</p>
              </div>
            </div>
          </FadeIn>
          <FadeIn delay={0.1}>
            <Text className="mt-10 text-lg leading-relaxed">{t('about.body1')}</Text>
          </FadeIn>
          <FadeIn delay={0.15}>
            <Text variant="muted" className="mt-5 leading-relaxed">
              {t('about.body2')}
            </Text>
          </FadeIn>
        </div>
      </Section>

      <Section surface="ink">
        <div className="max-w-2xl">
          <FadeIn>
            <Heading as="h2" level={2} className="text-cream">
              {t('home.closing.title')}
            </Heading>
            <Text className="mt-5 leading-relaxed text-cream/75">{t('home.closing.body')}</Text>
            <Link
              to="/diagnostic"
              className={cn(buttonVariants({ variant: 'inverse', size: 'lg' }), 'mt-9')}
            >
              {t('cta.diagnostic')}
            </Link>
          </FadeIn>
        </div>
      </Section>
    </PageTransition>
  );
}
