/** @fileoverview The in-context wallet line on a product page, for a signed-in owner: how many credits they
 * have, what this product costs, and (only when on an active plan with an allowance period) when the allowance
 * next resets. Read-only and never a gate (RunGate owns the gating); it just saves a trip to the account to
 * judge affordability. Renders nothing until the wallet has loaded. */
import { useTranslation } from 'react-i18next';
import { Text } from '@/shared/components/ui';
import { useWallet } from '../hooks/useCredits';

export function ProductBalanceNote({ cost, className }: { cost: number; className?: string }) {
  const { t, i18n } = useTranslation();
  const wallet = useWallet();
  const w = wallet.data;
  if (!w) return null;

  const fmt = (n: number) => new Intl.NumberFormat(i18n.language).format(n);
  // The allowance resets at the subscription's period end; fall back to it when the wallet's own
  // period-end was never populated, so an active plan always shows when more credits arrive.
  const resetIso = w.allowance_period_end ?? w.subscription?.current_period_end ?? null;
  const onPlan = w.subscription?.status === 'active' && Boolean(resetIso);
  const resetDate =
    onPlan && resetIso
      ? new Date(resetIso).toLocaleDateString(i18n.language, {
          year: 'numeric',
          month: 'long',
          day: 'numeric',
        })
      : null;

  return (
    <Text variant="muted" size="sm" className={className}>
      {resetDate
        ? t('products.balance.withReset', { have: fmt(w.spendable_credits), cost: fmt(cost), date: resetDate })
        : t('products.balance.line', { have: fmt(w.spendable_credits), cost: fmt(cost) })}
    </Text>
  );
}
