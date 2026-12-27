/** @fileoverview BandHeader — the grounding spine: a section index, a hairline, an uppercase kicker, then the title. Always left-anchored so every band shares one grid. */
import { Heading } from '@/shared/components/ui';
import { FadeIn } from '@/shared/components/motion';
import { cn } from '@/shared/lib/cn';
import { Kicker } from './Kicker';

interface BandHeaderProps {
  eyebrow: string;
  title?: string;
  index?: string;
  titleLevel?: 2 | 3;
  /** On the dark-moment surface: flip the spine + title to cream. */
  onDark?: boolean;
}

export function BandHeader({ eyebrow, title, index, titleLevel = 2, onDark = false }: BandHeaderProps) {
  const Tag = (`h${titleLevel}`) as 'h2' | 'h3';
  return (
    <FadeIn>
      <div className="max-w-2xl">
        <div className="flex items-center gap-3.5">
          {index && (
            <span
              className={cn('font-sans text-sm font-medium tabular-nums', onDark ? 'text-cream/40' : 'text-ink/45')}
            >
              {index}
            </span>
          )}
          <span aria-hidden className={cn('h-px w-8', onDark ? 'bg-cream/25' : 'bg-ink/20')} />
          <Kicker className={onDark ? 'text-cream/60' : undefined}>{eyebrow}</Kicker>
        </div>
        {title && (
          <Heading as={Tag} level={titleLevel} className={cn('mt-5', onDark && 'text-cream')}>
            {title}
          </Heading>
        )}
      </div>
    </FadeIn>
  );
}
