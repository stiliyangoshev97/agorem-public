/** @fileoverview React Query hooks for Products. A run spends credits, so it cross-invalidates the wallet. */
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { useTranslation } from 'react-i18next';
import { ApiError } from '@/shared/api/client';
import { ACCOUNT_GRID_PAGE_SIZE, GRID_PAGE_SIZE } from '@/shared/lib/pagination';
import { creditsKeys } from '@/features/credits/api/creditsApi';
import { useShortfallRoute } from '@/features/credits/hooks/useCredits';
import { getProduct, getProducts, getRuns, getUsedProducts, productsKeys, runProduct } from '../api/productsApi';

/** The catalogue grid, paged with "Load more" (a grid-sized batch). The registry changes rarely. */
export const useProducts = () =>
  useInfiniteQuery({
    queryKey: productsKeys.catalog(),
    queryFn: ({ pageParam }) => getProducts(GRID_PAGE_SIZE, pageParam),
    initialPageParam: 0,
    getNextPageParam: (lastPage, allPages) =>
      lastPage.has_more ? allPages.reduce((n, p) => n + p.products.length, 0) : undefined,
    staleTime: 10 * 60_000,
  });

export const useProduct = (slug: string) =>
  useQuery({
    queryKey: productsKeys.detail(slug),
    queryFn: () => getProduct(slug),
    enabled: Boolean(slug),
  });

export const useRuns = (enabled = true) =>
  useQuery({ queryKey: productsKeys.runs(), queryFn: () => getRuns(), enabled });

/** The products this owner has used at least once (My Products), paged with "Load more". Enabled on the
 * signed-in account page. */
export const useUsedProducts = (enabled = true) =>
  useInfiniteQuery({
    queryKey: productsKeys.used(),
    queryFn: ({ pageParam }) => getUsedProducts(ACCOUNT_GRID_PAGE_SIZE, pageParam),
    initialPageParam: 0,
    getNextPageParam: (lastPage, allPages) =>
      lastPage.has_more ? allPages.reduce((n, p) => n + p.products.length, 0) : undefined,
    enabled,
  });

/**
 * Run a product. Insufficient credits (402) is a backstop (the client gate usually prevents it); it routes
 * to subscribe or top up depending on the plan. Charging is server-authoritative; on success we refetch the
 * wallet + run history.
 */
export const useRunProduct = (slug: string) => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const routeShortfall = useShortfallRoute();
  return useMutation({
    mutationFn: (input: Record<string, unknown>) => runProduct(slug, input),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: creditsKeys.wallet() });
      void qc.invalidateQueries({ queryKey: creditsKeys.all });
      void qc.invalidateQueries({ queryKey: productsKeys.runs() });
      void qc.invalidateQueries({ queryKey: productsKeys.used() });
    },
    onError: (e: Error) => {
      if (e instanceof ApiError && e.status === 402) {
        toast.error(t('products.run.insufficient'));
        routeShortfall();
        return;
      }
      toast.error(e.message);
    },
  });
};
