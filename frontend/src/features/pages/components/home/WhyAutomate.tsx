/** @fileoverview WhyAutomate — the honest hook: automating is worth it only when it truly fits. Left-anchored statement (band 01). */
import { useTranslation } from 'react-i18next';
import { Section, Text } from '@/shared/components/ui';
import { FadeIn } from '@/shared/components/motion';
import { BandHeader } from './BandHeader';

export function WhyAutomate() {
  const { t } = useTranslation();
  return (
    <Section surface="ink" containerClassName="max-w-5xl">
      <BandHeader index="01" eyebrow={t('home.why.kicker')} title={t('home.why.title')} onDark />
      <FadeIn delay={0.1}>
        <Text size="lg" className="mt-8 max-w-2xl leading-relaxed text-cream/80">
          {t('home.why.body')}
        </Text>
      </FadeIn>
    </Section>
  );
}
