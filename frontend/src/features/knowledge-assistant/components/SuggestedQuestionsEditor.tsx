/** @fileoverview Owner-curated suggested questions: edit, show/hide, remove, add your own (max 6).
 *  Collapsed behind a Disclosure so it never crowds the page; each row reads as a writing line, not a
 *  form field, and visibility is a quiet text control, not a switch. Only the shown ones reach visitors.
 *  Saving replaces the whole list (free, no AI). */
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, Disclosure, Input, Text } from '@/shared/components/ui';
import { cn } from '@/shared/lib/cn';
import { useUpdateSuggestedQuestions } from '../hooks/useKnowledgeAssistant';
import type { SuggestedQuestion } from '../schemas/knowledgeAssistant';

const MAX = 6;
const TEXT_MAX = 160;
// Reads as plain text in the divided list; an underline appears only while you are editing it.
const LINE_INPUT =
  'h-9 rounded-none border-0 bg-transparent px-0 focus-visible:ring-0 focus:border-b focus:border-ink/40';
const QUIET_LINK = 'shrink-0 text-sm text-muted underline-offset-4 hover:text-ink hover:underline';

const norm = (list: SuggestedQuestion[]) =>
  JSON.stringify(list.map((q) => ({ text: q.text.trim(), active: q.active })));

export function SuggestedQuestionsEditor({ value }: { value: SuggestedQuestion[] }) {
  const { t } = useTranslation();
  const save = useUpdateSuggestedQuestions();
  const [draft, setDraft] = useState<SuggestedQuestion[]>(value);
  const [adding, setAdding] = useState('');
  const lastServer = useRef(norm(value));

  // Re-sync the draft whenever the server value changes (e.g. after a successful save).
  useEffect(() => {
    const next = norm(value);
    if (next !== lastServer.current) {
      lastServer.current = next;
      setDraft(value);
    }
  }, [value]);

  const dirty = norm(draft) !== lastServer.current;
  const cleaned = draft.map((q) => ({ ...q, text: q.text.trim() })).filter((q) => q.text);

  const setText = (i: number, text: string) =>
    setDraft((d) => d.map((q, j) => (j === i ? { ...q, text: text.slice(0, TEXT_MAX) } : q)));
  const toggle = (i: number) =>
    setDraft((d) => d.map((q, j) => (j === i ? { ...q, active: !q.active } : q)));
  const remove = (i: number) => setDraft((d) => d.filter((_, j) => j !== i));
  const add = () => {
    const text = adding.trim().slice(0, TEXT_MAX);
    if (!text || draft.length >= MAX) return;
    setDraft((d) => [...d, { text, active: true }]);
    setAdding('');
  };

  return (
    <section className="mt-10 border-t border-ink/10 pt-10">
      <Disclosure title={t('ka.suggested.title')} count={draft.length} level={4}>
        <Text variant="muted" size="sm" className="mt-3 max-w-prose">
          {t('ka.suggested.note')}
        </Text>

        {draft.length > 0 && (
          <ul className="mt-6 divide-y divide-ink/10 border-y border-ink/10">
            {draft.map((q, i) => (
              <li key={i} className="flex items-center gap-4 py-2.5">
                <div className={cn('min-w-0 flex-1', !q.active && 'opacity-45')}>
                  <Input
                    value={q.text}
                    onChange={(e) => setText(i, e.target.value)}
                    maxLength={TEXT_MAX}
                    showCount={false}
                    aria-label={t('ka.suggested.questionLabel', { n: i + 1 })}
                    className={LINE_INPUT}
                  />
                </div>
                <button type="button" onClick={() => toggle(i)} className={QUIET_LINK}>
                  {q.active ? t('ka.suggested.hide') : t('ka.suggested.show')}
                </button>
                <button type="button" onClick={() => remove(i)} className={QUIET_LINK}>
                  {t('ka.suggested.removeOne')}
                </button>
              </li>
            ))}
          </ul>
        )}

        {draft.length === 0 && (
          <Text variant="muted" size="sm" className="mt-6">
            {t('ka.suggested.emptyHint')}
          </Text>
        )}

        {draft.length < MAX ? (
          <div className="mt-5">
            <div className="flex items-center gap-4">
              <div className="min-w-0 flex-1">
                <Input
                  value={adding}
                  onChange={(e) => setAdding(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), add())}
                  maxLength={TEXT_MAX}
                  showCount={false}
                  placeholder={t('ka.suggested.addPlaceholder')}
                  className={LINE_INPUT}
                />
              </div>
              <Button variant="ghost" size="sm" onClick={add} disabled={!adding.trim()} className="shrink-0">
                {t('ka.suggested.add')}
              </Button>
            </div>
            <Text variant="muted" size="sm" className="mt-2">
              {t('ka.suggested.remaining', { count: MAX - draft.length })}
            </Text>
          </div>
        ) : (
          <Text variant="muted" size="sm" className="mt-5">
            {t('ka.suggested.full', { max: MAX })}
          </Text>
        )}

        <div className="mt-8 flex items-center gap-4">
          <Button onClick={() => save.mutate(cleaned)} disabled={!dirty || save.isPending}>
            {save.isPending ? t('ka.suggested.saving') : t('ka.suggested.save')}
          </Button>
          {dirty && !save.isPending && (
            <Text variant="muted" size="sm">
              {t('ka.suggested.unsaved')}
            </Text>
          )}
        </div>
      </Disclosure>
    </section>
  );
}
