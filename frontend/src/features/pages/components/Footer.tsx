/** @fileoverview Site footer — the dark base: a quiet one-line about, a small row of links, and the
 * owner's social marks (when configured) on warm-black. No brand mark. */
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Container } from '@/shared/components/ui';
import { socialLinksFrom } from '@/shared/lib/social';
import { useSiteConfig } from '../hooks/usePages';
import { SOCIAL_ICONS } from './socialIcons';

const LINKS = [
  { to: '/about', key: 'nav.about' },
  { to: '/legal/terms', key: 'footer.legal.terms' },
  { to: '/legal/privacy', key: 'footer.legal.privacy' },
  { to: '/legal/acceptable-use', key: 'footer.legal.aup' },
] as const;

export function Footer() {
  const { t } = useTranslation();
  const { data: config } = useSiteConfig();
  const socialLinks = socialLinksFrom(config?.social);

  return (
    <footer className="border-t border-cream/10 bg-ink py-12 pb-28 text-sm text-cream/55 lg:pb-12">
      <Container className="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
        <span>{t('footer.about')}</span>
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:gap-8">
          <nav className="flex flex-wrap items-center gap-x-6 gap-y-2">
            {LINKS.map((item) => (
              <Link key={item.to} to={item.to} className="transition-colors hover:text-cream">
                {t(item.key)}
              </Link>
            ))}
          </nav>
          {socialLinks.length > 0 && (
            <ul className="flex items-center gap-5">
              {socialLinks.map((item) => {
                const Icon = SOCIAL_ICONS[item.platform];
                return (
                  <li key={item.platform}>
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={t(item.labelKey)}
                      className="inline-flex transition-colors hover:text-cream"
                    >
                      <Icon />
                    </a>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </Container>
    </footer>
  );
}
