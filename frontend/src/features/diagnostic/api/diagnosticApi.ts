/** @fileoverview Diagnostic API calls (Zod-parsed at the boundary) + query-key factory. */
import { apiClient } from '@/shared/api/client';
import {
  activeResponseSchema,
  answerResponseSchema,
  reportResponseSchema,
  sessionResponseSchema,
  startResponseSchema,
  verifyResponseSchema,
  type ActiveResponse,
  type AnswerResponse,
  type ReportResponse,
  type SessionResponse,
  type StartResponse,
  type VerifyResponse,
  type WishFormValues,
} from '../schemas/diagnostic';

export const diagnosticKeys = {
  all: ['diagnostic'] as const,
  active: ['diagnostic', 'active'] as const,
  session: (id: string) => [...diagnosticKeys.all, 'session', id] as const,
  report: (id: string) => [...diagnosticKeys.all, 'report', id] as const,
};

export const startDiagnostic = async (turnstileToken: string | null): Promise<StartResponse> => {
  // Identity-first (0.70.0): the route requires a signed-in account. It ALSO verifies an invisible
  // Turnstile token server-side before the interview seeds its first question (0.150.13), so a scripted
  // account never reaches a Claude call. Always pass an awaited `getToken()`, never a synchronous read.
  const { data } = await apiClient.post('/api/diagnostic', { turnstile_token: turnstileToken });
  return startResponseSchema.parse(data);
};

/** Resume resolve (0.136.0): the owner's single non-terminal diagnostic, or { active:false }. No LLM. */
export const getActiveDiagnostic = async (): Promise<ActiveResponse> => {
  const { data } = await apiClient.get('/api/diagnostic/active');
  return activeResponseSchema.parse(data);
};

export const answerDiagnostic = async (id: string, answer: string): Promise<AnswerResponse> => {
  const { data } = await apiClient.post(`/api/diagnostic/${id}/answer`, { answer });
  return answerResponseSchema.parse(data);
};

/** Identity-first (0.70.0): the owner signed in before the interview, so verify is cookie-proven, no code. */
export const verifyDiagnosticSignedIn = async (id: string): Promise<VerifyResponse> => {
  const { data } = await apiClient.post(`/api/diagnostic/${id}/verify`, {});
  return verifyResponseSchema.parse(data);
};

export const submitWish = async (id: string, values: WishFormValues): Promise<void> => {
  await apiClient.post(`/api/diagnostic/${id}/wish`, {
    wish: values.wish?.trim() || undefined,
  });
};

export const getReport = async (id: string): Promise<ReportResponse> => {
  const { data } = await apiClient.get(`/api/diagnostic/${id}/report`);
  return reportResponseSchema.parse(data);
};

export const getSession = async (id: string): Promise<SessionResponse> => {
  const { data } = await apiClient.get(`/api/diagnostic/${id}`);
  return sessionResponseSchema.parse(data);
};

/** The SSE endpoint for report generation progress (consumed via EventSource in the hook). */
export const reportEventsUrl = (id: string): string => {
  const base = import.meta.env.VITE_API_URL ?? '';
  return `${base}/api/diagnostic/${id}/events`;
};
