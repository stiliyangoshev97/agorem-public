/** @fileoverview The review table: the batch read into rows, already filled against the stack's fixed
 * columns. The owner corrects a cell inline, then confirms (append) or discards. The columns are the
 * stack's own, set when he made the stack, so the review is about the values, not the shape. Free. */
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, Card, ConfirmModal, Heading, Spinner, Text } from '@/shared/components/ui';
import { cn } from '@/shared/lib/cn';
import { useConfirmBatch, useDiscardBatch, useReviewEdit } from '../hooks/useInvoicesToSpreadsheet';
import type { BatchReview } from '../schemas/invoicesToSpreadsheet';

export function ReviewTable({
  stackId,
  batchId,
  review,
  onDone,
}: {
  stackId: string;
  batchId: string;
  review: BatchReview;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const reviewEdit = useReviewEdit(stackId, batchId);
  const confirm = useConfirmBatch(stackId);
  const discard = useDiscardBatch(stackId);

  const [confirmingDiscard, setConfirmingDiscard] = useState(false);

  const columns = review.candidate_columns;

  const commitCell = (readId: string, rowIndex: number, key: string, next: string, prev: string) => {
    if (next === prev) return;
    reviewEdit.mutate({ cells: [{ read_id: readId, row_index: rowIndex, key, value: next }] });
  };

  const handleConfirm = () => confirm.mutate({ batchId }, { onSuccess: () => onDone() });

  const handleDiscard = () =>
    discard.mutate(
      { batchId },
      { onSuccess: () => onDone(), onSettled: () => setConfirmingDiscard(false) },
    );

  const reading = review.status === 'reading';

  return (
    <div className="space-y-8">
      <div>
        <Heading as="h2" level={3}>
          {t('invoices.review.title')}
        </Heading>
        <Text variant="muted" className="mt-2 max-w-2xl leading-relaxed">
          {t('invoices.review.lede')}
        </Text>
      </div>

      <Card padding="none" className="overflow-hidden shadow-soft">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-ink/10 bg-sand/60">
                <th className="px-4 py-3 text-left align-top font-sans font-medium text-ink/70">
                  {t('invoices.review.document')}
                </th>
                {columns.map((col) => (
                  <th
                    key={col.key}
                    className="min-w-44 break-words px-4 py-3 text-left align-top font-sans font-medium text-ink/70"
                  >
                    {col.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {review.rows.map((row) => {
                const failed = row.status === 'failed';
                const pending = row.status === 'pending' || row.status === 'running';
                const firstOfRead = row.row_index === 0;
                return (
                  <tr
                    key={`${row.read_id}:${row.row_index}`}
                    className="border-b border-ink/10 last:border-0 align-top"
                  >
                    <td className="px-4 py-3">
                      {firstOfRead ? (
                        <Text size="sm" className="truncate">
                          {row.filename ?? ''}
                        </Text>
                      ) : (
                        <Text variant="muted" size="sm" className="truncate" aria-hidden>
                          ↳
                        </Text>
                      )}
                      {failed && firstOfRead && (
                        <Text variant="error" size="sm" className="mt-1">
                          {t('invoices.review.failed')}
                        </Text>
                      )}
                      {pending && firstOfRead && <Spinner size="sm" className="mt-1" />}
                    </td>
                    {columns.map((col) => (
                      <td key={col.key} className="px-2 py-2">
                        <input
                          key={`${row.read_id}:${row.row_index}:${col.key}:${row.values[col.key] ?? ''}`}
                          defaultValue={row.values[col.key] ?? ''}
                          disabled={failed || pending}
                          onBlur={(e) =>
                            commitCell(
                              row.read_id,
                              row.row_index,
                              col.key,
                              e.target.value,
                              row.values[col.key] ?? '',
                            )
                          }
                          className={cn(
                            'w-full rounded-md border border-transparent bg-transparent px-2 py-1.5 font-sans text-base text-ink sm:text-sm',
                            'hover:border-ink/15 focus:border-ink/30 focus:bg-cream focus:outline-none',
                            (failed || pending) && 'opacity-50',
                          )}
                        />
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="flex flex-col-reverse gap-3 sm:flex-row sm:flex-wrap sm:items-center sm:justify-end sm:gap-4">
        <Button
          variant="ghost"
          onClick={() => setConfirmingDiscard(true)}
          disabled={reading || confirm.isPending || discard.isPending}
        >
          {t('invoices.review.discard')}
        </Button>
        <Button onClick={handleConfirm} disabled={reading || confirm.isPending}>
          {confirm.isPending ? t('invoices.drop.checking') : t('invoices.review.confirm')}
        </Button>
      </div>

      <ConfirmModal
        open={confirmingDiscard}
        title={t('invoices.review.discardTitle')}
        body={t('invoices.review.discardBody')}
        confirmLabel={t('invoices.review.discard')}
        cancelLabel={t('common.cancel')}
        tone="danger"
        loading={discard.isPending}
        onConfirm={handleDiscard}
        onCancel={() => setConfirmingDiscard(false)}
      />
    </div>
  );
}
