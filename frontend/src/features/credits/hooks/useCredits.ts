/** @fileoverview React Query hooks for Credits, Wallet & the subscription plan. */
import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query';
import { toast } from 'sonner';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '@/shared/api/client';
import { PAGE_SIZE } from '@/shared/lib/pagination';
import { authKeys } from '@/features/auth/api/authApi';
import {
  createPortal,
  createSubscribe,
  createTopup,
  creditsKeys,
  getPacks,
  getTransactions,
  getWallet,
} from '../api/creditsApi';
import type { TopupInput, Wallet } from '../schemas/credits';

/** What an unaffordable run needs next: subscribe first (no active plan) or top up (plan but short). */
export type RunGate = { canRun: boolean; needs: 'subscribe' | 'topup' | 'resubscribe' | 'updateCard' | null; spendable: number };

const isActive = (wallet?: Wallet) => wallet?.subscription?.status === 'active';

/**
 * Model C: spending any credit needs the subscription to grant access. A user with NO subscription has
 * never subscribed, so their balance is the one-time free taste, which is usable (the pre-subscription
 * trial); an `active` or `past_due` (dunning, not cut off) plan also grants spend. A `canceled` plan
 * freezes the held credits (preserved, not destroyed) until the owner resubscribes.
 */
const grantsAccess = (wallet?: Wallet) => {
  const status = wallet?.subscription?.status;
  return wallet?.subscription == null || status === 'active' || status === 'past_due';
};

/** Decide the gate from a wallet + a cost. A run needs an access-granting subscription AND enough credits.
 * The unaffordable case picks one of four doors: `topup` (active plan, short), `updateCard` (a past_due
 * plan whose payment failed: already subscribed, so fix the card, never subscribe again), `resubscribe` (a
 * frozen wallet: subscribed once, now canceled), or `subscribe` (never subscribed: the free taste). */
export const gateFor = (wallet: Wallet | undefined, cost: number): RunGate => {
  const spendable = wallet?.spendable_credits ?? 0;
  const canRun = grantsAccess(wallet) && spendable >= cost;
  const status = wallet?.subscription?.status;
  const needs: RunGate['needs'] = canRun
    ? null
    : isActive(wallet)
      ? 'topup'
      : status === 'past_due'
        ? 'updateCard'
        : grantsAccess(wallet)
          ? 'subscribe'
          : 'resubscribe';
  return { canRun, spendable, needs };
};

/** The 402 backstop route, read from the cached wallet (the client gate prevents most 402s). */
const routeForShortfall = (qc: QueryClient, navigate: (to: string) => void) => {
  const wallet = qc.getQueryData<Wallet>(creditsKeys.wallet());
  const status = wallet?.subscription?.status;
  navigate(
    isActive(wallet)
      ? '/account?topup=needed'
      : status === 'past_due'
        ? '/account'
        : '/account?subscribe=needed',
  );
};

/** The user's wallet (own wallet only; server derives it from the session). Disabled when signed out. */
export const useWallet = (enabled = true) =>
  useQuery({
    queryKey: creditsKeys.wallet(),
    queryFn: getWallet,
    enabled,
  });

/** Per-product affordability against the spendable balance (allowance + purchased). */
export const useRunGate = (cost: number, enabled = true): RunGate => {
  const wallet = useWallet(enabled);
  return gateFor(wallet.data, cost);
};

/** The configurable credit packs + plan price/allowance. Fetched lazily (only when needed). */
export const usePacks = (enabled: boolean) =>
  useQuery({
    queryKey: creditsKeys.packs(),
    queryFn: getPacks,
    enabled,
    staleTime: 10 * 60_000, // packs change rarely
  });

/** The append-only ledger, newest first (own ledger only), paged with a "Load more" control. */
export const useTransactions = () =>
  useInfiniteQuery({
    queryKey: creditsKeys.transactions(),
    queryFn: ({ pageParam }) => getTransactions(PAGE_SIZE, pageParam),
    initialPageParam: 0,
    getNextPageParam: (lastPage, allPages) =>
      lastPage.has_more ? allPages.reduce((n, p) => n + p.transactions.length, 0) : undefined,
  });

/**
 * Start a top-up (overage credits; only for active subscribers). Resolve the pack server-side, then hand
 * off to Stripe's hosted Checkout. Crediting is webhook-only, so we never optimistically change the balance.
 * A subscribe-first refusal (409) routes to the plan instead of a dead-end toast.
 */
export const useTopup = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  return useMutation({
    mutationFn: (input: TopupInput) => createTopup(input),
    onSuccess: ({ checkout_url }) => {
      window.location.href = checkout_url; // leave the SPA for the hosted payment page
    },
    onError: (e: Error) => {
      if (e instanceof ApiError && e.code === 'subscription_required') {
        toast.error(t('plan.topup.needsPlan'));
        navigate('/account?subscribe=needed');
        return;
      }
      toast.error(e.message || t('credits.topup.error'));
    },
  });
};

/**
 * Start the recurring subscription. Hands off to Stripe's hosted Checkout; the allowance is granted by the
 * webhook, never optimistically. An already-subscribed refusal (409) is a no-op toast.
 */
export const useSubscribe = () => {
  const { t } = useTranslation();
  return useMutation({
    mutationFn: (interval: 'monthly' | 'annual' = 'monthly') => createSubscribe(interval),
    onSuccess: ({ checkout_url }) => {
      window.location.href = checkout_url;
    },
    onError: (e: Error) => {
      if (e instanceof ApiError && e.code === 'already_subscribed') {
        toast(t('plan.alreadySubscribed'));
        return;
      }
      toast.error(e.message || t('plan.subscribe.error'));
    },
  });
};

/** Open the Stripe Billing Portal to update the card, see invoices, or cancel. */
export const usePortal = () => {
  const { t } = useTranslation();
  return useMutation({
    mutationFn: () => createPortal(),
    onSuccess: ({ portal_url }) => {
      window.location.href = portal_url;
    },
    onError: (e: Error) => toast.error(e.message || t('plan.portal.error')),
  });
};

/** Invalidate wallet + ledger + account summary after returning from a settled payment. */
export const useRefreshCredits = () => {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: creditsKeys.wallet() });
    void qc.invalidateQueries({ queryKey: creditsKeys.all });
    void qc.invalidateQueries({ queryKey: authKeys.me() });
  };
};

/** Route a run's 402 (insufficient credits) to the right next step, read from the cached wallet. */
export const useShortfallRoute = () => {
  const qc = useQueryClient();
  const navigate = useNavigate();
  return () => routeForShortfall(qc, navigate);
};
