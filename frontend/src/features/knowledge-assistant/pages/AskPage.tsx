/** @fileoverview The public ask page (/ask/:token): no account. A live chat that answers from the owner's
 *  information. The visitor's message appears at once; the answer streams in word by word (text/event-stream)
 *  and the final de-dashed text replaces the streamed draft. The conversation lives only in this browser and
 *  is sent back to contextualise the next question; nothing is stored on our side. */
import { useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, Card, Heading, Input, Markdown, Spinner, Text } from '@/shared/components/ui';
import { Seo } from '@/shared/components/Seo';
import { Wordmark } from '@/shared/components/brand';
import { ApiError } from '@/shared/api/client';
import { useTurnstile } from '@/shared/components/turnstile/useTurnstile';
import { askRoomStream } from '../api/knowledgeAssistantApi';
import { useRoomMeta, useUnlock } from '../hooks/useKnowledgeAssistant';
import type { AskTurn } from '../schemas/knowledgeAssistant';

type ChatMessage = {
  id: number;
  role: 'visitor' | 'assistant';
  content: string;
  status: 'streaming' | 'done' | 'error';
};

function Shell({ children }: { children: React.ReactNode }) {
  const { t } = useTranslation();
  return (
    <div className="flex min-h-screen flex-col bg-cream text-ink">
      <Seo title="Knowledge Assistant | Agorem" noindex />
      <header className="mx-auto w-full max-w-2xl px-6 py-6">
        <Wordmark />
      </header>
      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col px-6 pb-4">{children}</main>
      <footer className="mx-auto w-full max-w-2xl px-6 pb-6">
        <Text variant="muted" size="sm">
          {t('ka.ask.footer')}
        </Text>
      </footer>
    </div>
  );
}

export function AskPage() {
  const { token = '' } = useParams();
  const { t } = useTranslation();
  const meta = useRoomMeta(token);
  const [roomPass, setRoomPass] = useState<string | null>(null);
  const [suggested, setSuggested] = useState<string[]>([]);

  if (meta.isLoading) {
    return (
      <Shell>
        <div className="flex flex-1 items-center justify-center py-20">
          <Spinner size="lg" />
        </div>
      </Shell>
    );
  }
  if (meta.isError || !meta.data) {
    return (
      <Shell>
        <Card padding="lg" className="mt-10 shadow-soft">
          <Text>{t('ka.ask.notFound')}</Text>
        </Card>
      </Shell>
    );
  }

  const data = meta.data;
  const needsUnlock = data.password_required && !roomPass;
  const effectiveSuggested = suggested.length ? suggested : data.suggested_questions;

  return (
    <Shell>
      {needsUnlock ? (
        <UnlockGate
          token={token}
          onUnlocked={(pass, qs) => {
            setRoomPass(pass);
            setSuggested(qs);
          }}
        />
      ) : !data.available ? (
        <Card padding="lg" className="mt-10 shadow-soft">
          <Text>{t('ka.ask.unavailable')}</Text>
        </Card>
      ) : (
        <Chat
          token={token}
          roomPass={roomPass}
          suggested={effectiveSuggested}
          onLocked={() => setRoomPass(null)}
        />
      )}
    </Shell>
  );
}

function UnlockGate({
  token,
  onUnlocked,
}: {
  token: string;
  onUnlocked: (roomPass: string, suggested: string[]) => void;
}) {
  const { t } = useTranslation();
  const turnstile = useTurnstile('knowledge_unlock');
  const unlock = useUnlock(token);
  const [password, setPassword] = useState('');

  const submit = async () => {
    if (!password.trim()) return;
    // Wait for the invisible bot check; reading `token` here would send null before the widget solved.
    const turnstileToken = await turnstile.getToken();
    if (turnstile.enabled && !turnstileToken) {
      toast.error(t('common.botCheck.unavailable'));
      return;
    }
    unlock.mutate(
      { password, turnstileToken },
      {
        onSuccess: (res) => onUnlocked(res.room_pass, res.suggested_questions),
        onError: () => undefined,
        onSettled: () => turnstile.reset(),
      },
    );
  };

  return (
    <Card padding="lg" className="mt-10 shadow-soft">
      <Heading as="h1" level={3}>
        {t('ka.unlock.title')}
      </Heading>
      <Text variant="muted" className="mt-2">
        {t('ka.unlock.lede')}
      </Text>
      <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-start">
        <div className="flex-1">
          <Input
            type="password"
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && void submit()}
            placeholder={t('ka.unlock.placeholder')}
            error={unlock.isError ? t('ka.unlock.wrong') : undefined}
          />
        </div>
        <Button onClick={submit} disabled={unlock.isPending || turnstile.solving || !password.trim()} className="shrink-0">
          {t('ka.unlock.submit')}
        </Button>
      </div>
      {turnstile.widget}
    </Card>
  );
}

function Chat({
  token,
  roomPass,
  suggested,
  onLocked,
}: {
  token: string;
  roomPass: string | null;
  suggested: string[];
  onLocked: () => void;
}) {
  const { t } = useTranslation();
  const turnstile = useTurnstile('knowledge_ask');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [pending, setPending] = useState(false);
  const nextId = useRef(1);
  const pinnedRef = useRef(true);

  // Follow the conversation like a chat app: keep the newest message in view as the answer streams in,
  // but stop the moment the visitor scrolls up to re-read, so we never yank them back to the bottom.
  useEffect(() => {
    const onScroll = () => {
      pinnedRef.current =
        window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 140;
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    if (pinnedRef.current) window.scrollTo({ top: document.documentElement.scrollHeight });
  }, [messages]);

  const send = async (raw: string) => {
    const question = raw.trim();
    if (!question || pending) return;

    // Wait for the invisible bot check BEFORE the chat bubbles are pushed and the box is cleared, so a
    // check that could not run leaves the asker's question exactly where they typed it.
    const turnstileToken = await turnstile.getToken();
    if (turnstile.enabled && !turnstileToken) {
      toast.error(t('common.botCheck.unavailable'));
      return;
    }
    setInput('');
    pinnedRef.current = true; // sending a question always re-pins us to the live end of the chat

    const history: AskTurn[] = messages
      .filter((m) => m.status === 'done')
      .map((m) => ({ role: m.role === 'visitor' ? 'asker' : 'assistant', content: m.content }));

    const assistantId = nextId.current + 1;
    setMessages((prev) => [
      ...prev,
      { id: nextId.current, role: 'visitor', content: question, status: 'done' },
      { id: assistantId, role: 'assistant', content: '', status: 'streaming' },
    ]);
    nextId.current += 2;
    setPending(true);

    const patch = (id: number, fields: Partial<ChatMessage>) =>
      setMessages((prev) => prev.map((m) => (m.id === id ? { ...m, ...fields } : m)));

    try {
      const done = await askRoomStream(
        { token, question, history, roomPass, turnstileToken },
        (delta) =>
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + delta } : m)),
          ),
      );
      patch(assistantId, { content: done.answer, status: 'done' });
    } catch (e) {
      if (e instanceof ApiError && e.code === 'room_locked') {
        patch(assistantId, { content: t('ka.ask.relock'), status: 'error' });
        onLocked();
      } else {
        patch(assistantId, { content: t('ka.ask.error'), status: 'error' });
      }
    } finally {
      setPending(false);
      turnstile.reset();
    }
  };

  const empty = messages.length === 0;

  return (
    <div className="flex flex-1 flex-col">
      <div className="flex-1">
        {empty ? (
          <div className="pt-6">
            <Heading as="h1" level={3}>
              {t('ka.ask.greeting')}
            </Heading>
            {suggested.length > 0 && (
              <div className="mt-6">
                <Text variant="muted" size="sm">
                  {t('ka.ask.suggestedLabel')}
                </Text>
                <div className="mt-3 flex flex-wrap gap-2">
                  {suggested.map((q, i) => (
                    <button
                      key={i}
                      onClick={() => send(q)}
                      disabled={pending || turnstile.solving}
                      className="max-w-full break-words rounded-md border border-ink/15 px-4 py-2 text-sm text-ink/80 transition-colors hover:border-ink/40 hover:text-ink disabled:opacity-50"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-5 pt-4">
            {messages.map((m) => (
              <Message key={m.id} message={m} />
            ))}
          </div>
        )}
      </div>

      <div className="sticky bottom-0 mt-6 bg-cream pt-3">
        <div className="flex items-start gap-3">
          <div className="flex-1">
            <Input
              maxLength={1000}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && send(input)}
              placeholder={t('ka.ask.placeholder')}
              disabled={pending}
              aria-label={t('ka.ask.placeholder')}
            />
          </div>
          <Button onClick={() => send(input)} disabled={pending || turnstile.solving || !input.trim()} className="shrink-0">
            {t('ka.ask.send')}
          </Button>
        </div>
        {turnstile.widget}
      </div>
    </div>
  );
}

function Message({ message }: { message: ChatMessage }) {
  if (message.role === 'visitor') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-ink px-4 py-2.5 text-cream">
          <p className="whitespace-pre-wrap break-words font-sans leading-relaxed">{message.content}</p>
        </div>
      </div>
    );
  }

  const streamingEmpty = message.status === 'streaming' && !message.content;
  return (
    <div className="flex justify-start">
      <div className="max-w-[85%] rounded-2xl rounded-bl-sm bg-sand/60 px-4 py-2.5 text-ink">
        {streamingEmpty ? (
          <TypingDots />
        ) : (
          <div className="break-words leading-relaxed [&_p]:my-0 [&_p+p]:mt-2.5">
            <Markdown>{message.content || ' '}</Markdown>
          </div>
        )}
      </div>
    </div>
  );
}

function TypingDots() {
  const { t } = useTranslation();
  return (
    <span className="flex items-center gap-1 py-1.5" role="status" aria-label={t('ka.ask.answering')}>
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="h-1.5 w-1.5 animate-pulse rounded-full bg-ink/40 motion-reduce:animate-none"
          style={{ animationDelay: `${i * 200}ms` }}
        />
      ))}
    </span>
  );
}
