/** @fileoverview A calm multi-file drop zone for invoices/receipts (PDFs or photos), styled from the
 * existing tokens (cream surface, ink hairline, soft rounding). Click or drag several files at once; the
 * page validates + counts them server-side before any charge. The bytes are sent, verified by content,
 * never rendered. */
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { cn } from '@/shared/lib/cn';

const ACCEPT = 'application/pdf,image/jpeg,image/png,image/webp,image/heic,image/heif';

export function InvoiceDropZone({
  disabled,
  pending,
  onFiles,
}: {
  disabled?: boolean;
  pending?: boolean;
  onFiles: (files: File[]) => void;
}) {
  const { t } = useTranslation();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const pick = (list: FileList | null) => {
    if (!list || disabled) return;
    const files = Array.from(list);
    if (files.length) onFiles(files);
  };

  return (
    <label
      htmlFor="invoices-drop"
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled) setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        pick(e.dataTransfer.files);
      }}
      className={cn(
        'flex cursor-pointer flex-col items-center justify-center gap-1 rounded-2xl border border-dashed bg-cream px-6 py-12 text-center transition-colors duration-200 ease-calm',
        dragging ? 'border-ink/40 bg-ink/5' : 'border-ink/25 hover:border-ink/40',
        (disabled || pending) && 'cursor-not-allowed opacity-60',
      )}
    >
      <span className="font-sans text-sm text-ink">
        {pending ? t('invoices.drop.checking') : t('invoices.drop.hint')}
      </span>
      <span className="font-sans text-xs text-muted">{t('invoices.drop.accept')}</span>
      <input
        ref={inputRef}
        id="invoices-drop"
        type="file"
        multiple
        accept={ACCEPT}
        disabled={disabled || pending}
        className="sr-only"
        onChange={(e) => pick(e.target.files)}
      />
    </label>
  );
}
