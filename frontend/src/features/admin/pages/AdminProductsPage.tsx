/** @fileoverview Operator Products panel: every product (including the ones clients cannot see yet), each
 *  with its lifecycle status, price, tester count, and lifetime runs. A mirror of the public catalogue for
 *  the operator, linking to the per-product lifecycle control. Products are authored in code; this panel
 *  controls only status, the beta tester list, and the client messages. */
import { Link } from 'react-router-dom';
import { Card, PageHeader, Spinner, Text } from '@/shared/components/ui';
import { useAdminProducts } from '../hooks/useAdmin';
import { ProductStatusBadge } from '../components/ProductStatusBadge';

export function AdminProductsPage() {
  const products = useAdminProducts();

  return (
    <div>
      <PageHeader
        eyebrow="Catalogue"
        title="Products"
        level={2}
        lede="Every product, including the ones clients cannot see yet. Open one to set its status, beta testers, and client messages. A product's copy and price live in code; this panel controls only its lifecycle."
      />

      <div className="mt-8 space-y-3">
        {products.isPending ? (
          <Spinner />
        ) : products.isError ? (
          <Text variant="muted">Could not load products.</Text>
        ) : products.data.products.length === 0 ? (
          <Text variant="muted">No products yet. Products are added in code.</Text>
        ) : (
          products.data.products.map((p) => (
            <Link key={p.slug} to={`/admin/products/${p.slug}`} className="block">
              <Card padding="lg" className="transition-colors hover:border-ink/20">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-3">
                      <Text className="font-medium">{p.title || p.slug}</Text>
                      <ProductStatusBadge status={p.status} />
                      {!p.is_active && <span className="text-xs text-error">retired</span>}
                    </div>
                    <Text variant="muted" size="sm" className="mt-0.5">
                      {p.slug}
                    </Text>
                  </div>
                  <div className="flex items-center gap-5 text-sm text-muted">
                    <span>{p.cost_credits} credits</span>
                    {p.status === 'beta' && (
                      <span>
                        {p.beta_count} {p.beta_count === 1 ? 'tester' : 'testers'}
                      </span>
                    )}
                    <span>
                      {p.run_count} {p.run_count === 1 ? 'run' : 'runs'}
                    </span>
                  </div>
                </div>
              </Card>
            </Link>
          ))
        )}
      </div>
    </div>
  );
}
