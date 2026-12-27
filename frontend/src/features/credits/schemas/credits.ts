/** @fileoverview Zod schemas + inferred types for Credits & Wallet (the single source of truth).
 *
 * Everything the client reads is in CREDITS. Euro (`amount_cents`) appears only on packs (the point of
 * purchase) and on top-up/refund ledger rows (the recorded accounting figure).
 */
import { z } from 'zod';

/** The user's plan, as the account needs it. Null when there has never been a subscription. */
export const subscriptionSchema = z.object({
  status: z.string(),
  interval: z.string().default('monthly'), // 'monthly' | 'annual'
  plan_credits: z.number().int().nonnegative(),
  price_cents: z.number().int().nonnegative(),
  current_period_end: z.string().nullable().optional(),
  cancel_at_period_end: z.boolean().default(false),
});
export type Subscription = z.infer<typeof subscriptionSchema>;

/**
 * The hybrid wallet: the resetting monthly allowance + the persistent purchased balance + the plan.
 * `spendable_credits` (allowance + purchased) is the number that decides whether a run can happen.
 */
export const walletSchema = z.object({
  credits_balance: z.number().int().nonnegative(), // purchased + free taste (persists)
  allowance_credits: z.number().int().nonnegative(), // monthly subscription allowance (resets)
  allowance_period_end: z.string().nullable().optional(), // when the allowance resets
  spendable_credits: z.number().int().nonnegative(), // allowance + purchased (the held total, shown even when frozen)
  usable_credits: z.number().int().nonnegative().default(0), // Model C: spendable while the subscription grants spend, else 0 (frozen)
  subscription: subscriptionSchema.nullable().optional(),
});
export type Wallet = z.infer<typeof walletSchema>;

export const creditPackSchema = z.object({
  pack_id: z.string(),
  amount_cents: z.number().int().nonnegative(),
  credits: z.number().int().nonnegative(),
  label: z.string(),
});
export type CreditPack = z.infer<typeof creditPackSchema>;

export const packsResponseSchema = z.object({
  packs: z.array(creditPackSchema),
  credit_eur_rate: z.number().int().positive(),
  topup_min_cents: z.number().int().positive(),
  topup_max_cents: z.number().int().positive(),
  subscription_price_cents: z.number().int().nonnegative(), // the monthly recurring plan price
  subscription_allowance_credits: z.number().int().nonnegative(), // monthly allowance the plan grants
  subscription_annual_price_cents: z.number().int().nonnegative(), // the annual plan price (three months free)
  subscription_annual_allowance_credits: z.number().int().nonnegative(), // the annual allowance (a yearly pool)
});
export type PacksResponse = z.infer<typeof packsResponseSchema>;

/** A top-up is started by a preset pack OR a custom euro amount (exactly one; server-validated). */
export type TopupInput = { pack_id: string } | { amount_cents: number };

export const topupResponseSchema = z.object({
  checkout_url: z.string().url(),
});
export type TopupResponse = z.infer<typeof topupResponseSchema>;

/** Start the recurring subscription (Stripe mode=subscription Checkout). */
export const subscribeResponseSchema = z.object({
  checkout_url: z.string().url(),
});
export type SubscribeResponse = z.infer<typeof subscribeResponseSchema>;

/** Open the Stripe Billing Portal to manage or cancel the subscription. */
export const portalResponseSchema = z.object({
  portal_url: z.string().url(),
});
export type PortalResponse = z.infer<typeof portalResponseSchema>;

export const transactionKind = z.enum([
  'topup',
  'spend',
  'refund',
  'adjustment',
  'free_pass',
  'subscription_started',
  'subscription_renewed',
  'subscription_canceled',
  'subscription_payment_failed',
]);
export type TransactionKind = z.infer<typeof transactionKind>;

/** The subscription life-event rows carry the plan interval so the activity labels monthly vs annual. */
export const transactionInterval = z.enum(['monthly', 'annual']);
export type TransactionInterval = z.infer<typeof transactionInterval>;

export const transactionSchema = z.object({
  kind: transactionKind,
  bucket: z.string(), // which balance moved: 'purchased' | 'allowance'
  credits_delta: z.number().int(),
  balance_after_credits: z.number().int().nonnegative(),
  amount_cents: z.number().int().nullable().optional(),
  interval: transactionInterval.nullable().optional(), // set on subscription_* rows: 'monthly' | 'annual'
  created_at: z.string(),
  product_slug: z.string().nullable().optional(), // set on spend: which product was paid for
  product_title: z.string().nullable().optional(), // the product's display name, localized
});
export type Transaction = z.infer<typeof transactionSchema>;

export const transactionsResponseSchema = z.object({
  transactions: z.array(transactionSchema),
  has_more: z.boolean().default(false),
});
export type TransactionsResponse = z.infer<typeof transactionsResponseSchema>;
