/** @fileoverview Matching API calls (Zod-parsed at the boundary) + query-key factory. */
import { apiClient } from '@/shared/api/client';
import { accountMatchesSchema, type AccountMatches } from '../schemas/matching';

export const matchingKeys = {
  all: ['matching'] as const,
  account: () => [...matchingKeys.all, 'account'] as const,
};

export const getAccountMatches = async (): Promise<AccountMatches> => {
  const { data } = await apiClient.get('/api/account/matches');
  return accountMatchesSchema.parse(data);
};
