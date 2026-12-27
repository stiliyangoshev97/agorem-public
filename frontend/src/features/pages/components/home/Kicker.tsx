/** @fileoverview Kicker — a small uppercase label that sits above a section heading. */
import type { ReactNode } from 'react';
import { Text } from '@/shared/components/ui';
import { cn } from '@/shared/lib/cn';

export function Kicker({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <Text variant="muted" size="sm" className={cn('uppercase tracking-[0.2em]', className)}>
      {children}
    </Text>
  );
}
