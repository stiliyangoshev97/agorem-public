/** @fileoverview React Query hooks for Invoices to Spreadsheet (stacks, the charged read, review, sheet). */
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { ApiError } from '@/shared/api/client';
import { creditsKeys } from '@/features/credits/api/creditsApi';
import { useShortfallRoute } from '@/features/credits/hooks/useCredits';
import {
  confirmBatch,
  createStack,
  deleteRow,
  deleteStack,
  discardBatch,
  editRow,
  editStackColumns,
  emailSheet,
  getBatch,
  getStack,
  invoicesKeys,
  listStacks,
  readBatch,
  renameStack,
  reviewEdit,
  undoStack,
  validateBatch,
} from '../api/invoicesToSpreadsheetApi';
import type { ColumnInput } from '../schemas/invoicesToSpreadsheet';

// ── stacks ──
export const useStacks = (enabled = true) =>
  useQuery({ queryKey: invoicesKeys.stacks(), queryFn: listStacks, enabled, retry: false });

// The running sheet pages its rows ("Load more"): each page is a full StackResponse (same metadata) carrying
// a rows window; the page component flattens rows across pages and reads metadata from the first page.
export const useStack = (id: string | null) =>
  useInfiniteQuery({
    queryKey: invoicesKeys.stack(id ?? ''),
    queryFn: ({ pageParam }) => getStack(id as string, undefined, pageParam),
    initialPageParam: 0,
    getNextPageParam: (lastPage, allPages) =>
      lastPage.stack.has_more ? allPages.reduce((n, p) => n + p.stack.rows.length, 0) : undefined,
    enabled: Boolean(id),
  });

export const useCreateStack = () => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ name, columns }: { name: string; columns: ColumnInput[] }) =>
      createStack(name, columns),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: invoicesKeys.stacks() });
      toast.success(t('invoices.stacks.created'));
    },
    onError: (e: Error) => {
      if (e instanceof ApiError && e.code === 'stack_cap') {
        toast.error(t('invoices.stacks.cap'));
        return;
      }
      toast.error(e.message || t('invoices.error'));
    },
  });
};

export const useRenameStack = (id: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => renameStack(id, name),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: invoicesKeys.stacks() });
      void qc.invalidateQueries({ queryKey: invoicesKeys.stack(id) });
      toast.success(t('invoices.stacks.renamed'));
    },
    onError: (e: Error) => toast.error(e.message || t('invoices.error')),
  });
};

export const useEditStackColumns = (id: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (columns: ColumnInput[]) => editStackColumns(id, columns),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: invoicesKeys.stack(id) });
      void qc.invalidateQueries({ queryKey: invoicesKeys.stacks() });
      toast.success(t('invoices.columns.saved'));
    },
    onError: (e: Error) => toast.error(e.message || t('invoices.error')),
  });
};

export const useDeleteStack = () => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteStack(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: invoicesKeys.stacks() });
      toast.success(t('invoices.stacks.deleted'));
    },
    onError: (e: Error) => toast.error(e.message || t('invoices.error')),
  });
};

// ── batch ──
export const useValidateBatch = (stackId: string) => {
  const { t } = useTranslation();
  return useMutation({
    mutationFn: (files: File[]) => validateBatch(stackId, files),
    onError: (e: Error) => {
      if (e instanceof ApiError && e.code === 'batch_over_cap') {
        toast.error(e.message);
        return;
      }
      toast.error(e.message || t('invoices.error'));
    },
  });
};

export const useReadBatch = (stackId: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const routeShortfall = useShortfallRoute();
  return useMutation({
    mutationFn: ({ batchId, turnstileToken }: { batchId: string; turnstileToken: string | null }) =>
      readBatch(stackId, batchId, turnstileToken),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: creditsKeys.all });
      const count = res.reads.filter((r) => r.status === 'running').length;
      if (count > 0) {
        toast.success(t('invoices.charged', { count, credits: res.charged_credits }));
      }
    },
    onError: (e: Error) => {
      if (e instanceof ApiError && e.status === 402) {
        toast.error(t('invoices.insufficient'));
        routeShortfall();
        return;
      }
      toast.error(e.message || t('invoices.error'));
    },
  });
};

/** Poll the batch review while documents are still being read. */
export const useBatch = (stackId: string, batchId: string | null) =>
  useQuery({
    queryKey: invoicesKeys.batch(stackId, batchId ?? ''),
    queryFn: () => getBatch(stackId, batchId as string),
    enabled: Boolean(batchId),
    refetchInterval: (query) => (query.state.data?.status === 'reading' ? 1500 : false),
  });

export const useReviewEdit = (stackId: string, batchId: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      cells: { read_id: string; row_index: number; key: string; value: string }[];
    }) => reviewEdit(stackId, batchId, payload),
    onSuccess: (data) => {
      qc.setQueryData(invoicesKeys.batch(stackId, batchId), (prev: unknown) =>
        prev ? { ...(prev as object), ...data } : prev,
      );
    },
    onError: (e: Error) => toast.error(e.message || t('invoices.error')),
  });
};

export const useConfirmBatch = (stackId: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ batchId }: { batchId: string }) => confirmBatch(stackId, batchId),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: invoicesKeys.stack(stackId) });
      void qc.invalidateQueries({ queryKey: invoicesKeys.stacks() });
      if (res.appended > 0) {
        toast.success(t('invoices.review.confirmed', { count: res.appended }));
      }
    },
    onError: (e: Error) => {
      if (e instanceof ApiError && e.code === 'rows_cap') {
        toast.error(t('invoices.sheet.rowsCap'));
        return;
      }
      toast.error(e.message || t('invoices.error'));
    },
  });
};

export const useDiscardBatch = (stackId: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ batchId }: { batchId: string }) => discardBatch(stackId, batchId),
    onSuccess: (_res, { batchId }) => {
      void qc.invalidateQueries({ queryKey: invoicesKeys.batch(stackId, batchId) });
      void qc.invalidateQueries({ queryKey: invoicesKeys.stack(stackId) });
      void qc.invalidateQueries({ queryKey: invoicesKeys.stacks() });
      toast.success(t('invoices.review.discarded'));
    },
    onError: (e: Error) => {
      if (e instanceof ApiError && e.code === 'already_confirmed') {
        toast.error(t('invoices.review.alreadyConfirmed'));
        return;
      }
      toast.error(e.message || t('invoices.error'));
    },
  });
};

// ── post-save fixes ──
export const useEditRow = (stackId: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ rowId, data }: { rowId: string; data: Record<string, string> }) =>
      editRow(stackId, rowId, data),
    onSuccess: () => void qc.invalidateQueries({ queryKey: invoicesKeys.stack(stackId) }),
    onError: (e: Error) => toast.error(e.message || t('invoices.error')),
  });
};

export const useDeleteRow = (stackId: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (rowId: string) => deleteRow(stackId, rowId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: invoicesKeys.stack(stackId) });
      void qc.invalidateQueries({ queryKey: invoicesKeys.stacks() });
      toast.success(t('invoices.sheet.deleted'));
    },
    onError: (e: Error) => toast.error(e.message || t('invoices.error')),
  });
};

export const useUndo = (stackId: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => undoStack(stackId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: invoicesKeys.stack(stackId) });
      void qc.invalidateQueries({ queryKey: invoicesKeys.stacks() });
      toast.success(t('invoices.sheet.undone'));
    },
    onError: (e: Error) => {
      if (e instanceof ApiError && e.code === 'nothing_to_undo') {
        toast(t('invoices.sheet.nothingToUndo'));
        return;
      }
      toast.error(e.message || t('invoices.error'));
    },
  });
};

export const useEmailSheet = (stackId: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (to: string) => emailSheet(stackId, to),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: invoicesKeys.stack(stackId) }); // refresh the "last sent" line
      toast.success(t('invoices.sheet.emailSent'));
    },
    onError: (e: Error) => {
      if (e instanceof ApiError && e.code === 'email_daily_cap') {
        toast.error(t('invoices.sheet.emailCapReached'));
        return;
      }
      toast.error(e.message || t('invoices.error'));
    },
  });
};
