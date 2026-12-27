/**
 * @fileoverview <Seo>: a dependency-free document-head manager. On each route change it sets the title and
 * upserts the description, canonical link, robots directive, Open Graph, and Twitter Card meta tags so a
 * JS-rendering crawler (Google, Bing) sees per-page metadata. The static index.html carries the same baseline
 * for crawlers that do not run JS. Renders nothing. With explicit props it sets fixed metadata (used by the
 * standalone /admin and /ask trees); with no props it resolves from the current route.
 */
import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { DEFAULT_META, SITE_IMAGE, SITE_NAME, SITE_URL, resolveMeta, type RouteMeta } from '@/shared/lib/seo';

function upsertMeta(attr: 'name' | 'property', key: string, content: string) {
  let el = document.head.querySelector<HTMLMetaElement>(`meta[${attr}="${key}"]`);
  if (!el) {
    el = document.createElement('meta');
    el.setAttribute(attr, key);
    document.head.appendChild(el);
  }
  el.setAttribute('content', content);
}

function upsertLink(rel: string, href: string) {
  let el = document.head.querySelector<HTMLLinkElement>(`link[rel="${rel}"]`);
  if (!el) {
    el = document.createElement('link');
    el.setAttribute('rel', rel);
    document.head.appendChild(el);
  }
  el.setAttribute('href', href);
}

type SeoProps = Partial<RouteMeta>;

export function Seo({ title, description, noindex }: SeoProps) {
  const { pathname } = useLocation();

  useEffect(() => {
    const base = title
      ? { title, description: description ?? DEFAULT_META.description, noindex }
      : resolveMeta(pathname);
    const meta: RouteMeta = noindex !== undefined ? { ...base, noindex } : base;
    const url = `${SITE_URL}${pathname}`;

    document.title = meta.title;
    upsertMeta('name', 'description', meta.description);
    upsertMeta('name', 'robots', meta.noindex ? 'noindex, nofollow' : 'index, follow');
    upsertLink('canonical', url);

    upsertMeta('property', 'og:type', 'website');
    upsertMeta('property', 'og:site_name', SITE_NAME);
    upsertMeta('property', 'og:locale', 'en');
    upsertMeta('property', 'og:title', meta.title);
    upsertMeta('property', 'og:description', meta.description);
    upsertMeta('property', 'og:url', url);
    upsertMeta('property', 'og:image', SITE_IMAGE);

    upsertMeta('name', 'twitter:card', 'summary_large_image');
    upsertMeta('name', 'twitter:title', meta.title);
    upsertMeta('name', 'twitter:description', meta.description);
    upsertMeta('name', 'twitter:image', SITE_IMAGE);
  }, [pathname, title, description, noindex]);

  return null;
}
