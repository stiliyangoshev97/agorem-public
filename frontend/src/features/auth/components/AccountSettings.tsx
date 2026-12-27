/** @fileoverview Account settings: the tiny editable profile (name, marketing preference) and the
 * delete-account action (the right to erasure). Lives as a calm card at the bottom of the account. */
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import {
  Button,
  Card,
  Checkbox,
  ConfirmModal,
  Heading,
  Input,
  Text,
} from '@/shared/components/ui';
import { useDeleteAccount, useUpdateProfile } from '../hooks/useAuth';
import type { User } from '../schemas/auth';

export function AccountSettings({ user }: { user: User }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const update = useUpdateProfile();
  const remove = useDeleteAccount();

  const [name, setName] = useState(user.name ?? '');
  const [marketing, setMarketing] = useState(user.marketing_opt_in);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    setName(user.name ?? '');
    setMarketing(user.marketing_opt_in);
  }, [user.name, user.marketing_opt_in]);

  const dirty =
    name.trim() !== (user.name ?? '').trim() || marketing !== user.marketing_opt_in;

  const save = () => {
    const trimmed = name.trim();
    if (!trimmed) return;
    update.mutate(
      { name: trimmed, marketing_opt_in: marketing },
      { onSuccess: () => toast.success(t('profile.saved')) },
    );
  };

  const onDelete = () => {
    remove.mutate(undefined, {
      onSuccess: () => {
        setConfirmDelete(false);
        navigate('/');
        toast.success(t('profile.delete.done'));
      },
    });
  };

  return (
    <Card padding="lg" className="shadow-soft">
      <Heading as="h2" level={4}>
        {t('profile.settings.title')}
      </Heading>

      <div className="mt-6 max-w-md space-y-6">
        <Input
          id="settings-name"
          label={t('profile.name')}
          maxLength={120}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <Checkbox checked={marketing} onChange={setMarketing} label={t('consent.marketing')} />
        <Button variant="secondary" onClick={save} disabled={!dirty || update.isPending}>
          {t('profile.save')}
        </Button>
      </div>

      <div className="mt-8 border-t border-ink/10 pt-6">
        <Text className="font-medium">{t('profile.delete.title')}</Text>
        <Text variant="muted" size="sm" className="mt-1 max-w-xl leading-relaxed">
          {t('profile.delete.lede')}
        </Text>
        <Button
          variant="ghost"
          size="sm"
          className="-ml-3 mt-2 text-error hover:bg-error/5"
          onClick={() => setConfirmDelete(true)}
        >
          {t('profile.delete.cta')}
        </Button>
      </div>

      <ConfirmModal
        open={confirmDelete}
        tone="danger"
        title={t('profile.delete.confirm.title')}
        body={t('profile.delete.confirm.body')}
        confirmLabel={t('profile.delete.confirm.cta')}
        cancelLabel={t('common.cancel')}
        loading={remove.isPending}
        onConfirm={onDelete}
        onCancel={() => setConfirmDelete(false)}
      />
    </Card>
  );
}
