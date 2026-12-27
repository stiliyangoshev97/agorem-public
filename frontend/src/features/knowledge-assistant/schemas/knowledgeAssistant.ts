/** @fileoverview Zod schemas for the Knowledge Assistant. Types are inferred; never hand-written. */
import { z } from 'zod';

export const suggestedQuestionSchema = z.object({
  text: z.string(),
  active: z.boolean(),
});
export type SuggestedQuestion = z.infer<typeof suggestedQuestionSchema>;

export const assistantViewSchema = z.object({
  id: z.string(),
  share_url: z.string(),
  password_set: z.boolean(),
  suggested_questions: z.array(suggestedQuestionSchema).default([]),
  sources_count: z.number().int().nonnegative(),
  total_chars: z.number().int().nonnegative(),
  available: z.boolean(),
});
export type AssistantView = z.infer<typeof assistantViewSchema>;

export const capsViewSchema = z.object({
  sources_max: z.number().int(),
  total_chars_max: z.number().int(),
  source_max_bytes: z.number().int(),
  source_max_chars: z.number().int(),
  paste_max_chars: z.number().int(),
});
export type CapsView = z.infer<typeof capsViewSchema>;

export const costsViewSchema = z.object({
  question_credits: z.number().int().nonnegative(),
  source_credits: z.number().int().nonnegative(),
});
export type CostsView = z.infer<typeof costsViewSchema>;

export const assistantResponseSchema = z.object({
  assistant: assistantViewSchema,
  caps: capsViewSchema,
  costs: costsViewSchema,
});
export type AssistantResponse = z.infer<typeof assistantResponseSchema>;

export const suggestedQuestionsResponseSchema = z.object({
  suggested_questions: z.array(suggestedQuestionSchema).default([]),
});
export type SuggestedQuestionsResponse = z.infer<typeof suggestedQuestionsResponseSchema>;

export const sourceItemSchema = z.object({
  id: z.string(),
  kind: z.string(),
  filename: z.string().nullable(),
  chars: z.number().int(),
  created_at: z.string(),
});
export type SourceItem = z.infer<typeof sourceItemSchema>;

export const sourcesListResponseSchema = z.object({
  sources: z.array(sourceItemSchema).default([]),
});
export type SourcesListResponse = z.infer<typeof sourcesListResponseSchema>;

export const addSourceResponseSchema = z.object({
  source: sourceItemSchema,
  charged_credits: z.number().int(),
  assistant: assistantViewSchema,
});
export type AddSourceResponse = z.infer<typeof addSourceResponseSchema>;

export const passwordResponseSchema = z.object({ password_set: z.boolean() });
export const regenerateLinkResponseSchema = z.object({ share_url: z.string() });

export const roomMetaResponseSchema = z.object({
  password_required: z.boolean(),
  available: z.boolean(),
  suggested_questions: z.array(z.string()).default([]),
});
export type RoomMetaResponse = z.infer<typeof roomMetaResponseSchema>;

export const unlockResponseSchema = z.object({
  room_pass: z.string(),
  suggested_questions: z.array(z.string()).default([]),
});
export type UnlockResponse = z.infer<typeof unlockResponseSchema>;

/** The ask response is a text/event-stream (token frames then a terminal `done`), consumed in the API
 *  client; these are the parsed terminal payload + the per-token delta shapes. */
export const askDoneSchema = z.object({ answer: z.string(), available: z.boolean() });
export type AskDone = z.infer<typeof askDoneSchema>;

/** An in-visit conversation turn, held only in the browser and sent back to contextualise the next ask. */
export type AskTurn = { role: 'asker' | 'assistant'; content: string };
