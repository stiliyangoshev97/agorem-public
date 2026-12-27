/** @fileoverview Login — email → emailed 6-digit code → (a name only if the account is new). No magic link.
 *  The email step looks identical whether or not the account exists; the name is asked only after a valid
 *  code (so account existence is never revealed to someone who can't read the inbox). */
import { useMemo, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, Container, Heading, Input, Text } from '@/shared/components/ui';
import { PageTransition, FadeIn } from '@/shared/components/motion';
import { useTurnstile } from '@/shared/components/turnstile/useTurnstile';
import { ApiError } from '@/shared/api/client';
import { consumePostLoginRedirect } from '@/shared/lib/postLoginRedirect';
import { OtpForm } from '../components/OtpForm';
import { ConsentFields } from '../components/ConsentFields';
import { useRequestLoginCode, useVerifyLoginCode } from '../hooks/useAuth';
import {
  loginNameSchema,
  loginRequestSchema,
  type LoginNameValues,
  type LoginRequestValues,
  type LoginVerifyResult,
} from '../schemas/auth';

type Phase = 'email' | 'code' | 'name';

export function LoginPage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const turnstile = useTurnstile('login_request');
  const requestCode = useRequestLoginCode();
  const verify = useVerifyLoginCode();

  const [phase, setPhase] = useState<Phase>('email');
  const [email, setEmail] = useState('');
  const [code, setCode] = useState(''); // kept for the name re-verify (the code is single-use, consumed then)
  const [codeError, setCodeError] = useState<string | undefined>();
  // A brand-new account (the name step) must accept the Terms + Privacy; marketing is optional, default off.
  const [terms, setTerms] = useState(false);
  const [marketing, setMarketing] = useState(false);
  const [consentError, setConsentError] = useState(false);
  // Return to where the visitor was headed (e.g. an agreement /sign page), else /account.
  const redirectTo = useMemo(() => consumePostLoginRedirect() ?? '/account', []);

  const emailForm = useForm<LoginRequestValues>({
    resolver: zodResolver(loginRequestSchema),
    // The agreement sign flow deep-links here with the recipient email prefilled.
    defaultValues: { email: params.get('email') ?? '' },
  });
  const nameForm = useForm<LoginNameValues>({ resolver: zodResolver(loginNameSchema) });

  const finish = (res: LoginVerifyResult) => {
    if (res.user) navigate(redirectTo, { replace: true });
  };

  const submitEmail = emailForm.handleSubmit(async (v) => {
    // Wait for the invisible bot check rather than sending whatever token happens to exist: the widget
    // solves asynchronously, and a submit that beat it used to be answered 403 "Bot check required".
    const turnstileToken = await turnstile.getToken();
    if (turnstile.enabled && !turnstileToken) {
      toast.error(t('common.botCheck.unavailable'));
      return;
    }
    requestCode.mutate(
      { email: v.email, turnstileToken },
      {
        onSuccess: () => {
          setEmail(v.email);
          setPhase('code');
        },
        onError: (e) => {
          const code = e instanceof ApiError ? e.code : undefined;
          toast.error(code === 'disposable_email' ? t('login.email.disposable') : (e as Error).message);
        },
        onSettled: () => turnstile.reset(),
      },
    );
  });

  const submitCode = (entered: string) => {
    setCodeError(undefined);
    verify.mutate(
      { email, code: entered },
      {
        onSuccess: (res) => {
          if (res.needs_name) {
            setCode(entered); // a new account: collect a name, then re-verify the same code
            setPhase('name');
          } else {
            finish(res);
          }
        },
        onError: (e: Error) => setCodeError(e.message),
      },
    );
  };

  const submitName = nameForm.handleSubmit((v) => {
    if (!terms) {
      setConsentError(true);
      return;
    }
    // Name is optional (0.70.0): consent is what a new account requires; the name can be set later.
    verify.mutate(
      { email, code, name: v.name?.trim() || undefined, termsAccepted: terms, marketingOptIn: marketing },
      { onSuccess: finish, onError: () => setPhase('code') },
    );
  });

  return (
    <PageTransition>
      <Container className="flex min-h-[80vh] max-w-md flex-col justify-center py-20">
        <div className="rounded-2xl border border-ink/10 bg-cream p-8 shadow-soft sm:p-10">
          {phase === 'email' && (
            <FadeIn>
              <Heading as="h1" level={3}>
                {t('login.title')}
              </Heading>
              <Text variant="muted" className="mt-3 leading-relaxed">
                {t('login.lede')}
              </Text>
              <form onSubmit={submitEmail} className="mt-8 space-y-5">
                <Input
                  id="email"
                  type="email"
                  maxLength={254}
                  label={t('login.email')}
                  autoComplete="email"
                  autoFocus
                  error={emailForm.formState.errors.email && t('login.email.error')}
                  {...emailForm.register('email')}
                />
                <Button type="submit" size="lg" className="w-full" disabled={requestCode.isPending || turnstile.solving}>
                  {t('login.submit')}
                </Button>
                {turnstile.widget}
              </form>
            </FadeIn>
          )}

          {phase === 'code' && (
            <FadeIn>
              <Heading as="h1" level={3}>
                {t('login.code.title')}
              </Heading>
              <Text variant="muted" className="mt-3 leading-relaxed">
                {t('login.code.lede', { email })}
              </Text>
              <div className="mt-8">
                <OtpForm onSubmit={submitCode} isPending={verify.isPending} error={codeError} />
              </div>
            </FadeIn>
          )}

          {phase === 'name' && (
            <FadeIn>
              <Heading as="h1" level={3}>
                {t('login.name.title')}
              </Heading>
              <Text variant="muted" className="mt-3 leading-relaxed">
                {t('login.name.lede')}
              </Text>
              <form onSubmit={submitName} className="mt-8 space-y-5">
                <Input
                  id="name"
                  label={t('login.name')}
                  maxLength={120}
                  autoComplete="name"
                  autoFocus
                  error={nameForm.formState.errors.name && t('login.name.error')}
                  {...nameForm.register('name')}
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
                <Button type="submit" size="lg" className="w-full" disabled={verify.isPending}>
                  {t('login.name.submit')}
                </Button>
              </form>
            </FadeIn>
          )}
        </div>
      </Container>
    </PageTransition>
  );
}
