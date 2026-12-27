/** @fileoverview ClosingCta — the one dark moment: a warm-black band, cream type, products primary with the diagnostic as the quiet finder. The page resolves into ink. */
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Section, Heading, Text, buttonVariants } from '@/shared/components/ui';
import { FadeIn } from '@/shared/components/motion';

export function ClosingCta() {
  const { t } = useTranslation();
  return (
    <Section surface="ink" className="py-28 sm:py-36" containerClassName="mx-auto max-w-2xl text-center">
      <FadeIn>
        <span aria-hidden className="mx-auto mb-7 block h-px w-9 bg-cream/30" />
        <Heading as="h2" level={2} className="text-cream">
          {t('home.closing.title')}
        </Heading>
        <Text size="lg" className="mt-6 leading-relaxed text-cream/70">
          {t('home.closing.body')}
        </Text>
        <div className="mt-10 flex flex-col items-center gap-4 sm:flex-row sm:justify-center">
          <Link to="/products" className={buttonVariants({ variant: 'inverse', size: 'lg' })}>
            {t('cta.products')}
          </Link>
          <Link to="/diagnostic" className={buttonVariants({ variant: 'inverse-outline', size: 'lg' })}>
            {t('cta.diagnostic')}
          </Link>
        </div>
      </FadeIn>
    </Section>
  );
}
