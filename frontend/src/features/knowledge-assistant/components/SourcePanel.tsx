/** @fileoverview Drop-in sources: add a PDF / Word doc / pasted text (paid embed), list them, remove one. */
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, Card, ConfirmModal, Disclosure, FileField, Heading, Text, Textarea } from '@/shared/components/ui';
import { WorkingState } from '@/shared/components/motion';
import { RunCostLine } from '@/features/credits/components/RunCostLine';
import { useTurnstile } from '@/shared/components/turnstile/useTurnstile';
import { useAddSource, useRemoveSource, useSources } from '../hooks/useKnowledgeAssistant';
import type { CapsView, CostsView } from '../schemas/knowledgeAssistant';

const ACCEPT =
  '.pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document';

export function SourcePanel({ caps, costs }: { caps: CapsView; costs: CostsView }) {
  const { t } = useTranslation();
  // Only the size is shown up front, in the drop box itself (like Understand and Sign); the "split it into
  // smaller files" guidance appears solely on the over-cap rejection, not as a standing instruction.
  const mb = Math.round(caps.source_max_bytes / 1_048_576);
  const turnstile = useTurnstile('knowledge_embed');
  const add = useAddSource();
  const remove = useRemoveSource();
  const sources = useSources();
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState('');
  const [confirmId, setConfirmId] = useState<string | null>(null);

  const handleAdd = async () => {
    if (!file && !text.trim()) {
      toast.error(t('ka.errors.empty_source'));
      return;
    }
    if (file && file.size === 0) {
      toast.error(t('ka.errors.no_text_layer'));
      return;
    }
    // Wait for the invisible bot check; reading `token` here would send null before the widget solved.
    const turnstileToken = await turnstile.getToken();
    if (turnstile.enabled && !turnstileToken) {
      toast.error(t('common.botCheck.unavailable'));
      return;
    }
    add.mutate(
      { file, text: file ? null : text.trim(), turnstileToken },
      {
        // Clear the inputs ONLY on success. An over-limit or failed add keeps the owner's typed text in
        // place so they can shorten it and try again; the error toast tells them to add it in smaller pieces.
        onSuccess: (res) => {
          setFile(null);
          setText('');
          toast.success(t('ka.sources.charged', { count: res.charged_credits }));
        },
        onSettled: () => turnstile.reset(),
      },
    );
  };

  const items = sources.data?.sources ?? [];

  return (
    <Card padding="lg" bleed className="sm:shadow-soft">
      <Heading as="h2" level={4}>
        {t('ka.sources.title')}
      </Heading>

      {add.isPending ? (
        <WorkingState
          steps={[
            file ? t('ka.sources.steps.checking') : t('ka.sources.steps.checkingText'),
            t('ka.sources.steps.embedding'),
            t('ka.sources.steps.finishing'),
          ]}
        />
      ) : (
        <>
          <div className="mt-6 space-y-4">
            <FileField
              id="ka-source-file"
              accept={ACCEPT}
              hint={t('ka.sources.dropHint', { mb })}
              selectedName={file?.name ?? null}
              onSelect={(f) => {
                setFile(f);
                setText('');
              }}
            />
            {!file && (
              <Textarea
                label={t('ka.sources.pasteLabel')}
                rows={5}
                maxLength={caps.paste_max_chars}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder={t('ka.sources.pastePlaceholder')}
              />
            )}
            {turnstile.widget}
            <div className="space-y-3">
              <Button className="w-full" size="lg" onClick={handleAdd} disabled={turnstile.solving || (!file && !text.trim())}>
                {t('ka.sources.add')}
              </Button>
              <RunCostLine className="text-center">
                {t('ka.sources.costLine', {
                  source: costs.source_credits,
                  answer: costs.question_credits,
                })}
              </RunCostLine>
            </div>
          </div>

          <div className="mt-8 border-t border-ink/10 pt-6">
            {items.length === 0 ? (
              <Text variant="muted">{t('ka.sources.empty')}</Text>
            ) : (
              <Disclosure title={t('ka.sources.listTitle')} count={items.length}>
                <ul className="mt-5 divide-y divide-ink/10">
                  {items.map((src) => (
                    <li key={src.id} className="flex items-center justify-between gap-4 py-3">
                      <div className="min-w-0">
                        <Text className="truncate">
                          {src.filename ?? (src.kind === 'text' ? t('ka.sources.textLabel') : t('ka.sources.pasteLabel'))}
                        </Text>
                        <Text variant="muted" size="sm">
                          {t('ka.sources.chars', { count: src.chars })}
                        </Text>
                      </div>
                      <button
                        onClick={() => setConfirmId(src.id)}
                        className="shrink-0 text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
                      >
                        {t('ka.sources.remove')}
                      </button>
                    </li>
                  ))}
                </ul>
              </Disclosure>
            )}
          </div>
        </>
      )}

      <ConfirmModal
        open={confirmId !== null}
        title={t('ka.sources.removeConfirm')}
        body={t('ka.sources.removeConfirmBody')}
        confirmLabel={t('ka.sources.remove')}
        cancelLabel={t('common.cancel')}
        tone="danger"
        loading={remove.isPending}
        onConfirm={() => {
          if (confirmId)
            remove.mutate(confirmId, { onSettled: () => setConfirmId(null) });
        }}
        onCancel={() => setConfirmId(null)}
      />
    </Card>
  );
}
