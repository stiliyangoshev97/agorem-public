/** @fileoverview The stack's running sheet: the confirmed rows, with light post-save fixes (edit a cell,
 * delete a row, undo the last change) and the two ways to use it (download one XLSX, or email it). Free. */
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, Card, Heading, Text } from '@/shared/components/ui';
import { cn } from '@/shared/lib/cn';
import { downloadSheet } from '../api/invoicesToSpreadsheetApi';
import { useDeleteRow, useEditRow, useUndo } from '../hooks/useInvoicesToSpreadsheet';
import type { StackDetail } from '../schemas/invoicesToSpreadsheet';
import { EmailControl } from './EmailControl';

export function RunningSheet({
  stack,
  onLoadMore,
  loadingMore,
}: {
  stack: StackDetail;
  onLoadMore?: () => void;
  loadingMore?: boolean;
}) {
  const { t } = useTranslation();
  const deleteRow = useDeleteRow(stack.id);
  const undo = useUndo(stack.id);
  const editRow = useEditRow(stack.id);
  const [downloading, setDownloading] = useState(false);

  const hasRows = stack.rows.length > 0;

  const handleDownload = async () => {
    setDownloading(true);
    try {
      await downloadSheet(stack.id, `${stack.name}.xlsx`);
    } catch {
      toast.error(t('invoices.error'));
    } finally {
      setDownloading(false);
    }
  };

  const commitCell = (rowId: string, data: Record<string, string>, key: string, next: string, prev: string) => {
    if (next === prev) return;
    editRow.mutate({ rowId, data: { ...data, [key]: next } });
  };

  if (!hasRows) {
    return (
      <Card padding="lg" className="shadow-soft">
        <Text variant="muted">{t('invoices.sheet.empty')}</Text>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <Heading as="h2" level={3}>
          {t('invoices.sheet.title')}
        </Heading>
        <div className="flex w-full flex-col gap-3 sm:w-auto sm:flex-row sm:flex-wrap sm:items-center sm:justify-end">
          <Button onClick={handleDownload} disabled={downloading}>
            {t('invoices.sheet.download')}
          </Button>
          <Button
            variant="ghost"
            onClick={() => undo.mutate()}
            disabled={undo.isPending}
            title={t('invoices.sheet.undoHint')}
          >
            {t('invoices.sheet.undo')}
          </Button>
          <EmailControl stackId={stack.id} lastEmailed={stack.last_emailed} />
        </div>
      </div>

      <Card padding="none" className="overflow-hidden shadow-soft">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-ink/10 bg-sand/60">
                {stack.template.map((col) => (
                  <th key={col.key} className="min-w-40 px-4 py-3 text-left font-sans font-medium text-ink/70">
                    {col.label}
                  </th>
                ))}
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody>
              {stack.rows.map((row) => (
                <tr key={row.id} className="border-b border-ink/10 last:border-0">
                  {stack.template.map((col) => (
                    <td key={col.key} className="px-2 py-2">
                      <input
                        key={`${row.id}:${col.key}:${row.data[col.key] ?? ''}`}
                        defaultValue={row.data[col.key] ?? ''}
                        onBlur={(e) =>
                          commitCell(row.id, row.data, col.key, e.target.value, row.data[col.key] ?? '')
                        }
                        className={cn(
                          'w-full rounded-md border border-transparent bg-transparent px-2 py-1.5 font-sans text-base text-ink sm:text-sm',
                          'hover:border-ink/15 focus:border-ink/30 focus:bg-cream focus:outline-none',
                        )}
                      />
                    </td>
                  ))}
                  <td className="px-4 py-2 text-right">
                    <button
                      type="button"
                      onClick={() => deleteRow.mutate(row.id)}
                      className="text-xs text-muted underline-offset-4 hover:text-ink hover:underline"
                    >
                      {t('invoices.sheet.deleteRow')}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {stack.has_more && onLoadMore && (
        <div className="flex justify-center">
          <Button variant="ghost" onClick={onLoadMore} disabled={loadingMore}>
            {t('common.loadMore')}
          </Button>
        </div>
      )}
    </div>
  );
}
