/** @fileoverview Cookie notice — a calm, dismissible, non-blocking strip at the bottom of the public app.
 *
 * Informational only: Agorem uses only strictly-necessary browser storage (a localStorage sign-in token + Cloudflare Turnstile's cookie) and
 * runs no tracking, so there is no accept/reject choice (none is required under GDPR/ePrivacy). One "Got it"
 * acknowledgement is remembered in localStorage, keyed to a version so a material cookie-policy change can
 * re-show it. Lives in AppLayout (public routes only, never /admin). No consent is stored server-side.
 */
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { motion, useReducedMotion } from 'framer-motion';
import { useTranslation } from 'react-i18next';
import { Button, Container } from '@/shared/components/ui';

// Bump this to re-show the notice after a material cookie-policy change.
const ACK_KEY = 'agorem_cookie_notice_v1';

export function CookieNotice() {
  const { t } = useTranslation();
  const reduce = useReducedMotion();
  const [dismissed, setDismissed] = useState<boolean>(() =>
    typeof localStorage !== 'undefined' ? localStorage.getItem(ACK_KEY) === '1' : false,
  );

  if (dismissed) return null;

  const handleAccept = () => {
    if (typeof localStorage !== 'undefined') localStorage.setItem(ACK_KEY, '1');
    setDismissed(true);
  };

  return (
    <motion.div
      role="region"
      aria-label={t('cookie.notice.label')}
      initial={reduce ? false : { opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: reduce ? 0 : 0.3, ease: [0.25, 0.46, 0.45, 0.94] }}
      className="fixed inset-x-0 bottom-0 z-40 border-t border-ink/10 bg-cream/95 shadow-soft backdrop-blur-sm"
    >
      <Container className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
        <p className="min-w-0 text-sm leading-relaxed text-muted">
          {t('cookie.notice.body')}{' '}
          <Link
            to="/legal/privacy"
            className="whitespace-nowrap text-ink underline underline-offset-2 transition-opacity hover:opacity-70"
          >
            {t('cookie.notice.details')}
          </Link>
        </p>
        <Button size="sm" className="shrink-0 self-start sm:self-auto" onClick={handleAccept}>
          {t('cookie.notice.accept')}
        </Button>
      </Container>
    </motion.div>
  );
}
