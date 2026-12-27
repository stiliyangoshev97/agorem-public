/** ChoiceToggle — a small segmented control: the on-system replacement for hand-rolled radio-as-pills (contact channel, and other binary form choices). Themed ink-on-cream by default; `tone="inverse"` flips it cream-on-ink for the dark account masthead. Calm. */
import { cn } from '@/shared/lib/cn';

export interface ChoiceOption<T extends string> {
  value: T;
  label: string;
}

export function ChoiceToggle<T extends string>({
  options,
  value,
  onChange,
  ariaLabel,
  className,
  tone = 'default',
}: {
  options: ChoiceOption<T>[];
  value: T;
  onChange: (value: T) => void;
  ariaLabel?: string;
  className?: string;
  tone?: 'default' | 'inverse';
}) {
  const inverse = tone === 'inverse';
  return (
    <div
      role="group"
      aria-label={ariaLabel}
      className={cn(
        'inline-flex items-center gap-1 rounded-md border p-1',
        inverse ? 'border-cream/25 bg-cream/[0.06]' : 'border-ink/15 bg-cream',
        className,
      )}
    >
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(opt.value)}
            className={cn(
              'rounded-[4px] px-4 py-1.5 text-sm font-sans transition-colors',
              active
                ? inverse
                  ? 'bg-cream text-ink'
                  : 'bg-ink text-cream'
                : inverse
                  ? 'text-cream/60 hover:text-cream'
                  : 'text-ink/70 hover:text-ink',
            )}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
