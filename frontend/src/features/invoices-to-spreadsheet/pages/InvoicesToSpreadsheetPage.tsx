/** @fileoverview Invoices to Spreadsheet owner page: open or create a stack, drop a batch (the one paid
 * step, confirmed before any charge), check the table, confirm into the running sheet, and download or
 * email it. Browsing is open; using it requires sign-in and an account with credits. */
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Button, Card, ConfirmModal, Container, Heading, Input, PageHeader, PageLoader, Section, Spinner, Text } from '@/shared/components/ui';
import { FadeIn, PageTransition } from '@/shared/components/motion';
import { WorkingState } from '@/shared/components/motion/WorkingState';
import { useTurnstile } from '@/shared/components/turnstile/useTurnstile';
import { useMe } from '@/features/auth/hooks/useAuth';
import { useProduct } from '@/features/products/hooks/useProducts';
import { ProductHowItWorks } from '@/features/products/components/ProductHowItWorks';
import { useRunGate } from '@/features/credits/hooks/useCredits';
import { RunGate } from '@/features/credits/components/RunGate';
import { RunCostLine } from '@/features/credits/components/RunCostLine';
import { FeedbackModal } from '@/features/feedback/components/FeedbackModal';
import { ReportProblemModal } from '@/features/feedback/components/ReportProblemModal';
import { INVOICES_TO_SPREADSHEET_SLUG } from '@/shared/lib/products';
import {
  useBatch,
  useCreateStack,
  useDeleteStack,
  useReadBatch,
  useRenameStack,
  useStack,
  useStacks,
  useValidateBatch,
} from '../hooks/useInvoicesToSpreadsheet';
import { ColumnDefiner } from '../components/ColumnDefiner';
import { InvoiceDropZone } from '../components/InvoiceDropZone';
import { ReviewTable } from '../components/ReviewTable';
import { RunningSheet } from '../components/RunningSheet';
import { StackColumnsBar } from '../components/StackColumnsBar';
import type { BatchValidate, ColumnInput } from '../schemas/invoicesToSpreadsheet';

/** Rough pace of one document through the reader; the working bar's estimate, never a promise. */
const SECONDS_PER_DOCUMENT = 6;

export function InvoicesToSpreadsheetPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const me = useMe();
  const isSignedIn = Boolean(me.data?.user);
  const product = useProduct(INVOICES_TO_SPREADSHEET_SLUG);

  if (product.isLoading) {
    return <PageLoader />;
  }
  if (product.isError || !product.data) {
    return (
      <Container className="max-w-2xl py-24 text-center">
        <Heading as="h1" level={2}>
          {t('products.notFound')}
        </Heading>
        <Button variant="secondary" className="mt-6" onClick={() => navigate('/products')}>
          {t('products.back')}
        </Button>
      </Container>
    );
  }

  const p = product.data;
  const readCredits = p.cost_credits ?? 0;

  return (
    <PageTransition>
      <Section surface="ink" className="py-12 sm:py-16" containerClassName="max-w-3xl">
        <FadeIn>
          <Link
            to="/products"
            className="text-sm text-cream/70 underline-offset-4 hover:text-cream hover:underline"
          >
            {t('products.back')}
          </Link>
          <PageHeader onDark className="mt-5" title={p.title} lede={p.what} />
        </FadeIn>
      </Section>

      <Section surface="cream" className="py-14 sm:py-20" containerClassName="max-w-3xl">
        {!p.runnable ? (
          <FadeIn>
            <Card padding="lg" className="shadow-soft">
              <Text>
                {p.notice ??
                  t(p.status === 'maintenance' ? 'invoices.maintenance' : 'invoices.comingSoon')}
              </Text>
            </Card>
          </FadeIn>
        ) : !isSignedIn ? (
          <div className="space-y-10">
            <FadeIn>
              <InvoicesHowItWorks readCredits={readCredits} />
            </FadeIn>
            <FadeIn>
              <GatedStackPreview onSignIn={() => navigate('/login')} />
            </FadeIn>
          </div>
        ) : (
          <StackApp readCredits={readCredits} />
        )}
      </Section>
    </PageTransition>
  );
}

function InvoicesHowItWorks({ readCredits }: { readCredits: number }) {
  const { t } = useTranslation();
  return (
    <ProductHowItWorks
      className="border-b border-ink/10 pb-8"
      title={t('invoices.how.title')}
      steps={[t('invoices.how.step1'), t('invoices.how.step2'), t('invoices.how.step3')]}
      notes={[t('invoices.how.note1'), t('invoices.how.note2'), t('invoices.how.charge', { count: readCredits })]}
    />
  );
}

function GatedStackPreview({ onSignIn }: { onSignIn: () => void }) {
  const { t } = useTranslation();
  const [name, setName] = useState('');
  const [, setColumns] = useState<ColumnInput[]>([]);
  return (
    <Card padding="lg" bleed className="sm:shadow-soft">
      <div className="space-y-6">
        <Input
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={120}
          placeholder={t('invoices.stacks.namePlaceholder')}
        />
        <div>
          <Text className="font-medium">{t('invoices.columns.defineTitle')}</Text>
          <Text variant="muted" size="sm" className="mt-1 max-w-2xl leading-relaxed">
            {t('invoices.columns.defineLede')}
          </Text>
          <div className="mt-4">
            <ColumnDefiner onChange={setColumns} max={60} />
          </div>
        </div>
        <Button className="w-full" size="lg" onClick={onSignIn}>
          {t('invoices.stacks.create')}
        </Button>
      </div>
    </Card>
  );
}

function StackApp({ readCredits }: { readCredits: number }) {
  const stacks = useStacks();
  const columnsMax = stacks.data?.caps.columns_max ?? 60;
  const [activeStackId, setActiveStackId] = useState<string | null>(null);
  if (activeStackId) {
    return (
      <StackView
        stackId={activeStackId}
        readCredits={readCredits}
        columnsMax={columnsMax}
        onBack={() => setActiveStackId(null)}
      />
    );
  }
  return <StacksList onOpen={setActiveStackId} columnsMax={columnsMax} readCredits={readCredits} />;
}

function StacksList({
  onOpen,
  columnsMax,
  readCredits,
}: {
  onOpen: (id: string) => void;
  columnsMax: number;
  readCredits: number;
}) {
  const { t, i18n } = useTranslation();
  const stacks = useStacks();
  const create = useCreateStack();
  const remove = useDeleteStack();
  const [name, setName] = useState('');
  const [columns, setColumns] = useState<ColumnInput[]>([]);
  const [pendingDelete, setPendingDelete] = useState<{ id: string; name: string } | null>(null);

  const columnsValid = columns.length > 0 && columns.every((c) => c.label.trim().length > 0);
  const canCreate = name.trim().length > 0 && columnsValid && !create.isPending;

  const handleCreate = () => {
    if (!canCreate) return;
    create.mutate({ name: name.trim(), columns }, { onSuccess: (res) => onOpen(res.stack.id) });
  };

  return (
    <div className="space-y-8">
      <InvoicesHowItWorks readCredits={readCredits} />

      <div>
        <Heading as="h2" level={3}>
          {t('invoices.stacks.title')}
        </Heading>
        <Text variant="muted" className="mt-2 max-w-2xl leading-relaxed">
          {t('invoices.stacks.lede')}
        </Text>
      </div>

      <Card padding="lg" bleed className="sm:shadow-soft">
        <div className="space-y-6">
          <Input
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={120}
            placeholder={t('invoices.stacks.namePlaceholder')}
          />
          <div>
            <Text className="font-medium">{t('invoices.columns.defineTitle')}</Text>
            <Text variant="muted" size="sm" className="mt-1 max-w-2xl leading-relaxed">
              {t('invoices.columns.defineLede')}
            </Text>
            <div className="mt-4">
              <ColumnDefiner onChange={setColumns} max={columnsMax} />
            </div>
          </div>
          <Button className="w-full" size="lg" onClick={handleCreate} disabled={!canCreate}>
            {t('invoices.stacks.create')}
          </Button>
        </div>
      </Card>

      {stacks.isLoading ? (
        <Spinner size="lg" />
      ) : (stacks.data?.stacks.length ?? 0) === 0 ? (
        <Text variant="muted">{t('invoices.stacks.empty')}</Text>
      ) : (
        <ul className="space-y-3">
          {stacks.data!.stacks.map((s) => (
            <li key={s.id}>
              <Card padding="md" className="flex items-center justify-between gap-4 shadow-soft">
                <button onClick={() => onOpen(s.id)} className="min-w-0 flex-1 text-left">
                  <Heading as="h3" level={4} className="truncate">
                    {s.name}
                  </Heading>
                  <Text variant="muted" size="sm" className="mt-1">
                    {t('invoices.stacks.rows', { count: s.rows_count })}
                    {' · '}
                    {t('invoices.stacks.columns', { count: s.columns_count })}
                    {' · '}
                    {new Date(s.updated_at).toLocaleDateString(i18n.language, {
                      year: 'numeric',
                      month: 'short',
                      day: 'numeric',
                    })}
                  </Text>
                </button>
                <div className="flex shrink-0 items-center gap-3">
                  <Button variant="secondary" onClick={() => onOpen(s.id)}>
                    {t('invoices.stacks.open')}
                  </Button>
                  <button
                    onClick={() => setPendingDelete({ id: s.id, name: s.name })}
                    className="text-xs text-muted underline-offset-4 hover:text-ink hover:underline"
                  >
                    {t('invoices.stacks.delete')}
                  </button>
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}

      <ConfirmModal
        open={pendingDelete !== null}
        title={t('invoices.stacks.deleteTitle')}
        body={t('invoices.stacks.deleteConfirm')}
        confirmLabel={t('invoices.stacks.delete')}
        cancelLabel={t('common.cancel')}
        tone="danger"
        loading={remove.isPending}
        onConfirm={() => {
          if (!pendingDelete) return;
          remove.mutate(pendingDelete.id, { onSettled: () => setPendingDelete(null) });
        }}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}

function StackView({
  stackId,
  readCredits,
  columnsMax,
  onBack,
}: {
  stackId: string;
  readCredits: number;
  columnsMax: number;
  onBack: () => void;
}) {
  const { t } = useTranslation();
  const stack = useStack(stackId);
  const rename = useRenameStack(stackId);
  const validate = useValidateBatch(stackId);
  const read = useReadBatch(stackId);
  const gate = useRunGate(readCredits);
  const turnstile = useTurnstile('invoices_read');

  const [pending, setPending] = useState<BatchValidate | null>(null);
  const [batchId, setBatchId] = useState<string | null>(null);
  // The document count is known BEFORE the read starts, so the working bar can be paced from its very first
  // frame. Deriving the estimate from the polled batch instead made the bar restart: `expectedSeconds` was
  // undefined until the first poll landed (unpaced trickle), then became a number (paced clock, starting at
  // zero), and the polled row count kept growing as multi-row statements finished, shrinking the fill again.
  const [readDocuments, setReadDocuments] = useState(1);
  const batch = useBatch(stackId, batchId);

  const startRead = async (bid: string, documents: number) => {
    // Wait for the invisible bot check; reading `token` here would send null before the widget solved.
    // The refusal is pre-charge, so no credit was ever at risk, but the owner saw a bare 403.
    const turnstileToken = await turnstile.getToken();
    if (turnstile.enabled && !turnstileToken) {
      toast.error(t('common.botCheck.unavailable'));
      return;
    }
    read.mutate(
      { batchId: bid, turnstileToken },
      {
        onSuccess: () => {
          setReadDocuments(documents);
          setBatchId(bid);
          setPending(null);
        },
        onSettled: () => turnstile.reset(),
      },
    );
  };

  const handleFiles = (files: File[]) => {
    validate.mutate(files, {
      onSuccess: (res) => {
        // One document goes straight to reading (no bill-shock card for a single read); a batch of more
        // than one, any rejected file, or insufficient credits shows the pre-read confirmation first.
        if (res.will_read_count === 1 && res.rejected.length === 0 && gate.canRun) {
          void startRead(res.batch_id, res.will_read_count);
        } else {
          setPending(res);
        }
      },
    });
  };

  const handleRead = () => {
    if (!pending) return;
    void startRead(pending.batch_id, pending.will_read_count);
  };

  // The sheet pages its rows: flatten the loaded pages, take metadata from the first page, and carry the
  // last page's has_more so RunningSheet shows "Load more" only while older rows remain.
  const firstStack = stack.data?.pages[0]?.stack;
  const lastStack = stack.data?.pages.at(-1)?.stack;
  const stackData = firstStack
    ? {
        ...firstStack,
        rows: stack.data?.pages.flatMap((p) => p.stack.rows) ?? [],
        has_more: lastStack?.has_more ?? false,
      }
    : undefined;
  const totalCost = pending ? pending.will_read_count * readCredits : 0;

  return (
    <div className="space-y-8">
      <div className="flex items-center justify-between gap-4">
        <button
          onClick={onBack}
          className="text-sm text-muted underline-offset-4 hover:text-ink hover:underline"
        >
          {t('invoices.stacks.back')}
        </button>
      </div>

      {stack.isLoading || !stackData ? (
        <Spinner size="lg" />
      ) : (
        <>
          <input
            key={stackData.id}
            defaultValue={stackData.name}
            maxLength={120}
            onBlur={(e) => {
              const next = e.target.value.trim();
              if (next && next !== stackData.name) rename.mutate(next);
            }}
            className="w-full rounded-md border border-transparent bg-transparent font-serif text-2xl text-ink hover:border-ink/15 focus:border-ink/30 focus:outline-none"
          />

          {/* the batch area sits ABOVE the running sheet and never replaces it: drop zone when idle, then
              the pre-read confirmation, the working state, or the review block as a batch moves through. */}
          {pending ? (
            <ReadConfirm
              pending={pending}
              totalCost={totalCost}
              canRun={gate.canRun}
              needs={gate.needs}
              isReading={read.isPending}
              onRead={handleRead}
              onCancel={() => setPending(null)}
            />
          ) : batchId ? (
            batch.data?.status === 'discarded' ? (
              <Card padding="lg" className="shadow-soft">
                <Text>{t('invoices.discarded.note')}</Text>
                <Button className="mt-5" variant="secondary" onClick={() => setBatchId(null)}>
                  {t('invoices.discarded.back')}
                </Button>
              </Card>
            ) : batch.data && batch.data.status === 'ready' ? (
              <ReviewTable
                stackId={stackId}
                batchId={batchId}
                review={batch.data}
                onDone={() => setBatchId(null)}
              />
            ) : (
              // A read just started; while the first poll loads (batch.data still empty) show the SAME
              // working state as the reading status, not a bare spinner, so the upload flows straight into
              // one continuous bar. The old left-aligned spinner flashed off-centre on mobile before the bar.
              <WorkingState
                steps={[
                  t('invoices.reading.steps.reading'),
                  t('invoices.reading.steps.pulling'),
                  t('invoices.reading.steps.building'),
                ]}
                expectedSeconds={Math.max(8, readDocuments * SECONDS_PER_DOCUMENT)}
              />
            )
          ) : (
            <div className="space-y-5">
              <StackColumnsBar
                stackId={stackId}
                template={stackData.template}
                columnsMax={columnsMax}
              />
              <div className="space-y-3">
                <InvoiceDropZone pending={validate.isPending} onFiles={handleFiles} />
                {readCredits > 0 && (
                  <RunCostLine className="text-center">
                    {t('invoices.drop.costLine', { count: readCredits })}
                  </RunCostLine>
                )}
              </div>
            </div>
          )}

          {/* the running sheet is always on screen, so a confirmed batch drops in beneath the rows already there */}
          <RunningSheet
            stack={stackData}
            onLoadMore={() => void stack.fetchNextPage()}
            loadingMore={stack.isFetchingNextPage}
          />

          {/* invisible Turnstile, mounted with the stack so the single-document fast path carries a token */}
          {turnstile.widget}

          <div className="flex justify-end gap-6">
            <FeedbackModal slug={INVOICES_TO_SPREADSHEET_SLUG} />
            <ReportProblemModal slug={INVOICES_TO_SPREADSHEET_SLUG} />
          </div>
        </>
      )}
    </div>
  );
}

function ReadConfirm({
  pending,
  totalCost,
  canRun,
  needs,
  isReading,
  onRead,
  onCancel,
}: {
  pending: BatchValidate;
  totalCost: number;
  canRun: boolean;
  needs: ReturnType<typeof useRunGate>['needs'];
  isReading: boolean;
  onRead: () => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const willRead = pending.will_read_count > 0;

  return (
    <Card padding="lg" className="shadow-soft">
      {willRead ? (
        <>
          <Heading as="h3" level={4}>
            {t('invoices.drop.confirmTitle')}
          </Heading>
          <Text className="mt-3">
            {t('invoices.drop.will', { count: pending.will_read_count, credits: totalCost })}
          </Text>
        </>
      ) : (
        <Text>{t('invoices.drop.noneAccepted')}</Text>
      )}

      {pending.rejected.length > 0 && (
        <div className="mt-4">
          <Text variant="muted" size="sm">
            {t('invoices.drop.rejected')}
          </Text>
          <ul className="mt-1 space-y-1">
            {pending.rejected.map((r, i) => (
              <li key={`${r.filename}-${i}`} className="break-words text-sm text-muted">
                {r.filename} ({reasonText(r.reason, t)})
              </li>
            ))}
          </ul>
        </div>
      )}

      {willRead && !canRun && needs ? (
        <div className="mt-6">
          <RunGate needs={needs} />
        </div>
      ) : (
        <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center sm:gap-4">
          {willRead && canRun && (
            <Button onClick={onRead} disabled={isReading}>
              {isReading ? t('invoices.reading.title') : t('invoices.drop.read')}
            </Button>
          )}
          <Button variant="secondary" onClick={onCancel}>
            {t('invoices.drop.cancel')}
          </Button>
        </div>
      )}
    </Card>
  );
}

function reasonText(reason: string, t: (k: string) => string): string {
  const key = `invoices.errors.${reason}`;
  const text = t(key);
  return text === key ? reason : text;
}
