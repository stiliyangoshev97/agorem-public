/** @fileoverview Operator product lifecycle control: set a product's status, edit the beta tester
 *  allowlist, write the client-visible coming-soon and maintenance messages, and open the product to
 *  test it. Content and price are authored in code; this page never touches them. */
import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Button, Card, PageHeader, Select, Spinner, Text, Textarea } from '@/shared/components/ui';
import { UNDERSTAND_AND_SIGN_SLUG, UNDERSTAND_AND_SIGN_PATH } from '@/shared/lib/products';
import { useAdminProduct, useUpdateAdminProduct } from '../hooks/useAdmin';
import { messageText } from '../schemas/admin';
import { ProductStatusBadge } from '../components/ProductStatusBadge';

const STATUS_OPTIONS = [
  { value: 'draft', label: 'Draft (invisible to clients)' },
  { value: 'coming_soon', label: 'Coming soon (visible, not runnable)' },
  { value: 'beta', label: 'Beta (only allowlisted testers)' },
  { value: 'live', label: 'Live (runnable by everyone)' },
  { value: 'maintenance', label: 'Maintenance (paused, shows a reason)' },
];

export function AdminProductDetailPage() {
  const { slug = '' } = useParams();
  const detail = useAdminProduct(slug);
  const update = useUpdateAdminProduct(slug);

  const [status, setStatus] = useState('live');
  const [betaText, setBetaText] = useState('');
  const [comingSoonEn, setComingSoonEn] = useState('');
  const [maintenanceEn, setMaintenanceEn] = useState('');

  useEffect(() => {
    const d = detail.data;
    if (!d) return;
    setStatus(d.status);
    setBetaText((d.beta_emails ?? []).join('\n'));
    setComingSoonEn(messageText(d.coming_soon_message));
    setMaintenanceEn(messageText(d.maintenance_message));
  }, [detail.data]);

  if (detail.isPending) {
    return <Spinner />;
  }
  if (detail.isError || !detail.data) {
    return (
      <div>
        <Link to="/admin/products" className="text-sm text-muted underline-offset-4 hover:text-ink hover:underline">
          ← All products
        </Link>
        <Text variant="muted" className="mt-6">
          Could not load this product.
        </Text>
      </div>
    );
  }

  const d = detail.data;
  const testHref = slug === UNDERSTAND_AND_SIGN_SLUG ? UNDERSTAND_AND_SIGN_PATH : `/products/${slug}`;

  const handleSave = () => {
    const beta_emails = betaText
      .split(/[\n,]/)
      .map((e) => e.trim())
      .filter(Boolean);
    update.mutate({
      status,
      beta_emails,
      coming_soon_message: { en: comingSoonEn },
      maintenance_message: { en: maintenanceEn },
    });
  };

  return (
    <div>
      <Link to="/admin/products" className="text-sm text-muted underline-offset-4 hover:text-ink hover:underline">
        ← All products
      </Link>
      <PageHeader className="mt-4" eyebrow={d.slug} title={d.title || d.slug} level={2} lede={d.what} />

      <div className="mt-8 space-y-5">
        {/* Status */}
        <Card padding="lg">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Text className="font-medium">Status</Text>
            <ProductStatusBadge status={d.status} />
          </div>
          <Text variant="muted" size="sm" className="mt-0.5">
            Controls who can see and run this product. The change is live immediately, with no deploy. After
            moving a product to or from Live, run Recompute matches in Settings so reports include it.
          </Text>
          <div className="mt-4 max-w-md">
            <Select value={status} onChange={setStatus} options={STATUS_OPTIONS} ariaLabel="Product status" />
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-4 text-sm">
            <a
              href={testHref}
              target="_blank"
              rel="noreferrer"
              className="text-ink underline-offset-4 hover:underline"
            >
              Open and test this product →
            </a>
            <Text variant="muted" size="sm">
              {d.cost_credits} credits per run · charged to whoever runs it, including you.
            </Text>
          </div>
        </Card>

        {/* Beta testers */}
        <Card padding="lg">
          <Text className="font-medium">Beta testers</Text>
          <Text variant="muted" size="sm" className="mt-0.5">
            One email per line. These accounts can run the product while its status is Beta; everyone else
            sees it as coming soon. Ignored for other statuses.
          </Text>
          <Textarea
            id="beta-emails"
            className="mt-4"
            rows={5}
            value={betaText}
            onChange={(e) => setBetaText(e.target.value)}
            placeholder={'tester@example.com\nanother@example.com'}
          />
        </Card>

        {/* Client messages */}
        <Card padding="lg">
          <Text className="font-medium">Client messages</Text>
          <Text variant="muted" size="sm" className="mt-0.5">
            What clients read when the product is not runnable. Leave a field empty to use the calm default.
          </Text>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <Textarea
              id="coming-soon-en"
              label="Coming soon"
              rows={3}
              maxLength={500}
              value={comingSoonEn}
              onChange={(e) => setComingSoonEn(e.target.value)}
            />
            <Textarea
              id="maintenance-en"
              label="Maintenance reason"
              rows={3}
              maxLength={500}
              value={maintenanceEn}
              onChange={(e) => setMaintenanceEn(e.target.value)}
            />
          </div>
        </Card>

        <div className="flex justify-end">
          <Button onClick={handleSave} disabled={update.isPending}>
            {update.isPending ? 'Saving…' : 'Save changes'}
          </Button>
        </div>
      </div>
    </div>
  );
}
