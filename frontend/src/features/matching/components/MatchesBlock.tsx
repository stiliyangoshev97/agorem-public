/** @fileoverview MatchesBlock — the products that fit the signed-in owner, shown on the report + account.
 *
 * Fed by GET /api/account/matches (the owner's current matches, from his latest diagnostic). Renders
 * nothing while loading or when logged out (a 401 errors quietly). On the report it leads with the
 * fitting products (or an honest "nothing fits yet"); on the account it is a sibling card. Each product
 * is shown in its OWN approved copy; no score, no price beyond the credit cost chip.
 */
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Card, Heading, LoadMore, Text, buttonVariants } from '@/shared/components/ui';
import { ACCOUNT_GRID_PAGE_SIZE } from '@/shared/lib/pagination';
import { CostChip } from '@/features/products/components/CostChip';
import { ProductIcon, ArrowRight } from '@/features/products/components/icons';
import { useAccountMatches } from '../hooks/useMatching';
import type { MatchedProduct } from '../schemas/matching';

function MatchedCard({ product }: { product: MatchedProduct }) {
  const { t } = useTranslation();
  return (
    <Link to={`/products/${product.slug}`} className="group block h-full focus:outline-none">
      <Card
        padding="md"
        className="flex h-full flex-col shadow-soft transition-all duration-300 ease-calm hover:-translate-y-0.5 hover:border-ink/20"
      >
        <div className="flex items-start justify-between gap-3">
          <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-ink/10 bg-sand text-ink">
            <ProductIcon slug={product.slug} />
          </span>
          <CostChip credits={product.cost_credits} />
        </div>
        <Heading as="h3" level={4} className="mt-4">
          {product.title}
        </Heading>
        <Text variant="muted" size="sm" className="mt-2 flex-1 leading-relaxed">
          {product.what}
        </Text>
        <span className="mt-4 inline-flex items-center gap-1.5 text-sm font-medium text-ink">
          {t('products.card.use')}
          <ArrowRight className="transition-transform duration-300 ease-calm group-hover:translate-x-0.5" />
        </span>
      </Card>
    </Link>
  );
}

export function MatchesBlock({ context }: { context: 'report' | 'account' }) {
  const { t } = useTranslation();
  const matches = useAccountMatches();
  // The heading still counts every match; the grid reveals a tight batch at a time so the account (which
  // stacks this beside "products you have used") never becomes a wall of cards.
  const [visible, setVisible] = useState(ACCOUNT_GRID_PAGE_SIZE);

  // Logged out (401) or still loading: render nothing, calmly.
  if (matches.isLoading || matches.isError) return null;

  const products = matches.data?.products ?? [];
  const hasDiagnostic = matches.data?.has_diagnostic ?? false;
  // An owner who has never run the diagnostic is invited, not told "nothing fits" (account only;
  // the report is always post-diagnostic). A non-empty list never reaches this branch.
  const showInvite = context === 'account' && products.length === 0 && !hasDiagnostic;
  const isReport = context === 'report';

  // The report leads with a counted, affirming heading ("3 products fit your business"); a flat label
  // would bury the result the owner came for. The account keeps its calm static title.
  const title = showInvite
    ? t('matches.account.inviteTitle')
    : isReport && products.length > 0
      ? t('matches.report.titleCount', { count: products.length })
      : t(isReport ? 'matches.report.title' : 'matches.account.title');
  const empty = t(isReport ? 'matches.report.empty' : 'matches.account.empty');

  const inner = (
    <>
      <Heading as="h2" level={4}>
        {title}
      </Heading>
      {showInvite ? (
        <div className="mt-3">
          <Text variant="muted" className="max-w-2xl leading-relaxed">
            {t('matches.account.inviteBody')}
          </Text>
          <Link to="/diagnostic" className={`${buttonVariants({ variant: 'primary' })} mt-5`}>
            {t('cta.diagnostic')}
          </Link>
        </div>
      ) : products.length === 0 ? (
        <Text variant="muted" className="mt-3 max-w-2xl leading-relaxed">
          {empty}
        </Text>
      ) : (
        <>
          <div className="mt-5 grid gap-5 sm:grid-cols-2">
            {products.slice(0, visible).map((p) => (
              <MatchedCard key={p.slug} product={p} />
            ))}
          </div>
          {products.length > visible && (
            <LoadMore
              onClick={() => setVisible((v) => v + ACCOUNT_GRID_PAGE_SIZE)}
              loading={false}
              label={t('common.loadMore')}
            />
          )}
        </>
      )}
    </>
  );

  if (context === 'account') {
    return <Card padding="lg">{inner}</Card>;
  }
  return <section className="mb-14">{inner}</section>;
}
