/** PageTransition — calm entrance for a routed page (opacity + slight rise, reduced-motion aware). */
import { motion, useReducedMotion } from 'framer-motion';
import type { ReactNode } from 'react';

const EASE_CALM = [0.25, 0.46, 0.45, 0.94] as const;

export function PageTransition({ children }: { children: ReactNode }) {
  const reduce = useReducedMotion();
  return (
    <motion.div
      initial={{ opacity: 0, y: reduce ? 0 : 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: reduce ? 0 : 0.4, ease: EASE_CALM }}
    >
      {children}
    </motion.div>
  );
}
