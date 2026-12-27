/** @fileoverview Operator leads: the people who finished the diagnostic, grouped by client (email).
 * The list (left) is one card per client; the sticky detail (right) shows that client's diagnostics, each
 * opening to the answers, the report, a simple Contacted toggle, and one editable private note. The fit
 * verdict is never shown here. Internal English chrome; lead content is shown verbatim.
 */
import { useEffect, useState } from 'react';
import {
  Button,
  Card,
  ChoiceToggle,
  ConfirmModal,
  LoadMore,
  Markdown,
  PageHeader,
  Spinner,
  Text,
  Textarea,
} from '@/shared/components/ui';
import { useDeleteLead, useLead, useLeads, useUpdateLead } from '../hooks/useAdmin';
import type { ClientSummary, LeadDetail } from '../schemas/admin';

function fmt(iso?: string | null) {
  return iso ? new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '';
}

function plural(n: number, word: string) {
  return `${n} ${word}${n === 1 ? '' : 's'}`;
}

function ContactedBadge({ contacted }: { contacted: boolean }) {
  return contacted ? (
    <span className="inline-flex shrink-0 items-center rounded-full bg-ink px-2.5 py-0.5 text-xs font-sans text-cream">
      Contacted
    </span>
  ) : (
    <span className="inline-flex shrink-0 items-center rounded-full border border-ink/15 px-2.5 py-0.5 text-xs font-sans text-muted">
      Not contacted
    </span>
  );
}

/** A flagged diagnostic: the moderation screen judged it possibly illegal. The verdict stays hidden; this
 * only surfaces the flag so the operator can find and review it (the alert email points here). */
function FlaggedBadge() {
  return (
    <span className="inline-flex shrink-0 items-center rounded-full border border-error/30 bg-error/[0.06] px-2.5 py-0.5 text-xs font-sans text-error">
      Flagged
    </span>
  );
}

/** The opened diagnostic: the answers, the report, the Contacted toggle, the editable note, and erase. */
export function DiagnosticDetail({ sessionId }: { sessionId: string }) {
  const detail = useLead(sessionId);
  const update = useUpdateLead(sessionId);
  const remove = useDeleteLead();
  const [notes, setNotes] = useState('');
  const [showReport, setShowReport] = useState(false);
  const [showTranscript, setShowTranscript] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const serverNotes = detail.data?.notes ?? '';
  useEffect(() => {
    setNotes(serverNotes);
  }, [sessionId, serverNotes]);

  if (detail.isPending) return <div className="py-6"><Spinner /></div>;
  if (!detail.data) return <Text variant="muted" className="py-4">Could not load this diagnostic.</Text>;
  const d: LeadDetail = detail.data;
  const topics = (d.session.shared_memory?.topics ?? {}) as Record<string, unknown>;
  const topicEntries = Object.entries(topics).filter(([, v]) => v != null && String(v).trim() !== '');
  const dirty = notes.trim() !== serverNotes.trim();

  const saveNotes = () => {
    const trimmed = notes.trim();
    if (trimmed !== serverNotes.trim()) {
      update.mutate({ notes: trimmed });
      setNotes(trimmed);
    }
  };

  return (
    <div className="space-y-6">
      {/* flagged notice (only when the moderation screen flagged this diagnostic) */}
      {d.session.flagged && (
        <div className="rounded-xl border border-error/25 bg-error/[0.06] p-4">
          <Text size="sm" className="text-error">
            This diagnostic was flagged by the moderation screen as possibly illegal or abusive. Review it
            and take action if needed.
          </Text>
        </div>
      )}

      {/* contacted */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Text size="sm" variant="muted">Have you emailed them about this diagnostic?</Text>
        <ChoiceToggle
          ariaLabel="Contacted by email"
          value={d.contacted ? 'yes' : 'no'}
          onChange={(v) => update.mutate({ contacted: v === 'yes' })}
          options={[
            { value: 'no', label: 'Not contacted' },
            { value: 'yes', label: 'Contacted' },
          ]}
        />
      </div>

      {/* the answers */}
      <div>
        <Text className="text-xs uppercase tracking-wide text-muted">What they told us</Text>
        {topicEntries.length > 0 ? (
          <dl className="mt-3 space-y-3">
            {topicEntries.map(([k, v]) => (
              <div key={k}>
                <dt className="text-xs uppercase tracking-wide text-muted">{k.replace(/_/g, ' ')}</dt>
                <dd className="mt-0.5 leading-relaxed text-ink">{String(v)}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <Text variant="muted" size="sm" className="mt-2">No business picture was captured.</Text>
        )}
        {d.session.wish_box && (
          <div className="mt-4 rounded-xl bg-ink/[0.03] p-4">
            <Text className="text-xs uppercase tracking-wide text-muted">Their wish</Text>
            <Text size="sm" className="mt-1 leading-relaxed">{d.session.wish_box}</Text>
          </div>
        )}
      </div>

      {/* your note */}
      <div>
        <Textarea
          id={`notes-${sessionId}`}
          label="Your private note"
          maxLength={4000}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          onBlur={saveNotes}
          placeholder="A reminder for yourself. Only you ever see this."
          rows={3}
        />
        {dirty && (
          <Button variant="secondary" size="sm" className="mt-2" disabled={update.isPending} onClick={saveNotes}>
            Save note
          </Button>
        )}
      </div>

      {/* the report + transcript, quiet by default */}
      {(d.session.report_md || d.session.transcript.length > 0) && (
        <div className="border-t border-ink/10 pt-4">
          <div className="flex flex-wrap gap-2">
            {d.session.report_md && (
              <Button variant="ghost" size="sm" className="-ml-3" onClick={() => setShowReport((v) => !v)}>
                {showReport ? 'Hide report' : 'Show the report they received'}
              </Button>
            )}
            {d.session.transcript.length > 0 && (
              <Button variant="ghost" size="sm" onClick={() => setShowTranscript((v) => !v)}>
                {showTranscript ? 'Hide transcript' : 'Show transcript'}
              </Button>
            )}
          </div>
          {showReport && d.session.report_md && (
            <div className="mt-4 border-t border-ink/10 pt-4"><Markdown>{d.session.report_md}</Markdown></div>
          )}
          {showTranscript && d.session.transcript.length > 0 && (
            <div className="mt-4 space-y-2">
              {d.session.transcript.map((m) => (
                <div key={m.sequence} className="text-sm leading-relaxed">
                  <span className="text-muted">{m.role}: </span>
                  <span className="whitespace-pre-wrap text-ink/90">{m.content}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* erase */}
      <div className="border-t border-ink/10 pt-4">
        <Button variant="ghost" size="sm" className="-ml-3 text-error hover:bg-error/5" onClick={() => setConfirmDelete(true)}>
          Erase this diagnostic
        </Button>
        <Text variant="muted" size="sm" className="mt-1">
          Permanently erases this diagnostic, its answers, and its report. This is the operator side of erasure by request.
        </Text>
        <ConfirmModal
          open={confirmDelete}
          tone="danger"
          title="Erase this diagnostic?"
          body="This permanently erases this diagnostic, its answers, and its report. It cannot be undone."
          confirmLabel="Erase"
          cancelLabel="Cancel"
          loading={remove.isPending}
          onConfirm={() => {
            remove.mutate(sessionId);
            setConfirmDelete(false);
          }}
          onCancel={() => setConfirmDelete(false)}
        />
      </div>
    </div>
  );
}

/** The selected client: a header, then their diagnostics as an accordion (one open at a time). */
function ClientPane({ client }: { client: ClientSummary }) {
  const [openSession, setOpenSession] = useState<string | null>(client.diagnostics[0]?.session_id ?? null);
  useEffect(() => {
    setOpenSession(client.diagnostics[0]?.session_id ?? null);
  }, [client.email]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="space-y-5">
      <div>
        <Text size="lg" className="break-all font-medium">{client.email}</Text>
        <Text variant="muted" size="sm" className="mt-1">
          {plural(client.diagnostic_count, 'diagnostic')} · {client.contacted_count} contacted · latest {fmt(client.latest_at)}
        </Text>
      </div>

      <ul className="space-y-3">
        {client.diagnostics.map((dg, i) => {
          const open = openSession === dg.session_id;
          const number = client.diagnostic_count - i; // diagnostics are newest-first; the oldest is #1
          return (
            <li key={dg.session_id}>
              <Card padding="md" className={open ? 'border-ink/30' : undefined}>
                <button
                  className="flex w-full items-center justify-between gap-3 text-left"
                  onClick={() => setOpenSession(open ? null : dg.session_id)}
                >
                  <span>
                    <Text className="font-medium">Diagnostic {number}</Text>
                    <Text variant="muted" size="sm" className="mt-0.5">{fmt(dg.created_at)}</Text>
                  </span>
                  <span className="flex shrink-0 items-center gap-2">
                    {dg.flagged && <FlaggedBadge />}
                    <ContactedBadge contacted={dg.contacted} />
                  </span>
                </button>
                {open && (
                  <div className="mt-5 border-t border-ink/10 pt-5">
                    <DiagnosticDetail sessionId={dg.session_id} />
                  </div>
                )}
              </Card>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function ClientCard({ client, selected, onSelect }: { client: ClientSummary; selected: boolean; onSelect: () => void }) {
  return (
    <button
      onClick={onSelect}
      className={`w-full rounded-2xl border p-4 text-left transition-colors ${
        selected ? 'border-ink/40 bg-ink/[0.04]' : 'border-ink/10 hover:border-ink/25'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <Text className="break-all font-medium">{client.email}</Text>
        {client.flagged_count > 0 && <FlaggedBadge />}
      </div>
      <Text variant="muted" className="mt-1.5 line-clamp-2 text-sm leading-relaxed">{client.business_label}</Text>
      <Text variant="muted" className="mt-2 text-xs">
        {plural(client.diagnostic_count, 'diagnostic')} · {client.contacted_count} contacted · {fmt(client.latest_at)}
      </Text>
    </button>
  );
}

export function AdminLeadsPage() {
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const leads = useLeads(flaggedOnly);
  const [selectedEmail, setSelectedEmail] = useState<string | null>(null);
  const clients = leads.data?.pages.flatMap((p) => p.clients) ?? [];
  const selected = clients.find((c) => c.email.toLowerCase() === selectedEmail?.toLowerCase()) ?? null;

  return (
    <div>
      <PageHeader
        eyebrow="Pipeline"
        title="Leads"
        level={2}
        lede="The people who finished the diagnostic and left an email, grouped by client, newest first."
      />

      <div className="mt-6">
        <ChoiceToggle
          ariaLabel="Filter leads"
          value={flaggedOnly ? 'flagged' : 'all'}
          onChange={(v) => {
            setFlaggedOnly(v === 'flagged');
            setSelectedEmail(null);
          }}
          options={[
            { value: 'all', label: 'All' },
            { value: 'flagged', label: 'Flagged' },
          ]}
        />
      </div>

      <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-[24rem_1fr] lg:items-start">
        <div>
          {leads.isPending ? (
            <Spinner />
          ) : clients.length === 0 ? (
            <Text variant="muted">
              {flaggedOnly
                ? 'No flagged diagnostics.'
                : 'No leads yet. When someone finishes the diagnostic, they appear here.'}
            </Text>
          ) : (
            <>
              <ul className="space-y-2.5">
                {clients.map((c) => (
                  <li key={c.email}>
                    <ClientCard
                      client={c}
                      selected={selected?.email === c.email}
                      onSelect={() => setSelectedEmail(c.email)}
                    />
                  </li>
                ))}
              </ul>
              {leads.hasNextPage && (
                <LoadMore
                  onClick={() => leads.fetchNextPage()}
                  loading={leads.isFetchingNextPage}
                  label="Load more"
                />
              )}
            </>
          )}
        </div>

        <div className="lg:sticky lg:top-8">
          {selected ? (
            <ClientPane client={selected} />
          ) : (
            <Card padding="lg" className="flex min-h-[12rem] items-center justify-center">
              <Text variant="muted">Select a client to see their diagnostics.</Text>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
