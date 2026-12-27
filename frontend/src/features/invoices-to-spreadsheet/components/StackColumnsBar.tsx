/** @fileoverview The stack's columns at a glance, with a quiet way to edit them. Shows what the sheet
 * tracks (useful before any rows exist, when the sheet itself has no header to show), and opens an inline
 * editor to add, rename, or remove a column. Editing is free and changes nothing already saved: an added
 * column is blank on rows already in the sheet. */
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, Card, Text } from '@/shared/components/ui';
import { useEditStackColumns } from '../hooks/useInvoicesToSpreadsheet';
import type { Column, ColumnInput } from '../schemas/invoicesToSpreadsheet';
import { ColumnDefiner } from './ColumnDefiner';

export function StackColumnsBar({
  stackId,
  template,
  columnsMax,
}: {
  stackId: string;
  template: Column[];
  columnsMax: number;
}) {
  const { t } = useTranslation();
  const edit = useEditStackColumns(stackId);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<ColumnInput[]>([]);

  const startEdit = () => {
    setDraft(template.map((c) => ({ key: c.key, label: c.label, type: c.type })));
    setEditing(true);
  };

  const valid = draft.length > 0 && draft.every((c) => c.label.trim().length > 0);

  const handleSave = () => {
    if (!valid) return;
    edit.mutate(draft, { onSuccess: () => setEditing(false) });
  };

  if (editing) {
    return (
      <Card padding="lg" className="shadow-soft">
        <Text className="font-medium">{t('invoices.columns.editTitle')}</Text>
        <Text variant="muted" size="sm" className="mt-1 max-w-2xl leading-relaxed">
          {t('invoices.columns.editNote')}
        </Text>
        <div className="mt-5">
          <ColumnDefiner initialColumns={draft} onChange={setDraft} max={columnsMax} />
        </div>
        <div className="mt-6 flex flex-wrap items-center gap-3">
          <Button onClick={handleSave} disabled={!valid || edit.isPending}>
            {t('invoices.columns.save')}
          </Button>
          <Button variant="secondary" onClick={() => setEditing(false)} disabled={edit.isPending}>
            {t('common.cancel')}
          </Button>
        </div>
      </Card>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <Text variant="muted" size="sm">
        {t('invoices.columns.tracks')}
      </Text>
      <div className="flex flex-wrap items-center gap-2">
        {template.map((col) => (
          <span
            key={col.key}
            className="max-w-full break-words rounded-full border border-ink/15 px-2.5 py-0.5 font-sans text-xs text-ink/70"
          >
            {col.label}
          </span>
        ))}
      </div>
      <button
        type="button"
        onClick={startEdit}
        className="text-xs text-muted underline-offset-4 hover:text-ink hover:underline"
      >
        {t('invoices.columns.edit')}
      </button>
    </div>
  );
}
