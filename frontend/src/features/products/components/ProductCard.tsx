/** @fileoverview One catalog card: an icon, title, what/who, the cost chip, and one obvious way in. The card
 * is the action. A coming_soon product (not yet runnable in production) renders as a calm, dimmed,
 * non-link card with a "Coming soon" label instead of the way in. */
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Card, Heading, Text } from '@/shared/components/ui';
import { cn } from '@/shared/lib/cn';
import { ProductIcon, ArrowRight } from './icons';
import { CostChip } from './CostChip';
import type { ProductSummary } from '../schemas/products';

export function ProductCard({ product }: { product: ProductSummary }) {
  const { t } = useTranslation();
  const comingSoon = !product.runnable;
  const pausedLabel = product.status === 'maintenance' ? t('common.maintenance') : t('common.comingSoon');

  const body = (
    <Card
      padding="lg"
      className={cn(
        'flex h-full flex-col shadow-soft',
        comingSoon
          ? 'opacity-60'
          : 'transition-all duration-300 ease-calm hover:-translate-y-0.5 hover:border-ink/20',
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <span className="inline-flex h-12 w-12 items-center justify-center rounded-xl border border-ink/10 bg-sand text-ink">
          <ProductIcon slug={product.slug} />
        </span>
        <CostChip credits={product.cost_credits} />
      </div>
      <Heading as="h2" level={4} className="mt-6">
        {product.title}
      </Heading>
      <Text variant="muted" size="sm" className="mt-2 flex-1 leading-relaxed">
        {product.what}
      </Text>
      {product.who && (
        <Text variant="muted" size="sm" className="mt-1">
          {product.who}
        </Text>
      )}
      {comingSoon ? (
        <span className="mt-6 inline-flex items-center text-sm font-medium text-muted">
          {pausedLabel}
        </span>
      ) : (
        <span className="mt-6 inline-flex items-center gap-1.5 text-sm font-medium text-ink">
          {t('products.card.use')}
          <ArrowRight className="transition-transform duration-300 ease-calm group-hover:translate-x-0.5" />
        </span>
      )}
    </Card>
  );

  if (comingSoon) {
    return (
      <div className="block h-full" aria-disabled="true">
        {body}
      </div>
    );
  }
  return (
    <Link to={`/products/${product.slug}`} className="group block h-full focus:outline-none">
      {body}
    </Link>
  );
}
