/** Spinner — a quiet, slow loading indicator. */
import { cn } from '@/shared/lib/cn';

const sizes = { sm: 'h-4 w-4', md: 'h-6 w-6', lg: 'h-8 w-8' } as const;

export function Spinner({ size = 'md', className }: { size?: keyof typeof sizes; className?: string }) {
  return (
    <span
      role="status"
      aria-label="Loading"
      className={cn('inline-block animate-spin rounded-full border-2 border-ink/20 border-t-ink', sizes[size], className)}
    />
  );
}
