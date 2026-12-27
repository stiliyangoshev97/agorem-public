/** Heading — serif display type (Cormorant Garamond), calm sizes. */
import { cva, type VariantProps } from 'class-variance-authority';
import type { HTMLAttributes } from 'react';
import { cn } from '@/shared/lib/cn';

const headingVariants = cva('font-serif text-ink tracking-tight break-words', {
  variants: {
    level: {
      1: 'text-4xl sm:text-5xl leading-tight',
      2: 'text-3xl sm:text-4xl leading-tight',
      3: 'text-2xl leading-snug',
      4: 'text-xl leading-snug',
    },
  },
  defaultVariants: { level: 2 },
});

type Tag = 'h1' | 'h2' | 'h3' | 'h4';

export interface HeadingProps
  extends HTMLAttributes<HTMLHeadingElement>,
    VariantProps<typeof headingVariants> {
  as?: Tag;
}

export function Heading({ className, level, as, ...props }: HeadingProps) {
  const Tag: Tag = as ?? (`h${level ?? 2}` as Tag);
  return <Tag className={cn(headingVariants({ level }), className)} {...props} />;
}
