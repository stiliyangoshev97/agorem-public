/** @fileoverview Profile-completion modal: opens on the account when the profile is incomplete (a
 * diagnostic-born account with no name, or an older account with no recorded consent). It collects the
 * name and the consent tick (plus the optional marketing choice), then it is gone. A quiet "Sign out"
 * avoids trapping anyone who does not want to complete it. */
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Button, Card, Heading, Input, Text } from '@/shared/components/ui';
import { ConsentFields } from './ConsentFields';
import { useLogout, useUpdateProfile } from '../hooks/useAuth';
import type { User } from '../schemas/auth';

export function ProfileModal({ user }: { user: User }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const update = useUpdateProfile();
  const logout = useLogout();

  const [name, setName] = useState(user.name ?? '');
  const [terms, setTerms] = useState(false);
  const [marketing, setMarketing] = useState(user.marketing_opt_in);
  const [nameError, setNameError] = useState(false);
  const [consentError, setConsentError] = useState(false);

  const save = () => {
    const trimmed = name.trim();
    if (!trimmed) {
      setNameError(true);
      return;
    }
    if (!terms) {
      setConsentError(true);
      return;
    }
    update.mutate({ name: trimmed, marketing_opt_in: marketing, terms_accepted: true });
  };

  const onSignOut = () => logout.mutate(undefined, { onSuccess: () => navigate('/') });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4">
      <Card padding="lg" className="w-full max-w-md shadow-soft">
        <Heading as="h2" level={4}>
          {t('profile.complete.title')}
        </Heading>
        <Text variant="muted" className="mt-2 leading-relaxed">
          {t('profile.complete.lede')}
        </Text>

        <div className="mt-6 space-y-5">
          <Input
            id="profile-name"
            label={t('profile.name')}
            maxLength={120}
            value={name}
            autoFocus
            onChange={(e) => {
              setName(e.target.value);
              if (e.target.value.trim()) setNameError(false);
            }}
            error={nameError ? t('profile.name.error') : undefined}
          />
          <ConsentFields
            terms={terms}
            onTerms={(v) => {
              setTerms(v);
              if (v) setConsentError(false);
            }}
            marketing={marketing}
            onMarketing={setMarketing}
            error={consentError}
          />
          <Button className="w-full" onClick={save} disabled={update.isPending}>
            {t('profile.complete.save')}
          </Button>
        </div>

        <button
          onClick={onSignOut}
          className="mt-5 block w-full text-center text-sm text-muted underline-offset-4 transition-colors hover:text-ink"
        >
          {t('account.logout')}
        </button>
      </Card>
    </div>
  );
}
