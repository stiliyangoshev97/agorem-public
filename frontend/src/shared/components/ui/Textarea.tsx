/** Textarea — labelled multi-line field with error/helper text (pairs with React Hook Form). When
 * `maxLength` is set it hard-caps typing and shows a quiet right-aligned "count / max" indicator that is
 * always visible (a reserved row, so focusing never reflows the field); pass `showCount={false}` to
 * suppress it. */
import { forwardRef, useEffect, useRef, useState, type ChangeEvent, type MutableRefObject, type TextareaHTMLAttributes } from 'react';
import { cn } from '@/shared/lib/cn';

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  error?: string;
  helperText?: string;
  showCount?: boolean;
}

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ className, label, error, helperText, id, rows = 4, maxLength, showCount = true, onChange, ...props }, ref) => {
    const innerRef = useRef<HTMLTextAreaElement | null>(null);
    const [typedLen, setTypedLen] = useState(0);
    const len = typeof props.value === 'string' ? props.value.length : typedLen;
    const counting = showCount && typeof maxLength === 'number';

    useEffect(() => {
      if (typeof props.value !== 'string' && innerRef.current) setTypedLen(innerRef.current.value.length);
    }, [props.value, props.defaultValue]);

    const setRefs = (node: HTMLTextAreaElement | null) => {
      innerRef.current = node;
      if (typeof ref === 'function') ref(node);
      else if (ref) (ref as MutableRefObject<HTMLTextAreaElement | null>).current = node;
    };
    const handleChange = (e: ChangeEvent<HTMLTextAreaElement>) => {
      setTypedLen(e.target.value.length);
      onChange?.(e);
    };
    return (
      <div className="space-y-1.5">
        {label && (
          <label htmlFor={id} className="block text-sm font-sans text-ink/80">
            {label}
          </label>
        )}
        <textarea
          ref={setRefs}
          id={id}
          rows={rows}
          maxLength={maxLength}
          onChange={handleChange}
          className={cn(
            'w-full rounded-md border bg-cream px-3 py-2.5 font-sans text-ink placeholder:text-muted resize-y',
            'transition-colors duration-200 ease-calm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink/30',
            error ? 'border-error' : 'border-ink/20 focus:border-ink/40',
            className,
          )}
          aria-invalid={error ? true : undefined}
          {...props}
        />
        {(error || helperText || counting) && (
          <div className="flex min-h-[1.25rem] items-baseline justify-between gap-3">
            <span className="text-sm">
              {error ? <span className="text-error">{error}</span> : helperText ? <span className="text-muted">{helperText}</span> : null}
            </span>
            {counting && !error && (
              <span className="shrink-0 text-xs tabular-nums text-muted" aria-hidden="true">
                {len.toLocaleString()} / {maxLength.toLocaleString()}
              </span>
            )}
          </div>
        )}
      </div>
    );
  },
);
Textarea.displayName = 'Textarea';
