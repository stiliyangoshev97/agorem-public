/** @fileoverview AccountHeader, the ink masthead: it carries the money state. The greeting and the credits
 * to spend (the one display moment) sit up top; beneath a hairline a plan strip states the plan and its
 * interval, then breaks the spendable total into its two natures (the allowance left and when it resets,
 * and the purchased credits the owner keeps), and the one dark-band action (Top up + Manage when
 * active, Manage when a payment needs attention). When the plan has ended (canceled), the strip says so
 * plainly (the date it ended, that the monthly credits stopped, that purchased credits stay) above the same
 * chooser to start again. With no plan, the subscribe chooser (Monthly/Annual + price + Subscribe) lives in
 * the strip itself (PlanChooser, inverse). Cream type on ink, inverse buttons, never an inverted card. */
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Section, Heading, Text, Button, ConfirmModal } from '@/shared/components/ui';
import { usePortal, useWallet } from '@/features/credits/hooks/useCredits';
import { PlanChooser } from '@/features/credits/components/PlanChooser';
import { useLogout } from '../hooks/useAuth';

export function AccountHeader({
  name,
  picking,
  onToggleTopup,
}: {
  name: string;
  picking: boolean;
  onToggleTopup: () => void;
}) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const wallet = useWallet();
  const portal = usePortal();
  const logout = useLogout();
  const onSignOut = () => logout.mutate(undefined, { onSuccess: () => navigate('/') });
  // A calm heads-up before the Stripe portal: cancelling there keeps the credits but, under Model C, pauses
  // the ability to use the products. Since cancellation happens on Stripe (out of our control), this
  // pre-handoff notice is where the owner learns the consequence.
  const [manageNotice, setManageNotice] = useState(false);

  const w = wallet.data;
  const sub = w?.subscription ?? null;
  const active = sub?.status === 'active';
  const pastDue = sub?.status === 'past_due';
  const ended = sub?.status === 'canceled';
  const annual = sub?.interval === 'annual';

  const formatDate = (iso?: string | null) =>
    iso ? new Date(iso).toLocaleDateString(i18n.language, { year: 'numeric', month: 'long', day: 'numeric' }) : '';
  const fmt = (n: number) => new Intl.NumberFormat(i18n.language).format(n);

  // Break the spendable total into its two natures so the owner sees what resets and what they keep:
  // line one is the resetting allowance (or the end date when cancelling), line two the purchased credits
  // that persist. The big number up top is the sum of both.
  const summaryLines = (() => {
    if (!w) return [];
    const lines: string[] = [];
    if (sub?.cancel_at_period_end && sub.current_period_end) {
      lines.push(t('plan.active.endsOn', { date: formatDate(sub.current_period_end) }));
    } else {
      const allowance = t(annual ? 'plan.active.allowanceYear' : 'plan.active.allowance', { credits: fmt(w.allowance_credits) });
      // The allowance resets at the subscription's period end; fall back to it when the wallet's own
      // period-end was never populated, so an active plan always states when its credits come back.
      const resetIso = w.allowance_period_end ?? sub?.current_period_end ?? null;
      lines.push(
        resetIso
          ? `${allowance}  ·  ${t('plan.active.resets', { date: formatDate(resetIso) })}`
          : allowance,
      );
    }
    if (w.credits_balance > 0) lines.push(t('plan.active.purchased', { credits: fmt(w.credits_balance) }));
    return lines;
  })();

  // The plan line states the plan and how many credits it grants each period (the grant, not only what is
  // left), so the owner always knows what the plan gives.
  const planLabel = (() => {
    if (!active && !pastDue) return t('plan.none');
    const name = annual ? t('plan.annual') : t('plan.monthly');
    if (active && sub)
      return `${name}  ·  ${t(annual ? 'plan.active.grantYear' : 'plan.active.grantMonth', { credits: fmt(sub.plan_credits) })}`;
    return name;
  })();

  return (
    <Section surface="ink" className="py-12 sm:py-14" containerClassName="max-w-5xl">
      <div className="flex items-center justify-between gap-4">
        <span className="font-sans text-sm uppercase tracking-[0.2em] text-cream/50">{t('nav.account')}</span>
        <button
          onClick={onSignOut}
          className="text-sm text-cream/50 underline-offset-4 transition-colors hover:text-cream"
        >
          {t('account.logout')}
        </button>
      </div>

      <div className="mt-8 flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
        <Heading as="h1" level={2} className="min-w-0 text-cream">
          {name}
        </Heading>
        <div className="sm:text-right">
          <span className="block text-xs uppercase tracking-[0.2em] text-cream/50">{t('account.spendable')}</span>
          <span className="mt-2 block font-serif text-5xl leading-none text-cream tabular-nums">
            {fmt(w?.spendable_credits ?? 0)}
          </span>
        </div>
      </div>

      {active || pastDue ? (
        <div className="mt-10 flex flex-col gap-4 border-t border-cream/10 pt-6 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <Text className="text-cream">{planLabel}</Text>
            {active ? (
              summaryLines.map((line, i) => (
                <Text key={i} size="sm" className="mt-1 text-cream/60">
                  {line}
                </Text>
              ))
            ) : (
              <Text size="sm" className="mt-1 text-cream/60">
                {t('plan.pastDue.body')}
              </Text>
            )}
          </div>

          {active && (
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="inverse" onClick={onToggleTopup}>
                {picking ? t('credits.topup.cancel') : t('account.topup')}
              </Button>
              <Button variant="inverse-outline" onClick={() => setManageNotice(true)} disabled={portal.isPending}>
                {t('plan.manage')}
              </Button>
            </div>
          )}
          {pastDue && (
            <Button variant="inverse" onClick={() => portal.mutate()} disabled={portal.isPending}>
              {t('plan.updateCard')}
            </Button>
          )}
        </div>
      ) : ended ? (
        <div className="mt-10 border-t border-cream/10 pt-6">
          <Text className="text-cream">
            {sub?.current_period_end
              ? t('plan.ended.title', { date: formatDate(sub.current_period_end) })
              : t('plan.ended.titleNoDate')}
          </Text>
          <Text size="sm" className="mt-1 max-w-xl text-cream/60">
            {t('plan.ended.body')}
          </Text>
          <div className="mt-6">
            <PlanChooser showIntro={false} />
          </div>
        </div>
      ) : (
        <div className="mt-10 border-t border-cream/10 pt-6">
          <PlanChooser />
        </div>
      )}

      <ConfirmModal
        open={manageNotice}
        title={t('plan.manageNotice.title')}
        body={t('plan.manageNotice.body')}
        confirmLabel={t('plan.manageNotice.confirm')}
        cancelLabel={t('plan.manageNotice.cancel')}
        loading={portal.isPending}
        onConfirm={() => portal.mutate()}
        onCancel={() => setManageNotice(false)}
      />
    </Section>
  );
}
