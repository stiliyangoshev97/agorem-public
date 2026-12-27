/** @fileoverview React Query auth hooks: session query + code-login / logout mutations. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  authKeys,
  deleteAccount,
  getMe,
  requestLoginCode,
  updateProfile,
  verifyLoginCode,
} from '../api/authApi';
import type { ProfileUpdate } from '../schemas/auth';
import { useAuthStore } from '../store/authStore';
import { setToken } from '@/shared/api/token';
import { siteKeys } from '@/features/pages/api/pagesApi';

export const useMe = () =>
  useQuery({
    queryKey: authKeys.me(),
    queryFn: getMe,
    staleTime: 60_000,
    // The session is a bearer token sent from localStorage, so /me is deterministic: it succeeds with a
    // valid token or 401s without one. A 401 is authoritative (not the transient cross-site-cookie race it
    // was under cookies), so do not retry it; the guard redirects to /login at once.
    retry: false,
  });

export const useRequestLoginCode = () =>
  useMutation({
    // The caller maps the error (a disposable-email refusal needs a localized message), so no toast here.
    mutationFn: ({ email, turnstileToken }: { email: string; turnstileToken: string | null }) =>
      requestLoginCode(email, turnstileToken),
  });

export const useVerifyLoginCode = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      email,
      code,
      name,
      termsAccepted,
      marketingOptIn,
    }: {
      email: string;
      code: string;
      name?: string;
      termsAccepted?: boolean;
      marketingOptIn?: boolean;
    }) => verifyLoginCode(email, code, name, termsAccepted, marketingOptIn),
    onSuccess: (res) => {
      // needs_name=true → no user yet (the UI collects a name + consent, then re-verifies). Else logged in:
      // store the bearer token FIRST so the follow-up /me (and every later call) carries it.
      if (res.user && res.token) {
        setToken(res.token);
        useAuthStore.getState().setUser(res.user);
        qc.invalidateQueries({ queryKey: authKeys.me() });
        // Re-read site config so an operator who just signed in is recognised at once (no maintenance modal).
        void qc.invalidateQueries({ queryKey: siteKeys.config() });
      }
    },
  });
};

/** Edit the profile (settings) or complete it (the modal, which also records consent). */
export const useUpdateProfile = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (patch: ProfileUpdate) => updateProfile(patch),
    onSuccess: (me) => {
      useAuthStore.getState().setUser(me.user);
      qc.setQueryData(authKeys.me(), me);
      void qc.invalidateQueries({ queryKey: authKeys.me() });
    },
    onError: (e: Error) => toast.error(e.message),
  });
};

/** Right to erasure: delete the account, then clear all local session + cached state. */
export const useDeleteAccount = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => deleteAccount(),
    onSuccess: () => {
      // Same signed-out reflection as logout: set /me in place (so the header's live observer flips to
      // "Sign in" without a reload), then purge every other cached query.
      useAuthStore.getState().reset();
      qc.setQueryData(authKeys.me(), null);
      qc.removeQueries({ predicate: (query) => query.queryKey[0] !== authKeys.all[0] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
};

export const useLogout = () => {
  const qc = useQueryClient();
  return useMutation({
    // A bearer-token session is discarded client-side; there is no server endpoint to call (stateless JWT).
    mutationFn: async () => {},
    onSuccess: () => {
      useAuthStore.getState().reset(); // clears the stored token + the store's cached user
      // Update /me IN PLACE to the signed-out state. The site header holds a live `useMe` observer, so
      // writing `null` here notifies it and it re-renders to "Sign in" at once, no reload. We must NOT
      // `qc.clear()` the me query: clearing destroys it out from under the observer, which then detaches
      // and never re-renders (the header stayed "Account" until a manual reload — the bug this fixes).
      qc.setQueryData(authKeys.me(), null);
      // Purge every OTHER cached query (wallet, matches, transactions, ...) so no private data lingers for
      // a next user on the same tab; the me query (and its live observer) is left intact.
      qc.removeQueries({ predicate: (query) => query.queryKey[0] !== authKeys.all[0] });
    },
  });
};

