/** @fileoverview Auth + account API calls (Zod-parsed at the boundary) + query-key factory. */
import { apiClient } from '@/shared/api/client';
import {
  loginVerifyResponseSchema,
  meResponseSchema,
  type LoginVerifyResult,
  type Me,
  type ProfileUpdate,
} from '../schemas/auth';

export const authKeys = {
  all: ['auth'] as const,
  me: () => [...authKeys.all, 'me'] as const,
};

export const requestLoginCode = async (email: string, turnstileToken: string | null): Promise<void> => {
  await apiClient.post('/api/auth/login/request', { email, turnstile_token: turnstileToken });
};

export const verifyLoginCode = async (
  email: string,
  code: string,
  name?: string,
  termsAccepted?: boolean,
  marketingOptIn?: boolean,
): Promise<LoginVerifyResult> => {
  const { data } = await apiClient.post('/api/auth/login/verify', {
    email,
    code,
    name: name || undefined,
    terms_accepted: termsAccepted ?? false,
    marketing_opt_in: marketingOptIn ?? false,
  });
  return loginVerifyResponseSchema.parse(data);
};

export const getMe = async (): Promise<Me> => {
  const { data } = await apiClient.get('/api/account/me');
  return meResponseSchema.parse(data);
};

export const updateProfile = async (patch: ProfileUpdate): Promise<Me> => {
  const { data } = await apiClient.patch('/api/account/me', patch);
  return meResponseSchema.parse(data);
};

export const deleteAccount = async (): Promise<void> => {
  await apiClient.delete('/api/account/me');
};
