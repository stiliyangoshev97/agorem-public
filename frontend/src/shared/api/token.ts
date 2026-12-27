/** @fileoverview The session bearer token, held in localStorage (the source of truth for the session).
 *
 * The Axios request interceptor reads it and sends `Authorization: Bearer <token>` on every call; the
 * auth flow writes it on login (verify) and clears it on sign-out. A token in localStorage, not a cookie,
 * is what lets the session work across registrable domains on every browser, including Safari and iOS,
 * where a third-party cookie is blocked. Every access is guarded so a browser with storage disabled
 * (private mode) degrades to a signed-out session instead of throwing. */
const TOKEN_KEY = 'agorem_token';

export const getToken = (): string | null => {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
};

export const setToken = (token: string): void => {
  try {
    localStorage.setItem(TOKEN_KEY, token);
  } catch {
    /* storage unavailable (private mode); the caller stays signed in only for this tab's lifetime */
  }
};

export const clearToken = (): void => {
  try {
    localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable; nothing to clear */
  }
};
