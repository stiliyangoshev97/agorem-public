/**
 * @fileoverview SEO metadata: the production base URL, the shared social-card image, and the per-route
 * title/description map the <Seo> head manager resolves. These strings drive search snippets and social
 * cards only; no on-page copy lives here, and none of these values change a rendered string. All copy is
 * sourced from the existing approved page copy and kept dash-free and on-voice.
 */

export const SITE_URL = 'https://agorem.app';
export const SITE_NAME = 'Agorem';
export const SITE_IMAGE = `${SITE_URL}/og-image.png`;

// The home title and description are the home hero, word for word (i18n `home.hero.headline` and
// `home.hero.sub`), so the snippet opens onto the same words it promised. Social scrapers never run JS and
// so never read these: they read the static block in index.html, which carries the identical strings there
// (minus the brand suffix, which platforms render themselves). Keep the two files in step.
const DEFAULT_TITLE = 'Hand off the work you keep repeating. | Agorem';
const DEFAULT_DESCRIPTION = 'Ready-made tools, each does one job well. Try one free, no card.';

export interface RouteMeta {
  title: string;
  description: string;
  noindex?: boolean;
}

export const DEFAULT_META: RouteMeta = { title: DEFAULT_TITLE, description: DEFAULT_DESCRIPTION };

const EXACT: Record<string, RouteMeta> = {
  '/': DEFAULT_META,
  '/about': {
    title: 'About | Agorem',
    description:
      'Agorem is a small product company. Every product starts from a real problem a business struggles with, and comes with free credits to try.',
  },
  '/products': {
    title: 'Products | Agorem',
    description:
      'Ready-made automation products, each one does a single job well and runs on credits. Browse the catalogue and try one free.',
  },
  '/understand-and-sign': {
    title: 'Understand and Sign | Agorem',
    description:
      'Scan a contract you already have for a plain-English read of what it says, the clauses worth attention, and what looks missing. Then sign it in your browser.',
  },
  '/knowledge-assistant': {
    title: 'Knowledge Assistant | Agorem',
    description:
      'Turn your own documents into one shareable assistant that answers questions from that information, day and night, in the asker’s language.',
  },
  '/invoices-to-spreadsheet': {
    title: 'Invoices to Spreadsheet | Agorem',
    description:
      'Drop in invoices and receipts and get their details read into one running spreadsheet, which you confirm before anything is saved.',
  },
  '/diagnostic': {
    title: 'Find the products that fit your business | Agorem',
    description:
      'Answer a few questions in your own words. You get a straight read, including when nothing fits yet, and you can try a fitting product free.',
  },
  '/legal/terms': { title: 'Terms of Service | Agorem', description: 'The terms for using Agorem and its products.' },
  '/legal/privacy': { title: 'Privacy Policy | Agorem', description: 'How Agorem collects, uses, and protects your data.' },
  '/legal/aup': { title: 'Acceptable Use Policy | Agorem', description: 'What you can and cannot do when using Agorem.' },
  '/legal/acceptable-use': {
    title: 'Acceptable Use Policy | Agorem',
    description: 'What you can and cannot do when using Agorem.',
  },
  '/legal/gdpr': { title: 'Privacy Policy | Agorem', description: 'How Agorem collects, uses, and protects your data.' },
  '/login': { title: 'Sign in | Agorem', description: DEFAULT_DESCRIPTION, noindex: true },
  '/account': { title: 'Your account | Agorem', description: DEFAULT_DESCRIPTION, noindex: true },
  '/sign': { title: 'Sign a document | Agorem', description: DEFAULT_DESCRIPTION, noindex: true },
};

/**
 * Resolve the metadata for a pathname. Exact routes win; dynamic product/detail routes fall to their
 * section meta; everything unmapped is a soft 404 and is marked noindex so empty SPA shells never index.
 */
export function resolveMeta(pathname: string): RouteMeta {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, '') : pathname;
  if (EXACT[path]) return EXACT[path];
  if (path.startsWith('/understand-and-sign')) return EXACT['/understand-and-sign'];
  if (path.startsWith('/products/')) return EXACT['/products'];
  return { ...DEFAULT_META, noindex: true };
}
