/** @fileoverview The subscribe chooser, rendered inside the ink account masthead: a Monthly/Annual choice,
 * the chosen plan's credits + price, the annual saving, and the one inverse Subscribe action. Cream on ink
 * (inverse toggle + button), never an inverted card. The Stripe-return toast/refetch lives in AccountPage
 * (always mounted), so this is purely the chooser. It serves both the never-subscribed case and the re-subscribe
 * path after a plan ended; in the ended case the strip already states what happened, so `showIntro={false}`
 * suppresses the "No plan yet" heading and offer lede and the chooser shows just the choice + Subscribe.
 */
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, ChoiceToggle, Text } from '@/shared/components/ui';
import { usePacks, useSubscribe } from '../hooks/useCredits';

export function PlanChooser({ showIntro = true }: { showIntro?: boolean }) {
  const { t, i18n } = useTranslation();
  const packs = usePacks(true);
  const subscribe = useSubscribe();
  const [interval, setInterval] = useState<'monthly' | 'annual'>('monthly');

  const formatEuro = (cents: number) =>
    new Intl.NumberFormat(i18n.language, { style: 'currency', currency: 'EUR' }).format(cents / 100);
  const fmt = (n: number) => new Intl.NumberFormat(i18n.language).format(n);
  const p = packs.data;

  return (
    <div>
      {showIntro && (
        <>
          <Text className="text-cream">{t('plan.none')}</Text>
          <Text size="sm" className="mt-1 max-w-xl text-cream/60">
            {t('plan.offer.lede')}
          </Text>
        </>
      )}

      <div className="mt-6 flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <ChoiceToggle
            tone="inverse"
            ariaLabel={t('plan.title')}
            value={interval}
            onChange={setInterval}
            options={[
              { value: 'monthly', label: t('plan.interval.monthly') },
              { value: 'annual', label: t('plan.interval.annual') },
            ]}
          />
          {p && (
            <Text size="sm" className="mt-3 text-cream/70">
              {interval === 'annual'
                ? t('plan.choose.annualDetail', {
                    credits: fmt(p.subscription_annual_allowance_credits),
                    price: formatEuro(p.subscription_annual_price_cents),
                  })
                : t('plan.choose.monthlyDetail', {
                    credits: fmt(p.subscription_allowance_credits),
                    price: formatEuro(p.subscription_price_cents),
                  })}
            </Text>
          )}
          {interval === 'annual' && (
            <Text size="sm" className="mt-1 font-medium text-cream">
              {t('plan.choose.annualSave')}
            </Text>
          )}
        </div>

        <Button
          variant="inverse"
          className="shrink-0"
          onClick={() => subscribe.mutate(interval)}
          disabled={subscribe.isPending}
        >
          {t('plan.subscribe')}
        </Button>
      </div>

      <Text size="sm" className="mt-4 max-w-xl text-cream/50">
        {t('plan.offer.disclosure')}
      </Text>
    </div>
  );
}
