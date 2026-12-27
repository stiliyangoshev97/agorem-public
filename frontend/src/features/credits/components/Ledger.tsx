/** @fileoverview Account ledger: the append-only credit activity, newest first. Reads in credits.
 *
 * Top-up rows also show the euro paid (the recorded accounting figure); spends show the credits used.
 */
import { useTranslation } from 'react-i18next';
import { Card, Disclosure, LoadMore, Spinner, Text } from '@/shared/components/ui';
import { cn } from '@/shared/lib/cn';
import { useTransactions } from '../hooks/useCredits';
import type { Transaction } from '../schemas/credits';

export function Ledger() {
  const { t, i18n } = useTranslation();
  const txs = useTransactions();
  const items = (txs.data?.pages ?? []).flatMap((p) => p.transactions);

  const formatDate = (iso: string) =>
    new Date(iso).toLocaleDateString(i18n.language, { year: 'numeric', month: 'short', day: 'numeric' });

  const formatEuro = (cents: number) =>
    new Intl.NumberFormat(i18n.language, { style: 'currency', currency: 'EUR' }).format(
      Math.abs(cents) / 100,
    );

  const signed = (n: number) => (n > 0 ? `+${n}` : `${n}`);

  // The subscription life-event rows show the euro charged (started / renewed) and label the plan from the
  // row's interval, so an annual renewal never reads "Monthly". Canceled / payment-failed rows move no
  // credits, so they carry no credit figure.
  const SUBSCRIPTION_KINDS = [
    'subscription_started',
    'subscription_renewed',
    'subscription_canceled',
    'subscription_payment_failed',
  ];
  const EURO_KINDS = ['topup', 'refund', 'subscription_started', 'subscription_renewed'];

  const labelFor = (tx: Transaction) => {
    if (tx.kind === 'spend' && tx.product_title)
      return t('credits.ledger.spentOn', { product: tx.product_title });
    if (SUBSCRIPTION_KINDS.includes(tx.kind))
      return t(`credits.ledger.kind.${tx.kind}`, {
        plan: t(`credits.ledger.plan.${tx.interval ?? 'unknown'}`),
      });
    return t(`credits.ledger.kind.${tx.kind}`);
  };

  return (
    <Card>
      <Disclosure
        title={t('credits.ledger.title')}
        count={items.length > 0 ? items.length : undefined}
        hasMore={Boolean(txs.hasNextPage)}
      >
        {txs.isLoading ? (
          <div className="mt-5">
            <Spinner />
          </div>
        ) : items.length === 0 ? (
          <Text variant="muted" size="sm" className="mt-3">
            {t('credits.ledger.empty')}
          </Text>
        ) : (
          <ul className="mt-5 divide-y divide-ink/10">
            {items.map((tx: Transaction, i) => (
              <li key={`${tx.created_at}-${i}`} className="flex items-center justify-between gap-4 py-3">
                <div className="min-w-0">
                  <Text className="text-sm">{labelFor(tx)}</Text>
                  <Text variant="muted" size="sm">
                    {formatDate(tx.created_at)}
                    {EURO_KINDS.includes(tx.kind) && tx.amount_cents != null
                      ? ` · ${t('credits.ledger.euro', { amount: formatEuro(tx.amount_cents) })}`
                      : ''}
                  </Text>
                </div>
                {tx.credits_delta !== 0 && (
                  <Text className={cn('text-sm tabular-nums', tx.credits_delta < 0 ? 'text-muted' : 'text-ink')}>
                    {t('credits.ledger.delta', { delta: signed(tx.credits_delta) })}
                  </Text>
                )}
              </li>
            ))}
          </ul>
        )}

        {txs.hasNextPage && (
          <LoadMore
            onClick={() => void txs.fetchNextPage()}
            loading={txs.isFetchingNextPage}
            label={t('common.loadMore')}
          />
        )}
      </Disclosure>
    </Card>
  );
}
