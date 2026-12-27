/** @fileoverview ScrollToTop — on every route change, return the window to the top, so navigating from the
 *  bottom of one page never lands you at the bottom of the next. A `#hash` target wins when its element is
 *  present (so the Home section anchors still work). Renders nothing; mounted inside each routed layout. */
import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';

export function ScrollToTop() {
  const { pathname, hash } = useLocation();

  useEffect(() => {
    if (hash) {
      const target = document.getElementById(hash.slice(1));
      if (target) {
        target.scrollIntoView();
        return;
      }
    }
    window.scrollTo({ top: 0, left: 0 });
  }, [pathname, hash]);

  return null;
}
