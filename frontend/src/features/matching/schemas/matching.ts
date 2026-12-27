/** @fileoverview Zod schemas + inferred types for Matching (the owner's "products that fit you").
 *
 * A matched product is shown in its OWN approved copy (title/what/cost); the client never sees a score.
 */
import { z } from 'zod';

export const matchedProductSchema = z.object({
  slug: z.string(),
  title: z.string(),
  what: z.string(),
  cost_credits: z.number().int().nonnegative(),
});
export type MatchedProduct = z.infer<typeof matchedProductSchema>;

export const accountMatchesSchema = z.object({
  products: z.array(matchedProductSchema),
  // False only when the owner has never run a diagnostic; forks the empty state (invite vs "nothing fits yet").
  has_diagnostic: z.boolean().default(false),
});
export type AccountMatches = z.infer<typeof accountMatchesSchema>;
