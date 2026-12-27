/** @fileoverview React Query hook for the owner's product matches. Retry off (a logged-out call 401s). */
import { useQuery } from '@tanstack/react-query';
import { getAccountMatches, matchingKeys } from '../api/matchingApi';

export const useAccountMatches = () =>
  useQuery({
    queryKey: matchingKeys.account(),
    queryFn: () => getAccountMatches(),
    retry: false,
    staleTime: 60_000,
  });
