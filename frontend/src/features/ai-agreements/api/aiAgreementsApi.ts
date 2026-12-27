/** @fileoverview AI Agreements API calls (Zod-parsed at the boundary) + query-key factory.
 *
 * Scan is the one multipart request: the file rides in FormData and Content-Type is left to the browser
 * so the multipart boundary is set; the server charges and reads it. The source PDF is fetched as a
 * credentialed blob (so react-pdf renders bytes we hand it, never doing its own uncredentialed fetch).
 * Signing and sending are free; the browser sends only the signer name, a signature PNG, and placements.
 */
import { apiClient } from '@/shared/api/client';
import {
  documentsListSchema,
  evaluationDetailSchema,
  evaluationsListSchema,
  scanResponseSchema,
  sendResponseSchema,
  signResponseSchema,
  type DocumentsList,
  type EvaluationDetail,
  type EvaluationsList,
  type ScanResponse,
  type SendResponse,
  type SignRequestPayload,
  type SignResponse,
} from '../schemas/aiAgreements';

export const aiAgreementsKeys = {
  all: ['ai-agreements'] as const,
  evaluations: () => [...aiAgreementsKeys.all, 'evaluations'] as const,
  evaluation: (id: string) => [...aiAgreementsKeys.all, 'evaluation', id] as const,
  documents: () => [...aiAgreementsKeys.all, 'documents'] as const,
};

export const scanContract = async (
  file: File,
  turnstileToken: string | null,
): Promise<ScanResponse> => {
  const form = new FormData();
  form.append('file', file);
  if (turnstileToken) form.append('turnstile_token', turnstileToken);
  // postForm sets multipart/form-data + the boundary (overriding the instance JSON default).
  const { data } = await apiClient.postForm('/api/understand-and-sign/scan', form);
  return scanResponseSchema.parse(data);
};

export const listEvaluations = async (
  limit: number,
  offset: number,
): Promise<EvaluationsList> => {
  const { data } = await apiClient.get('/api/understand-and-sign/evaluations', { params: { limit, offset } });
  return evaluationsListSchema.parse(data);
};

export const getEvaluation = async (id: string): Promise<EvaluationDetail> => {
  const { data } = await apiClient.get(`/api/understand-and-sign/evaluations/${id}`);
  return evaluationDetailSchema.parse(data);
};

/** The owner's source PDF bytes, fetched WITH credentials, for react-pdf to render (never via the CDN). */
export const fetchSourcePdf = async (id: string): Promise<Uint8Array> => {
  const { data } = await apiClient.get(`/api/understand-and-sign/evaluations/${id}/pdf`, {
    responseType: 'arraybuffer',
  });
  return new Uint8Array(data as ArrayBuffer);
};

export const signContract = async (
  evaluationId: string,
  payload: SignRequestPayload,
): Promise<SignResponse> => {
  const { data } = await apiClient.post(`/api/understand-and-sign/evaluations/${evaluationId}/sign`, payload);
  return signResponseSchema.parse(data);
};

export const sendDocument = async (agreementId: string, recipientEmails: string[]): Promise<SendResponse> => {
  const { data } = await apiClient.post(`/api/understand-and-sign/agreements/${agreementId}/send`, {
    recipient_emails: recipientEmails,
  });
  return sendResponseSchema.parse(data);
};

export const listDocuments = async (limit: number, offset: number): Promise<DocumentsList> => {
  const { data } = await apiClient.get('/api/understand-and-sign/documents', { params: { limit, offset } });
  return documentsListSchema.parse(data);
};
