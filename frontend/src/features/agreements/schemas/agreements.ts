/** @fileoverview Zod schemas + inferred types for Agreements (the single source of truth).
 *
 * The view is token-addressed and public-by-token: document_html/title are present only when the
 * agreement is readable (signable or already signed); a void/expired link returns only the status.
 */
import { z } from 'zod';

export const agreementViewSchema = z.object({
  // 'partially_signed' = a two-party agreement the owner has signed; the counterparty link is now live.
  status: z.enum(['sent', 'partially_signed', 'signed', 'void', 'expired']),
  recipient_email: z.string().nullable().optional(),
  title: z.string().nullable().optional(),
  document_html: z.string().nullable().optional(),
  // 'html' renders the frozen body; 'upload' embeds the canonical PDF (fetched by token), never as HTML.
  source: z.string().nullable().optional(),
  signed_at: z.string().nullable().optional(),
  download_url: z.string().nullable().optional(),
});
export type AgreementView = z.infer<typeof agreementViewSchema>;

export const signResponseSchema = z.object({
  status: z.enum(['signed', 'partially_signed']),
  download_url: z.string().nullable().optional(),
});
export type SignResponse = z.infer<typeof signResponseSchema>;

export const accountAgreementSchema = z.object({
  id: z.string(),
  title: z.string(),
  status: z.string(),
  signed_at: z.string().nullable().optional(),
  download_url: z.string(),
});
export type AccountAgreement = z.infer<typeof accountAgreementSchema>;

export const agreementsListResponseSchema = z.object({
  agreements: z.array(accountAgreementSchema),
});
export type AgreementsListResponse = z.infer<typeof agreementsListResponseSchema>;

/** Mirrors the backend SignerName cap (1..120, trimmed). */
export const signFormSchema = z.object({
  signer_name: z.string().trim().min(1, 'required').max(120),
});
export type SignFormValues = z.infer<typeof signFormSchema>;
