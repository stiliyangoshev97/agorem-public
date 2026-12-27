/** @fileoverview The diagnostic result: the products that fit (or an honest "nothing fits yet"), plus the optional "wish a tool could do" box. */
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, FormSection, Text, Textarea } from '@/shared/components/ui';
import { FadeIn } from '@/shared/components/motion';
import { ApiError } from '@/shared/api/client';
import { MatchesBlock } from '@/features/matching/components/MatchesBlock';
import { useSubmitWish } from '../hooks/useDiagnostic';
import { wishFormSchema, type WishFormValues } from '../schemas/diagnostic';

export function ReportView({ sessionId, wishSubmitted = false }: { sessionId: string; wishSubmitted?: boolean }) {
  const { t } = useTranslation();
  const [saved, setSaved] = useState(false);
  const wish = useSubmitWish(sessionId);

  const { register, handleSubmit, watch } = useForm<WishFormValues>({
    resolver: zodResolver(wishFormSchema),
    defaultValues: { wish: '' },
  });
  const isEmpty = !watch('wish')?.trim();

  const submit = handleSubmit((values) =>
    wish.mutate(values, {
      onSuccess: () => setSaved(true),
      // Defensive: if the wish was already recorded (409), treat it as done rather than an error.
      onError: (e) => {
        if (e instanceof ApiError && e.code === 'wish_already_submitted') setSaved(true);
        else toast.error((e as Error).message);
      },
    }),
  );

  return (
    <FadeIn>
      {/* The result leads with the products that fit (or an honest "nothing fits yet"). */}
      <MatchesBlock context="report" />

      <div className="mt-14 max-w-2xl border-t border-ink/10 pt-12">
        {wishSubmitted || saved ? (
          <Text variant="muted">{t('diagnostic.wish.thanks')}</Text>
        ) : (
          <form onSubmit={submit}>
            <FormSection
              title={t('diagnostic.wish.title')}
              footer={
                <Button type="submit" disabled={wish.isPending || isEmpty}>
                  {t('diagnostic.wish.save')}
                </Button>
              }
            >
              <Textarea
                id="diagnostic-wish"
                rows={3}
                maxLength={1000}
                label={t('diagnostic.wish.label')}
                placeholder={t('diagnostic.wish.placeholder')}
                {...register('wish')}
              />
            </FormSection>
          </form>
        )}
      </div>
    </FadeIn>
  );
}
