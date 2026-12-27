/** DocumentSheet — a designed document container: a rounded cream sheet (soft shadow) with an optional header region (which may be ink) over a measure-capped body. Used by the diagnostic report and the agreement, so both read as real documents, not text on a field. `bare` drops the outer chrome for embedding inside another panel. */
import type { ReactNode } from 'react';
import { cn } from '@/shared/lib/cn';

export function DocumentSheet({
  header,
  children,
  className,
  bodyClassName,
  bare = false,
}: {
  header?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
  bare?: boolean;
}) {
  return (
    <article
      className={cn(
        bare ? '' : 'overflow-hidden rounded-2xl border border-ink/10 bg-cream shadow-soft',
        className,
      )}
    >
      {header}
      <div className={cn('px-6 py-8 sm:px-10 sm:py-10', bare && 'px-0 sm:px-0', bodyClassName)}>{children}</div>
    </article>
  );
}
