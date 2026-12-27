/** @fileoverview Home scroll helpers — smooth-scroll to a section and deep-link hash handling, reduced-motion aware. */
import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { useReducedMotion } from 'framer-motion';

export function scrollToId(id: string, smooth: boolean): void {
  const el = document.getElementById(id);
  if (el) el.scrollIntoView({ behavior: smooth ? 'smooth' : 'auto', block: 'start' });
}

/** Scroll to the section named in the URL hash, on first load and whenever the hash changes. */
export function useScrollToHash(): void {
  const { hash } = useLocation();
  const reduce = useReducedMotion();
  useEffect(() => {
    if (!hash) return;
    const id = hash.replace('#', '');
    const raf = requestAnimationFrame(() => scrollToId(id, !reduce));
    return () => cancelAnimationFrame(raf);
  }, [hash, reduce]);
}
