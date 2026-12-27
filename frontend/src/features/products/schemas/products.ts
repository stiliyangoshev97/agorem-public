/** @fileoverview Zod schemas + inferred types for Products (the single source of truth).
 *
 * Everything client-facing is priced in CREDITS. A product run is charged atomically server-side; the
 * frontend never sets or trusts the cost.
 */
import { z } from 'zod';

/** Operator-managed lifecycle status: draft (never reaches a non-operator) / coming_soon (visible,
 *  non-runnable) / beta (runnable only by allowlisted testers) / live (runnable by all) / maintenance
 *  (visible, non-runnable, shows the operator's reason). */
export const productStatus = z.enum(['draft', 'coming_soon', 'beta', 'live', 'maintenance']);
export type ProductStatus = z.infer<typeof productStatus>;

export const productSummarySchema = z.object({
  slug: z.string(),
  title: z.string(),
  what: z.string(),
  who: z.string(),
  cost_credits: z.number().int().nonnegative(),
  active: z.boolean().default(true),
  status: productStatus.default('live'),
  runnable: z.boolean().default(true), // false for a coming_soon product in production
});
export type ProductSummary = z.infer<typeof productSummarySchema>;

export const productsResponseSchema = z.object({
  products: z.array(productSummarySchema),
  has_more: z.boolean().default(false),
});
export type ProductsResponse = z.infer<typeof productsResponseSchema>;

/** A product the signed-in owner has used at least once (My Products): a ProductSummary plus usage. */
export const usedProductSchema = productSummarySchema.extend({
  last_used_at: z.string(),
  run_count: z.number().int().nonnegative(),
});
export type UsedProduct = z.infer<typeof usedProductSchema>;

export const usedProductsResponseSchema = z.object({
  products: z.array(usedProductSchema),
  has_more: z.boolean().default(false),
});
export type UsedProductsResponse = z.infer<typeof usedProductsResponseSchema>;

/** A single field descriptor the detail page renders the run form from (registry-as-data). */
export const productFieldSchema = z.object({
  name: z.string(),
  type: z.string(), // 'textarea' | 'text' | 'select'
  max: z.number().int().optional(),
  options: z.array(z.string()).optional(),
  required: z.boolean().optional(),
});
export type ProductField = z.infer<typeof productFieldSchema>;

export const productDetailSchema = z.object({
  slug: z.string(),
  title: z.string(),
  what: z.string(),
  who: z.string(),
  cost_credits: z.number().int().nonnegative(),
  input_schema: z.object({ fields: z.array(productFieldSchema).default([]) }).default({ fields: [] }),
  status: productStatus.default('live'),
  runnable: z.boolean().default(true),
  // Operator's coming-soon/maintenance message for the current non-runnable state, or null (then the
  // UI falls back to the generic translated copy).
  notice: z.string().nullable().optional(),
});
export type ProductDetail = z.infer<typeof productDetailSchema>;

export const runOutputSchema = z
  .object({ post_md: z.string(), platform: z.string().optional() })
  .passthrough();

export const runResponseSchema = z.object({
  run_id: z.string(),
  status: z.string(),
  cost_credits: z.number().int(),
  output: runOutputSchema.nullable().optional(),
  error: z.string().nullable().optional(),
});
export type RunResponse = z.infer<typeof runResponseSchema>;

export const productRunSchema = z.object({
  run_id: z.string(),
  product_slug: z.string(),
  status: z.string(),
  cost_credits: z.number().int(),
  output: runOutputSchema.nullable().optional(),
  error: z.string().nullable().optional(),
  created_at: z.string(),
  completed_at: z.string().nullable().optional(),
});
export type ProductRun = z.infer<typeof productRunSchema>;

export const runsResponseSchema = z.object({ runs: z.array(productRunSchema) });
export type RunsResponse = z.infer<typeof runsResponseSchema>;
