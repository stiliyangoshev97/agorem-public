/** @fileoverview The shareable link (copy / regenerate) and the optional, rotatable room password. */
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, ConfirmModal, Heading, Input, Text } from '@/shared/components/ui';
import { useRegenerateLink, useSetPassword } from '../hooks/useKnowledgeAssistant';
import type { AssistantView } from '../schemas/knowledgeAssistant';

/** The one width both the link and the password field share, so the two rows read as a pair. */
const FIELD_WIDTH = 'w-full sm:w-[28rem]';

/** How many trailing characters of the link stay visible. The token tail is what changes on regenerate. */
const TAIL_CHARS = 10;

/**
 * The share link, middle-truncated: the head ellipsises, the tail is pinned, so the owner always sees
 * both where the link starts and the token characters that change when he makes a new one.
 *
 * It is a display, not an input: the visible text is deliberately incomplete, so selecting it would copy
 * a wrong URL. Selection is off and the full URL reaches assistive tech and the tooltip; Copy link is the
 * only way to take it.
 */
function ShareLinkField({ url }: { url: string }) {
  const cut = Math.max(0, url.length - TAIL_CHARS);
  return (
    <div
      title={url}
      className={`${FIELD_WIDTH} flex h-10 select-none items-center rounded-md border border-ink/20 bg-cream px-3 font-mono text-sm text-ink`}
    >
      <span className="sr-only">{url}</span>
      <span aria-hidden className="min-w-0 truncate">
        {url.slice(0, cut)}
      </span>
      <span aria-hidden className="shrink-0">
        {url.slice(cut)}
      </span>
    </div>
  );
}

export function RoomControls({ assistant }: { assistant: AssistantView }) {
  const { t } = useTranslation();
  const setPassword = useSetPassword();
  const regenerate = useRegenerateLink();
  const [password, setPwd] = useState('');
  const [editing, setEditing] = useState(false);
  const [confirmRegen, setConfirmRegen] = useState(false);

  const copyLink = () => {
    void navigator.clipboard?.writeText(assistant.share_url).then(() => toast.success(t('ka.share.copied')));
  };

  const savePassword = () => {
    if (!password.trim()) return;
    setPassword.mutate(password, {
      onSuccess: () => {
        setPwd('');
        setEditing(false);
      },
    });
  };

  return (
    <>
      {/* Share link */}
      <section className="mt-10 border-t border-ink/10 pt-10">
        <Heading as="h2" level={4}>
          {t('ka.share.title')}
        </Heading>
        <Text variant="muted" size="sm" className="mt-2">
          {t('ka.share.note')}
        </Text>
        <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center">
          <ShareLinkField url={assistant.share_url} />
          <Button variant="secondary" onClick={copyLink} className="w-full shrink-0 sm:w-auto">
            {t('ka.share.copy')}
          </Button>
        </div>
        <button
          onClick={() => setConfirmRegen(true)}
          className="mt-4 text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
        >
          {t('ka.share.regenerate')}
        </button>
      </section>

      {/* Room password */}
      <section className="mt-10 border-t border-ink/10 pt-10">
        <Heading as="h2" level={4}>
          {t('ka.password.title')}
        </Heading>
        <Text variant="muted" size="sm" className="mt-2">
          {assistant.password_set ? t('ka.password.on') : t('ka.password.off')}
        </Text>

        {editing ? (
          <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className={FIELD_WIDTH}>
              <Input
                type="password"
                maxLength={128}
                showCount={false}
                aria-label={t('ka.password.title')}
                value={password}
                onChange={(e) => setPwd(e.target.value)}
                placeholder={t('ka.password.placeholder')}
              />
            </div>
            <div className="flex shrink-0 gap-3">
              <Button onClick={savePassword} disabled={setPassword.isPending || !password.trim()}>
                {t('ka.password.save')}
              </Button>
              <Button variant="ghost" onClick={() => { setEditing(false); setPwd(''); }}>
                {t('common.cancel')}
              </Button>
            </div>
          </div>
        ) : (
          <div className="mt-4 flex flex-wrap gap-3">
            <Button variant="secondary" onClick={() => setEditing(true)}>
              {assistant.password_set ? t('ka.password.change') : t('ka.password.set')}
            </Button>
            {assistant.password_set && (
              <Button variant="ghost" onClick={() => setPassword.mutate(null)} disabled={setPassword.isPending}>
                {t('ka.password.clear')}
              </Button>
            )}
          </div>
        )}
        <Text variant="muted" size="sm" className="mt-4">
          {t('ka.password.note')}
        </Text>
      </section>

      <ConfirmModal
        open={confirmRegen}
        title={t('ka.share.regenerateConfirm')}
        body={t('ka.share.regenerateConfirmBody')}
        confirmLabel={t('ka.share.regenerate')}
        cancelLabel={t('common.cancel')}
        tone="danger"
        loading={regenerate.isPending}
        onConfirm={() => regenerate.mutate(undefined, { onSettled: () => setConfirmRegen(false) })}
        onCancel={() => setConfirmRegen(false)}
      />
    </>
  );
}
