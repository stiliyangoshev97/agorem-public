/** @fileoverview Offer: the three outcomes of handing work to a product (hours back, money kept, off your mind). Band 02. */
import { useTranslation } from 'react-i18next';
import { Section, Heading, Text } from '@/shared/components/ui';
import { FadeIn } from '@/shared/components/motion';
import { BandHeader } from './BandHeader';
import { SHAPE_ICONS } from './icons';

const SHAPES = ['shape1', 'shape2', 'shape3'] as const;

export function Offer() {
  const { t } = useTranslation();
  return (
    <Section surface="cream" containerClassName="max-w-5xl">
      <BandHeader index="02" eyebrow={t('home.offer.kicker')} title={t('home.offer.title')} />
      <div className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {SHAPES.map((s, i) => {
          const Icon = SHAPE_ICONS[s];
          return (
            <FadeIn key={s} delay={i * 0.06}>
              <div className="flex h-full flex-col rounded-2xl border border-ink/10 bg-cream p-8 shadow-soft sm:p-9">
                <span className="inline-flex h-12 w-12 items-center justify-center rounded-xl border border-ink/10 bg-sand text-ink">
                  {Icon ? <Icon /> : null}
                </span>
                <Heading as="h3" level={4} className="mt-6">
                  {t(`home.offer.${s}.title`)}
                </Heading>
                <Text variant="muted" className="mt-3 flex-1 leading-relaxed">
                  {t(`home.offer.${s}.body`)}
                </Text>
              </div>
            </FadeIn>
          );
        })}
      </div>
      <FadeIn delay={0.12}>
        <Text variant="muted" size="sm" className="mt-8 max-w-2xl leading-relaxed">
          {t('home.offer.note')}
        </Text>
      </FadeIn>
    </Section>
  );
}
