/** @fileoverview Zod schemas + inferred types for the diagnostic (the single source of truth). */
import { z } from 'zod';

export const startResponseSchema = z.object({
  id: z.string().uuid(), // the new in-progress session, or (on cooldown) the existing completed one to open
  status: z.string(), // 'in_progress' | 'cooldown'
  question: z.string().nullable().optional(), // first question (in_progress only)
  available_at: z.string().nullable().optional(), // when a new diagnostic unlocks (cooldown only)
  wish_submitted: z.boolean().optional().default(false), // cooldown only: the existing session already has a wish, so hide the box
});
export type StartResponse = z.infer<typeof startResponseSchema>;

export const answerResponseSchema = z.object({
  status: z.string(),
  question: z.string().nullable().optional(),
  interview_complete: z.boolean(),
  unclear: z.boolean().optional().default(false), // true ⇒ unintelligible answer; the same question is re-served
});
export type AnswerResponse = z.infer<typeof answerResponseSchema>;

export const verifyResponseSchema = z.object({
  status: z.string(),
  verified: z.boolean(),
});
export type VerifyResponse = z.infer<typeof verifyResponseSchema>;

// Resume resolve (0.136.0): the owner's single non-terminal diagnostic, or active=false when none.
export const activeResponseSchema = z.object({
  active: z.boolean(),
  id: z.string().uuid().nullable().optional(),
  status: z.string().nullable().optional(), // 'in_progress' | 'awaiting_verification' | 'verified'
  question: z.string().nullable().optional(), // the last unanswered question (in_progress only)
  wish_submitted: z.boolean().optional().default(false), // the resumable session already has a wish
});
export type ActiveResponse = z.infer<typeof activeResponseSchema>;

export const reportResponseSchema = z.object({
  status: z.string(),
  report_md: z.string().nullable().optional(),
  wish_submitted: z.boolean().optional().default(false), // the session already has a wish, so hide the box (survives reload)
});
export type ReportResponse = z.infer<typeof reportResponseSchema>;

export const messageSchema = z.object({
  role: z.enum(['interviewer', 'visitor']),
  content: z.string(),
  question_key: z.string().nullable().optional(),
  sequence: z.number().int(),
});
export type DiagnosticMessage = z.infer<typeof messageSchema>;

export const sessionResponseSchema = z.object({
  id: z.string().uuid(),
  status: z.string(),
  verified: z.boolean(),
  interview_complete: z.boolean(),
  messages: z.array(messageSchema),
});
export type SessionResponse = z.infer<typeof sessionResponseSchema>;

// ── Form schemas ──
export const answerFormSchema = z.object({
  answer: z.string().trim().min(1, 'required').max(4000),
});
export type AnswerFormValues = z.infer<typeof answerFormSchema>;

export const emailFormSchema = z.object({
  email: z.string().email().max(254),
});
export type EmailFormValues = z.infer<typeof emailFormSchema>;

export const wishFormSchema = z.object({
  wish: z.string().max(1000).optional().or(z.literal('')), // mirrors the backend Wish cap
});
export type WishFormValues = z.infer<typeof wishFormSchema>;
