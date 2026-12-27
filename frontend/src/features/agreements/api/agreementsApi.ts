/** @fileoverview Agreements API calls (Zod-parsed at the boundary) + query-key factory.
 *
 * The token is `<agreement_id>.<secret>` (url-safe; `.`/`-`/`_` are unreserved), placed in the path.
 * The PDF download is a plain authenticated GET the browser follows (an <a href>), not an API call here.
 */
import { apiClient } from '@/shared/api/client';
import {
  agreementViewSchema,
  agreementsListResponseSchema,
  signResponseSchema,
  type AgreementView,
  type AgreementsListResponse,
  type SignResponse,
} from '../schemas/agreements';

export const agreementsKeys = {
  all: ['agreements'] as const,
  view: (token: string) => [...agreementsKeys.all, 'view', token] as const,
  account: () => [...agreementsKeys.all, 'account'] as const,
};

export const getAgreementByToken = async (token: string): Promise<AgreementView> => {
  const { data } = await apiClient.get(`/api/agreements/sign/${token}`);
  return agreementViewSchema.parse(data);
};

export const signAgreement = async (token: string, signerName: string): Promise<SignResponse> => {
  const { data } = await apiClient.post(`/api/agreements/sign/${token}`, { signer_name: signerName });
  return signResponseSchema.parse(data);
};

export const listAccountAgreements = async (): Promise<AgreementsListResponse> => {
  const { data } = await apiClient.get('/api/account/agreements');
  return agreementsListResponseSchema.parse(data);
};
