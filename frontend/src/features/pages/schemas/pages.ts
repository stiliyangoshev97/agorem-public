/** @fileoverview Zod schema (and inferred type) for the public site config response.
 *
 * It carries the operator-managed site states (announcement + maintenance) and `is_operator` (derived
 * server-side from the session cookie), so the shell can exempt the operator from the maintenance modal
 * without a second round-trip. English only: a message is a plain English string, or an object carrying
 * an `en` string.
 */
import { z } from 'zod';

export const siteMessageSchema = z.union([
  z.string(),
  z.object({ en: z.string().nullable().optional() }),
]);
export type SiteMessage = z.infer<typeof siteMessageSchema>;

export const siteFlagSchema = z.object({
  active: z.boolean().default(false),
  message: siteMessageSchema.nullable().default(''),
});

export const siteSocialSchema = z.object({
  facebook: z.string().nullable().default(null),
  x: z.string().nullable().default(null),
  linkedin: z.string().nullable().default(null),
});
export type SiteSocial = z.infer<typeof siteSocialSchema>;

export const siteConfigSchema = z.object({
  is_operator: z.boolean().default(false),
  announcement: siteFlagSchema.default({ active: false, message: '' }),
  maintenance: siteFlagSchema.default({ active: false, message: '' }),
  social: siteSocialSchema.default({ facebook: null, x: null, linkedin: null }),
});

export type SiteConfig = z.infer<typeof siteConfigSchema>;

/** Resolve a site message to its English text, accepting either a plain string or an `{ en }` object. */
export function resolveSiteMessage(message: SiteMessage | null | undefined): string | null {
  if (!message) return null;
  const text = typeof message === 'string' ? message : message.en;
  return text && text.trim() ? text : null;
}
