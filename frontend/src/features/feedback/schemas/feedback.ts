/** @fileoverview Zod schemas + inferred types for the client feedback channel (the single source of truth).
 *
 * The message is the client's own plain text. `useful` is the optional yes/no, valid only on feedback.
 */
import { z } from 'zod';

export const feedbackKind = z.enum(['feedback', 'problem']);
export type FeedbackKind = z.infer<typeof feedbackKind>;

export const feedbackCreateRequestSchema = z.object({
  product_slug: z.string(),
  kind: feedbackKind,
  useful: z.boolean().optional(),
  message: z.string(),
});
export type FeedbackCreateRequest = z.infer<typeof feedbackCreateRequestSchema>;

export const feedbackCreateResponseSchema = z.object({ id: z.string() });
export type FeedbackCreateResponse = z.infer<typeof feedbackCreateResponseSchema>;
