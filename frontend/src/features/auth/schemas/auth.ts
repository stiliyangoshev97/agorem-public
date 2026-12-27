/** @fileoverview Zod schemas + inferred types for auth + account (the single source of truth). */
import { z } from 'zod';

export const userSchema = z.object({
  id: z.string().uuid(),
  name: z.string().nullable().optional(), // null until set (a diagnostic-created account has no name yet)
  email: z.string(),
  created_at: z.string(),
  is_active: z.boolean().default(true), // false ⇒ operator-deactivated; the account shows a calm banner
  marketing_opt_in: z.boolean().default(false), // product-news opt-in (default off), editable in settings
});
export type User = z.infer<typeof userSchema>;

/** What the profile modal / settings editor sends. Every field optional; only present ones change. */
export type ProfileUpdate = {
  name?: string;
  marketing_opt_in?: boolean;
  terms_accepted?: boolean;
};

export const meResponseSchema = z.object({
  user: userSchema,
  wallet: z.object({
    credits_balance: z.number().int(),
    allowance_credits: z.number().int().nonnegative().default(0),
    allowance_period_end: z.string().nullable().optional(),
    spendable_credits: z.number().int().nonnegative().default(0),
    subscription: z
      .object({
        status: z.string(),
        plan_credits: z.number().int().nonnegative(),
        current_period_end: z.string().nullable().optional(),
        cancel_at_period_end: z.boolean().default(false),
      })
      .nullable()
      .optional(),
  }),
  agreements_count: z.number().int(),
  // false ⇒ the account is missing a name or a recorded consent; the account opens the profile modal.
  profile_complete: z.boolean().default(true),
});
export type Me = z.infer<typeof meResponseSchema>;

// Code login: email → code → (name only if the email is new). The email step is identical either way.
export const loginRequestSchema = z.object({
  email: z.string().email().max(254),
});
export type LoginRequestValues = z.infer<typeof loginRequestSchema>;

// The name is optional at sign-in (0.70.0): a new account needs consent, not a name (set it later in the
// profile). The step still collects consent; the name field may be left blank.
export const loginNameSchema = z.object({
  name: z.string().trim().max(120),
});
export type LoginNameValues = z.infer<typeof loginNameSchema>;

// needs_name=true ⇒ a valid code for a new email: the UI collects a name then re-verifies. Else user + token
// are set (the SPA stores the token and sends it as `Authorization: Bearer`); token is null/absent when needs_name.
export const loginVerifyResponseSchema = z.object({
  needs_name: z.boolean(),
  user: userSchema.nullable(),
  token: z.string().nullable().optional(),
});
export type LoginVerifyResult = z.infer<typeof loginVerifyResponseSchema>;

export const otpFormSchema = z.object({
  code: z.string().regex(/^\d{6}$/, 'six_digits'),
});
export type OtpFormValues = z.infer<typeof otpFormSchema>;
