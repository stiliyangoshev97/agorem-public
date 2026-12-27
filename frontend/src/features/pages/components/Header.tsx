/** @fileoverview Site header: the wordmark on the left; the account link + the single Browse products CTA
 * on the right, inline at every width (no hamburger; the nav is only two items). Sticky, condenses on scroll. */
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Container, buttonVariants } from '@/shared/components/ui';
import { Wordmark } from '@/shared/components/brand';
import { useMe } from '@/features/auth/hooks/useAuth';
import { cn } from '@/shared/lib/cn';

// No left-nav links. Products is the single primary CTA (the dark button on the right); How it works is
// reached by scrolling Home (and the FAQ is always available), and the diagnostic is a quiet finder from
// the hero and the products page. So neither earns a header item.

function useScrolled(threshold = 12) {
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > threshold);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, [threshold]);
  return scrolled;
}

export function Header() {
  const { t } = useTranslation();
  const me = useMe();
  const scrolled = useScrolled();
  const account = { to: me.data ? '/account' : '/login', key: me.data ? 'nav.account' : 'nav.signin' };

  return (
    <header
      className={cn(
        'sticky top-0 z-40 transition-all duration-300 ease-calm',
        scrolled
          ? 'border-b border-ink/10 bg-cream/85 backdrop-blur-md'
          : 'border-b border-transparent bg-cream',
      )}
    >
      <Container className="flex items-center justify-between gap-4 py-4 sm:gap-6">
        <Link to="/" aria-label="Agorem home">
          <Wordmark className={cn('transition-all duration-300 ease-calm', scrolled ? 'h-8 sm:h-9' : 'h-9 sm:h-10')} />
        </Link>

        <div className="flex items-center gap-3 sm:gap-5">
          <Link to={account.to} className="text-sm text-muted transition-colors hover:text-ink">
            {t(account.key)}
          </Link>
          <Link to="/products" className={cn(buttonVariants({ variant: 'primary', size: 'sm' }), 'whitespace-nowrap')}>
            <span className="sm:hidden">{t('cta.products.short')}</span>
            <span className="hidden sm:inline">{t('cta.products')}</span>
          </Link>
        </div>
      </Container>
    </header>
  );
}
