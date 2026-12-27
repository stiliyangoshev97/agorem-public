/** @fileoverview Checkbox — a calm square with a clickable label that may contain links (the consent tick,
 * the marketing opt-in). Ink-on-cream; the native control is tinted with the ink accent. */
import { type ReactNode, useId } from 'react';
import { cn } from '@/shared/lib/cn';

export function Checkbox({
  checked,
  onChange,
  label,
  id,
  className,
  disabled,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: ReactNode;
  id?: string;
  className?: string;
  disabled?: boolean;
}) {
  const auto = useId();
  const inputId = id ?? auto;
  return (
    <label
      htmlFor={inputId}
      className={cn(
        'flex items-start gap-3 text-sm leading-relaxed text-ink/80',
        disabled ? 'cursor-not-allowed opacity-60' : 'cursor-pointer',
        className,
      )}
    >
      <input
        id={inputId}
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 h-4 w-4 shrink-0 rounded border border-ink/30 accent-ink focus:outline-none focus:ring-2 focus:ring-ink/25"
      />
      <span>{label}</span>
    </label>
  );
}
