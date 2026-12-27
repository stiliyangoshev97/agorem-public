/** @fileoverview ResultDocument — a product run result framed as a finished artifact (titled sheet + measured Markdown + cost), not a raw model dump. Used by the fresh result and the expanded history rows. */
import { useTranslation } from 'react-i18next';
import { DocumentSheet, Heading, Markdown, Text } from '@/shared/components/ui';
import { cn } from '@/shared/lib/cn';

export function ResultDocument({
  md,
  costCredits,
  onCopy,
  bare = false,
}: {
  md: string;
  costCredits?: number;
  onCopy?: () => void;
  bare?: boolean;
}) {
  const { t } = useTranslation();
  return (
    <DocumentSheet
      bare={bare}
      bodyClassName="max-w-2xl"
      header={
        <div
          className={cn(
            'flex items-center justify-between gap-4 border-b border-ink/10 px-6 py-5 sm:px-8',
            bare && 'px-0 pt-0 sm:px-0',
          )}
        >
          <Heading as="h3" level={4}>
            {t('products.result.title')}
          </Heading>
          {onCopy && (
            <button
              type="button"
              onClick={onCopy}
              className="text-xs text-muted underline-offset-4 hover:text-ink hover:underline"
            >
              {t('products.result.copy')}
            </button>
          )}
        </div>
      }
    >
      <Markdown variant="document">{md}</Markdown>
      {costCredits != null && (
        <Text variant="muted" size="sm" className="mt-6 border-t border-ink/10 pt-4">
          {t('products.result.cost', { count: costCredits })}
        </Text>
      )}
    </DocumentSheet>
  );
}
