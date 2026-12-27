/** @fileoverview Operator controls: gift free credits, recompute product matches, and account moderation
 * (deactivate / reactivate an abused account). A small controls surface, not a CMS. Pricing + the diagnostic
 * windows live in app_settings with safe defaults and are changed by migration, not edited here.
 */
import { useState } from 'react';
import { Button, Card, Input, PageHeader, Text } from '@/shared/components/ui';
import { useDeactivateUser, useGrantCredits, useReactivateUser, useRecomputeMatches } from '../hooks/useAdmin';
import { SiteControls } from '../components/SiteControls';

export function AdminSettingsPage() {
  const grant = useGrantCredits();
  const recompute = useRecomputeMatches();
  const deactivate = useDeactivateUser();
  const reactivate = useReactivateUser();

  const [giftEmail, setGiftEmail] = useState('');
  const [giftCredits, setGiftCredits] = useState('');
  const [modEmail, setModEmail] = useState('');
  const [modReason, setModReason] = useState('');

  const giftN = parseInt(giftCredits, 10);
  const canGift = Boolean(giftEmail) && giftN >= 1 && giftN <= 100;

  return (
    <div>
      <PageHeader
        eyebrow="Controls"
        title="Settings"
        level={2}
        lede="The few operator actions: gifting credits, refreshing product matches, moderating an account, the site announcement and maintenance toggles, the footer social links, and the emergency AI controls."
      />

      <div className="mt-8 space-y-5">
        <Card padding="lg">
          <Text className="font-medium">Gift credits</Text>
          <Text variant="muted" size="sm" className="mt-0.5">
            Give a user free credits so they can try a product. Up to 100 per gift; it lands straight in their wallet.
          </Text>
          <form
            className="mt-4 grid max-w-md grid-cols-1 gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (canGift) grant.mutate({ user_email: giftEmail, credits: giftN }, { onSuccess: () => setGiftCredits('') });
            }}
          >
            <Input id="gift-email" type="email" maxLength={254} label="Account email" value={giftEmail} onChange={(e) => setGiftEmail(e.target.value)} placeholder="name@example.com" />
            <Input id="gift-credits" type="number" min={1} max={100} label="Credits" value={giftCredits} onChange={(e) => setGiftCredits(e.target.value)} placeholder="50" className="w-40" />
            <Button type="submit" variant="secondary" disabled={!canGift || grant.isPending} className="w-fit">
              Grant credits
            </Button>
          </form>
        </Card>

        <Card padding="lg">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <Text className="font-medium">Product matches</Text>
              <Text variant="muted" size="sm" className="mt-0.5">Re-score every business against every product. Run this after adding a product in code.</Text>
            </div>
            <Button variant="secondary" disabled={recompute.isPending} onClick={() => recompute.mutate()}>Recompute matches</Button>
          </div>
        </Card>

        <Card padding="lg">
          <Text className="font-medium">Account moderation</Text>
          <Text variant="muted" size="sm" className="mt-0.5">
            Deactivate an abused account (it is blocked and its subscription is cancelled) or reactivate one. The user is emailed either way.
          </Text>
          <div className="mt-4 grid max-w-md grid-cols-1 gap-3">
            <Input id="mod-email" type="email" maxLength={254} label="Account email" value={modEmail} onChange={(e) => setModEmail(e.target.value)} placeholder="name@example.com" />
            <Input id="mod-reason" maxLength={500} label="Reason (internal audit, optional)" value={modReason} onChange={(e) => setModReason(e.target.value)} />
            <div className="flex gap-3">
              <Button variant="ghost" disabled={!modEmail || deactivate.isPending} className="text-error hover:bg-error/5" onClick={() => deactivate.mutate({ user_email: modEmail, reason: modReason || undefined })}>
                Deactivate
              </Button>
              <Button variant="secondary" disabled={!modEmail || reactivate.isPending} onClick={() => reactivate.mutate({ user_email: modEmail })}>
                Reactivate
              </Button>
            </div>
          </div>
        </Card>

        <SiteControls />
      </div>
    </div>
  );
}
