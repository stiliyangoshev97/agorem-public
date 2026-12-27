/** @fileoverview Hero — a left-anchored statement of what Agorem makes, with the products as the primary action and the diagnostic as the quiet finder, grounded by a top eyebrow and a baseline rule. */
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Container, Heading, Text, buttonVariants } from '@/shared/components/ui';
import { FadeIn } from '@/shared/components/motion';
import { Grain } from './Grain';
import { Kicker } from './Kicker';

export function Hero() {
  const { t } = useTranslation();

  return (
    <section className="relative overflow-hidden bg-cream">
      <Grain />
      <Container className="relative flex min-h-[82vh] max-w-5xl flex-col justify-center py-16">
        <FadeIn>
          <div className="flex items-center gap-3.5">
            <span aria-hidden className="h-px w-8 bg-ink/20" />
            <Kicker>{t('home.hero.kicker')}</Kicker>
          </div>
        </FadeIn>

        <FadeIn delay={0.06}>
          <Heading as="h1" level={1} className="mt-8 max-w-4xl text-5xl leading-[1.04] sm:text-6xl lg:text-7xl">
            {t('home.hero.headline')}
          </Heading>
        </FadeIn>

        <FadeIn delay={0.12}>
          <Text variant="muted" size="lg" className="mt-7 max-w-2xl leading-relaxed">
            {t('home.hero.sub')}
          </Text>
        </FadeIn>

        <FadeIn delay={0.18}>
          <div className="mt-10 flex flex-col gap-4 sm:flex-row sm:items-center">
            <Link to="/products" className={buttonVariants({ size: 'lg' })}>
              {t('cta.products')}
            </Link>
            <Link to="/diagnostic" className={buttonVariants({ variant: 'secondary', size: 'lg' })}>
              {t('cta.diagnostic')}
            </Link>
          </div>
        </FadeIn>
      </Container>
    </section>
  );
}
