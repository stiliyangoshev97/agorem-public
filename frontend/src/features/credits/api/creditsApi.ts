/** @fileoverview Credits API calls (Zod-parsed at the boundary) + query-key factory. */
import { apiClient } from '@/shared/api/client';
import {
  packsResponseSchema,
  portalResponseSchema,
  subscribeResponseSchema,
  topupResponseSchema,
  transactionsResponseSchema,
  walletSchema,
  type PacksResponse,
  type PortalResponse,
  type SubscribeResponse,
  type TopupInput,
  type TopupResponse,
  type TransactionsResponse,
  type Wallet,
} from '../schemas/credits';

export const creditsKeys = {
  all: ['credits'] as const,
  wallet: () => [...creditsKeys.all, 'wallet'] as const,
  packs: () => [...creditsKeys.all, 'packs'] as const,
  transactions: () => [...creditsKeys.all, 'transactions'] as const,
};

export const getWallet = async (): Promise<Wallet> => {
  const { data } = await apiClient.get('/api/credits/wallet');
  return walletSchema.parse(data);
};

export const getPacks = async (): Promise<PacksResponse> => {
  const { data } = await apiClient.get('/api/credits/packs');
  return packsResponseSchema.parse(data);
};

export const createTopup = async (input: TopupInput): Promise<TopupResponse> => {
  const { data } = await apiClient.post('/api/credits/topup', input);
  return topupResponseSchema.parse(data);
};

export const createSubscribe = async (
  interval: 'monthly' | 'annual' = 'monthly',
): Promise<SubscribeResponse> => {
  const { data } = await apiClient.post('/api/credits/subscribe', { interval });
  return subscribeResponseSchema.parse(data);
};

export const createPortal = async (): Promise<PortalResponse> => {
  const { data } = await apiClient.post('/api/credits/portal');
  return portalResponseSchema.parse(data);
};

export const getTransactions = async (
  limit: number,
  offset: number,
): Promise<TransactionsResponse> => {
  const { data } = await apiClient.get('/api/credits/transactions', {
    params: { limit, offset },
  });
  return transactionsResponseSchema.parse(data);
};
