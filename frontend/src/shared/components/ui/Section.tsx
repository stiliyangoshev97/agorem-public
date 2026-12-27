/** Section — a full-bleed band with calm vertical rhythm and an optional warm sand surface (rhythm only, never a dark fill). */
import type { HTMLAttributes, ReactNode } from 'react';
import { cn } from '@/shared/lib/cn';
import { Container } from './Container';

export interface SectionProps extends HTMLAttributes<HTMLElement> {
  /** `ink` is the bounded "dark moment" surface (cream type) — see DESIGN.md. Not dark mode. */
  surface?: 'cream' | 'sand' | 'ink';
  container?: boolean;
  containerClassName?: string;
  children?: ReactNode;
}

const SURFACE: Record<NonNullable<SectionProps['surface']>, string> = {
  cream: 'bg-cream',
  sand: 'bg-sand',
  ink: 'bg-ink text-cream',
};

export function Section({
  surface = 'cream',
  container = true,
  className,
  containerClassName,
  children,
  ...props
}: SectionProps) {
  return (
    <section className={cn('py-16 sm:py-32', SURFACE[surface], className)} {...props}>
      {container ? <Container className={containerClassName}>{children}</Container> : children}
    </section>
  );
}
