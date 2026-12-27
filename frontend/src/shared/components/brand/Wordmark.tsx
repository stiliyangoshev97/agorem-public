/** Wordmark — the official lowercase "agorem" logotype, rendered from the brand SVG. */
import { cn } from '@/shared/lib/cn';

export function Wordmark({ className }: { className?: string }) {
  return (
    <img
      src="/agorem.svg"
      alt="agorem"
      draggable={false}
      className={cn('block h-8 w-auto select-none', className)}
    />
  );
}
