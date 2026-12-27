/** @fileoverview Shown in place of a product's action when the spendable balance cannot cover it.
 *
 * One calm line and one obvious next step, carried to the account where the plan and top-up live:
 * subscribe (never subscribed), top up (active plan, short), update card (a past_due plan whose payment
 * failed), or resubscribe (a canceled, frozen wallet).
 */
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Button, Card, Text } from '@/shared/components/ui';

const GATE = {
  subscribe: { to: '/account?subscribe=needed', body: 'credits.gate.subscribe.body', cta: 'credits.gate.subscribe.cta' },
  topup: { to: '/account?topup=needed', body: 'credits.gate.topup.body', cta: 'credits.gate.topup.cta' },
  resubscribe: { to: '/account?subscribe=needed', body: 'credits.gate.resubscribe.body', cta: 'credits.gate.resubscribe.cta' },
  updateCard: { to: '/account', body: 'credits.gate.updateCard.body', cta: 'credits.gate.updateCard.cta' },
} as const;

export function RunGate({ needs }: { needs: 'subscribe' | 'topup' | 'resubscribe' | 'updateCard' }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const gate = GATE[needs];
  return (
    <Card padding="lg" className="shadow-soft">
      <Text className="leading-relaxed">{t(gate.body)}</Text>
      <Button className="mt-5" onClick={() => navigate(gate.to)}>
        {t(gate.cta)}
      </Button>
    </Card>
  );
}
