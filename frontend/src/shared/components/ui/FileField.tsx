/** FileField — a calm, on-brand file picker (the one upload surface, the AI Agreements PDF).
 *
 * Composed from the existing tokens (cream surface, ink hairline, soft rounding); no new colors. Click or
 * drag a file onto the field; the chosen filename is shown. Controlled by `onSelect(file)`. Accessible:
 * a real labelled <input type="file"> drives it, so keyboard + screen readers work; the drop zone is a
 * visual affordance over it. The file is sent to the server, verified by content, and never rendered.
 */
import { useRef, useState } from 'react';
import { cn } from '@/shared/lib/cn';

export function FileField({
  id,
  label,
  hint,
  accept = 'application/pdf',
  disabled,
  selectedName,
  onSelect,
  className,
}: {
  id?: string;
  label?: string;
  hint?: string;
  accept?: string;
  disabled?: boolean;
  selectedName?: string | null;
  onSelect: (file: File) => void;
  className?: string;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const pick = (file: File | undefined) => {
    if (file && !disabled) onSelect(file);
  };

  return (
    <div className={cn('space-y-1.5', className)}>
      {label && (
        <label htmlFor={id} className="block font-sans text-sm text-ink/80">
          {label}
        </label>
      )}
      <label
        htmlFor={id}
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          pick(e.dataTransfer.files?.[0]);
        }}
        className={cn(
          'flex cursor-pointer flex-col items-center justify-center gap-1 rounded-2xl border border-dashed bg-cream px-6 py-10 text-center transition-colors duration-200 ease-calm',
          dragging ? 'border-ink/40 bg-ink/5' : 'border-ink/25 hover:border-ink/40',
          disabled && 'cursor-not-allowed opacity-50',
        )}
      >
        <span className="break-words font-sans text-sm text-ink">
          {selectedName ? selectedName : hint}
        </span>
        {!selectedName && (
          <span className="font-sans text-xs text-muted">PDF</span>
        )}
        <input
          ref={inputRef}
          id={id}
          type="file"
          accept={accept}
          disabled={disabled}
          className="sr-only"
          onChange={(e) => pick(e.target.files?.[0])}
        />
      </label>
    </div>
  );
}
