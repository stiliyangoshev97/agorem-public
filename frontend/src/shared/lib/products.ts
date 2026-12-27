/**
 * @fileoverview Stable product-identity constants. The Understand and Sign product's slug is the single
 * source of truth for its catalogue slug and its public route, so a future rename is a one-line change and
 * the slug is never spelled by hand in two places. The source folders keep the `ai-agreements` codename.
 */

export const UNDERSTAND_AND_SIGN_SLUG = 'understand-and-sign';
export const UNDERSTAND_AND_SIGN_PATH = `/${UNDERSTAND_AND_SIGN_SLUG}`;

/** Knowledge Assistant: the owner's config page lives at its slug path; the public ask link is /ask/:token. */
export const KNOWLEDGE_ASSISTANT_SLUG = 'knowledge-assistant';
export const KNOWLEDGE_ASSISTANT_PATH = `/${KNOWLEDGE_ASSISTANT_SLUG}`;

/** Invoices to Spreadsheet: a multi-step flow (stacks, batches, review, the running sheet) at its slug path. */
export const INVOICES_TO_SPREADSHEET_SLUG = 'invoices-to-spreadsheet';
export const INVOICES_TO_SPREADSHEET_PATH = `/${INVOICES_TO_SPREADSHEET_SLUG}`;
