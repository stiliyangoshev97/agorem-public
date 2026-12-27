/** @fileoverview The quiet "your documents" area: past readings (re-open is free) and signed documents
 * (download, or send the executed copy once, now or later). Kept out of the working flow so the scan/sign
 * screens stay one idea, one action. Each list is a collapsed-by-default `Disclosure` (the shared primitive)
 * with a visible count, so the archive never crowds the page; the load-more paging is unchanged inside each
 * panel. A document can be sent only once; an already-sent one shows "Sent". */
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Disclosure, LoadMore, Text } from '@/shared/components/ui';
import { downloadCredentialedFile } from '@/shared/api/download';
import { useDocuments, useEvaluations } from '../hooks/useAiAgreements';
import type { DocumentItem } from '../schemas/aiAgreements';
import { SendForm } from './SendForm';

function DownloadButton({ path, filename, className }: { path: string; filename: string; className: string }) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const onClick = async () => {
    if (busy) return;
    setBusy(true);
    try {
      await downloadCredentialedFile(path, filename);
    } catch {
      toast.error(t('aiagreements.documents.downloadError'));
    } finally {
      setBusy(false);
    }
  };
  return (
    <button type="button" onClick={onClick} disabled={busy} className={className}>
      {t('aiagreements.documents.download')}
    </button>
  );
}

const fmtDate = (iso: string) =>
  new Date(iso).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' });

const fmtDateTimeUtc = (iso: string) => {
  const d = new Date(iso);
  const date = d.toISOString().slice(0, 10);
  const time = d.toISOString().slice(11, 16);
  return `${date} ${time} UTC`;
};

function SignatureRecordPanel({ record, agreementId }: { record: NonNullable<DocumentItem['signature_record']>; agreementId: string }) {
  const { t } = useTranslation();
  return (
    <div className="mt-4 rounded-2xl border border-ink/10 bg-cream p-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <span aria-hidden className="h-px w-5 bg-ink/25" />
            <span className="font-sans text-[0.65rem] uppercase tracking-[0.18em] text-muted">
              {t('aiagreements.documents.recordEyebrow')}
            </span>
          </div>
          <Text className="mt-2 font-serif text-xl leading-tight">{t('aiagreements.documents.signatureRecord')}</Text>
        </div>
        <DownloadButton
          path={`/api/agreements/${agreementId}/certificate`}
          filename="signature-record.pdf"
          className="shrink-0 text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
        />
      </div>
      <dl className="mt-4 space-y-3 border-t border-ink/10 pt-4">
        <div>
          <dt className="font-sans text-[0.65rem] uppercase tracking-[0.12em] text-muted">
            {t('aiagreements.documents.recordSignedBy')}
          </dt>
          <dd className="break-words text-sm text-ink">{record.signer_name}</dd>
          <dd className="break-words text-xs text-muted">{record.signer_email}</dd>
        </div>
        <div>
          <dt className="font-sans text-[0.65rem] uppercase tracking-[0.12em] text-muted">
            {t('aiagreements.documents.recordDate')}
          </dt>
          <dd className="text-sm text-ink">{fmtDateTimeUtc(record.signed_at)}</dd>
        </div>
        <div>
          <dt className="font-sans text-[0.65rem] uppercase tracking-[0.12em] text-muted">
            {t('aiagreements.documents.recordFingerprint')}
          </dt>
          <dd className="break-all font-mono text-xs text-muted">{record.fingerprint}</dd>
        </div>
      </dl>
      <Text variant="muted" size="sm" className="mt-4 border-t border-ink/10 pt-4 leading-relaxed">
        {record.note}
      </Text>
    </div>
  );
}

function SentRecordPanel({ id, to, sentAt }: { id: string; to: string[]; sentAt: string | null }) {
  const { t } = useTranslation();
  return (
    <div id={id} className="mt-4 rounded-2xl border border-ink/10 bg-cream p-5">
      <Text className="font-serif text-xl leading-tight">{t('aiagreements.documents.sentRecipientsTitle')}</Text>
      <dl className="mt-4 space-y-3 border-t border-ink/10 pt-4">
        <div>
          <dt className="font-sans text-[0.65rem] uppercase tracking-[0.12em] text-muted">
            {t('aiagreements.documents.sentRecipientsLabel')}
          </dt>
          {to.map((addr) => (
            <dd key={addr} className="break-words text-sm text-ink">
              {addr}
            </dd>
          ))}
        </div>
        {sentAt && (
          <div>
            <dt className="font-sans text-[0.65rem] uppercase tracking-[0.12em] text-muted">
              {t('aiagreements.documents.recordDate')}
            </dt>
            <dd className="text-sm text-ink">{fmtDate(sentAt)}</dd>
          </div>
        )}
      </dl>
    </div>
  );
}

function SignedDocRow({ doc }: { doc: DocumentItem }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [recordOpen, setRecordOpen] = useState(false);
  const [sentOpen, setSentOpen] = useState(false);

  return (
    <li className="py-4">
      <div className="flex items-center justify-between gap-4">
        <div className="min-w-0">
          <Text className="truncate font-medium">{doc.filename || t('aiagreements.documents.untitled')}</Text>
          {doc.signed_at && (
            <Text variant="muted" size="sm">
              {fmtDate(doc.signed_at)}
            </Text>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-4">
          {doc.signature_record && (
            <button
              type="button"
              onClick={() => setRecordOpen((v) => !v)}
              className="text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
            >
              {t('aiagreements.documents.signatureRecord')}
            </button>
          )}
          {doc.download_url && (
            <DownloadButton
              path={doc.download_url}
              filename="agreement.pdf"
              className="text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
            />
          )}
          {!doc.sent && (
            <button
              type="button"
              onClick={() => setOpen((v) => !v)}
              className="text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
            >
              {t('aiagreements.documents.send')}
            </button>
          )}
          {doc.sent &&
            (doc.sent_to.length > 0 ? (
              <button
                type="button"
                onClick={() => setSentOpen((v) => !v)}
                aria-expanded={sentOpen}
                aria-controls={`sent-panel-${doc.agreement_id}`}
                className="text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
              >
                {t('aiagreements.documents.sent')}
              </button>
            ) : (
              <span className="text-sm text-muted">{t('aiagreements.documents.sent')}</span>
            ))}
        </div>
      </div>
      {recordOpen && doc.signature_record && (
        <SignatureRecordPanel record={doc.signature_record} agreementId={doc.agreement_id} />
      )}
      {sentOpen && doc.sent && doc.sent_to.length > 0 && (
        <SentRecordPanel id={`sent-panel-${doc.agreement_id}`} to={doc.sent_to} sentAt={doc.sent_at ?? null} />
      )}
      {open && !doc.sent && (
        <div className="mt-4 rounded-2xl border border-ink/10 bg-cream p-5">
          <SendForm agreementId={doc.agreement_id} onSent={() => setOpen(false)} />
        </div>
      )}
    </li>
  );
}

export function Documents({ onOpenReading }: { onOpenReading: (id: string) => void }) {
  const { t } = useTranslation();
  const evaluations = useEvaluations();
  const documents = useDocuments();

  const readings = (evaluations.data?.pages ?? []).flatMap((p) => p.evaluations);
  const signed = (documents.data?.pages ?? []).flatMap((p) => p.documents);
  if (readings.length === 0 && signed.length === 0) return null;

  return (
    <div className="mt-16 border-t border-ink/10">
      {readings.length > 0 && (
        <div className="border-b border-ink/10">
          <Disclosure
            title={t('aiagreements.documents.readings')}
            count={readings.length}
            hasMore={Boolean(evaluations.hasNextPage)}
            headerClassName="py-5"
          >
            <div className="pb-6">
              <ul className="divide-y divide-ink/10">
                {readings.map((r) => (
                  <li key={r.id} className="flex items-center justify-between gap-4 py-4">
                    <div className="min-w-0">
                      <Text className="truncate font-medium">{r.filename || t('aiagreements.documents.untitled')}</Text>
                      <Text variant="muted" size="sm">
                        {fmtDate(r.created_at)}
                        {r.signed ? ` · ${t('aiagreements.documents.signedBadge')}` : ''}
                      </Text>
                    </div>
                    <button
                      type="button"
                      onClick={() => onOpenReading(r.id)}
                      className="shrink-0 text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
                    >
                      {t('aiagreements.documents.open')}
                    </button>
                  </li>
                ))}
              </ul>
              {evaluations.hasNextPage && (
                <LoadMore
                  onClick={() => void evaluations.fetchNextPage()}
                  loading={evaluations.isFetchingNextPage}
                  label={t('common.loadMore')}
                />
              )}
            </div>
          </Disclosure>
        </div>
      )}

      {signed.length > 0 && (
        <div className="border-b border-ink/10">
          <Disclosure
            title={t('aiagreements.documents.documents')}
            count={signed.length}
            hasMore={Boolean(documents.hasNextPage)}
            headerClassName="py-5"
          >
            <div className="pb-6">
              <ul className="divide-y divide-ink/10">
                {signed.map((d) => (
                  <SignedDocRow key={d.agreement_id} doc={d} />
                ))}
              </ul>
              {documents.hasNextPage && (
                <LoadMore
                  onClick={() => void documents.fetchNextPage()}
                  loading={documents.isFetchingNextPage}
                  label={t('common.loadMore')}
                />
              )}
            </div>
          </Disclosure>
        </div>
      )}
    </div>
  );
}
