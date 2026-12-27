/** @fileoverview Sign page (/sign?token=) — the exact agreement, calm and alone, with one Sign action.
 *
 * Public-by-token: anyone with the link reads the document. Signing requires a verified session whose
 * email matches the recipient (enforced server-side). States handled: loading, invalid/expired/void,
 * already signed (confirmation + download), not signed in (route to login, then back here), signed in as
 * the wrong email, and the signable state (read + type your name + Sign).
 *
 * The document body is rendered from server-sanitised HTML (nh3 narrow allowlist, de-dashed, frozen +
 * hashed at issue). It carries no script/style/event handlers, so it is injected directly; we never use
 * a raw-HTML markdown renderer (no rehype-raw) and never render untrusted user text this way.
 */
import { useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import {
  Button,
  Container,
  DocumentSheet,
  FormSection,
  Heading,
  Input,
  PageHeader,
  Spinner,
  Text,
} from '@/shared/components/ui';
import { Wordmark } from '@/shared/components/brand';
import { PageTransition, FadeIn } from '@/shared/components/motion';
import { setPostLoginRedirect } from '@/shared/lib/postLoginRedirect';
import { downloadCredentialedFile } from '@/shared/api/download';
import { useMe } from '@/features/auth/hooks/useAuth';
import { signFormSchema, type AgreementView, type SignFormValues } from '../schemas/agreements';
import { useAgreementView, useSignAgreement } from '../hooks/useAgreements';

const API_BASE = import.meta.env.VITE_API_URL ?? '';

const DOC_CLASSES =
  'font-sans text-ink/90 leading-relaxed ' +
  '[&_h1]:font-serif [&_h1]:text-2xl [&_h1]:text-ink [&_h1]:mt-8 [&_h1]:mb-3 ' +
  '[&_h2]:font-serif [&_h2]:text-xl [&_h2]:text-ink [&_h2]:mt-7 [&_h2]:mb-2 ' +
  '[&_h3]:font-serif [&_h3]:text-lg [&_h3]:text-ink [&_h3]:mt-6 [&_h3]:mb-2 ' +
  '[&_h4]:font-serif [&_h4]:text-base [&_h4]:text-ink [&_h4]:mt-5 [&_h4]:mb-2 ' +
  '[&_p]:mb-4 [&_strong]:font-semibold [&_strong]:text-ink [&_em]:italic ' +
  '[&_ul]:list-disc [&_ul]:pl-5 [&_ul]:mb-4 [&_ul]:space-y-1 ' +
  '[&_ol]:list-decimal [&_ol]:pl-5 [&_ol]:mb-4 [&_ol]:space-y-1 [&_li]:leading-relaxed ' +
  '[&_blockquote]:border-l-2 [&_blockquote]:border-ink/20 [&_blockquote]:pl-4 [&_blockquote]:italic ' +
  '[&_table]:w-full [&_table]:border-collapse [&_table]:my-4 ' +
  '[&_td]:border [&_td]:border-ink/15 [&_td]:p-2 [&_th]:border [&_th]:border-ink/15 [&_th]:p-2 [&_th]:text-left';

function ActionPanel({ children }: { children: ReactNode }) {
  return (
    <div className="mt-8 rounded-2xl border border-ink/10 bg-cream p-6 shadow-soft sm:p-8">{children}</div>
  );
}

function SignedCopyDownload({ downloadUrl }: { downloadUrl: string }) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const onClick = async () => {
    if (busy) return;
    setBusy(true);
    try {
      await downloadCredentialedFile(downloadUrl, 'agreement.pdf');
    } catch {
      toast.error(t('sign.signed.downloadError'));
    } finally {
      setBusy(false);
    }
  };
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={busy}
      className="mt-6 inline-block text-sm text-ink underline underline-offset-4 hover:opacity-70"
    >
      {t('sign.signed.download')}
    </button>
  );
}

function AgreementDocument({ view, token }: { view: AgreementView; token: string }) {
  const { t } = useTranslation();
  const header = (
    <div className="flex items-center justify-between gap-4 border-b border-ink/10 px-6 pb-5 pt-7 sm:px-10">
      <Wordmark className="h-6" />
      <span className="font-sans text-xs uppercase tracking-[0.2em] text-muted">{t('sign.doctype')}</span>
    </div>
  );
  // An uploaded contract is the canonical PDF, never rendered as HTML. The strict CSP (object-src 'none',
  // frame-src without 'self') blocks an inline embed, so the reader opens the exact PDF in a new tab
  // (a top-level navigation, allowed) before signing.
  if (view.source === 'upload') {
    const pdfUrl = `${API_BASE}/api/agreements/sign/${token}/pdf`;
    return (
      <DocumentSheet header={header}>
        {view.title && (
          <Heading as="h1" level={2} className="mb-6">
            {view.title}
          </Heading>
        )}
        <Text variant="muted" className="leading-relaxed">
          {t('sign.pdfNote')}
        </Text>
        <a
          href={pdfUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-5 inline-block rounded-md border border-ink/15 bg-cream px-5 py-3 font-sans text-ink shadow-soft transition-colors hover:border-ink/35"
        >
          {t('sign.openPdf')}
        </a>
      </DocumentSheet>
    );
  }
  return (
    <DocumentSheet header={header}>
      {view.title && (
        <Heading as="h1" level={2} className="mb-6">
          {view.title}
        </Heading>
      )}
      {/* Server-sanitised, frozen agreement HTML (operator-authored, nh3 narrow allowlist). */}
      <div className={DOC_CLASSES} dangerouslySetInnerHTML={{ __html: view.document_html ?? '' }} />
    </DocumentSheet>
  );
}

function InvalidScreen() {
  const { t } = useTranslation();
  return (
    <PageTransition>
      <Container className="flex min-h-[60vh] max-w-md flex-col items-center justify-center py-24 text-center">
        <Heading as="h1" level={2}>
          {t('sign.invalid.title')}
        </Heading>
        <Text variant="muted" className="mt-4 leading-relaxed">
          {t('sign.invalid.body')}
        </Text>
      </Container>
    </PageTransition>
  );
}

export function SignPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const token = params.get('token') ?? '';

  const me = useMe();
  const view = useAgreementView(token);
  const sign = useSignAgreement(token);

  const data = view.data;
  const recipient = data?.recipient_email ?? '';
  const currentEmail = me.data?.user.email ?? '';
  const emailMatches = useMemo(
    () => Boolean(currentEmail && recipient && currentEmail.toLowerCase() === recipient.toLowerCase()),
    [currentEmail, recipient],
  );

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<SignFormValues>({
    resolver: zodResolver(signFormSchema),
    values: { signer_name: me.data?.user.name ?? '' },
  });

  if (!token) return <InvalidScreen />;
  if (view.isPending || me.isLoading) {
    return (
      <Container className="flex min-h-[50vh] items-center justify-center py-24">
        <Spinner />
      </Container>
    );
  }
  if (view.isError || !data || data.status === 'void' || data.status === 'expired') {
    return <InvalidScreen />;
  }

  // ── already signed: confirmation + the document ──
  if (data.status === 'signed') {
    return (
      <PageTransition>
        <Container className="max-w-2xl py-20">
          <FadeIn>
            <PageHeader
              eyebrow={t('sign.doctype')}
              title={t('sign.signed.title')}
              lede={t('sign.signed.body')}
            />
            {data.download_url && <SignedCopyDownload downloadUrl={data.download_url} />}
          </FadeIn>
          <FadeIn>
            <div className="mt-10">
              <AgreementDocument view={data} token={token} />
            </div>
          </FadeIn>
        </Container>
      </PageTransition>
    );
  }

  // ── status === 'sent' (signable) ──
  const goToLogin = () => {
    setPostLoginRedirect(`/sign?token=${token}`);
    navigate(`/login?email=${encodeURIComponent(recipient)}`);
  };

  const onSign = (values: SignFormValues) =>
    sign.mutate(values.signer_name, {
      onSuccess: () => toast.success(t('sign.success')),
      onError: (e: Error) => toast.error(e.message),
    });

  return (
    <PageTransition>
      <Container className="max-w-2xl py-20">
        <FadeIn>
          <AgreementDocument view={data} token={token} />
        </FadeIn>

        <FadeIn>
          {!me.data ? (
            <ActionPanel>
              <Heading as="h2" level={4}>
                {t('sign.notSignedIn.title')}
              </Heading>
              <Text variant="muted" size="sm" className="mt-2 leading-relaxed">
                {t('sign.notSignedIn.body', { email: recipient })}
              </Text>
              <Button className="mt-5" onClick={goToLogin}>
                {t('sign.notSignedIn.cta')}
              </Button>
            </ActionPanel>
          ) : !emailMatches ? (
            <ActionPanel>
              <Heading as="h2" level={4}>
                {t('sign.wrongEmail.title')}
              </Heading>
              <Text variant="muted" size="sm" className="mt-2 leading-relaxed">
                {t('sign.wrongEmail.body', { recipient, current: currentEmail })}
              </Text>
              <Button variant="secondary" className="mt-5 break-words" onClick={goToLogin}>
                {t('sign.wrongEmail.cta', { recipient })}
              </Button>
            </ActionPanel>
          ) : (
            <ActionPanel>
              <form onSubmit={handleSubmit(onSign)}>
                <FormSection
                  title={t('sign.action.title')}
                  footer={
                    <Button type="submit" size="lg" disabled={sign.isPending}>
                      {sign.isPending ? t('sign.signing') : t('sign.submit')}
                    </Button>
                  }
                >
                  <Input
                    id="signer_name"
                    label={t('sign.name.label')}
                    maxLength={120}
                    autoComplete="name"
                    error={errors.signer_name && t('sign.name.error')}
                    {...register('signer_name')}
                  />
                  <Text variant="muted" size="sm" className="leading-relaxed">
                    {t('sign.eidas.note')}
                  </Text>
                </FormSection>
              </form>
            </ActionPanel>
          )}
        </FadeIn>
      </Container>
    </PageTransition>
  );
}
