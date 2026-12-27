/** @fileoverview A calm lifecycle-status pill for the operator Products panel (cream/ink palette only;
 *  maintenance uses the warm error tone). Operator chrome is single-language English. */
import { cn } from '@/shared/lib/cn';
import type { AdminProductStatus } from '../schemas/admin';

const STATUS_STYLE: Record<AdminProductStatus, string> = {
  live: 'bg-ink text-cream',
  beta: 'border border-ink/25 text-ink',
  coming_soon: 'border border-ink/15 text-muted',
  draft: 'border border-ink/15 text-muted',
  maintenance: 'border border-error/40 text-error',
};

export const PRODUCT_STATUS_LABEL: Record<AdminProductStatus, string> = {
  live: 'Live',
  beta: 'Beta',
  coming_soon: 'Coming soon',
  draft: 'Draft',
  maintenance: 'Maintenance',
};

export function ProductStatusBadge({ status }: { status: AdminProductStatus }) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium',
        STATUS_STYLE[status],
      )}
    >
      {PRODUCT_STATUS_LABEL[status]}
    </span>
  );
}
