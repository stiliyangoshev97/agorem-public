/** @fileoverview The open Info panel: a calm, non-blocking launcher + clickable questions. Reachable from
 *  any page (mounted in AppLayout). No email, no lead capture. Anything specific points to the diagnostic. */
import { useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { Markdown, Spinner, Text } from '@/shared/components/ui';
import { cn } from '@/shared/lib/cn';
import { useInfoQuestions } from '../hooks/useInfo';

export function InfoPanel() {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [expanded, setExpanded] = useState<string | null>(null);
  const reduce = useReducedMotion();
  const questions = useInfoQuestions(open);

  const items = questions.data?.questions ?? [];

  return (
    <div className="fixed bottom-5 right-5 z-40 flex flex-col items-end gap-3 print:hidden">
      <AnimatePresence>
        {open && (
          <motion.div
            initial={reduce ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reduce ? { opacity: 0 } : { opacity: 0, y: 8 }}
            transition={{ duration: 0.25, ease: [0.25, 0.46, 0.45, 0.94] }}
            className="flex max-h-[75vh] w-[min(92vw,24rem)] flex-col overflow-hidden rounded-2xl border border-ink/10 bg-cream shadow-soft"
            role="dialog"
            aria-label={t('info.title')}
          >
            <div className="bg-ink px-5 py-4">
              <div className="flex items-center gap-2.5">
                <span aria-hidden className="h-px w-6 bg-cream/25" />
                <span className="font-sans text-xs uppercase tracking-[0.2em] text-cream/60">
                  {t('info.title')}
                </span>
              </div>
              <Text className="mt-1.5 text-sm leading-relaxed text-cream/70">{t('info.lede')}</Text>
            </div>

            <div className="overflow-y-auto p-5">
              {questions.isPending ? (
                <Spinner />
              ) : questions.isError ? (
                <Text variant="muted" className="text-sm">
                  {t('info.error')}
                </Text>
              ) : (
                <ul className="space-y-1">
                  {items.map((q) => {
                    const isOpen = expanded === q.slug;
                    return (
                      <li key={q.slug} className="border-b border-ink/5 last:border-0">
                        <button
                          onClick={() => setExpanded(isOpen ? null : q.slug)}
                          aria-expanded={isOpen}
                          className="flex w-full items-center justify-between gap-3 py-3 text-left text-sm text-ink hover:text-ink/70"
                        >
                          <span className="min-w-0 break-words">{q.question}</span>
                          <span className={cn('shrink-0 text-ink/40 transition-transform', isOpen && 'rotate-45')}>+</span>
                        </button>
                        {isOpen && (
                          <div className="pb-4 pl-1 pr-2 text-sm">
                            <Markdown>{q.answer_md}</Markdown>
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}

              <Text variant="muted" size="sm" className="mt-5">
                {t('info.toDiagnostic')}{' '}
                <Link to="/diagnostic" className="text-ink underline underline-offset-4" onClick={() => setOpen(false)}>
                  {t('info.toDiagnostic.cta')}
                </Link>
              </Text>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label={open ? t('info.close') : t('info.launch')}
        className="rounded-full border border-ink/15 bg-cream px-5 py-2.5 text-sm text-ink shadow-soft transition-colors hover:border-ink/30"
      >
        {open ? t('info.close') : t('info.launch')}
      </button>
    </div>
  );
}
