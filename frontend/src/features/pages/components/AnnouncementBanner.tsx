/** @fileoverview Site announcement bar — a calm, dismissible, non-blocking strip at the very top of the
 * public app. The operator sets it from /admin; it never blocks anything. Dismissal is keyed to the
 * message text, so a later, different announcement appears again. Lives in AppLayout (public routes only,
 * never /admin). */
import { useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { useTranslation } from 'react-i18next';
import { Container } from '@/shared/components/ui';
import { useSiteConfig } from '../hooks/usePages';
import { resolveSiteMessage } from '../schemas/pages';

const DISMISSED_KEY = 'agorem_announcement_dismissed';

/** A tiny stable hash of the message, so dismissing one announcement does not hide a later, different one. */
function hashMessage(text: string): string {
  let h = 5381;
  for (let i = 0; i < text.length; i += 1) h = ((h << 5) + h + text.charCodeAt(i)) | 0;
  return String(h >>> 0);
}

function CloseIcon() {
  return (
    <svg viewBox="0 0 16 16" width="14" height="14" fill="none" aria-hidden>
      <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export function AnnouncementBanner() {
  const { t } = useTranslation();
  const reduce = useReducedMotion();
  const config = useSiteConfig();
  const [dismissedKey, setDismissedKey] = useState<string | null>(() =>
    typeof localStorage !== 'undefined' ? localStorage.getItem(DISMISSED_KEY) : null,
  );

  const announcement = config.data?.announcement;
  const message = resolveSiteMessage(announcement?.message);
  if (!announcement?.active || !message) return null;

  const key = hashMessage(message);
  if (dismissedKey === key) return null;

  const handleClose = () => {
    if (typeof localStorage !== 'undefined') localStorage.setItem(DISMISSED_KEY, key);
    setDismissedKey(key);
  };

  return (
    <motion.div
      role="region"
      aria-label={t('announcement.label')}
      initial={reduce ? false : { opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: reduce ? 0 : 0.3, ease: [0.25, 0.46, 0.45, 0.94] }}
      className="border-b border-ink/10 bg-sand text-ink"
    >
      <Container className="flex items-center justify-between gap-4 py-2.5">
        <p className="min-w-0 text-sm leading-relaxed">{message}</p>
        <button
          onClick={handleClose}
          aria-label={t('announcement.dismiss')}
          className="inline-flex shrink-0 items-center justify-center rounded-md p-1.5 text-muted transition-colors hover:bg-ink/[0.06] hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink/30"
        >
          <CloseIcon />
        </button>
      </Container>
    </motion.div>
  );
}
