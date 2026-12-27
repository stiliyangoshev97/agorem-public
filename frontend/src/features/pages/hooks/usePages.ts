/** @fileoverview React Query hook for the public site config (announcement + maintenance).
 *
 * A short staleTime + a periodic refetch (and refetch on focus) so an operator's announcement/maintenance
 * toggle reaches already-open tabs within about a minute, without hammering the endpoint.
 */
import { useQuery } from '@tanstack/react-query';
import { getSiteConfig, siteKeys } from '../api/pagesApi';

export const useSiteConfig = () =>
  useQuery({
    queryKey: siteKeys.config(),
    queryFn: getSiteConfig,
    staleTime: 30_000,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
  });
