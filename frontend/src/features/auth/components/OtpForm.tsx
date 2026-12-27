/** @fileoverview Reusable 6-digit code form, used by the login page. */
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslation } from 'react-i18next';
import { Button, Input } from '@/shared/components/ui';
import { otpFormSchema, type OtpFormValues } from '../schemas/auth';

export function OtpForm({
  onSubmit,
  isPending = false,
  error,
}: {
  onSubmit: (code: string) => void;
  isPending?: boolean;
  error?: string;
}) {
  const { t } = useTranslation();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<OtpFormValues>({ resolver: zodResolver(otpFormSchema) });

  return (
    <form onSubmit={handleSubmit((v) => onSubmit(v.code))} className="space-y-5">
      <Input
        id="otp-code"
        label={t('otp.label')}
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={6}
        showCount={false}
        autoFocus
        placeholder="••••••"
        className="h-14 text-center font-serif text-2xl tracking-[0.5em]"
        error={errors.code ? t('otp.invalid') : error}
        {...register('code')}
      />
      <Button type="submit" size="lg" className="w-full" disabled={isPending}>
        {t('otp.submit')}
      </Button>
    </form>
  );
}
