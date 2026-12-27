/** @fileoverview ProductHowItWorks — the one consistent "How it works" disclosure every product page carries.
 * A calm collapsed section (reusing Disclosure) holding the numbered steps and a few quiet notes (what it needs,
 * the honest limit, how a charge works). Skeleton furniture: identical treatment on every product, only the
 * content differs. The price always stays visible under the action button (RunCostLine), never only here. */
import { Disclosure, Text } from '@/shared/components/ui';

export function ProductHowItWorks({
  title,
  steps,
  notes,
  className,
}: {
  title: string;
  steps: string[];
  notes?: string[];
  className?: string;
}) {
  return (
    <Disclosure title={title} level={4} className={className}>
      <ol className="mt-6 space-y-5">
        {steps.map((step, i) => (
          <li key={i} className="flex gap-3">
            <span className="font-serif text-lg leading-none text-ink/30 tabular-nums">{i + 1}</span>
            <Text className="flex-1 leading-relaxed">{step}</Text>
          </li>
        ))}
      </ol>
      {notes && notes.length > 0 && (
        <div className="mt-7 space-y-2 border-t border-ink/10 pt-6">
          {notes.map((note, i) => (
            <Text key={i} variant="muted" size="sm" className="leading-relaxed">
              {note}
            </Text>
          ))}
        </div>
      )}
    </Disclosure>
  );
}
