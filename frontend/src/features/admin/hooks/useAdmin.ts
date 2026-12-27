/** @fileoverview React Query hooks for the Operator Dashboard. Mutations invalidate + toast. */
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  ACCOUNTS_PAGE_SIZE,
  FEEDBACK_PAGE_SIZE,
  LEADS_PAGE_SIZE,
  adminKeys,
  deactivateUser,
  reactivateUser,
  deleteLead,
  getAccountMetrics,
  getAdminProduct,
  getAdminProducts,
  getAnalytics,
  getFeedback,
  getLead,
  getLeads,
  listAccounts,
  getSiteSettings,
  getWhoami,
  grantCredits,
  markFeedbackViewed,
  patchLead,
  recomputeMatches,
  updateAdminProduct,
  updateSiteSettings,
  type FeedbackFilter,
  type ProductUpdateBody,
  type SiteSettingsUpdateBody,
} from '../api/adminApi';
import { siteKeys } from '@/features/pages/api/pagesApi';

export const useWhoami = () =>
  useQuery({ queryKey: adminKeys.whoami(), queryFn: getWhoami, retry: false, staleTime: 60_000 });

export const useLeads = (flaggedOnly = false) =>
  useInfiniteQuery({
    queryKey: adminKeys.leads(flaggedOnly),
    queryFn: ({ pageParam }) => getLeads(pageParam, flaggedOnly),
    initialPageParam: 0,
    getNextPageParam: (last, _all, lastOffset) =>
      last.has_more ? lastOffset + LEADS_PAGE_SIZE : undefined,
  });

export const useLead = (sessionId: string | null) =>
  useQuery({
    queryKey: adminKeys.lead(sessionId ?? ''),
    queryFn: () => getLead(sessionId as string),
    enabled: Boolean(sessionId),
  });

export const useUpdateLead = (sessionId: string) => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { contacted?: boolean; notes?: string }) => patchLead(sessionId, body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: adminKeys.lead(sessionId) });
      void qc.invalidateQueries({ queryKey: adminKeys.leads() });
      toast.success('Saved');
    },
    onError: (e: Error) => toast.error(e.message),
  });
};

export const useDeleteLead = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (sessionId: string) => deleteLead(sessionId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: adminKeys.all });
      toast.success('Lead deleted');
    },
    onError: (e: Error) => toast.error(e.message),
  });
};

export const useAnalytics = (from: string, to: string) =>
  useQuery({ queryKey: adminKeys.analytics(from, to), queryFn: () => getAnalytics(from, to) });

// ── accounts view (point-in-time metrics + a searchable, moderatable list) ──
export const useAccountMetrics = () =>
  useQuery({ queryKey: adminKeys.accountMetrics(), queryFn: getAccountMetrics });

export const useAccounts = (search = '', status = 'all') =>
  useInfiniteQuery({
    queryKey: adminKeys.accounts(search, status),
    queryFn: ({ pageParam }) => listAccounts(pageParam, search, status),
    initialPageParam: 0,
    getNextPageParam: (last, _all, lastOffset) =>
      last.has_more ? lastOffset + ACCOUNTS_PAGE_SIZE : undefined,
  });

export const useGrantCredits = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: grantCredits,
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: adminKeys.all });
      toast.success(`Granted ${r.credits_granted} credits. New balance ${r.balance}.`);
    },
    onError: (e: Error) => toast.error(e.message),
  });
};

export const useRecomputeMatches = () =>
  useMutation({
    mutationFn: recomputeMatches,
    onSuccess: () => toast.success('Matches recomputed.'),
    onError: (e: Error) => toast.error(e.message),
  });

export const useDeactivateUser = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: deactivateUser,
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: adminKeys.all });
      toast.success(
        r.subscription_cancelled
          ? `Account deactivated and subscription cancelled (${r.email}).`
          : `Account deactivated (${r.email}).`,
      );
    },
    onError: (e: Error) => toast.error(e.message),
  });
};

export const useReactivateUser = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: reactivateUser,
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: adminKeys.all });
      toast.success(`Account reactivated (${r.email}).`);
    },
    onError: (e: Error) => toast.error(e.message),
  });
};

// ── products (operator-managed lifecycle) ──
export const useAdminProducts = () =>
  useQuery({ queryKey: adminKeys.products(), queryFn: getAdminProducts });

export const useAdminProduct = (slug: string | null) =>
  useQuery({
    queryKey: adminKeys.product(slug ?? ''),
    queryFn: () => getAdminProduct(slug as string),
    enabled: Boolean(slug),
  });

export const useUpdateAdminProduct = (slug: string) => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ProductUpdateBody) => updateAdminProduct(slug, body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: adminKeys.product(slug) });
      void qc.invalidateQueries({ queryKey: adminKeys.products() });
      toast.success('Product saved');
    },
    onError: (e: Error) => toast.error(e.message),
  });
};

// ── feedback inbox (client feedback + problem reports) ──
export const useFeedbackInbox = (filter: FeedbackFilter = {}) =>
  useInfiniteQuery({
    queryKey: adminKeys.feedback(filter),
    queryFn: ({ pageParam }) => getFeedback(pageParam, filter),
    initialPageParam: 0,
    getNextPageParam: (last, _all, lastOffset) =>
      last.has_more ? lastOffset + FEEDBACK_PAGE_SIZE : undefined,
  });

export const useMarkFeedbackViewed = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, viewed }: { id: string; viewed: boolean }) => markFeedbackViewed(id, viewed),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [...adminKeys.all, 'feedback'] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
};

// ── site settings (announcement + maintenance) ──
export const useSiteSettings = () =>
  useQuery({ queryKey: adminKeys.site(), queryFn: getSiteSettings });

export const useUpdateSiteSettings = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: SiteSettingsUpdateBody) => updateSiteSettings(body),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: adminKeys.site() });
      void qc.invalidateQueries({ queryKey: siteKeys.config() }); // the live banner/modal reflect it at once
      toast.success('Site settings saved');
    },
    onError: (e: Error) => toast.error(e.message),
  });
};
