/** @fileoverview Products API calls (Zod-parsed at the boundary) + query-key factory. */
import { apiClient } from '@/shared/api/client';
import {
  productDetailSchema,
  productsResponseSchema,
  runResponseSchema,
  runsResponseSchema,
  usedProductsResponseSchema,
  type ProductDetail,
  type ProductsResponse,
  type RunResponse,
  type RunsResponse,
  type UsedProductsResponse,
} from '../schemas/products';

export const productsKeys = {
  all: ['products'] as const,
  catalog: () => [...productsKeys.all, 'catalog'] as const,
  detail: (slug: string) => [...productsKeys.all, 'detail', slug] as const,
  runs: () => [...productsKeys.all, 'runs'] as const,
  used: () => [...productsKeys.all, 'used'] as const,
};

export const getProducts = async (limit: number, offset: number): Promise<ProductsResponse> => {
  const { data } = await apiClient.get('/api/products', { params: { limit, offset } });
  return productsResponseSchema.parse(data);
};

export const getProduct = async (slug: string): Promise<ProductDetail> => {
  const { data } = await apiClient.get(`/api/products/${slug}`);
  return productDetailSchema.parse(data);
};

export const runProduct = async (
  slug: string,
  input: Record<string, unknown>,
): Promise<RunResponse> => {
  const { data } = await apiClient.post(`/api/products/${slug}/run`, { input });
  return runResponseSchema.parse(data);
};

export const getRuns = async (limit = 50): Promise<RunsResponse> => {
  const { data } = await apiClient.get('/api/products/runs', { params: { limit } });
  return runsResponseSchema.parse(data);
};

/** The products the signed-in owner has used at least once (My Products), newest used first. */
export const getUsedProducts = async (
  limit: number,
  offset: number,
): Promise<UsedProductsResponse> => {
  const { data } = await apiClient.get('/api/account/products', {
    params: { limit, offset },
  });
  return usedProductsResponseSchema.parse(data);
};
