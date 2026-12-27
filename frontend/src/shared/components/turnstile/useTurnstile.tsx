/** @fileoverview Cloudflare Turnstile hook: an invisible/managed bot check, lazy per action.
 *
 *  Returns an awaitable token + the widget to render + a reset(). The widget is invisible to real
 *  visitors (`appearance: 'interaction-only'`) and only ever surfaces a challenge when a request
 *  genuinely looks automated. The token rides in the request body; the server verifies it (we NEVER
 *  call siteverify from the browser) before any LLM/email work. Tokens are single-use (≈300s TTL), so
 *  callers reset() after each submit. The site key comes ONLY from VITE_TURNSTILE_SITE_KEY (nothing is
 *  hardcoded — see .env / .env.example; dev sets Cloudflare's public always-pass test key there). With
 *  no key the widget does not render and the action sends a null token: in dev the backend bypasses (no
 *  secret), in production it fails closed.
 *
 *  A caller MUST use `getToken()`, never read `token` at submit time. Cloudflare's script loads and
 *  solves asynchronously (hundreds of ms, and seconds on a slow network), so a submit that beats it
 *  would send a null token and the server would answer 403 "Bot check required" to a perfectly real
 *  person, with no challenge ever shown. `getToken()` resolves with the token the moment it exists,
 *  so the action simply waits instead of failing. */
import { useCallback, useRef, useState } from 'react';
import { Turnstile, type TurnstileInstance } from '@marsidev/react-turnstile';

const SITE_KEY = import.meta.env.VITE_TURNSTILE_SITE_KEY ?? '';

/** How long an action waits for the widget before giving up. Long enough for a slow script + solve,
 *  short enough that a broken Cloudflare does not hang the button. A timeout yields null, and the
 *  caller shows a calm retry line rather than sending a token-less request the server would reject. */
const SOLVE_TIMEOUT_MS = 8000;

export type TurnstileAction =
  | 'diagnostic_start'
  | 'login_request'
  | 'ai_agreements'
  | 'knowledge_embed'
  | 'knowledge_ask'
  | 'knowledge_unlock'
  | 'invoices_read';

export interface UseTurnstile {
  /** True when a site key is configured, so a null token means the check genuinely could not run. */
  enabled: boolean;
  /** True while an action is waiting for the widget, so the button can show its pending state. */
  solving: boolean;
  /** Resolve with the single-use token, waiting for the widget if it has not solved yet. Null when no
   *  site key is configured (the server decides), or when the widget failed or timed out. */
  getToken: () => Promise<string | null>;
  /** The widget element to render near the action (null when no site key — server fails closed). */
  widget: React.ReactNode;
  /** Clear + re-solve for the next submit (tokens are single-use). */
  reset: () => void;
}

export function useTurnstile(action: TurnstileAction): UseTurnstile {
  const ref = useRef<TurnstileInstance | null>(null);
  const tokenRef = useRef<string | null>(null);
  const waiters = useRef<((token: string | null) => void)[]>([]);
  const [solving, setSolving] = useState(false);

  /** Hand the outcome to everyone awaiting getToken(), then drop them. */
  const settle = useCallback((token: string | null) => {
    tokenRef.current = token;
    const pending = waiters.current;
    waiters.current = [];
    pending.forEach((resolve) => resolve(token));
  }, []);

  const reset = useCallback(() => {
    tokenRef.current = null;
    ref.current?.reset();
  }, []);

  const getToken = useCallback(async () => {
    if (!SITE_KEY) return null; // no widget rendered; the server bypasses (dev) or fails closed (prod)
    if (tokenRef.current) return tokenRef.current;
    setSolving(true);
    try {
      return await new Promise<string | null>((resolve) => {
        let done = false;
        const finish = (token: string | null) => {
          if (done) return;
          done = true;
          clearTimeout(timer);
          resolve(token);
        };
        const timer = setTimeout(() => {
          waiters.current = waiters.current.filter((w) => w !== finish);
          finish(null);
        }, SOLVE_TIMEOUT_MS);
        waiters.current.push(finish);
      });
    } finally {
      setSolving(false);
    }
  }, []);

  const widget = SITE_KEY ? (
    <Turnstile
      ref={ref}
      siteKey={SITE_KEY}
      options={{ action, appearance: 'interaction-only', size: 'flexible', theme: 'light' }}
      onSuccess={settle}
      onError={() => {
        // Release the waiters so the action fails calmly instead of hanging, then re-arm the widget:
        // without the reset a single transient error left the token null for the life of the page.
        settle(null);
        ref.current?.reset();
      }}
      onExpire={() => {
        settle(null);
        ref.current?.reset();
      }}
    />
  ) : null;

  return { enabled: Boolean(SITE_KEY), solving, getToken, widget, reset };
}
