/** Button — CVA variants themed to Agorem (cream/ink). */
import { cva, type VariantProps } from 'class-variance-authority';
import { forwardRef, type ButtonHTMLAttributes } from 'react';
import { cn } from '@/shared/lib/cn';

export const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 font-sans font-medium rounded-md transition-colors duration-200 ease-calm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink/30 focus-visible:ring-offset-2 focus-visible:ring-offset-cream disabled:opacity-50 disabled:cursor-not-allowed',
  {
    variants: {
      variant: {
        primary: 'bg-ink text-cream hover:bg-ink/90',
        secondary: 'bg-cream text-ink border border-ink/15 hover:border-ink/35 shadow-soft',
        ghost: 'bg-transparent text-ink hover:bg-ink/5',
        // On the deliberate ink (dark) surface only — see DESIGN.md "The dark moment".
        inverse: 'bg-cream text-ink hover:bg-cream/90',
        'inverse-outline': 'bg-transparent text-cream border border-cream/35 hover:border-cream/70',
      },
      size: {
        sm: 'h-8 px-3 text-sm',
        md: 'h-10 px-5 text-base',
        lg: 'h-12 px-7 text-lg',
      },
    },
    defaultVariants: { variant: 'primary', size: 'md' },
  },
);

export interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, ...props }, ref) => (
    <button ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />
  ),
);
Button.displayName = 'Button';
