/** @fileoverview The top-up panel: preset packs plus a custom amount (one decision at a time), shown when the account header opens it.
 *
 * The balance lives in the account header now; this owns only the purchase flow. Crediting is webhook-only,
 * so the return-from-Checkout handler just refetches; it never changes the balance itself. Always mounted
 * (the return handler must run even when the picker is closed); it renders nothing until opened. A custom
 * amount is range-checked here for UX, but the server is the authority (it recomputes the credits).
 */
import { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, Card, Input, Spinner, Text } from '@/shared/components/ui';
import { usePacks, useRefreshCredits, useTopup, useWallet } from '../hooks/useCredits';

export function WalletCard({ picking }: { picking: boolean }) {
  const { t } = useTranslation();
  useWallet(); // keep the balance query warm so the header updates after a top-up settles
  const packs = usePacks(picking);
  const topup = useTopup();
  const refresh = useRefreshCredits();
  const [searchParams, setSearchParams] = useSearchParams();
  const [custom, setCustom] = useState('');

  // Returning from Stripe Checkout: the webhook credits asynchronously, so we just refetch and reassure.
  // A ref guards against React StrictMode's dev double-invoke firing the toast twice (it persists across the
  // mount/cleanup/mount cycle, which clearing the query param alone cannot prevent before the replay).
  const handledTopupReturn = useRef(false);
  useEffect(() => {
    if (handledTopupReturn.current) return;
    const status = searchParams.get('topup');
    if (!status) return;
    handledTopupReturn.current = true;
    if (status === 'success') {
      toast.success(t('credits.topup.success'));
      refresh();
    } else if (status === 'cancel') {
      toast(t('credits.topup.canceled'));
    }
    const next = new URLSearchParams(searchParams);
    next.delete('topup');
    setSearchParams(next, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const minEuros = packs.data ? Math.ceil(packs.data.topup_min_cents / 100) : 5;
  const maxEuros = packs.data ? Math.floor(packs.data.topup_max_cents / 100) : 1000;
  const rate = packs.data?.credit_eur_rate ?? 1;

  const parsed = useMemo(() => {
    const n = Number(custom);
    if (!custom.trim() || !Number.isFinite(n) || !Number.isInteger(n)) return null;
    return n;
  }, [custom]);
  const valid = parsed !== null && parsed >= minEuros && parsed <= maxEuros;
  const customCredits = valid ? Math.floor((parsed * 100) / rate) : 0;

  const startCustom = () => {
    if (!valid || topup.isPending) return;
    topup.mutate({ amount_cents: parsed * 100 });
  };

  if (!picking) return null;

  return (
    <Card padding="lg" className="shadow-soft">
      <Text size="sm" variant="muted">
        {t('credits.topup.choose')}
      </Text>
      <Text size="sm" variant="muted" className="mt-1">
        {t('credits.topup.disclosure')}
      </Text>
      {packs.isLoading ? (
        <div className="mt-4">
          <Spinner />
        </div>
      ) : packs.data ? (
        <>
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            {packs.data.packs.map((pack) => (
              <button
                key={pack.pack_id}
                onClick={() => topup.mutate({ pack_id: pack.pack_id })}
                disabled={topup.isPending}
                className="rounded-xl border border-ink/15 px-4 py-4 text-center transition-colors hover:border-ink/40 disabled:cursor-not-allowed disabled:opacity-60"
              >
                <span className="block text-lg">{pack.label}</span>
                <span className="mt-1 block text-sm text-muted">
                  {t('credits.topup.credits', { count: pack.credits })}
                </span>
              </button>
            ))}
          </div>

          <div className="mt-6 border-t border-ink/10 pt-6">
            <Text size="sm" variant="muted">
              {t('credits.topup.custom.label')}
            </Text>
            <div className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-start">
              <div className="sm:flex-1">
                <Input
                  id="custom-topup"
                  type="number"
                  inputMode="numeric"
                  min={minEuros}
                  max={maxEuros}
                  placeholder={t('credits.topup.custom.placeholder')}
                  value={custom}
                  onChange={(e) => setCustom(e.target.value)}
                  error={
                    custom.trim() && !valid
                      ? parsed !== null && parsed < minEuros
                        ? t('credits.topup.custom.min', { min: minEuros })
                        : t('credits.topup.custom.error', { min: minEuros, max: maxEuros })
                      : undefined
                  }
                  helperText={
                    valid
                      ? t('credits.topup.custom.grants', { count: customCredits })
                      : t('credits.topup.custom.range', { min: minEuros, max: maxEuros })
                  }
                />
              </div>
              <Button
                className="w-full sm:w-auto"
                onClick={startCustom}
                disabled={topup.isPending || !valid}
              >
                {t('credits.topup.custom.cta')}
              </Button>
            </div>
          </div>
        </>
      ) : (
        <Text variant="muted" size="sm" className="mt-4">
          {t('credits.topup.error')}
        </Text>
      )}
      {topup.isPending && (
        <Text variant="muted" size="sm" className="mt-4">
          {t('credits.topup.starting')}
        </Text>
      )}
    </Card>
  );
}
