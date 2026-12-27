/** Text — body copy (Inter), with muted/error/success variants. */
import { cva, type VariantProps } from 'class-variance-authority';
import type { HTMLAttributes } from 'react';
import { cn } from '@/shared/lib/cn';

const textVariants = cva('font-sans break-words', {
  variants: {
    variant: {
      default: 'text-ink',
      muted: 'text-muted',
      error: 'text-error',
      success: 'text-success',
    },
    size: { sm: 'text-sm', md: 'text-base', lg: 'text-lg' },
  },
  defaultVariants: { variant: 'default', size: 'md' },
});

export interface TextProps
  extends HTMLAttributes<HTMLParagraphElement>,
    VariantProps<typeof textVariants> {}

export function Text({ className, variant, size, ...props }: TextProps) {
  return <p className={cn(textVariants({ variant, size }), className)} {...props} />;
}
