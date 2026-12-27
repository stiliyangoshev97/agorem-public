/** @fileoverview Zod schemas + inferred types for the Info feature (the single source of truth). */
import { z } from 'zod';

export const infoQuestionSchema = z.object({
  slug: z.string(),
  question: z.string(),
  answer_md: z.string(),
});
export type InfoQuestion = z.infer<typeof infoQuestionSchema>;

export const infoQuestionsResponseSchema = z.object({
  questions: z.array(infoQuestionSchema),
});
export type InfoQuestionsResponse = z.infer<typeof infoQuestionsResponseSchema>;
