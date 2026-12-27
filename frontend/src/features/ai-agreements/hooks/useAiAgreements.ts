/** @fileoverview React Query hooks for AI Agreements. Scanning spends credits (it cross-invalidates the
 * wallet + the evaluations list and routes a 402 to top-up); signing, sending, and re-display are free. */
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { useTranslation } from 'react-i18next';
import { ApiError } from '@/shared/api/client';
import { PAGE_SIZE } from '@/shared/lib/pagination';
import { creditsKeys } from '@/features/credits/api/creditsApi';
import { useShortfallRoute } from '@/features/credits/hooks/useCredits';
import { productsKeys } from '@/features/products/api/productsApi';
import {
  aiAgreementsKeys,
  getEvaluation,
  listDocuments,
  listEvaluations,
  scanContract,
  sendDocument,
  signContract,
} from '../api/aiAgreementsApi';
import type { SignRequestPayload } from '../schemas/aiAgreements';

type Translate = (key: string) => string;

/** The server's stable upload-rejection codes, each mapped to its own calm, localized i18n message so the
 * owner learns WHY a file was refused (too big, scanned with no text, encrypted, ...), not a generic one. */
const UPLOAD_ERROR_KEYS: Record<string, string> = {
  file_too_large: 'aiagreements.upload.errors.file_too_large',
  too_many_pages: 'aiagreements.upload.errors.too_many_pages',
  encrypted_pdf: 'aiagreements.upload.errors.encrypted_pdf',
  no_text_layer: 'aiagreements.upload.errors.no_text_layer',
  corrupt_pdf: 'aiagreements.upload.errors.corrupt_pdf',
  not_a_pdf: 'aiagreements.upload.errors.not_a_pdf',
  empty_file: 'aiagreements.upload.errors.empty_file',
  empty_pdf: 'aiagreements.upload.errors.empty_pdf',
  upload_timeout: 'aiagreements.upload.errors.upload_timeout',
  upload_cap: 'aiagreements.upload.errors.upload_cap',
  source_too_long: 'aiagreements.upload.errors.source_too_long',
};

const scanErrorMessage = (e: unknown, t: Translate): string => {
  const key = e instanceof ApiError && e.code ? UPLOAD_ERROR_KEYS[e.code] : undefined;
  return key ? t(key) : t('aiagreements.upload.error');
};

/** The send endpoint's stable error codes (a one-time send, capped at ten recipients). */
const SEND_ERROR_KEYS: Record<string, string> = {
  already_sent: 'aiagreements.done.alreadySent',
  too_many_recipients: 'aiagreements.done.tooMany',
  recipient_required: 'aiagreements.done.recipientError',
};

const sendErrorMessage = (e: unknown, t: Translate): string => {
  const key = e instanceof ApiError && e.code ? SEND_ERROR_KEYS[e.code] : undefined;
  return key ? t(key) : t('aiagreements.done.sendError');
};

export const useScan = () => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const routeShortfall = useShortfallRoute();
  return useMutation({
    mutationFn: ({ file, turnstileToken }: { file: File; turnstileToken: string | null }) =>
      scanContract(file, turnstileToken),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: creditsKeys.wallet() });
      void qc.invalidateQueries({ queryKey: creditsKeys.all });
      void qc.invalidateQueries({ queryKey: aiAgreementsKeys.evaluations() });
      void qc.invalidateQueries({ queryKey: productsKeys.used() });
    },
    onError: (e: Error) => {
      if (e instanceof ApiError && e.status === 402) {
        toast.error(t('aiagreements.scan.insufficient'));
        routeShortfall();
        return;
      }
      if (e instanceof ApiError && e.status === 409 && e.code === 'product_maintenance') {
        toast(t('aiagreements.scan.maintenance')); // paused for maintenance; no charge
        return;
      }
      if (e instanceof ApiError && e.status === 409 && e.code === 'product_not_live') {
        toast(t('aiagreements.scan.comingSoon')); // not runnable for this caller yet; no charge
        return;
      }
      toast.error(scanErrorMessage(e, t));
    },
  });
};

export const useEvaluations = (enabled = true) =>
  useInfiniteQuery({
    queryKey: aiAgreementsKeys.evaluations(),
    queryFn: ({ pageParam }) => listEvaluations(PAGE_SIZE, pageParam),
    initialPageParam: 0,
    getNextPageParam: (lastPage, allPages) =>
      lastPage.has_more ? allPages.reduce((n, p) => n + p.evaluations.length, 0) : undefined,
    enabled,
  });

export const useEvaluation = (id: string | null) =>
  useQuery({
    queryKey: aiAgreementsKeys.evaluation(id ?? ''),
    queryFn: () => getEvaluation(id as string),
    enabled: Boolean(id),
  });

export const useSign = (evaluationId: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: SignRequestPayload) => signContract(evaluationId, payload),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: aiAgreementsKeys.evaluations() });
      void qc.invalidateQueries({ queryKey: aiAgreementsKeys.documents() });
    },
    onError: (e: Error) => toast.error(e.message || t('aiagreements.sign.error')),
  });
};

export const useSend = (agreementId: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (recipientEmails: string[]) => sendDocument(agreementId, recipientEmails),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: aiAgreementsKeys.documents() }); // refresh the `sent` flag
      toast.success(t('aiagreements.done.sent'));
    },
    onError: (e: Error) => toast.error(sendErrorMessage(e, t)),
  });
};

export const useDocuments = (enabled = true) =>
  useInfiniteQuery({
    queryKey: aiAgreementsKeys.documents(),
    queryFn: ({ pageParam }) => listDocuments(PAGE_SIZE, pageParam),
    initialPageParam: 0,
    getNextPageParam: (lastPage, allPages) =>
      lastPage.has_more ? allPages.reduce((n, p) => n + p.documents.length, 0) : undefined,
    enabled,
  });
