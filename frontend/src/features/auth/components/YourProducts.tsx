/** @fileoverview Account panel: the products the signed-in owner has used at least once, most recently
 * used first. Each is the catalogue `ProductCard` (one click back in to use it again) with a quiet
 * last-used line beneath; a product no longer offered is marked "no longer available". A collapsed-by-default
 * `Disclosure` (history, not the point of the account), capped at a small grid batch with "Load more", and
 * hidden entirely when the owner has used nothing yet. Cream card, no inversion. */
import { useTranslation } from 'react-i18next';
import { Card, Disclosure, LoadMore, Text } from '@/shared/components/ui';
import { ProductCard } from '@/features/products/components/ProductCard';
import { useUsedProducts } from '@/features/products/hooks/useProducts';

export function YourProducts() {
  const { t, i18n } = useTranslation();
  const used = useUsedProducts();
  const items = (used.data?.pages ?? []).flatMap((p) => p.products);

  // A returning-reference list: while it loads, or when the owner has used nothing yet, it adds nothing to
  // the account, so it stays out of the stack entirely (no empty collapsed row).
  if (used.isPending || items.length === 0) return null;

  const formatDate = (iso: string) =>
    new Date(iso).toLocaleDateString(i18n.language, { year: 'numeric', month: 'short', day: 'numeric' });

  return (
    <Card padding="lg">
      <Disclosure
        title={t('account.products.title')}
        count={items.length}
        hasMore={Boolean(used.hasNextPage)}
      >
        <div className="mt-5 grid gap-5 sm:grid-cols-2">
          {items.map((product) => (
            <div key={product.slug} className="flex flex-col gap-2">
              <ProductCard product={product} />
              <Text variant="muted" size="sm" className="px-1">
                {product.active
                  ? t('account.products.lastUsed', { date: formatDate(product.last_used_at) })
                  : t('account.products.inactive')}
              </Text>
            </div>
          ))}
        </div>
        {used.hasNextPage && (
          <LoadMore
            onClick={() => void used.fetchNextPage()}
            loading={used.isFetchingNextPage}
            label={t('common.loadMore')}
          />
        )}
      </Disclosure>
    </Card>
  );
}
