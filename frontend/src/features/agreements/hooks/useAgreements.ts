/** @fileoverview React Query hooks for Agreements: view-by-token, sign, and the account list. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  agreementsKeys,
  getAgreementByToken,
  listAccountAgreements,
  signAgreement,
} from '../api/agreementsApi';

export const useAgreementView = (token: string) =>
  useQuery({
    queryKey: agreementsKeys.view(token),
    queryFn: () => getAgreementByToken(token),
    enabled: Boolean(token),
    retry: false, // an invalid/expired token is a 404; don't hammer it
  });

export const useAccountAgreements = () =>
  useQuery({ queryKey: agreementsKeys.account(), queryFn: listAccountAgreements });

/**
 * Sign the agreement. On success or a 409 (already signed) we refetch the view so the page reflects
 * the real server state (signed confirmation + download). The signer email == recipient gate is
 * enforced server-side; a 403 surfaces as an inline notice on the page.
 */
export const useSignAgreement = (token: string) => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (signerName: string) => signAgreement(token, signerName),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: agreementsKeys.view(token) });
      void qc.invalidateQueries({ queryKey: agreementsKeys.account() });
    },
  });
};
