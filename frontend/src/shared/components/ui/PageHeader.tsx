/** PageHeader — the non-Home grounded title: an eyebrow (hairline + kicker, optional index), a serif title, and an optional lede. `onDark` flips the type to cream on a dark surface. The reusable replacement for a floating page-top Heading. */
import type { ReactNode } from 'react';
import { cn } from '@/shared/lib/cn';
import { Heading } from './Heading';
import { Text } from './Text';

export interface PageHeaderProps {
  eyebrow?: string;
  index?: string;
  title: ReactNode;
  lede?: ReactNode;
  level?: 1 | 2;
  onDark?: boolean;
  className?: string;
}

export function PageHeader({ eyebrow, index, title, lede, level = 1, onDark = false, className }: PageHeaderProps) {
  const Tag = (`h${level}`) as 'h1' | 'h2';
  return (
    <div className={cn('max-w-2xl', className)}>
      {eyebrow && (
        <div className="flex items-center gap-3.5">
          {index && (
            <span className={cn('font-sans text-sm font-medium tabular-nums', onDark ? 'text-cream/40' : 'text-ink/45')}>
              {index}
            </span>
          )}
          <span aria-hidden className={cn('h-px w-8', onDark ? 'bg-cream/25' : 'bg-ink/20')} />
          <span className={cn('font-sans text-sm uppercase tracking-[0.2em]', onDark ? 'text-cream/60' : 'text-muted')}>
            {eyebrow}
          </span>
        </div>
      )}
      <Heading as={Tag} level={level} className={cn(eyebrow && 'mt-5', onDark && 'text-cream')}>
        {title}
      </Heading>
      {lede && (
        <Text size="lg" className={cn('mt-5 leading-relaxed', onDark ? 'text-cream/80' : 'text-ink/80')}>
          {lede}
        </Text>
      )}
    </div>
  );
}
