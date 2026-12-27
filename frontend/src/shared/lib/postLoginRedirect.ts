/** @fileoverview Remember where to return after a code sign-in (e.g. the agreement /sign page).
 *
 * Same-browser convenience only: the login code itself is verified server-side and carries no return path,
 * so we stash the intended destination in sessionStorage before sending the user to /login, and the
 * auth callback consumes it after a successful verify. Cross-device sign-in falls back gracefully (the
 * still-valid /sign link can simply be reopened).
 */
const KEY = 'agorem_post_login';

export function setPostLoginRedirect(path: string): void {
  try {
    sessionStorage.setItem(KEY, path);
  } catch {
    /* sessionStorage unavailable — fall back to /account after login */
  }
}

export function consumePostLoginRedirect(): string | null {
  try {
    const value = sessionStorage.getItem(KEY);
    if (value) sessionStorage.removeItem(KEY);
    // Only allow same-origin app paths (never an absolute URL) to avoid an open-redirect.
    return value && value.startsWith('/') && !value.startsWith('//') ? value : null;
  } catch {
    return null;
  }
}
