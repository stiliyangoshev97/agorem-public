/** @fileoverview Operator Feedback inbox: client feedback + problem reports, newest first.
 *
 * A read-and-acknowledge inbox, not a conversation: the operator reads each note (verbatim, in the
 * client's own language) and marks it viewed. Filter by kind or unviewed; Load more for the rest. The
 * client message is rendered as plain text. Operator chrome is English (single-language, internal).
 */
import { useState } from 'react';
import { Button, Card, ChoiceToggle, Disclosure, LoadMore, PageHeader, Spinner, Text } from '@/shared/components/ui';
import { useFeedbackInbox, useMarkFeedbackViewed } from '../hooks/useAdmin';
import type { FeedbackFilter } from '../api/adminApi';
import type { FeedbackItem } from '../schemas/admin';

type KindFilter = 'all' | 'feedback' | 'problem';

const KIND_OPTIONS: { value: KindFilter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'feedback', label: 'Feedback' },
  { value: 'problem', label: 'Problems' },
];

export function AdminFeedbackPage() {
  const [kind, setKind] = useState<KindFilter>('all');
  const [unviewedOnly, setUnviewedOnly] = useState(false);

  const filter: FeedbackFilter = {
    ...(kind === 'all' ? {} : { kind }),
    ...(unviewedOnly ? { unviewed: true } : {}),
  };
  const inbox = useFeedbackInbox(filter);
  const items = (inbox.data?.pages ?? []).flatMap((p) => p.items);
  const unviewed = inbox.data?.pages[0]?.unviewed_count ?? 0;

  return (
    <div>
      <PageHeader
        eyebrow="Inbox"
        title="Feedback"
        level={2}
        lede="What clients say about the products, and what they report as broken. Read each note and mark it viewed. Replies go by email, outside the app."
      />

      <div className="mt-6 flex flex-wrap items-center gap-3">
        <ChoiceToggle options={KIND_OPTIONS} value={kind} onChange={setKind} ariaLabel="Filter by kind" />
        <button
          type="button"
          onClick={() => setUnviewedOnly((v) => !v)}
          className={`rounded-md px-3 py-1.5 text-sm transition-colors ${
            unviewedOnly ? 'bg-ink/[0.06] font-medium text-ink' : 'text-muted hover:bg-ink/[0.03] hover:text-ink'
          }`}
        >
          Unviewed only{unviewed > 0 ? ` (${unviewed})` : ''}
        </button>
      </div>

      <div className="mt-6 space-y-3">
        {inbox.isPending ? (
          <Spinner />
        ) : inbox.isError ? (
          <Text variant="muted">Could not load feedback.</Text>
        ) : items.length === 0 ? (
          <Text variant="muted">Nothing here yet.</Text>
        ) : (
          items.map((item) => <FeedbackCard key={item.id} item={item} />)
        )}
      </div>

      {inbox.hasNextPage && (
        <LoadMore
          onClick={() => void inbox.fetchNextPage()}
          loading={inbox.isFetchingNextPage}
          label="Load more"
        />
      )}
    </div>
  );
}

function FeedbackCard({ item }: { item: FeedbackItem }) {
  const mark = useMarkFeedbackViewed();
  const when = new Date(item.created_at).toLocaleString('en-GB', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });

  return (
    <Card padding="lg" className={item.viewed ? 'opacity-70' : ''}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <span
            className={`rounded-full px-2 py-0.5 text-xs font-medium ${
              item.kind === 'problem' ? 'bg-error/10 text-error' : 'bg-ink/[0.06] text-ink'
            }`}
          >
            {item.kind === 'problem' ? 'Problem' : 'Feedback'}
          </span>
          <Text className="font-medium">{item.product_title}</Text>
          {item.kind === 'feedback' && item.useful != null && (
            <span className="text-xs text-muted">{item.useful ? 'Useful: yes' : 'Useful: no'}</span>
          )}
          {!item.viewed && <span className="h-1.5 w-1.5 rounded-full bg-ink" aria-label="unviewed" />}
        </div>
        <Text variant="muted" size="sm">
          {when}
        </Text>
      </div>

      <Disclosure title={item.kind === 'problem' ? 'Report' : 'Message'} level={4} className="mt-3">
        <Text className="mt-3 whitespace-pre-wrap break-words leading-relaxed">{item.message}</Text>
      </Disclosure>

      <div className="mt-4 flex items-center justify-between gap-3">
        <Text variant="muted" size="sm" className="min-w-0 break-all">
          {item.client_email ?? 'unknown'}
        </Text>
        <Button
          variant="ghost"
          size="sm"
          className="shrink-0"
          disabled={mark.isPending}
          onClick={() => mark.mutate({ id: item.id, viewed: !item.viewed })}
        >
          {item.viewed ? 'Mark not viewed' : 'Mark viewed'}
        </Button>
      </div>
    </Card>
  );
}
