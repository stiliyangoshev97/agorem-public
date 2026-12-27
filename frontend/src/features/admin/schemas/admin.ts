/** @fileoverview Zod schemas + inferred types for the Operator Dashboard (the single source of truth).
 *
 * The /admin chrome is operator-internal and English; lead/agreement CONTENT is shown verbatim. These
 * mirror the backend admin_schemas.
 */
import { z } from 'zod';

export const whoamiSchema = z.object({ email: z.string(), is_operator: z.boolean() });

// ── leads (a client list, grouped by email) ──
export const clientDiagnosticSchema = z.object({
  session_id: z.string(),
  created_at: z.string(),
  contacted: z.boolean(),
  flagged: z.boolean().default(false), // moderation flagged this diagnostic as illegal (verdict stays hidden)
  business_label: z.string(),
});
export type ClientDiagnostic = z.infer<typeof clientDiagnosticSchema>;

export const clientSummarySchema = z.object({
  email: z.string(),
  latest_at: z.string(),
  diagnostic_count: z.number(),
  contacted_count: z.number(),
  flagged_count: z.number().default(0),
  business_label: z.string(),
  diagnostics: z.array(clientDiagnosticSchema),
});
export type ClientSummary = z.infer<typeof clientSummarySchema>;

export const clientsListSchema = z.object({
  clients: z.array(clientSummarySchema),
  has_more: z.boolean().default(false),
});
export type ClientsList = z.infer<typeof clientsListSchema>;

export const transcriptMessageSchema = z.object({
  role: z.string(),
  content: z.string(),
  sequence: z.number(),
});

export const leadDetailSchema = z.object({
  session: z.object({
    session_id: z.string(),
    created_at: z.string(),
    report_md: z.string().nullable().optional(),
    shared_memory: z.record(z.string(), z.unknown()).default({}),
    transcript: z.array(transcriptMessageSchema),
    email: z.string().nullable().optional(),
    wish_box: z.string().nullable().optional(),
    flagged: z.boolean().default(false), // moderation flagged this session as illegal; verdict still hidden
  }),
  contacted: z.boolean().default(false),
  notes: z.string().nullable().optional(),
});
export type LeadDetail = z.infer<typeof leadDetailSchema>;

export const leadUpdateSchema = z.object({
  session_id: z.string(),
  contacted: z.boolean(),
  notes: z.string().nullable().optional(),
});
export type LeadUpdate = z.infer<typeof leadUpdateSchema>;

// ── analytics ──
export const analyticsSchema = z.object({
  from_date: z.string(),
  to_date: z.string(),
  revenue_cents: z.number(),
  revenue_topups_cents: z.number().default(0),
  revenue_subscriptions_cents: z.number().default(0),
  topups: z.object({ count: z.number(), credits_total: z.number() }),
  consumption: z.object({ credits_total: z.number() }),
  runs: z.array(z.object({ product_id: z.string(), status: z.string(), count: z.number() })),
  active_users: z.number(),
});
export type Analytics = z.infer<typeof analyticsSchema>;

// ── operator free-credit grant (a bounded gift so a user can try a product) ──
export const grantCreditsResponseSchema = z.object({
  user_id: z.string(),
  credits_granted: z.number().int(),
  balance: z.number().int(),
});
export type GrantCreditsResponse = z.infer<typeof grantCreditsResponseSchema>;

// ── match recompute ──
export const recomputeMatchesSchema = z.object({ recomputed: z.number() });

// ── site settings (operator-managed announcement + maintenance toggles) ──
const siteMessageSchema = z.union([
  z.string(),
  z.object({ en: z.string().nullable().optional() }),
]);

/** Read the English text from a site or lifecycle message (a plain string or an `{ en }` object). */
export function messageText(message: unknown): string {
  if (typeof message === 'string') return message;
  if (message && typeof message === 'object' && 'en' in message) {
    const en = (message as { en?: string | null }).en;
    return en ?? '';
  }
  return '';
}

const siteFlagSchema = z.object({
  active: z.boolean().default(false),
  message: siteMessageSchema.nullable().default(''),
});

export const feedbackEmailNotifySchema = z.object({
  feedback: z.boolean().default(true),
  problem: z.boolean().default(true),
});

// ── footer social links (operator-managed; each an http(s) URL or null) ──
export const siteSocialSchema = z.object({
  facebook: z.string().nullable().default(null),
  x: z.string().nullable().default(null),
  linkedin: z.string().nullable().default(null),
});

// ── emergency LLM guard (operator-only; the daily spend ceiling + the kill-switch) ──
export const llmGuardSchema = z.object({
  daily_budget_cents: z.number().int().default(5000),
  kill_switch: z.boolean().default(false),
});

export const siteSettingsSchema = z.object({
  announcement: siteFlagSchema,
  maintenance: siteFlagSchema,
  feedback_email_notify: feedbackEmailNotifySchema.default({ feedback: true, problem: true }),
  social: siteSocialSchema.default({ facebook: null, x: null, linkedin: null }),
  llm: llmGuardSchema.default({ daily_budget_cents: 5000, kill_switch: false }),
});
export type SiteSettings = z.infer<typeof siteSettingsSchema>;

// ── feedback inbox (client feedback + problem reports; read + acknowledge) ──
export const feedbackKind = z.enum(['feedback', 'problem']);

export const feedbackItemSchema = z.object({
  id: z.string(),
  kind: feedbackKind,
  product_slug: z.string(),
  product_title: z.string(),
  client_email: z.string().nullable().optional(),
  useful: z.boolean().nullable().optional(),
  message: z.string(),
  viewed: z.boolean(),
  created_at: z.string(),
});
export type FeedbackItem = z.infer<typeof feedbackItemSchema>;

export const feedbackListSchema = z.object({
  items: z.array(feedbackItemSchema),
  unviewed_count: z.number().int().default(0),
  has_more: z.boolean().default(false),
});
export type FeedbackList = z.infer<typeof feedbackListSchema>;

export const feedbackViewedSchema = z.object({
  id: z.string(),
  viewed: z.boolean(),
  viewed_at: z.string().nullable().optional(),
});
export type FeedbackViewed = z.infer<typeof feedbackViewedSchema>;

// ── products (operator-managed lifecycle; content/pricing stay in code/seeds) ──
export const adminProductStatus = z.enum(['draft', 'coming_soon', 'beta', 'live', 'maintenance']);
export type AdminProductStatus = z.infer<typeof adminProductStatus>;

export const adminProductSummarySchema = z.object({
  slug: z.string(),
  title: z.string(),
  status: adminProductStatus,
  cost_credits: z.number().int(),
  is_active: z.boolean(),
  beta_count: z.number().int(),
  run_count: z.number().int(),
});
export type AdminProductSummary = z.infer<typeof adminProductSummarySchema>;

export const adminProductsListSchema = z.object({ products: z.array(adminProductSummarySchema) });
export type AdminProductsList = z.infer<typeof adminProductsListSchema>;

const lifecycleMessageSchema = z.union([
  z.string(),
  z.object({ en: z.string().nullable().optional() }),
]);

export const adminProductDetailSchema = z.object({
  slug: z.string(),
  title: z.string(),
  what: z.string(),
  who: z.string(),
  cost_credits: z.number().int(),
  is_active: z.boolean(),
  status: adminProductStatus,
  beta_emails: z.array(z.string()),
  coming_soon_message: lifecycleMessageSchema,
  maintenance_message: lifecycleMessageSchema,
});
export type AdminProductDetail = z.infer<typeof adminProductDetailSchema>;

// ── accounts view (point-in-time account base + a moderatable list) ──
export const accountMetricsSchema = z.object({
  total_users: z.number().int(),
  active_subscriptions: z.number().int(),
  unsubscribed_users: z.number().int(),
  blocked_accounts: z.number().int(),
  deleted_accounts: z.number().int(),
});
export type AccountMetrics = z.infer<typeof accountMetricsSchema>;

export const accountSummarySchema = z.object({
  user_id: z.string(),
  email: z.string(),
  name: z.string().nullable().optional(),
  subscription_status: z.string(), // active | past_due | canceled | incomplete | none
  is_active: z.boolean(),
  is_operator: z.boolean().default(false),
  created_at: z.string(),
  last_login_at: z.string().nullable().optional(),
});
export type AccountSummary = z.infer<typeof accountSummarySchema>;

export const accountsListSchema = z.object({
  accounts: z.array(accountSummarySchema),
  has_more: z.boolean().default(false),
});
export type AccountsList = z.infer<typeof accountsListSchema>;

// ── account moderation (deactivate / reactivate) ──
export const userModerationSchema = z.object({
  user_id: z.string(),
  email: z.string(),
  is_active: z.boolean(),
  subscription_cancelled: z.boolean().default(false),
});
export type UserModeration = z.infer<typeof userModerationSchema>;
