/** @fileoverview Operator Dashboard API calls (Zod-parsed at the boundary) + query-key factory. */
import { apiClient } from '@/shared/api/client';
import {
  accountMetricsSchema,
  accountsListSchema,
  adminProductDetailSchema,
  adminProductsListSchema,
  analyticsSchema,
  clientsListSchema,
  feedbackListSchema,
  feedbackViewedSchema,
  grantCreditsResponseSchema,
  leadDetailSchema,
  leadUpdateSchema,
  recomputeMatchesSchema,
  siteSettingsSchema,
  userModerationSchema,
  whoamiSchema,
  type AccountMetrics,
  type AccountsList,
  type AdminProductDetail,
  type AdminProductsList,
  type Analytics,
  type ClientsList,
  type FeedbackList,
  type LeadDetail,
  type SiteSettings,
} from '../schemas/admin';

/** Partial site-settings update body (announcement + maintenance toggles + English messages + email toggles
 * + the footer social links + the operator-only emergency LLM guard). */
export type SiteSettingsUpdateBody = {
  announcement_active?: boolean;
  announcement_message?: { en?: string };
  maintenance_active?: boolean;
  maintenance_message?: { en?: string };
  feedback_email_notify?: { feedback?: boolean; problem?: boolean };
  social?: { facebook?: string | null; x?: string | null; linkedin?: string | null };
  llm?: { daily_budget_cents?: number; kill_switch?: boolean };
};

/** Partial product-lifecycle update body (operator-managed fields only). */
export type ProductUpdateBody = {
  status?: string;
  beta_emails?: string[];
  coming_soon_message?: { en?: string };
  maintenance_message?: { en?: string };
};

export const LEADS_PAGE_SIZE = 25;
export const FEEDBACK_PAGE_SIZE = 25;
export const ACCOUNTS_PAGE_SIZE = 25;

export type FeedbackFilter = { kind?: 'feedback' | 'problem'; unviewed?: boolean };

export const adminKeys = {
  all: ['admin'] as const,
  whoami: () => [...adminKeys.all, 'whoami'] as const,
  leads: (flagged = false) => [...adminKeys.all, 'leads', flagged] as const,
  lead: (id: string) => [...adminKeys.all, 'lead', id] as const,
  analytics: (from: string, to: string) => [...adminKeys.all, 'analytics', from, to] as const,
  products: () => [...adminKeys.all, 'products'] as const,
  product: (slug: string) => [...adminKeys.all, 'product', slug] as const,
  site: () => [...adminKeys.all, 'site'] as const,
  feedback: (filter: FeedbackFilter = {}) =>
    [...adminKeys.all, 'feedback', filter.kind ?? 'all', filter.unviewed ?? false] as const,
  accountMetrics: () => [...adminKeys.all, 'accounts', 'metrics'] as const,
  accounts: (search: string, status: string) =>
    [...adminKeys.all, 'accounts', 'list', search, status] as const,
};

export const getWhoami = async () => {
  const { data } = await apiClient.get('/api/admin/whoami');
  return whoamiSchema.parse(data);
};

export const getLeads = async (offset = 0, flaggedOnly = false): Promise<ClientsList> => {
  const { data } = await apiClient.get('/api/admin/leads', {
    params: { limit: LEADS_PAGE_SIZE, offset, ...(flaggedOnly ? { flagged: true } : {}) },
  });
  return clientsListSchema.parse(data);
};

export const getLead = async (sessionId: string): Promise<LeadDetail> => {
  const { data } = await apiClient.get(`/api/admin/leads/${sessionId}`);
  return leadDetailSchema.parse(data);
};

export const patchLead = async (
  sessionId: string,
  body: { contacted?: boolean; notes?: string },
) => {
  const { data } = await apiClient.patch(`/api/admin/leads/${sessionId}`, body);
  return leadUpdateSchema.parse(data);
};

export const deleteLead = async (sessionId: string): Promise<void> => {
  await apiClient.delete(`/api/admin/leads/${sessionId}`);
};

export const getAnalytics = async (from: string, to: string): Promise<Analytics> => {
  const { data } = await apiClient.get('/api/admin/analytics', { params: { from, to } });
  return analyticsSchema.parse(data);
};

export const grantCredits = async (body: { user_email?: string; user_id?: string; credits: number }) => {
  const { data } = await apiClient.post('/api/admin/credits/grant', body);
  return grantCreditsResponseSchema.parse(data);
};

export const recomputeMatches = async () => {
  const { data } = await apiClient.post('/api/admin/products/recompute-matches');
  return recomputeMatchesSchema.parse(data);
};

export const deactivateUser = async (body: { user_email?: string; user_id?: string; reason?: string }) => {
  const { data } = await apiClient.post('/api/admin/users/deactivate', body);
  return userModerationSchema.parse(data);
};

export const reactivateUser = async (body: { user_email?: string; user_id?: string }) => {
  const { data } = await apiClient.post('/api/admin/users/reactivate', body);
  return userModerationSchema.parse(data);
};

export const getAdminProducts = async (): Promise<AdminProductsList> => {
  const { data } = await apiClient.get('/api/admin/products');
  return adminProductsListSchema.parse(data);
};

export const getAdminProduct = async (slug: string): Promise<AdminProductDetail> => {
  const { data } = await apiClient.get(`/api/admin/products/${slug}`);
  return adminProductDetailSchema.parse(data);
};

export const updateAdminProduct = async (
  slug: string,
  body: ProductUpdateBody,
): Promise<AdminProductDetail> => {
  const { data } = await apiClient.patch(`/api/admin/products/${slug}`, body);
  return adminProductDetailSchema.parse(data);
};

export const getSiteSettings = async (): Promise<SiteSettings> => {
  const { data } = await apiClient.get('/api/admin/site');
  return siteSettingsSchema.parse(data);
};

export const updateSiteSettings = async (body: SiteSettingsUpdateBody): Promise<SiteSettings> => {
  const { data } = await apiClient.patch('/api/admin/site', body);
  return siteSettingsSchema.parse(data);
};

export const getFeedback = async (offset = 0, filter: FeedbackFilter = {}): Promise<FeedbackList> => {
  const { data } = await apiClient.get('/api/admin/feedback', {
    params: {
      limit: FEEDBACK_PAGE_SIZE,
      offset,
      ...(filter.kind ? { kind: filter.kind } : {}),
      ...(filter.unviewed ? { unviewed: true } : {}),
    },
  });
  return feedbackListSchema.parse(data);
};

export const markFeedbackViewed = async (feedbackId: string, viewed: boolean) => {
  const { data } = await apiClient.patch(`/api/admin/feedback/${feedbackId}`, { viewed });
  return feedbackViewedSchema.parse(data);
};

export const getAccountMetrics = async (): Promise<AccountMetrics> => {
  const { data } = await apiClient.get('/api/admin/accounts/metrics');
  return accountMetricsSchema.parse(data);
};

export const listAccounts = async (offset = 0, search = '', status = 'all'): Promise<AccountsList> => {
  const { data } = await apiClient.get('/api/admin/accounts', {
    params: { limit: ACCOUNTS_PAGE_SIZE, offset, status, ...(search ? { search } : {}) },
  });
  return accountsListSchema.parse(data);
};
