/** @fileoverview HowItWorks: the four steps as rungs on a left rail, plus the honesty note. Band 03, a dark band in the cream/black rhythm. */
import { useTranslation } from 'react-i18next';
import { Heading, Section, Text } from '@/shared/components/ui';
import { FadeIn } from '@/shared/components/motion';
import { BandHeader } from './BandHeader';

const STEPS = [1, 2, 3, 4] as const;

export function HowItWorks() {
  const { t } = useTranslation();
  return (
    <Section surface="ink" id="how-it-works" className="scroll-mt-20" containerClassName="max-w-5xl">
      <BandHeader index="03" eyebrow={t('home.how.kicker')} title={t('home.how.title')} onDark />
      <ol className="mt-12 border-l border-cream/15">
        {STEPS.map((n, i) => (
          <li key={n} className="grid grid-cols-[3rem_1fr] gap-5 py-6 pl-7 first:pt-0 last:pb-0 sm:gap-6">
            <span className="font-serif text-4xl leading-none text-cream/30 tabular-nums">{n}</span>
            <FadeIn delay={i * 0.05}>
              <Heading as="h3" level={4} className="text-cream">
                {t(`how.step${n}.title`)}
              </Heading>
              <Text className="mt-2 leading-relaxed text-cream/70">
                {t(`how.step${n}.body`)}
              </Text>
            </FadeIn>
          </li>
        ))}
      </ol>
      <FadeIn delay={0.1}>
        <div className="mt-12 max-w-2xl border-t border-cream/10 pt-8">
          <Text className="leading-relaxed text-cream">{t('how.honesty')}</Text>
        </div>
      </FadeIn>
    </Section>
  );
}
