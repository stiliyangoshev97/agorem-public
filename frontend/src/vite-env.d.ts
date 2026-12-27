/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
  /** Cloudflare Turnstile site key. Unset in dev → the always-pass test key (see useTurnstile). */
  readonly VITE_TURNSTILE_SITE_KEY?: string;
  /** Sentry DSN. Unset → the SDK disables itself, so dev and CI send nothing (see instrument.ts). */
  readonly VITE_SENTRY_DSN?: string;
  /** Release name, so an error ties to a commit. Set from the Vercel commit SHA in vite.config.ts. */
  readonly VITE_APP_VERSION?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
