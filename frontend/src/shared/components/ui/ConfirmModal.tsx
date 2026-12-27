/** @fileoverview ConfirmModal — a calm, branded confirmation dialog that replaces the native confirm(). Cream panel, one soft shadow, an optional warm danger tone; accessible (role=dialog, Escape, backdrop, focus defaults to Cancel), reduced-motion aware. */
import { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { cn } from '@/shared/lib/cn';
import { buttonVariants } from './Button';
import { Heading } from './Heading';
import { Text } from './Text';

const EASE = [0.25, 0.46, 0.45, 0.94] as const;

export interface ConfirmModalProps {
  open: boolean;
  title: string;
  body?: string;
  confirmLabel: string;
  cancelLabel: string;
  tone?: 'default' | 'danger';
  loading?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmModal({
  open,
  title,
  body,
  confirmLabel,
  cancelLabel,
  tone = 'default',
  loading = false,
  onConfirm,
  onCancel,
}: ConfirmModalProps) {
  const reduce = useReducedMotion();
  const cancelRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCancel();
    };
    document.addEventListener('keydown', onKey);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    cancelRef.current?.focus();
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = prevOverflow;
    };
  }, [open, onCancel]);

  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: reduce ? 0 : 0.2, ease: EASE }}
        >
          <div className="absolute inset-0 bg-ink/40 backdrop-blur-sm" onClick={onCancel} aria-hidden />
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-labelledby="confirm-modal-title"
            className="relative w-full max-w-sm rounded-2xl border border-ink/10 bg-cream p-7 shadow-soft sm:p-8"
            initial={{ opacity: 0, scale: reduce ? 1 : 0.97, y: reduce ? 0 : 6 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: reduce ? 1 : 0.97, y: reduce ? 0 : 6 }}
            transition={{ duration: reduce ? 0 : 0.2, ease: EASE }}
          >
            <Heading as="h2" level={4} id="confirm-modal-title">
              {title}
            </Heading>
            {body && (
              <Text variant="muted" className="mt-2 leading-relaxed">
                {body}
              </Text>
            )}
            <div className="mt-7 flex justify-end gap-3">
              <button ref={cancelRef} type="button" onClick={onCancel} className={buttonVariants({ variant: 'ghost', size: 'sm' })}>
                {cancelLabel}
              </button>
              <button
                type="button"
                onClick={onConfirm}
                disabled={loading}
                className={cn(
                  buttonVariants({ variant: 'primary', size: 'sm' }),
                  tone === 'danger' && 'bg-error text-cream hover:bg-error/90',
                )}
              >
                {confirmLabel}
              </button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}
