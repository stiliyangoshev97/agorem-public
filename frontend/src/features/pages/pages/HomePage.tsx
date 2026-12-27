/** @fileoverview Home — one calm scrolling story in six bands: hero, why, offer, how, trust, close. */
import { PageTransition } from '@/shared/components/motion';
import { Hero, WhyAutomate, Offer, HowItWorks, Proof, ClosingCta } from '../components/home';
import { useScrollToHash } from '../components/home/scroll';

export function HomePage() {
  useScrollToHash();
  return (
    <PageTransition>
      <Hero />
      <WhyAutomate />
      <Offer />
      <HowItWorks />
      <Proof />
      <ClosingCta />
    </PageTransition>
  );
}
