/** @fileoverview React Query hooks for the Knowledge Assistant (owner config + the public ask surface). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { ApiError } from '@/shared/api/client';
import { creditsKeys } from '@/features/credits/api/creditsApi';
import { useShortfallRoute } from '@/features/credits/hooks/useCredits';
import {
  addSource,
  getAssistant,
  getRoomMeta,
  knowledgeKeys,
  listSources,
  regenerateLink,
  removeSource,
  setPassword,
  unlockRoom,
  updateSuggestedQuestions,
} from '../api/knowledgeAssistantApi';
import type { SuggestedQuestion } from '../schemas/knowledgeAssistant';

const ADD_ERROR_KEYS: Record<string, string> = {
  embed_failed: 'ka.errors.embed_failed',
  source_refused: 'ka.errors.source_refused',
  source_cap: 'ka.errors.source_cap',
  total_chars_cap: 'ka.errors.total_chars_cap',
  unsupported_type: 'ka.errors.unsupported_type',
  no_text_layer: 'ka.errors.no_text_layer',
  corrupt_docx: 'ka.errors.unsupported_type',
  corrupt_pdf: 'ka.errors.unsupported_type',
  file_too_large: 'ka.errors.file_too_large',
  source_too_long: 'ka.errors.source_too_long',
  empty_file: 'ka.errors.empty_source',
  empty_source: 'ka.errors.empty_source',
  text_too_long: 'ka.errors.text_too_long',
  upload_timeout: 'ka.errors.generic',
};

// ── owner ──
export const useAssistant = () =>
  useQuery({ queryKey: knowledgeKeys.assistant(), queryFn: getAssistant, retry: false });

export const useSources = (enabled = true) =>
  useQuery({ queryKey: knowledgeKeys.sources(), queryFn: listSources, enabled });

export const useAddSource = () => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const routeShortfall = useShortfallRoute();
  return useMutation({
    mutationFn: (args: { file?: File | null; text?: string | null; turnstileToken: string | null }) =>
      addSource(args),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: knowledgeKeys.assistant() });
      void qc.invalidateQueries({ queryKey: knowledgeKeys.sources() });
      void qc.invalidateQueries({ queryKey: creditsKeys.all });
    },
    onError: (e: Error) => {
      if (e instanceof ApiError && e.status === 402) {
        toast.error(t('ka.errors.insufficient'));
        routeShortfall();
        return;
      }
      const key = e instanceof ApiError && e.code ? ADD_ERROR_KEYS[e.code] : undefined;
      toast.error(key ? t(key) : e.message || t('ka.errors.generic'));
    },
  });
};

export const useRemoveSource = () => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => removeSource(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: knowledgeKeys.assistant() });
      void qc.invalidateQueries({ queryKey: knowledgeKeys.sources() });
      toast.success(t('ka.sources.removed'));
    },
    onError: (e: Error) => toast.error(e.message || t('ka.errors.generic')),
  });
};

export const useUpdateSuggestedQuestions = () => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (questions: SuggestedQuestion[]) => updateSuggestedQuestions(questions),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: knowledgeKeys.assistant() });
      toast.success(t('ka.suggested.saved'));
    },
    onError: (e: Error) => toast.error(e.message || t('ka.errors.generic')),
  });
};

export const useSetPassword = () => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (password: string | null) => setPassword(password),
    onSuccess: (res) => {
      void qc.invalidateQueries({ queryKey: knowledgeKeys.assistant() });
      toast.success(res.password_set ? t('ka.password.saved') : t('ka.password.cleared'));
    },
    onError: (e: Error) => {
      const key = e instanceof ApiError && e.code === 'bad_password' ? 'ka.errors.bad_password' : undefined;
      toast.error(key ? t(key) : e.message || t('ka.errors.generic'));
    },
  });
};

export const useRegenerateLink = () => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => regenerateLink(),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: knowledgeKeys.assistant() });
      toast.success(t('ka.share.regenerated'));
    },
    onError: (e: Error) => toast.error(e.message || t('ka.errors.generic')),
  });
};

// ── public ask surface ──
// The room's `available` flag + suggested questions live here. Override the calm global query
// defaults (staleTime 30s, no focus refetch) so a source the owner just added lights up an
// already-open room without a manual refresh: always refetch on mount/focus, and poll only while
// the room is not yet serviceable (stop once it is). The backend embeds synchronously, so a
// refetch always reflects the new source.
export const useRoomMeta = (token: string) =>
  useQuery({
    queryKey: knowledgeKeys.room(token),
    queryFn: () => getRoomMeta(token),
    enabled: !!token,
    retry: false,
    staleTime: 0,
    refetchOnMount: 'always',
    refetchOnWindowFocus: true,
    refetchInterval: (query) => (query.state.data && !query.state.data.available ? 10_000 : false),
  });

export const useUnlock = (token: string) =>
  useMutation({
    mutationFn: (args: { password: string; turnstileToken: string | null }) =>
      unlockRoom({ token, password: args.password, turnstileToken: args.turnstileToken }),
  });
