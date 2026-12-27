/** @fileoverview Renders one contract evaluation as a real document: an ink verdict masthead (the calm,
 * Pyramid-first conclusion) over a measure-capped cream body holding the four axes and the grounded
 * component breakdown (each finding quoting the owner's own clause), then the disclaimer. The masthead
 * is the document's one dark moment, so the reading reads as a designed document, not a cream wall.
 *
 * Clause excerpts are the verbatim evidence the grounding rests on; they are rendered as PLAIN TEXT
 * (React escapes them), never as markdown or HTML. The agent's prose passed the server voice gate. Each
 * component shows ONE chip (its red-flag label when present, otherwise its status), and the per-clause
 * questions live inline next to their finding (there is no repeated aggregate list).
 *
 * The reading is the masthead conclusion over a point-by-point list of the contract's sections. Each section
 * is a collapsible row; a row carries a specific, closed-set concern phrase ("One sided indemnity") only
 * when the agent grounded a named red flag, and nothing otherwise. The phrase IS the flag: no badge, no
 * mark, no colour, no score. The eye catches the few rows that carry a phrase; the rest are quiet names,
 * each one tap from its full finding. The abstract axes scorecard was cut (it read as jargon for a signer).
 */
import { useId, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { useTranslation } from 'react-i18next';
import { Button, Card, DocumentSheet, Heading, Text } from '@/shared/components/ui';
import { cn } from '@/shared/lib/cn';
import type { EvaluationResult as Result } from '../schemas/aiAgreements';

const EASE_CALM = [0.25, 0.46, 0.45, 0.94] as const;

// The flag IS the concern. A row shows a specific, closed-set red-flag label ("One sided indemnity",
// "Renews on its own") when the agent grounded one, and NOTHING otherwise: no generic verdict word, no
// mark, no colour, no symbol. The contrast between the few rows that carry a concrete phrase and the many
// that do not is the entire signal. If a concern cannot be named from the closed set, the row stays a quiet
// name and the full finding is one tap away. Good news is never marked.
function FlagWord({ children }: { children: string }) {
  return <span className="font-sans text-sm font-medium text-ink">{children}</span>;
}

/** One point-by-point finding as a collapsible row: the label + badge stay visible; the detail opens on tap. */
function PointItem({ component: c }: { component: Result['components'][number] }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const reduce = useReducedMotion();
  const panelId = useId();

  const word = c.red_flag_label || '';

  const hasDetail = Boolean(c.finding || c.clause_excerpt || c.why_it_matters || c.suggested_question);

  if (!hasDetail) {
    return (
      <div className="flex flex-col gap-1 rounded-2xl border border-ink/10 bg-cream p-5 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
        <span className="font-sans font-medium text-ink">{c.label}</span>
        {word && <FlagWord>{word}</FlagWord>}
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-ink/10 bg-cream">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-controls={panelId}
        className="group flex w-full items-center justify-between gap-3 p-5 text-left"
      >
        <span className="flex min-w-0 flex-1 flex-col gap-1 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
          <span className="font-sans font-medium text-ink">{c.label}</span>
          {word && <FlagWord>{word}</FlagWord>}
        </span>
        <svg
          aria-hidden
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.5}
          className={cn(
            'h-4 w-4 shrink-0 text-ink/40 transition-transform duration-300 group-hover:text-ink/70 motion-reduce:transition-none',
            open && 'rotate-180',
          )}
        >
          <path d="m6 9 6 6 6-6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            key="panel"
            id={panelId}
            initial={reduce ? false : { height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={reduce ? { opacity: 0 } : { height: 0, opacity: 0 }}
            transition={{ duration: reduce ? 0 : 0.3, ease: EASE_CALM }}
            style={{ overflow: 'hidden' }}
          >
            <div className="px-5 pb-5">
              {c.finding && <Text className="leading-relaxed">{c.finding}</Text>}
              {c.clause_excerpt && (
                <blockquote className="mt-3 border-l-2 border-ink/20 pl-4 font-serif text-ink/80 italic">
                  {/* verbatim evidence, rendered as plain text */}
                  <span className="whitespace-pre-wrap break-words">{c.clause_excerpt}</span>
                </blockquote>
              )}
              {c.why_it_matters && (
                <Text variant="muted" size="sm" className="mt-3 leading-relaxed">
                  {c.why_it_matters}
                </Text>
              )}
              {c.suggested_question && (
                <div className="mt-4 rounded-md bg-ink/[0.035] px-4 py-3">
                  <p className="font-sans text-[11px] font-semibold uppercase tracking-[0.14em] text-muted">
                    {t('aiagreements.result.ask')}
                  </p>
                  <Text size="sm" className="mt-1.5 leading-relaxed">
                    {c.suggested_question}
                  </Text>
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export function EvaluationResult({
  result,
  onSignThis,
}: {
  result: Result;
  onSignThis?: () => void;
}) {
  const { t } = useTranslation();

  if (result.declined) {
    // A decline gives no reading and no interpretation, so it carries no legal-advice disclaimer: the
    // honest "this is not a contract" message is the whole response. (Older stored declines may still have
    // the field populated, so we never render it on a decline regardless of what the result holds.)
    return (
      <Card padding="lg" className="shadow-soft">
        <Heading as="h2" level={4}>
          {result.headline || t('aiagreements.result.declined')}
        </Heading>
      </Card>
    );
  }

  const band = result.overall_band ?? 'several_points_to_review';

  const header = (
    <div className="bg-ink px-6 py-9 sm:px-10 sm:py-11">
      <div className="flex items-center gap-3.5">
        <span aria-hidden className="h-px w-8 bg-cream/25" />
        <span className="font-sans text-sm uppercase tracking-[0.2em] text-cream/60">
          {t('aiagreements.result.evaluation')}
        </span>
      </div>
      <Heading as="h2" level={3} className="mt-5 text-cream">
        {result.headline || t(`aiagreements.band.${band}`, band)}
      </Heading>
      {result.plain_summary && (
        <Text className="mt-4 leading-relaxed text-cream/80">{result.plain_summary}</Text>
      )}
    </div>
  );

  const body = (
    <div className="max-w-2xl">
      {result.escalation_note && (
        <Text className="mb-8 leading-relaxed">{result.escalation_note}</Text>
      )}

      {result.components.length > 0 && (
        <div className="space-y-4">
          <Heading as="h3" level={4}>
            {t('aiagreements.result.breakdown')}
          </Heading>
          <div className="space-y-3">
            {result.components.map((c) => (
              <PointItem key={c.component} component={c} />
            ))}
          </div>
        </div>
      )}

      {result.missing_or_worth_adding.length > 0 && (
        <div className="mt-8 border-t border-ink/10 pt-8">
          <Heading as="h3" level={4}>
            {t('aiagreements.result.worthAdding')}
          </Heading>
          <ul className="mt-4 space-y-2">
            {result.missing_or_worth_adding.map((m, i) => (
              <li key={i}>
                <Text className="font-medium">{m.clause_type}</Text>
                {m.why_it_matters && (
                  <Text variant="muted" size="sm" className="leading-relaxed">
                    {m.why_it_matters}
                  </Text>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {onSignThis && (
        <div className="mt-8 border-t border-ink/10 pt-8">
          <Button onClick={onSignThis}>{t('aiagreements.result.signThis')}</Button>
        </div>
      )}

      {result.not_legal_advice && (
        <Text variant="muted" size="sm" className="mt-8 border-t border-ink/10 pt-6 leading-relaxed">
          {result.not_legal_advice}
        </Text>
      )}
    </div>
  );

  return <DocumentSheet header={header}>{body}</DocumentSheet>;
}
