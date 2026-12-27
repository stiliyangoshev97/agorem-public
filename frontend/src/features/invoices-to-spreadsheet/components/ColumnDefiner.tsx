/** @fileoverview ColumnDefiner: the owner types the columns a stack tracks, one label and one type each.
 * Used at stack creation and when editing a stack's columns. It owns its rows and emits the cleaned column
 * list on every change; the parent decides validity (every label filled) and when to submit. At least one
 * column is always kept, so a stack never loses its schema. */
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, Select, Text } from '@/shared/components/ui';
import type { ColumnInput, ColumnType } from '../schemas/invoicesToSpreadsheet';

type Row = { uid: number; key?: string; label: string; type: ColumnType };

const typeOptions = (t: (k: string) => string) => [
  { value: 'text', label: t('invoices.review.type.text') },
  { value: 'number', label: t('invoices.review.type.number') },
  { value: 'date', label: t('invoices.review.type.date') },
  { value: 'currency', label: t('invoices.review.type.currency') },
];

// A renamed column keeps its key (so saved rows still map); a new column omits it (the server derives one).
const toColumns = (rows: Row[]): ColumnInput[] =>
  rows.map((r) => ({ ...(r.key ? { key: r.key } : {}), label: r.label.trim(), type: r.type }));

export function ColumnDefiner({
  initialColumns,
  onChange,
  max,
}: {
  initialColumns?: ColumnInput[];
  onChange: (columns: ColumnInput[]) => void;
  max: number;
}) {
  const { t } = useTranslation();
  const uid = useRef(0);
  const [rows, setRows] = useState<Row[]>(() => {
    const seed = initialColumns?.length ? initialColumns : [{ label: '', type: 'text' as ColumnType }];
    return seed.map((c) => ({ uid: uid.current++, key: c.key, label: c.label, type: c.type ?? 'text' }));
  });

  const apply = (next: Row[]) => {
    setRows(next);
    onChange(toColumns(next));
  };

  const setLabel = (u: number, label: string) =>
    apply(rows.map((r) => (r.uid === u ? { ...r, label } : r)));
  const setType = (u: number, type: ColumnType) =>
    apply(rows.map((r) => (r.uid === u ? { ...r, type } : r)));
  const removeRow = (u: number) => apply(rows.filter((r) => r.uid !== u));
  const addRow = () => apply([...rows, { uid: uid.current++, label: '', type: 'text' }]);

  return (
    <div className="space-y-3">
      {rows.map((row) => (
        <div key={row.uid} className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-3">
          <input
            value={row.label}
            onChange={(e) => setLabel(row.uid, e.target.value)}
            maxLength={60}
            placeholder={t('invoices.columns.labelPlaceholder')}
            className="h-10 w-full min-w-0 rounded-md border border-ink/20 bg-cream px-3 font-sans text-ink placeholder:text-muted focus:border-ink/40 focus:outline-none sm:flex-1"
          />
          <div className="flex items-center gap-2 sm:gap-3">
            <div className="flex-1 sm:w-36 sm:flex-none">
              <Select
                value={row.type}
                onChange={(v) => setType(row.uid, v as ColumnType)}
                options={typeOptions(t)}
                ariaLabel={t('invoices.columns.typeLabel')}
              />
            </div>
            <button
              type="button"
              aria-label={t('invoices.columns.remove')}
              title={t('invoices.columns.remove')}
              onClick={() => removeRow(row.uid)}
              disabled={rows.length <= 1}
              className="shrink-0 px-1 text-lg leading-none text-muted transition-colors hover:text-ink disabled:cursor-not-allowed disabled:opacity-30"
            >
              ×
            </button>
          </div>
        </div>
      ))}

      <div className="flex flex-wrap items-center gap-3 pt-1">
        <Button variant="ghost" size="sm" onClick={addRow} disabled={rows.length >= max}>
          {t('invoices.columns.add')}
        </Button>
        {rows.length >= max && (
          <Text variant="muted" size="sm">
            {t('invoices.columns.maxReached', { count: max })}
          </Text>
        )}
      </div>
    </div>
  );
}
