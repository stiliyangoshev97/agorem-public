/** Input — labelled text field with error/helper text (pairs with React Hook Form). When `maxLength` is
 * set it hard-caps typing and shows a quiet right-aligned "count / max" indicator that is always visible
 * (a reserved row, so focusing never reflows the field); pass `showCount={false}` for a fixed-length field
 * such as an OTP code, where a counter is meaningless. */
import { forwardRef, useEffect, useRef, useState, type ChangeEvent, type InputHTMLAttributes, type MutableRefObject } from 'react';
import { cn } from '@/shared/lib/cn';

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  helperText?: string;
  showCount?: boolean;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ className, label, error, helperText, id, maxLength, showCount = true, onChange, ...props }, ref) => {
    const innerRef = useRef<HTMLInputElement | null>(null);
    const [typedLen, setTypedLen] = useState(0);
    const len = typeof props.value === 'string' ? props.value.length : typedLen;
    const counting = showCount && typeof maxLength === 'number';

    useEffect(() => {
      if (typeof props.value !== 'string' && innerRef.current) setTypedLen(innerRef.current.value.length);
    }, [props.value, props.defaultValue]);

    const setRefs = (node: HTMLInputElement | null) => {
      innerRef.current = node;
      if (typeof ref === 'function') ref(node);
      else if (ref) (ref as MutableRefObject<HTMLInputElement | null>).current = node;
    };
    const handleChange = (e: ChangeEvent<HTMLInputElement>) => {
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
        <input
          ref={setRefs}
          id={id}
          maxLength={maxLength}
          onChange={handleChange}
          className={cn(
            'w-full h-10 rounded-md border bg-cream px-3 font-sans text-ink placeholder:text-muted',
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
Input.displayName = 'Input';
