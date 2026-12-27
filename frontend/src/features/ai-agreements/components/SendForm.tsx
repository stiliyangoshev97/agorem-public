/** @fileoverview The one-time "email this signed document" form: up to ten recipients, sent once. Reused
 * by the post-sign DonePanel and the "send later" reveal in the documents list. The backend enforces both
 * the one-time send (409 already_sent) and the ten-recipient cap; this form keeps the owner inside them. */
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, Input, Text } from '@/shared/components/ui';
import { useSend } from '../hooks/useAiAgreements';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const MAX_RECIPIENTS = 10;

export function SendForm({ agreementId, onSent }: { agreementId: string; onSent?: (count: number) => void }) {
  const { t } = useTranslation();
  const send = useSend(agreementId);
  const [emails, setEmails] = useState<string[]>(['']);

  const setEmail = (i: number, value: string) => setEmails((rows) => rows.map((e, j) => (j === i ? value : e)));
  const addRow = () => setEmails((rows) => (rows.length >= MAX_RECIPIENTS ? rows : [...rows, '']));
  const removeRow = (i: number) => setEmails((rows) => rows.filter((_, j) => j !== i));

  const handleSend = () => {
    const cleaned = [...new Set(emails.map((e) => e.trim().toLowerCase()).filter(Boolean))];
    if (cleaned.length === 0 || !cleaned.every((e) => EMAIL_RE.test(e))) {
      toast.error(t('aiagreements.done.recipientError'));
      return;
    }
    if (cleaned.length > MAX_RECIPIENTS) {
      toast.error(t('aiagreements.done.tooMany'));
      return;
    }
    send.mutate(cleaned, { onSuccess: (res) => onSent?.(res.sent) });
  };

  return (
    <div>
      <div className="space-y-3">
        {emails.map((email, i) => (
          <div key={i} className="flex items-center gap-3">
            <div className="min-w-0 flex-1">
              <Input
                id={`ai-agreements-recipient-${agreementId}-${i}`}
                type="email"
                maxLength={254}
                showCount={false}
                value={email}
                onChange={(e) => setEmail(i, e.target.value)}
                placeholder={t('aiagreements.done.recipientPlaceholder')}
              />
            </div>
            {emails.length > 1 && (
              <button
                type="button"
                onClick={() => removeRow(i)}
                className="shrink-0 text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
              >
                {t('aiagreements.done.remove')}
              </button>
            )}
          </div>
        ))}
      </div>

      {emails.length < MAX_RECIPIENTS && (
        <button
          type="button"
          onClick={addRow}
          className="mt-3 text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
        >
          {t('aiagreements.done.addRecipient')}
        </button>
      )}

      <div className="mt-6">
        <Button variant="secondary" onClick={handleSend} disabled={send.isPending}>
          {send.isPending ? t('aiagreements.done.sending') : t('aiagreements.done.send')}
        </Button>
        <Text variant="muted" size="sm" className="mt-2">
          {t('aiagreements.done.limitNote')}
        </Text>
      </div>
    </div>
  );
}
