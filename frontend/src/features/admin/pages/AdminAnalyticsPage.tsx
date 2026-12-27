/** @fileoverview Operator analytics: revenue (recurring vs one-time), top-ups, consumption, per-product
 * runs, active accounts over a window. Read-only figures that reconcile to what credits + products recorded.
 * (The "Active in window" figure is period activity, NOT the subscriber count, which lives in /admin/accounts.)
 */
import { useState } from 'react';
import { Card, Heading, Input, PageHeader, Spinner, Text } from '@/shared/components/ui';
import { useAnalytics } from '../hooks/useAdmin';

function daysAgo(n: number): string {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return d.toISOString().slice(0, 10);
}

function Figure({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <Card padding="lg">
      <Text variant="muted" size="sm">{label}</Text>
      <Text className="mt-1.5 font-serif text-3xl text-ink">{value}</Text>
      {sub && <Text variant="muted" size="sm" className="mt-1.5">{sub}</Text>}
    </Card>
  );
}

export function AdminAnalyticsPage() {
  const [from, setFrom] = useState(daysAgo(30));
  const [to, setTo] = useState(daysAgo(0));
  const analytics = useAnalytics(`${from}T00:00:00Z`, `${to}T23:59:59Z`);
  const d = analytics.data;

  return (
    <div>
      <PageHeader eyebrow="Revenue & usage" title="Analytics" level={2} />

      <div className="mt-8 grid max-w-md grid-cols-2 gap-4">
        <Input id="from" type="date" label="From" value={from} max={to} onChange={(e) => setFrom(e.target.value)} />
        <Input id="to" type="date" label="To" value={to} min={from} onChange={(e) => setTo(e.target.value)} />
      </div>

      {analytics.isPending ? (
        <div className="mt-8"><Spinner /></div>
      ) : !d ? (
        <Text variant="muted" className="mt-8">Could not load analytics.</Text>
      ) : (
        <>
          <div className="mt-8 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            <Figure
              label="Revenue"
              value={`€${(d.revenue_cents / 100).toFixed(2)}`}
              sub={`€${(d.revenue_subscriptions_cents / 100).toFixed(2)} recurring · €${(d.revenue_topups_cents / 100).toFixed(2)} one-time`}
            />
            <Figure label="Top-ups" value={`${d.topups.count}`} sub={`${d.topups.credits_total} credits`} />
            <Figure label="Credits consumed" value={`${d.consumption.credits_total}`} />
            <Figure
              label="Active in window"
              value={`${d.active_users}`}
              sub="Ran a product or moved credits in this period"
            />
          </div>

          <Card padding="lg" className="mt-8">
            <Heading as="h3" level={4}>Product runs</Heading>
            <Text variant="muted" size="sm" className="mt-0.5">
              How many times clients ran a product (for example an Understand and Sign reading) in this window, grouped by outcome.
            </Text>
            {d.runs.length === 0 ? (
              <Text variant="muted" size="sm" className="mt-4">No one has run a product in this window yet.</Text>
            ) : (
              <ul className="mt-4 space-y-1.5 text-sm">
                {d.runs.map((r, i) => (
                  <li key={i} className="text-ink/90">
                    <span className="text-muted">{r.status}: </span>{r.count}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
