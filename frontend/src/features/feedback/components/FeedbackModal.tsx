/** @fileoverview Share feedback: a quiet always-available link on a product surface, plus its modal.
 *
 * The client opens it himself whenever he wants to say how a product is going (an optional "was this
 * useful?" yes/no plus a short note). There is no automatic prompt and no use-count. Self-contained: it
 * renders its own trigger and modal, symmetric with ReportProblemModal. Portal + AnimatePresence.
 */
import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { useTranslation } from 'react-i18next';
import { Button, Heading, Text, Textarea } from '@/shared/components/ui';
import { useSubmitFeedback } from '../hooks/useFeedback';

const EASE = [0.25, 0.46, 0.45, 0.94] as const;

interface FeedbackModalProps {
  slug: string;
  className?: string;
}

export function FeedbackModal({ slug, className }: FeedbackModalProps) {
  const { t } = useTranslation();
  const reduce = useReducedMotion();
  const submit = useSubmitFeedback();
  const [open, setOpen] = useState(false);
  const [useful, setUseful] = useState<boolean | null>(null);
  const [message, setMessage] = useState('');

  useEffect(() => {
    if (!open || typeof document === 'undefined') return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open]);

  const close = () => {
    setOpen(false);
    setUseful(null);
    setMessage('');
  };

  const handleSubmit = () => {
    const trimmed = message.trim();
    if (!trimmed) return;
    submit.mutate(
      { product_slug: slug, kind: 'feedback', useful: useful ?? undefined, message: trimmed },
      { onSuccess: close },
    );
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={`text-sm text-muted underline-offset-4 transition-colors hover:text-ink hover:underline ${className ?? ''}`}
      >
        {t('feedback.modal.trigger')}
      </button>

      {typeof document !== 'undefined' &&
        createPortal(
          <AnimatePresence>
            {open && (
              <motion.div
                className="fixed inset-0 z-[60] flex items-center justify-center p-4"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: reduce ? 0 : 0.2, ease: EASE }}
              >
                <button
                  type="button"
                  aria-label={t('feedback.modal.close')}
                  className="absolute inset-0 cursor-default bg-ink/45 backdrop-blur-sm"
                  onClick={close}
                />
                <motion.div
                  role="dialog"
                  aria-modal="true"
                  aria-labelledby="feedback-title"
                  className="relative w-full max-w-md rounded-2xl border border-ink/10 bg-cream p-8 shadow-soft"
                  initial={{ opacity: 0, scale: reduce ? 1 : 0.97, y: reduce ? 0 : 6 }}
                  animate={{ opacity: 1, scale: 1, y: 0 }}
                  exit={{ opacity: 0, scale: reduce ? 1 : 0.97, y: reduce ? 0 : 6 }}
                  transition={{ duration: reduce ? 0 : 0.3, ease: EASE }}
                >
                  <Heading as="h2" level={3} id="feedback-title">
                    {t('feedback.modal.title')}
                  </Heading>
                  <Text variant="muted" className="mt-3 leading-relaxed">
                    {t('feedback.modal.body')}
                  </Text>

                  <p className="mt-6 text-sm font-medium text-ink">{t('feedback.modal.usefulLabel')}</p>
                  <div className="mt-2 flex gap-2">
                    <Button
                      type="button"
                      variant={useful === true ? 'primary' : 'secondary'}
                      size="sm"
                      onClick={() => setUseful((v) => (v === true ? null : true))}
                    >
                      {t('feedback.modal.usefulYes')}
                    </Button>
                    <Button
                      type="button"
                      variant={useful === false ? 'primary' : 'secondary'}
                      size="sm"
                      onClick={() => setUseful((v) => (v === false ? null : false))}
                    >
                      {t('feedback.modal.usefulNo')}
                    </Button>
                  </div>

                  <Textarea
                    className="mt-5"
                    rows={4}
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                    placeholder={t('feedback.modal.placeholder')}
                    maxLength={2000}
                  />

                  <div className="mt-6 flex items-center justify-end gap-3">
                    <Button type="button" variant="ghost" size="sm" onClick={close}>
                      {t('feedback.modal.dismiss')}
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      onClick={handleSubmit}
                      disabled={!message.trim() || submit.isPending}
                    >
                      {t('feedback.modal.submit')}
                    </Button>
                  </div>
                </motion.div>
              </motion.div>
            )}
          </AnimatePresence>,
          document.body,
        )}
    </>
  );
}
