/** @fileoverview Operator Accounts: the true state of the account base.
 *
 * Five point-in-time figures (total users, active subscriptions, unsubscribed, blocked, deleted), then a
 * searchable, status-filterable, paginated list of every account where the operator blocks or unblocks
 * anyone directly (reusing the moderation actions). The figures are current state, not a date window.
 * The operator's own account is included (marked, never blockable). Operator chrome is English (internal).
 */
import { useEffect, useState } from 'react';
import {
  Button,
  Card,
  ChoiceToggle,
  ConfirmModal,
  Input,
  LoadMore,
  PageHeader,
  Spinner,
  Text,
} from '@/shared/components/ui';
import {
  useAccountMetrics,
  useAccounts,
  useDeactivateUser,
  useReactivateUser,
} from '../hooks/useAdmin';
import type { AccountSummary } from '../schemas/admin';

type AccountStatus = 'all' | 'active' | 'blocked';

const STATUS_OPTIONS: { value: AccountStatus; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'active', label: 'Active' },
  { value: 'blocked', label: 'Blocked' },
];

const SUB_LABEL: Record<string, string> = {
  active: 'Subscribed',
  past_due: 'Subscribed (past due)',
  canceled: 'Cancelled',
  incomplete: 'Incomplete',
  none: 'No subscription',
};

function Figure({ label, value }: { label: string; value: number }) {
  return (
    <Card padding="lg">
      <Text variant="muted" size="sm">
        {label}
      </Text>
      <Text className="mt-1.5 font-serif text-3xl text-ink">{value.toLocaleString('en-GB')}</Text>
    </Card>
  );
}

export function AdminAccountsPage() {
  const [query, setQuery] = useState('');
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState<AccountStatus>('all');
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query.trim()), 300);
    return () => clearTimeout(timer);
  }, [query]);

  const metrics = useAccountMetrics();
  const accounts = useAccounts(search, status);
  const rows = (accounts.data?.pages ?? []).flatMap((p) => p.accounts);
  const m = metrics.data;

  return (
    <div>
      <PageHeader
        eyebrow="Account base"
        title="Accounts"
        level={2}
        lede="Who your users really are, right now. The figures are point-in-time, not a date window. Filter and search the list, and block or unblock anyone from it."
      />

      {metrics.isPending ? (
        <div className="mt-8">
          <Spinner />
        </div>
      ) : !m ? (
        <Text variant="muted" className="mt-8">
          Could not load the figures.
        </Text>
      ) : (
        <div className="mt-8 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
          <Figure label="Total users" value={m.total_users} />
          <Figure label="Active subscriptions" value={m.active_subscriptions} />
          <Figure label="Unsubscribed" value={m.unsubscribed_users} />
          <Figure label="Blocked" value={m.blocked_accounts} />
          <Figure label="Deleted" value={m.deleted_accounts} />
        </div>
      )}

      <div className="mt-10 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="w-full sm:max-w-xs">
          <Input
            id="account-search"
            label="Search by email"
            placeholder="name@example.com"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <ChoiceToggle
          options={STATUS_OPTIONS}
          value={status}
          onChange={setStatus}
          ariaLabel="Filter accounts by status"
        />
      </div>

      <div className="mt-6 space-y-3">
        {accounts.isPending ? (
          <Spinner />
        ) : accounts.isError ? (
          <Text variant="muted">Could not load accounts.</Text>
        ) : rows.length === 0 ? (
          <Text variant="muted">
            {search ? 'No account matches that email.' : 'No accounts here.'}
          </Text>
        ) : (
          rows.map((account) => <AccountRow key={account.user_id} account={account} />)
        )}
      </div>

      {accounts.hasNextPage && (
        <LoadMore
          onClick={() => void accounts.fetchNextPage()}
          loading={accounts.isFetchingNextPage}
          label="Load more"
        />
      )}
    </div>
  );
}

function fmtDate(value: string | null | undefined): string {
  if (!value) return 'never';
  return new Date(value).toLocaleDateString('en-GB', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}

function AccountRow({ account }: { account: AccountSummary }) {
  const [confirming, setConfirming] = useState(false);
  const deactivate = useDeactivateUser();
  const reactivate = useReactivateUser();
  const busy = deactivate.isPending || reactivate.isPending;
  const blocked = !account.is_active;

  const handleConfirm = () => {
    const action = blocked ? reactivate : deactivate;
    action.mutate({ user_id: account.user_id }, { onSuccess: () => setConfirming(false) });
  };

  return (
    <Card padding="lg" className={blocked ? 'opacity-70' : ''}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <Text className="truncate font-medium">{account.email}</Text>
            {account.is_operator && (
              <span className="rounded-full bg-ink/[0.06] px-2 py-0.5 text-xs font-medium text-ink">
                Operator
              </span>
            )}
            {blocked && (
              <span className="rounded-full bg-error/10 px-2 py-0.5 text-xs font-medium text-error">
                Blocked
              </span>
            )}
          </div>
          <Text variant="muted" size="sm" className="mt-1">
            {account.name ? `${account.name} · ` : ''}
            {SUB_LABEL[account.subscription_status] ?? account.subscription_status} · Joined{' '}
            {fmtDate(account.created_at)} · Last seen {fmtDate(account.last_login_at)}
          </Text>
        </div>
        {!account.is_operator && (
          <Button
            variant={blocked ? 'secondary' : 'ghost'}
            size="sm"
            disabled={busy}
            onClick={() => setConfirming(true)}
          >
            {blocked ? 'Unblock' : 'Block'}
          </Button>
        )}
      </div>

      <ConfirmModal
        open={confirming}
        title={blocked ? 'Unblock this account?' : 'Block this account?'}
        body={
          blocked
            ? `${account.email} will be able to sign in and use the products again.`
            : `${account.email} will be signed out of every request and any active subscription will be cancelled.`
        }
        confirmLabel={blocked ? 'Unblock' : 'Block'}
        cancelLabel="Cancel"
        tone={blocked ? 'default' : 'danger'}
        loading={busy}
        onConfirm={handleConfirm}
        onCancel={() => setConfirming(false)}
      />
    </Card>
  );
}
