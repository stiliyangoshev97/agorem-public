/** @fileoverview Minimal line icons for the three outcomes (hours back, money kept, off your mind), in warm ink (stroke only, no fill). */
import type { ComponentType } from 'react';
import { cn } from '@/shared/lib/cn';

const common = {
  className: 'h-6 w-6',
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.5,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
  'aria-hidden': true,
};

export function IconHoursBack() {
  return (
    <svg {...common}>
      <circle cx="12" cy="12" r="8" />
      <path d="M12 8v4l3 2" />
    </svg>
  );
}

export function IconMoneyKept() {
  return (
    <svg {...common}>
      <path d="M12 4v16" />
      <path d="M15.9 6.5H10a2.7 2.7 0 0 0 0 5.5h4a2.7 2.7 0 0 1 0 5.5H7.3" />
    </svg>
  );
}

export function IconHandedOff() {
  return (
    <svg {...common}>
      <path d="M5 12.5l4 4L19 7" />
    </svg>
  );
}

export function ArrowRight({ className }: { className?: string }) {
  return (
    <svg {...common} className={cn('h-4 w-4', className)}>
      <path d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  );
}

export const SHAPE_ICONS: Record<string, ComponentType> = {
  shape1: IconHoursBack,
  shape2: IconMoneyKept,
  shape3: IconHandedOff,
};
