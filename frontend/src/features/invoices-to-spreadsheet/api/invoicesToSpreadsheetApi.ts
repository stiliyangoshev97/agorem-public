/** @fileoverview Invoices to Spreadsheet API client + React Query key factory. Responses are Zod-parsed. */
import { apiClient } from '@/shared/api/client';
import {
  type BatchReview,
  type BatchValidate,
  type ColumnInput,
  type ConfirmResponse,
  type DiscardResponse,
  type ReadStart,
  type ReviewEditResponse,
  type Row,
  type StackBriefResponse,
  type StackListResponse,
  type StackResponse,
  batchReviewResponseSchema,
  batchValidateResponseSchema,
  confirmResponseSchema,
  discardResponseSchema,
  emailResponseSchema,
  readStartResponseSchema,
  removedResponseSchema,
  reviewEditResponseSchema,
  rowResponseSchema,
  stackBriefResponseSchema,
  stackListResponseSchema,
  stackResponseSchema,
} from '../schemas/invoicesToSpreadsheet';

const BASE = '/api/invoices-to-spreadsheet';

export const invoicesKeys = {
  all: ['invoices-to-spreadsheet'] as const,
  stacks: () => [...invoicesKeys.all, 'stacks'] as const,
  stack: (id: string) => [...invoicesKeys.all, 'stack', id] as const,
  batch: (stackId: string, batchId: string) =>
    [...invoicesKeys.all, 'batch', stackId, batchId] as const,
};

// ── stacks ──
export const listStacks = async (): Promise<StackListResponse> => {
  const { data } = await apiClient.get(`${BASE}/stacks`);
  return stackListResponseSchema.parse(data);
};

export const createStack = async (
  name: string,
  columns: ColumnInput[],
): Promise<StackBriefResponse> => {
  const { data } = await apiClient.post(`${BASE}/stacks`, { name, columns });
  return stackBriefResponseSchema.parse(data);
};

export const getStack = async (id: string, limit?: number, offset = 0): Promise<StackResponse> => {
  const params: Record<string, number> = { offset };
  if (limit != null) params.limit = limit;
  const { data } = await apiClient.get(`${BASE}/stacks/${id}`, { params });
  return stackResponseSchema.parse(data);
};

export const renameStack = async (id: string, name: string): Promise<StackBriefResponse> => {
  const { data } = await apiClient.patch(`${BASE}/stacks/${id}`, { name });
  return stackBriefResponseSchema.parse(data);
};

export const editStackColumns = async (
  id: string,
  columns: ColumnInput[],
): Promise<StackBriefResponse> => {
  const { data } = await apiClient.patch(`${BASE}/stacks/${id}/columns`, { columns });
  return stackBriefResponseSchema.parse(data);
};

export const deleteStack = async (id: string) => {
  const { data } = await apiClient.delete(`${BASE}/stacks/${id}`);
  return removedResponseSchema.parse(data);
};

// ── batch ──
export const validateBatch = async (stackId: string, files: File[]): Promise<BatchValidate> => {
  const form = new FormData();
  for (const file of files) form.append('files', file);
  const { data } = await apiClient.postForm(`${BASE}/stacks/${stackId}/batches`, form);
  return batchValidateResponseSchema.parse(data);
};

export const readBatch = async (
  stackId: string,
  batchId: string,
  turnstileToken: string | null,
): Promise<ReadStart> => {
  const { data } = await apiClient.post(`${BASE}/stacks/${stackId}/batches/${batchId}/read`, {
    turnstile_token: turnstileToken,
  });
  return readStartResponseSchema.parse(data);
};

export const getBatch = async (stackId: string, batchId: string): Promise<BatchReview> => {
  const { data } = await apiClient.get(`${BASE}/stacks/${stackId}/batches/${batchId}`);
  return batchReviewResponseSchema.parse(data);
};

export const reviewEdit = async (
  stackId: string,
  batchId: string,
  payload: { cells: { read_id: string; row_index: number; key: string; value: string }[] },
): Promise<ReviewEditResponse> => {
  const { data } = await apiClient.patch(`${BASE}/stacks/${stackId}/batches/${batchId}`, payload);
  return reviewEditResponseSchema.parse(data);
};

export const confirmBatch = async (
  stackId: string,
  batchId: string,
): Promise<ConfirmResponse> => {
  const { data } = await apiClient.post(`${BASE}/stacks/${stackId}/batches/${batchId}/confirm`);
  return confirmResponseSchema.parse(data);
};

export const discardBatch = async (
  stackId: string,
  batchId: string,
): Promise<DiscardResponse> => {
  const { data } = await apiClient.post(`${BASE}/stacks/${stackId}/batches/${batchId}/discard`);
  return discardResponseSchema.parse(data);
};

// ── rows + sheet ──
export const editRow = async (stackId: string, rowId: string, rowData: Record<string, string>): Promise<Row> => {
  const { data } = await apiClient.patch(`${BASE}/stacks/${stackId}/rows/${rowId}`, { data: rowData });
  return rowResponseSchema.parse(data).row;
};

export const deleteRow = async (stackId: string, rowId: string) => {
  const { data } = await apiClient.delete(`${BASE}/stacks/${stackId}/rows/${rowId}`);
  return removedResponseSchema.parse(data);
};

export const undoStack = async (stackId: string): Promise<StackResponse> => {
  const { data } = await apiClient.post(`${BASE}/stacks/${stackId}/undo`);
  return stackResponseSchema.parse(data);
};

export const emailSheet = async (stackId: string, to: string) => {
  const { data } = await apiClient.post(`${BASE}/stacks/${stackId}/email`, { to });
  return emailResponseSchema.parse(data);
};

/** Download the running sheet as XLSX: fetch the bytes (credentialed) and trigger a browser save. */
export const downloadSheet = async (stackId: string, filename: string): Promise<void> => {
  const { data } = await apiClient.get(`${BASE}/stacks/${stackId}/sheet.xlsx`, {
    responseType: 'blob',
  });
  const url = URL.createObjectURL(data as Blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
};
