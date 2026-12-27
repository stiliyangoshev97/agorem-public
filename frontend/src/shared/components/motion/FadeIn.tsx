/** FadeIn — fade a section in, optionally from a direction, with an optional delay. Reduced-motion aware. */
import { motion, useReducedMotion } from 'framer-motion';
import type { ReactNode } from 'react';

const EASE_CALM = [0.25, 0.46, 0.45, 0.94] as const;
const OFFSETS = {
  up: { y: 20 },
  down: { y: -20 },
  left: { x: 20 },
  right: { x: -20 },
  none: {},
} as const;

export function FadeIn({
  children,
  direction = 'up',
  delay = 0,
  className,
}: {
  children: ReactNode;
  direction?: keyof typeof OFFSETS;
  delay?: number;
  className?: string;
}) {
  const reduce = useReducedMotion();
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, ...(reduce ? {} : OFFSETS[direction]) }}
      whileInView={{ opacity: 1, x: 0, y: 0 }}
      viewport={{ once: true, margin: '-60px' }}
      transition={{ duration: reduce ? 0 : 0.4, ease: EASE_CALM, delay: reduce ? 0 : delay }}
    >
      {children}
    </motion.div>
  );
}
