/** @fileoverview Disclosure — a calm collapsible section: a heading-level toggle (title + optional count +
 * a rotating chevron) over an animated height/opacity panel, collapsed by default. For secondary history
 * that should not crowd a surface (the Understand and Sign documents, the account activity ledger, the
 * products an owner has used), never for a surface's primary content. The consumer styles the wrapper and
 * the panel content; this owns only the toggle and the open/close. Reduced-motion aware; the visible title
 * is the accessible name (`aria-expanded` + `aria-controls`). */
import { useId, useState, type ReactNode } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { cn } from '@/shared/lib/cn';
import { Heading } from './Heading';

const EASE_CALM = [0.25, 0.46, 0.45, 0.94] as const;

export interface DisclosureProps {
  title: string;
  count?: number;
  hasMore?: boolean;
  defaultOpen?: boolean;
  level?: 2 | 3 | 4;
  className?: string;
  headerClassName?: string;
  children: ReactNode;
}

export function Disclosure({
  title,
  count,
  hasMore = false,
  defaultOpen = false,
  level = 4,
  className,
  headerClassName,
  children,
}: DisclosureProps) {
  const [open, setOpen] = useState(defaultOpen);
  const reduce = useReducedMotion();
  const panelId = useId();

  return (
    <div className={className}>
      <Heading as="h2" level={level}>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          aria-controls={panelId}
          className={cn('group flex w-full items-center justify-between gap-4 text-left', headerClassName)}
        >
          <span className="flex items-baseline gap-2">
            <span>{title}</span>
            {count !== undefined && (
              <span className="font-sans text-sm font-normal tracking-normal tabular-nums text-muted">
                <span aria-hidden>· </span>
                {count}
                {hasMore ? '+' : ''}
              </span>
            )}
          </span>
          <svg
            aria-hidden
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={1.5}
            className={cn(
              'h-4 w-4 shrink-0 text-ink/40 transition-transform duration-300 group-hover:text-ink/70 motion-reduce:transition-none',
              open && 'rotate-180',
            )}
          >
            <path d="m6 9 6 6 6-6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </Heading>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            key="panel"
            id={panelId}
            initial={reduce ? false : { height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={reduce ? { opacity: 0 } : { height: 0, opacity: 0 }}
            transition={{ duration: reduce ? 0 : 0.3, ease: EASE_CALM }}
            style={{ overflow: 'hidden' }}
          >
            {children}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
