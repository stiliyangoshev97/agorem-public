/** @fileoverview Stroke-only line glyphs for the storefront (warm ink). A per-slug product icon, so each
 * product reads as a distinct thing rather than the same generic mark, plus a generic fallback and the
 * card arrow. A new product maps its slug to a glyph in PRODUCT_ICONS; an unmapped slug falls back to the
 * generic mark so nothing ever renders blank. */
import type { ComponentType } from 'react';
import { cn } from '@/shared/lib/cn';
import {
  INVOICES_TO_SPREADSHEET_SLUG,
  KNOWLEDGE_ASSISTANT_SLUG,
  UNDERSTAND_AND_SIGN_SLUG,
} from '@/shared/lib/products';

const common = {
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.5,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
  'aria-hidden': true,
};

/** A generic "automation / modules" mark: the fallback for a product with no bespoke glyph yet. */
export function ProductGlyph({ className = 'h-6 w-6' }: { className?: string }) {
  return (
    <svg {...common} className={className}>
      <rect x="3" y="3" width="7" height="7" rx="1.5" />
      <rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="7" rx="1.5" />
      <path d="M17.5 14.5v6M14.5 17.5h6" />
    </svg>
  );
}

/** Understand and Sign: a document with two lines of text and a signature stroke. */
export function AgreementGlyph({ className = 'h-6 w-6' }: { className?: string }) {
  return (
    <svg {...common} className={className}>
      <rect x="5" y="3" width="14" height="18" rx="2" />
      <path d="M8.5 8h7M8.5 11h4.5" />
      <path d="M8 16.4c1-1.4 2-1.4 3 0s2 1.4 3 0" />
    </svg>
  );
}

/** Knowledge Assistant: a support headset (headband, ear cups, mic boom), the hosted assistant that answers. */
export function KnowledgeAssistantGlyph({ className = 'h-6 w-6' }: { className?: string }) {
  return (
    <svg {...common} className={className}>
      <path d="M4 14v-2a8 8 0 0 1 16 0v2" />
      <rect x="2" y="13" width="4.5" height="6.5" rx="2" />
      <rect x="17.5" y="13" width="4.5" height="6.5" rx="2" />
      <path d="M20 19.5v1a3 3 0 0 1-3 3h-4" />
    </svg>
  );
}

/** Invoices to Spreadsheet: one invoice sheet (folded corner, a header line) whose lower body is ruled into a
 * small table, so the paper itself becomes the spreadsheet. One object, one idea: the invoice is a table. */
export function InvoicesToSpreadsheetGlyph({ className = 'h-6 w-6' }: { className?: string }) {
  return (
    <svg {...common} className={className}>
      <path d="M6 3h8l4 4v12a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2z" />
      <path d="M14 3v4h4" />
      <path d="M9 9.5h4" />
      <path d="M6 14h12M6 17.5h12M12 14V21" />
    </svg>
  );
}

const PRODUCT_ICONS: Record<string, ComponentType<{ className?: string }>> = {
  [UNDERSTAND_AND_SIGN_SLUG]: AgreementGlyph,
  [KNOWLEDGE_ASSISTANT_SLUG]: KnowledgeAssistantGlyph,
  [INVOICES_TO_SPREADSHEET_SLUG]: InvoicesToSpreadsheetGlyph,
};

/** The product's own glyph by slug, falling back to the generic mark so a new product never renders blank. */
export function ProductIcon({ slug, className }: { slug: string; className?: string }) {
  const Icon = PRODUCT_ICONS[slug] ?? ProductGlyph;
  return <Icon className={className} />;
}

export function ArrowRight({ className }: { className?: string }) {
  return (
    <svg {...common} className={cn('h-4 w-4', className)}>
      <path d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  );
}
