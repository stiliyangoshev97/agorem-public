/** @fileoverview Maintenance modal — a full-screen blocking overlay shown to every non-operator while the
 * operator has maintenance on. The server also refuses the spend/write actions (this is the calm UX over
 * that). Exempt: the operator (server-derived `is_operator`), the sign-in route (so the operator can log
 * in and lift it), and /admin (a separate route tree, so this never mounts there). No dismiss control. */
import { useEffect } from 'react';
import { createPortal } from 'react-dom';
import { Link, useLocation } from 'react-router-dom';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { useTranslation } from 'react-i18next';
import { Heading, Text } from '@/shared/components/ui';
import { useSiteConfig } from '../hooks/usePages';
import { resolveSiteMessage } from '../schemas/pages';

const EASE = [0.25, 0.46, 0.45, 0.94] as const;

export function MaintenanceModal() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const reduce = useReducedMotion();
  const config = useSiteConfig();

  const maintenance = config.data?.maintenance;
  const show =
    Boolean(maintenance?.active) && !config.data?.is_operator && pathname !== '/login';

  useEffect(() => {
    if (!show || typeof document === 'undefined') return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previous;
    };
  }, [show]);

  if (typeof document === 'undefined') return null;

  const message = resolveSiteMessage(maintenance?.message) ?? t('maintenance.body');

  return createPortal(
    <AnimatePresence>
      {show && (
        <motion.div
          className="fixed inset-0 z-[60] flex items-center justify-center p-4"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: reduce ? 0 : 0.2, ease: EASE }}
        >
          <div className="absolute inset-0 bg-ink/45 backdrop-blur-sm" aria-hidden />
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-labelledby="maintenance-title"
            className="relative w-full max-w-md rounded-2xl border border-ink/10 bg-cream p-8 text-center shadow-soft"
            initial={{ opacity: 0, scale: reduce ? 1 : 0.97, y: reduce ? 0 : 6 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: reduce ? 1 : 0.97, y: reduce ? 0 : 6 }}
            transition={{ duration: reduce ? 0 : 0.3, ease: EASE }}
          >
            <Heading as="h2" level={3} id="maintenance-title">
              {t('maintenance.title')}
            </Heading>
            <Text variant="muted" className="mt-4 leading-relaxed">
              {message}
            </Text>
            <Link
              to="/login"
              className="mt-6 inline-block text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
            >
              {t('maintenance.operatorSignIn')}
            </Link>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}
