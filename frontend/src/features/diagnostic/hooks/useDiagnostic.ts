/** @fileoverview React Query hooks for the diagnostic + an SSE hook for live report progress. */
import { useEffect, useRef } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  answerDiagnostic,
  diagnosticKeys,
  getActiveDiagnostic,
  getReport,
  getSession,
  reportEventsUrl,
  startDiagnostic,
  submitWish,
  verifyDiagnosticSignedIn,
} from '../api/diagnosticApi';
import { matchingKeys } from '@/features/matching/api/matchingApi';
import type { WishFormValues } from '../schemas/diagnostic';

export const useStartDiagnostic = () =>
  useMutation({
    mutationFn: (turnstileToken: string | null) => startDiagnostic(turnstileToken),
    onError: (e: Error) => toast.error(e.message),
  });

/** Resume resolve (0.136.0): on entry, does the signed-in owner have an unfinished diagnostic to pick up?
 *  A cheap read (no LLM); the page routes by the returned status. */
export const useActiveDiagnostic = (enabled: boolean) =>
  useQuery({
    queryKey: diagnosticKeys.active,
    queryFn: getActiveDiagnostic,
    enabled,
    staleTime: 0,
    refetchOnWindowFocus: false,
  });

export const useAnswerDiagnostic = (id: string) =>
  useMutation({
    mutationFn: (answer: string) => answerDiagnostic(id, answer),
    onError: (e: Error) => toast.error(e.message),
  });

/** Identity-first: finalize the diagnostic with no code (the owner signed in before the interview). */
export const useVerifyDiagnosticSignedIn = (id: string) =>
  useMutation({
    mutationFn: () => verifyDiagnosticSignedIn(id),
    onError: (e: Error) => toast.error(e.message),
  });

// Errors are handled at the call site (ReportView) so a 409 "already submitted" can be treated as done
// rather than toasted; a shared onError here would double-fire alongside the call-site handler.
export const useSubmitWish = (id: string) =>
  useMutation({
    mutationFn: (values: WishFormValues) => submitWish(id, values),
  });

/** Polls the report (the authoritative content) until it is completed; the SSE hook speeds the reveal. */
export const useReport = (id: string, enabled: boolean) =>
  useQuery({
    queryKey: diagnosticKeys.report(id),
    queryFn: () => getReport(id),
    enabled: enabled && Boolean(id),
    refetchInterval: (query) => (query.state.data?.status === 'completed' ? false : 1500),
  });

export const useSession = (id: string, enabled = true) =>
  useQuery({
    queryKey: diagnosticKeys.session(id),
    queryFn: () => getSession(id),
    enabled: enabled && Boolean(id),
  });

/** Live report progress over SSE. Updates the status phase; a terminal event triggers an instant
 *  report refetch. If the stream drops, the polling `useReport` query still resolves the report. */
export const useReportStream = (
  id: string,
  { enabled, onProgress }: { enabled: boolean; onProgress?: (phase: string) => void },
) => {
  const qc = useQueryClient();
  const onProgressRef = useRef(onProgress);
  onProgressRef.current = onProgress;

  useEffect(() => {
    if (!enabled || !id) return;
    const source = new EventSource(reportEventsUrl(id));

    source.addEventListener('progress', (event) => {
      try {
        const data = JSON.parse((event as MessageEvent).data);
        if (data?.phase) onProgressRef.current?.(data.phase);
      } catch {
        /* ignore malformed frames */
      }
    });
    const terminal = () => {
      qc.invalidateQueries({ queryKey: diagnosticKeys.report(id) });
      // Matches were recomputed server-side before this event; refetch them for the report + account.
      qc.invalidateQueries({ queryKey: matchingKeys.all });
      source.close();
    };
    source.addEventListener('report_ready', terminal);
    source.addEventListener('report_error', terminal);

    return () => source.close();
  }, [id, enabled, qc]);
};
