/** @fileoverview Zod schemas for Invoices to Spreadsheet. Types are inferred; never hand-written. */
import { z } from 'zod';

export const columnTypeSchema = z.enum(['text', 'number', 'date', 'currency']);
export type ColumnType = z.infer<typeof columnTypeSchema>;

export const columnSchema = z.object({
  key: z.string(),
  label: z.string(),
  type: columnTypeSchema.default('text'),
});
export type Column = z.infer<typeof columnSchema>;

// A column the owner defines on the create or edit-columns form: a label and a type. The server derives
// the stable `key` from the label for a new column, or keeps the `key` we send back for a rename.
export const columnInputSchema = z.object({
  key: z.string().optional(),
  label: z.string(),
  type: columnTypeSchema.default('text'),
});
export type ColumnInput = z.infer<typeof columnInputSchema>;

// ── stacks ──
export const stackSummarySchema = z.object({
  id: z.string(),
  name: z.string(),
  columns_count: z.number().int().nonnegative(),
  rows_count: z.number().int().nonnegative(),
  updated_at: z.string(),
});
export type StackSummary = z.infer<typeof stackSummarySchema>;

export const stackCapsSchema = z.object({
  batch_max_documents: z.number().int(),
  stacks_max: z.number().int(),
  rows_max: z.number().int(),
  columns_max: z.number().int(),
  pdf_max_bytes: z.number().int(),
  image_max_bytes: z.number().int(),
});
export type StackCaps = z.infer<typeof stackCapsSchema>;

export const stackCostsSchema = z.object({ read_credits: z.number().int().nonnegative() });
export type StackCosts = z.infer<typeof stackCostsSchema>;

export const stackListResponseSchema = z.object({
  stacks: z.array(stackSummarySchema),
  caps: stackCapsSchema,
  costs: stackCostsSchema,
});
export type StackListResponse = z.infer<typeof stackListResponseSchema>;

export const rowSchema = z.object({
  id: z.string(),
  ordinal: z.number().int(),
  data: z.record(z.string(), z.string()),
});
export type Row = z.infer<typeof rowSchema>;

export const lastEmailedSchema = z.object({ at: z.string(), to: z.array(z.string()) });
export type LastEmailed = z.infer<typeof lastEmailedSchema>;

export const stackDetailSchema = z.object({
  id: z.string(),
  name: z.string(),
  template: z.array(columnSchema),
  rows: z.array(rowSchema),
  rows_total: z.number().int().nonnegative().default(0),
  has_more: z.boolean().default(false),
  last_emailed: lastEmailedSchema.nullable().default(null),
});
export type StackDetail = z.infer<typeof stackDetailSchema>;

export const stackResponseSchema = z.object({ stack: stackDetailSchema });
export type StackResponse = z.infer<typeof stackResponseSchema>;

export const stackBriefSchema = z.object({
  id: z.string(),
  name: z.string(),
  template: z.array(columnSchema),
  rows_count: z.number().int().nonnegative(),
});
export type StackBrief = z.infer<typeof stackBriefSchema>;

export const stackBriefResponseSchema = z.object({ stack: stackBriefSchema });
export type StackBriefResponse = z.infer<typeof stackBriefResponseSchema>;

// ── batch: validate -> read -> review -> confirm ──
export const acceptedFileSchema = z.object({
  index: z.number().int(),
  filename: z.string(),
  kind: z.enum(['pdf', 'image']),
});
export const rejectedFileSchema = z.object({ filename: z.string(), reason: z.string() });

export const batchValidateResponseSchema = z.object({
  batch_id: z.string(),
  accepted: z.array(acceptedFileSchema),
  rejected: z.array(rejectedFileSchema),
  read_credits: z.number().int(),
  will_read_count: z.number().int(),
});
export type BatchValidate = z.infer<typeof batchValidateResponseSchema>;

export const readStatusEnum = z.enum(['pending', 'running', 'succeeded', 'failed']);
export type ReadStatusValue = z.infer<typeof readStatusEnum>;

export const readStatusSchema = z.object({
  id: z.string(),
  filename: z.string().nullable().optional(),
  status: readStatusEnum,
});

export const readStartResponseSchema = z.object({
  reads: z.array(readStatusSchema),
  charged_credits: z.number().int(),
  skipped_for_credits: z.number().int().default(0),
});
export type ReadStart = z.infer<typeof readStartResponseSchema>;

export const reviewRowSchema = z.object({
  read_id: z.string(),
  row_index: z.number().int().default(0),
  filename: z.string().nullable().optional(),
  status: readStatusEnum,
  values: z.record(z.string(), z.string()),
  error: z.string().nullable().optional(),
});
export type ReviewRow = z.infer<typeof reviewRowSchema>;

export const batchReviewResponseSchema = z.object({
  status: z.enum(['reading', 'ready', 'discarded']),
  candidate_columns: z.array(columnSchema),
  rows: z.array(reviewRowSchema),
  charged_credits: z.number().int(),
});
export type BatchReview = z.infer<typeof batchReviewResponseSchema>;

export const reviewEditResponseSchema = z.object({
  candidate_columns: z.array(columnSchema),
  rows: z.array(reviewRowSchema),
});
export type ReviewEditResponse = z.infer<typeof reviewEditResponseSchema>;

export const confirmResponseSchema = z.object({ appended: z.number().int(), stack: stackBriefSchema });
export type ConfirmResponse = z.infer<typeof confirmResponseSchema>;

export const discardResponseSchema = z.object({
  discarded: z.boolean(),
  charged_credits: z.number().int(),
});
export type DiscardResponse = z.infer<typeof discardResponseSchema>;

export const rowResponseSchema = z.object({ row: rowSchema });
export const removedResponseSchema = z.object({ removed: z.boolean() });
export const emailResponseSchema = z.object({
  sent: z.boolean(),
  last_emailed: lastEmailedSchema.nullable().default(null),
});
