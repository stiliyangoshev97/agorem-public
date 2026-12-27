/** @fileoverview The running sheet's email control: a calm dropdown anchored to the "Email it" trigger.
 * Compose a recipient and send the spreadsheet, with a quiet record of where it last went tucked inside.
 * Mirrors the Select listbox aesthetic (cream popover, hairline border, one soft shadow, ease-calm motion),
 * so the email action is one self-contained control rather than a button plus a floating status line. */
import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { useTranslation } from 'react-i18next';
import { Button, Text } from '@/shared/components/ui';
import { cn } from '@/shared/lib/cn';
import { useEmailSheet } from '../hooks/useInvoicesToSpreadsheet';
import type { LastEmailed } from '../schemas/invoicesToSpreadsheet';

const formatSentDate = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' });

function ChevronDown({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 16 16" fill="none" aria-hidden className={className}>
      <path d="M4 6l4 4 4-4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function EmailControl({ stackId, lastEmailed }: { stackId: string; lastEmailed: LastEmailed | null }) {
  const { t } = useTranslation();
  const reduce = useReducedMotion();
  const email = useEmailSheet(stackId);
  const [open, setOpen] = useState(false);
  const [to, setTo] = useState('');
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const sent = lastEmailed && lastEmailed.to.length > 0 ? lastEmailed : null;

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const r = requestAnimationFrame(() => inputRef.current?.focus());
    return () => cancelAnimationFrame(r);
  }, [open]);

  const close = () => {
    setOpen(false);
    triggerRef.current?.focus();
  };

  const send = () => {
    const clean = to.trim();
    if (!clean) return;
    email.mutate(clean, {
      onSuccess: () => {
        setTo('');
        setOpen(false);
      },
    });
  };

  return (
    <div ref={rootRef} className="relative">
      <Button
        ref={triggerRef}
        variant="secondary"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="dialog"
        aria-expanded={open}
        className="w-full sm:w-auto"
      >
        {t('invoices.sheet.email')}
        <ChevronDown
          className={cn(
            'h-4 w-4 shrink-0 text-ink/40 transition-transform duration-200 ease-calm',
            open && 'rotate-180',
          )}
        />
      </Button>

      <AnimatePresence>
        {open && (
          <motion.div
            role="dialog"
            aria-label={t('invoices.sheet.email')}
            onKeyDown={(e) => {
              if (e.key === 'Escape') {
                e.stopPropagation();
                close();
              }
            }}
            initial={reduce ? { opacity: 0 } : { opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reduce ? { opacity: 0 } : { opacity: 0, y: -4 }}
            transition={{ duration: 0.15, ease: [0.25, 0.46, 0.45, 0.94] }}
            className="absolute right-0 top-full z-20 mt-2 w-[min(20rem,calc(100vw-2.5rem))] rounded-2xl border border-ink/15 bg-cream p-5 text-left shadow-soft"
          >
            <input
              ref={inputRef}
              type="email"
              value={to}
              onChange={(e) => setTo(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') send();
              }}
              placeholder={t('invoices.sheet.emailPlaceholder')}
              className="h-10 w-full rounded-md border border-ink/20 bg-cream px-3 font-sans text-ink placeholder:text-muted transition-colors duration-200 ease-calm focus:border-ink/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink/30"
            />
            <Button
              variant="secondary"
              onClick={send}
              disabled={email.isPending || !to.trim()}
              className="mt-3 w-full"
            >
              {t('invoices.sheet.emailSend')}
            </Button>
            {sent && (
              <div className="mt-4 border-t border-ink/10 pt-3">
                <Text variant="muted" size="sm">
                  {t('invoices.sheet.lastSent', { recipient: sent.to[0], date: formatSentDate(sent.at) })}
                </Text>
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
