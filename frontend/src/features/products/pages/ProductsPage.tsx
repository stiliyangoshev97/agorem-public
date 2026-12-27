/** @fileoverview Products catalog: a calm grid of the live registry, closing on a dark cross-sell to the diagnostic. Browsing is open; running is gated. */
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Container, Heading, LoadMore, PageHeader, Section, Spinner, Text, buttonVariants } from '@/shared/components/ui';
import { PageTransition, FadeIn } from '@/shared/components/motion';
import { useProducts } from '../hooks/useProducts';
import { ProductCard } from '../components/ProductCard';

export function ProductsPage() {
  const { t } = useTranslation();
  const products = useProducts();
  const items = (products.data?.pages ?? []).flatMap((p) => p.products);

  return (
    <PageTransition>
      <Container className="max-w-5xl py-20 sm:py-24">
        <FadeIn>
          <PageHeader eyebrow={t('products.kicker')} title={t('products.title')} lede={t('products.lede')} />
        </FadeIn>

        <div className="mt-12">
          {products.isLoading ? (
            <Spinner />
          ) : products.isError ? (
            <Text variant="muted">{t('products.error')}</Text>
          ) : items.length === 0 ? (
            <Text variant="muted">{t('products.empty')}</Text>
          ) : (
            <>
              <div className="grid gap-6 sm:grid-cols-2">
                {items.map((p, i) => (
                  <FadeIn key={p.slug} delay={i * 0.05}>
                    <ProductCard product={p} />
                  </FadeIn>
                ))}
              </div>
              {products.hasNextPage && (
                <LoadMore
                  onClick={() => void products.fetchNextPage()}
                  loading={products.isFetchingNextPage}
                  label={t('common.loadMore')}
                />
              )}
            </>
          )}
        </div>
      </Container>

      <Section surface="ink" className="py-24 sm:py-28" containerClassName="mx-auto max-w-2xl text-center">
        <FadeIn>
          <span aria-hidden className="mx-auto mb-6 block h-px w-9 bg-cream/30" />
          <Heading as="h2" level={2} className="text-cream">
            {t('products.closing.title')}
          </Heading>
          <Text size="lg" className="mt-5 leading-relaxed text-cream/70">
            {t('products.closing.body')}
          </Text>
          <div className="mt-8">
            <Link to="/diagnostic" className={buttonVariants({ variant: 'inverse', size: 'lg' })}>
              {t('cta.diagnostic')}
            </Link>
          </div>
        </FadeIn>
      </Section>
    </PageTransition>
  );
}
