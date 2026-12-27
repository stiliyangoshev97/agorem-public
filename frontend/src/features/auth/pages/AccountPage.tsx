/** @fileoverview Account, the signed-in surface: an ink header (greeting + credits to spend; the plan, or
 * the Monthly/Annual subscribe chooser when there is none), then a calm stack of cream cards on a cream
 * surface, the top-up picker, product matches, products used, diagnostics, and activity at the bottom. */
import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Container, Heading, Text } from '@/shared/components/ui';
import { PageTransition, FadeIn } from '@/shared/components/motion';
import { useMe } from '../hooks/useAuth';
import { AccountHeader } from '../components/AccountHeader';
import { AccountSettings } from '../components/AccountSettings';
import { ProfileModal } from '../components/ProfileModal';
import { YourProducts } from '../components/YourProducts';
import { MatchesBlock } from '@/features/matching/components/MatchesBlock';
import { useRefreshCredits } from '@/features/credits/hooks/useCredits';
import { WalletCard } from '@/features/credits/components/WalletCard';
import { Ledger } from '@/features/credits/components/Ledger';

export function AccountPage() {
  const me = useMe();
  const user = me.data?.user;
  const { t } = useTranslation();
  const [searchParams, setSearchParams] = useSearchParams();
  const refresh = useRefreshCredits();
  // A run that ran short routes here with ?topup=needed; open the picker straight away.
  const [picking, setPicking] = useState(searchParams.get('topup') === 'needed');

  // Returning from Stripe subscription Checkout: the webhook grants the plan asynchronously, so we just
  // refetch and reassure. The chooser lives in the masthead, but the redirect is a full page load, so this
  // always-mounted handler runs on mount regardless of plan state. A ref guards against React StrictMode's
  // dev double-invoke (and any future re-mount) firing the toast twice; it persists across the
  // mount/cleanup/mount cycle, which clearing the query param alone cannot prevent before the replay.
  const handledSubscribeReturn = useRef(false);
  useEffect(() => {
    if (handledSubscribeReturn.current) return;
    const status = searchParams.get('subscribe');
    if (!status) return;
    handledSubscribeReturn.current = true;
    if (status === 'success') {
      toast.success(t('plan.subscribe.success'));
      refresh();
    } else if (status === 'cancel') {
      toast(t('plan.subscribe.canceled'));
    }
    const next = new URLSearchParams(searchParams);
    next.delete('subscribe');
    setSearchParams(next, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <PageTransition>
      <AccountHeader
        name={user?.name || user?.email || ''}
        picking={picking}
        onToggleTopup={() => setPicking((p) => !p)}
      />

      {user && me.data && !me.data.profile_complete && user.is_active !== false && (
        <ProfileModal user={user} />
      )}

      <Container className="max-w-5xl py-16 sm:py-20">
        {user?.is_active === false ? (
          <div className="rounded-2xl border border-error/25 bg-error/[0.06] p-6 sm:p-8">
            <Heading as="h2" level={4} className="text-error">Your account has been deactivated</Heading>
            <Text className="mt-3 leading-relaxed text-error/80">
              You can no longer use the products, and your subscription has been cancelled so you will not be charged again.
            </Text>
            <Text size="sm" className="mt-2 text-error/70">
              If you think this is a mistake, reply to the email we sent you and we will look into it.
            </Text>
          </div>
        ) : (
          <div className="space-y-8">
            <WalletCard picking={picking} />

            <FadeIn>
              <MatchesBlock context="account" />
            </FadeIn>

            <FadeIn>
              <YourProducts />
            </FadeIn>

            <FadeIn>
              <Ledger />
            </FadeIn>

            {user && (
              <FadeIn>
                <AccountSettings user={user} />
              </FadeIn>
            )}
          </div>
        )}
      </Container>
    </PageTransition>
  );
}
