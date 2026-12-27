/** AlphaIcon — the Greek α (the only icon mark). */
import { cn } from '@/shared/lib/cn';

export function AlphaIcon({ className }: { className?: string }) {
  return <span className={cn('font-serif italic text-ink', className)} aria-hidden>α</span>;
}
