/** @fileoverview Site config API: query-key factory + fetch (Zod-parsed at the boundary). */
import { apiClient } from '@/shared/api/client';
import { siteConfigSchema, type SiteConfig } from '../schemas/pages';

export const siteKeys = {
  all: ['site'] as const,
  config: () => [...siteKeys.all, 'config'] as const,
};

export const getSiteConfig = async (): Promise<SiteConfig> => {
  const { data } = await apiClient.get('/api/site/config');
  return siteConfigSchema.parse(data);
};
