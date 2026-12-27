/** Card — soft cream panel with a quiet ink border. `bleed` drops the frame on mobile (DESIGN.md 6a). */
import { forwardRef, type HTMLAttributes } from 'react';
import { cn } from '@/shared/lib/cn';

type Padding = 'none' | 'sm' | 'md' | 'lg';

// Framed at every width. `lg` tightens to p-6 on phones, p-8 from sm up (mobile density; desktop unchanged).
const PADDING: Record<Padding, string> = { none: 'p-0', sm: 'p-4', md: 'p-6', lg: 'p-6 sm:p-8' };
// `bleed`: no frame or padding below sm, so the surface sits on the band like Understand and Sign on a phone.
const PADDING_BLEED: Record<Padding, string> = { none: 'p-0', sm: 'sm:p-4', md: 'sm:p-6', lg: 'sm:p-8' };

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  padding?: Padding;
  /** Bleed to the band on mobile (no border/background/padding below sm), framed from sm up. */
  bleed?: boolean;
}

export const Card = forwardRef<HTMLDivElement, CardProps>(
  ({ className, padding = 'md', bleed = false, ...props }, ref) => (
    <div
      ref={ref}
      className={cn(
        'transition-colors',
        bleed
          ? 'sm:rounded-2xl sm:border sm:border-ink/10 sm:bg-cream'
          : 'rounded-2xl border border-ink/10 bg-cream',
        (bleed ? PADDING_BLEED : PADDING)[padding],
        className,
      )}
      {...props}
    />
  ),
);
Card.displayName = 'Card';
