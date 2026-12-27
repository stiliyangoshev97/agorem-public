/** @fileoverview Zod schemas + inferred types for AI Agreements (the single source of truth).
 *
 * Two plain steps: Scan (the paid, grounded reading) then Sign (place a real signature on the document).
 * The evaluation `result` is the structured display schema the contract_review agent assembled and the
 * server stored; it is rendered verbatim (clause excerpts are evidence, never reshaped). The operator-only
 * 0-100 balance number is never sent, so it has no field here. The browser never sends PDF bytes; it sends
 * only the signer name, a small signature PNG, and the placements as fractions of the page.
 */
import { z } from 'zod';

export const resultComponentSchema = z
  .object({
    component: z.string(),
    label: z.string(),
    status: z.string(),
    finding: z.string().default(''),
    clause_excerpt: z.string().default(''),
    excerpt_location: z.string().default(''),
    why_it_matters: z.string().default(''),
    suggested_question: z.string().default(''),
    red_flag_tag: z.string().nullable().optional(),
    red_flag_label: z.string().nullable().optional(),
    confidence: z.string().default('medium'),
  })
  .passthrough();
export type ResultComponent = z.infer<typeof resultComponentSchema>;

export const axisSchema = z
  .object({ axis: z.string(), indicator: z.string(), one_line: z.string().default('') })
  .passthrough();
export type Axis = z.infer<typeof axisSchema>;

export const watchOutSchema = z
  .object({
    component: z.string(),
    label: z.string(),
    finding: z.string().default(''),
    red_flag_tag: z.string().nullable().optional(),
    red_flag_label: z.string().nullable().optional(),
  })
  .passthrough();

export const missingSchema = z
  .object({ clause_type: z.string(), why_it_matters: z.string().default('') })
  .passthrough();

export const evaluationResultSchema = z
  .object({
    declined: z.boolean().default(false),
    headline: z.string().default(''),
    plain_summary: z.string().default(''),
    detected_type: z.string().nullable().optional(),
    overall_band: z.string().nullable().optional(),
    axes: z.array(axisSchema).default([]),
    components: z.array(resultComponentSchema).default([]),
    watch_outs: z.array(watchOutSchema).default([]),
    missing_or_worth_adding: z.array(missingSchema).default([]),
    questions_to_ask: z.array(z.string()).default([]),
    not_legal_advice: z.string().default(''),
    escalation_note: z.string().nullable().optional(),
    rubric_version: z.string().nullable().optional(),
  })
  .passthrough();
export type EvaluationResult = z.infer<typeof evaluationResultSchema>;

// ── scan (the paid step) ──
export const scanResponseSchema = z.object({
  evaluation_id: z.string(),
  status: z.enum(['succeeded', 'failed']),
  filename: z.string(),
  page_count: z.number().int().nonnegative(),
  result: evaluationResultSchema,
});
export type ScanResponse = z.infer<typeof scanResponseSchema>;

export const evaluationSummarySchema = z.object({
  id: z.string(),
  filename: z.string().nullable().optional(),
  detected_type: z.string().nullable().optional(),
  overall_band: z.string().nullable().optional(),
  signed: z.boolean().default(false),
  created_at: z.string(),
});
export type EvaluationSummary = z.infer<typeof evaluationSummarySchema>;

export const evaluationsListSchema = z.object({
  evaluations: z.array(evaluationSummarySchema),
  has_more: z.boolean().default(false),
});
export type EvaluationsList = z.infer<typeof evaluationsListSchema>;

/** The operator-set sign limits, served by the API so the UI enforces the same numbers the service does. */
export const signCapsSchema = z.object({
  placements_max: z.number().int().positive(),
  annotations_max: z.number().int().nonnegative(),
  annotation_text_max: z.number().int().positive(),
});
export type SignCaps = z.infer<typeof signCapsSchema>;

export const evaluationDetailSchema = z.object({
  evaluation: evaluationResultSchema,
  can_sign: z.boolean().default(false),
  sign_caps: signCapsSchema,
});
export type EvaluationDetail = z.infer<typeof evaluationDetailSchema>;

// ── sign (place a real signature on the document) ──
/** A placement is a fraction of the rendered page, top-left origin, in 0..1. */
export const placementSchema = z.object({
  page: z.number().int().nonnegative(),
  x: z.number().min(0).max(1),
  y: z.number().min(0).max(1),
  w: z.number().gt(0).max(1),
  h: z.number().gt(0).max(1),
});
export type Placement = z.infer<typeof placementSchema>;

/** A free-text note the signer types and places: a placement plus the plain text (his own words). */
export const annotationSchema = placementSchema.extend({
  text: z.string().min(1).max(120),
});
export type Annotation = z.infer<typeof annotationSchema>;

/** The sign request body: a required signature (PNG + placements) plus optional free-text notes. */
export const signRequestSchema = z.object({
  signer_name: z.string().min(1).max(120),
  signature_png: z.string().min(1),
  placements: z.array(placementSchema).min(1),
  annotations: z.array(annotationSchema).default([]),
});
export type SignRequestPayload = z.infer<typeof signRequestSchema>;

export const signResponseSchema = z.object({
  status: z.literal('signed'),
  download_url: z.string().nullable().optional(),
  agreement_id: z.string().nullable().optional(),
});
export type SignResponse = z.infer<typeof signResponseSchema>;

// ── send (deliver the executed copy) ──
export const sendResponseSchema = z.object({ sent: z.number().int().nonnegative() });
export type SendResponse = z.infer<typeof sendResponseSchema>;

// ── the in-app eIDAS evidence (no longer appended to the signed document) ──
export const signatureRecordSchema = z.object({
  signer_name: z.string(),
  signer_email: z.string(),
  signed_at: z.string(),
  fingerprint: z.string(), // the document SHA-256 actually signed, grouped into 8-char runs
  note: z.string(), // the fixed simple-electronic-signature (eIDAS) line
});
export type SignatureRecord = z.infer<typeof signatureRecordSchema>;

// ── documents (the quiet 'your documents' list) ──
export const documentItemSchema = z.object({
  agreement_id: z.string(),
  filename: z.string(),
  signed_at: z.string().nullable().optional(),
  download_url: z.string().nullable().optional(),
  sent: z.boolean().default(false), // the executed copy has already been emailed (the one-time send is used)
  sent_at: z.string().nullable().optional(), // when the one-time executed-copy send happened
  sent_to: z.array(z.string()).default([]), // who the executed copy was emailed to
  signature_record: signatureRecordSchema.nullable().optional(),
});
export type DocumentItem = z.infer<typeof documentItemSchema>;

export const documentsListSchema = z.object({
  documents: z.array(documentItemSchema),
  has_more: z.boolean().default(false),
});
export type DocumentsList = z.infer<typeof documentsListSchema>;
