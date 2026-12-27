/** @fileoverview RunCostLine — the quiet, always-visible cost of a use, shown directly under a product's
 * primary action button. A factual muted footnote (operational honesty: the owner knows what a press costs
 * before pressing), never a price baked onto the button label, never hidden behind a toggle. States the cost
 * only (not the balance, which ProductBalanceNote owns), so it reads the same for every viewer. */
import type { ReactNode } from 'react';
import { Text } from '@/shared/components/ui';
import { cn } from '@/shared/lib/cn';

export function RunCostLine({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <Text variant="muted" size="sm" className={cn('leading-relaxed', className)}>
      {children}
    </Text>
  );
}
