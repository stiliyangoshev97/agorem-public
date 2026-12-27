/** @fileoverview Proof — why this is worth trusting: two substance points and the named engineer behind it. Band 04. */
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Heading, Section, Text } from '@/shared/components/ui';
import { FadeIn } from '@/shared/components/motion';
import { BandHeader } from './BandHeader';

const POINTS = ['point1', 'point2'] as const;

export function Proof() {
  const { t } = useTranslation();
  return (
    <Section surface="cream" containerClassName="max-w-5xl">
      <BandHeader index="04" eyebrow={t('home.proof.kicker')} title={t('home.proof.title')} />
      <div className="mt-12 grid gap-10 border-t border-ink/10 pt-10 sm:grid-cols-2 sm:gap-0 sm:divide-x sm:divide-ink/10">
        {POINTS.map((p, i) => (
          <FadeIn key={p} delay={i * 0.06} className="sm:px-10 sm:first:pl-0 sm:last:pr-0">
            <Heading as="h3" level={4}>
              {t(`home.proof.${p}.title`)}
            </Heading>
            <Text variant="muted" className="mt-3 leading-relaxed">
              {t(`home.proof.${p}.body`)}
            </Text>
          </FadeIn>
        ))}
      </div>

      <FadeIn delay={0.1}>
        <div className="mt-12 rounded-2xl border border-ink/10 bg-cream p-8 shadow-soft sm:p-10">
          <div className="grid gap-8 sm:grid-cols-[auto_1fr] sm:items-start">
            <span
              aria-hidden
              className="flex h-16 w-16 items-center justify-center rounded-2xl border border-ink/10 bg-sand font-serif text-2xl tracking-wide text-ink shadow-soft sm:h-20 sm:w-20"
            >
              SG
            </span>
            <div>
              <Heading as="h3" level={3}>
                {t('home.founder.title')}
              </Heading>
              <Text variant="muted" size="sm" className="mt-1">
                {t('home.founder.role')}
              </Text>
              <Text variant="muted" className="mt-4 max-w-2xl leading-relaxed">
                {t('home.founder.body')}
              </Text>
              <Link
                to="/about"
                className="mt-5 inline-block text-sm font-medium text-ink underline-offset-4 hover:underline"
              >
                {t('home.founder.cta')}
              </Link>
            </div>
          </div>
        </div>
      </FadeIn>
    </Section>
  );
}
