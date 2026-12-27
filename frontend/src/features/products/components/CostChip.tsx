/** @fileoverview CostChip — the credits cost as a small bordered chip, so the price reads as a deliberate
 *  object. One number per card, the same shape for every product. The Knowledge Assistant shows its per-answer
 *  price here like the others; its one-time per-source price lives on its own Add button (0.114.0). */
import { useTranslation } from 'react-i18next';
import { cn } from '@/shared/lib/cn';

export function CostChip({ credits, className }: { credits: number; className?: string }) {
  const { t } = useTranslation();
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full border border-ink/15 bg-cream px-3 py-1 text-xs font-medium tabular-nums text-ink',
        className,
      )}
    >
      {t('products.cost', { count: credits })}
    </span>
  );
}
