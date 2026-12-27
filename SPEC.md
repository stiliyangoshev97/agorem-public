# SPEC — Agorem (agorem.app)

> Technical specification. **HOW** each feature behaves and is built. Implements BRD.md — never changes business intent. Read CLAUDE.md for architecture, design system, and code patterns.
>
> One section per feature, mirroring BRD order. Each follows: User Flow · Functional Behavior · Validation Rules · Edge Cases · System Logic · API Design · Data Model · Constraints.

## Tech Stack (canonical — see CLAUDE.md)

- **Backend:** Python 3.13, FastAPI, SQLAlchemy 2.0 async + asyncpg, Alembic, Pydantic v2, LangGraph + LangChain, Anthropic Claude SDK, Stripe SDK, Resend (email). Feature layers: routes → controller → service → repository (`flush`, not `commit`).
- **Frontend:** React 19 + Vite + TypeScript, Tailwind + CVA, TanStack Query, Zustand, Zod, React Hook Form, Axios, React Router 7, `sonner` (toasts).
- **DB:** PostgreSQL 17 + pgvector (the `knowledge_assistant` product's retrieval; established by migration 0006, retained).
- **AI:** Anthropic Claude, model per product (set 2026-06-20): the diagnostic interviewer + product matcher (`diagnostic_model`) and the Knowledge Assistant answerer use Haiku 4.5; Understand and Sign (the contract reading + evaluator, `content_model`/`evaluator_model`) uses Sonnet 4.6 (the high-stakes flagship; a live test showed Haiku misses predatory-clause traps). All generation/reasoning calls via `app/core/claude_client.py` (`guarded_call`/`guarded_stream`), token-capped. One entry point, **two auth backends** picked by `CLAUDE_AUTH_MODE`: `api` (production — Anthropic API, billed) or `subscription` (local dev — `claude-agent-sdk` + the logged-in `claude` CLI, billed to the dev's Claude Pro/Max subscription, no API spend). Production MUST use `api`.
- **Embeddings (retrieval only, the one non-Anthropic AI):** OpenAI `text-embedding-3-small` (1536-dim) via `app/core/embeddings.py` (`guarded_embed`), for the Knowledge Assistant's pgvector retrieval; never used to generate or reason. Counted into the same global daily LLM kill-switch + `llm_usage` ledger. `OPENAI_API_KEY` required where the product is enabled (api-billed in dev + prod; smokes use a `FakeEmbeddings` seam). OpenAI is on the sub-processor list.

## Shared Conventions

- **IDs:** UUID v4 primary keys everywhere (`id UUID PK default uuid4`).
- **Timestamps:** every table has `created_at`, `updated_at` (`TimestampMixin`).
- **Money & credits:** money is integer **euro cents** (`*_cents int`); the user-facing wallet unit is integer **credits** (`credits_*`, `cost_credits int`). Never floats. Balances never negative. (See `credits` for the euro↔credit rate.)
- **Errors:** typed `AppException` subclasses (`NotFoundException` 404, `ValidationException` 400/422, `UnauthorizedException` 401 [not authenticated], `ForbiddenException` 403 [authenticated but not allowed — Turnstile fail, wrong-action token, non-operator on `/admin`, signer-email mismatch], `ConflictException` 409, `RateLimitException` 429, `PaymentException` 402). Controllers map domain errors → these. No raw `HTTPException` in routes. Responses never leak internals.
- **Ownership authz:** every account-scoped resource (wallet, transactions, product run, agreement, diagnostic report) is derived from `get_current_user().sub` and ownership-checked. A cross-account access returns **404** (no existence leak) — **except** the token-addressed agreement sign flow, which returns **403** with an explicit "issued to a different email" message.
- **Auth context:** protected routes depend on `get_current_user()` (reads the JWT from the `Authorization: Bearer` header). Operator routes depend on `get_current_operator()` (a distinct, stronger guard). Public routes depend on neither.
- **Rate limiting & abuse:** Redis-backed limiter (per-IP + per-session + per-user) on all public/LLM/email endpoints; Cloudflare Turnstile before any LLM call; per-call token caps + a global daily LLM-spend kill-switch. Identity-revealing endpoints equalise response timing. The single source of truth for all of this is **Feature: Security & Abuse Protection** — see its rate-limit and validation tables.
- **English-only on the wire:** the app is English only. There is no `locale` on any request, no `Accept-Language` detection, and no `locale` cookie. English is implicit; all client-facing copy is English.
- **AI hard rules:** a shared `app/agents/hard_rules.py` post-processes every client-facing agent output to assert: no price/number-as-price, no guarantee/certainty language, no invented build specifics, Pyramid structure (conclusion-first soft-check). Violations trigger a single re-prompt; persistent violation falls back to a safe templated line.
- **SSE:** the diagnostic and product runs that stream use a single Server-Sent-Events channel per session/run.
- **Discoverability (SEO):** the public site is indexable, with **no change to any visible copy**. A dependency-free document-head manager (`frontend/src/shared/components/Seo.tsx`) reads a route → metadata map (`frontend/src/shared/lib/seo.ts`) and, on each route change, sets `document.title` and upserts the `description`, `canonical` (always the production `https://agorem.app` origin), `robots`, Open Graph, and Twitter Card tags, so a JavaScript-rendering crawler (Google, Bing) gets page-specific metadata. It is rendered once in `AppLayout` (public tree) and, with an explicit `noindex`, in `AdminLayout` and the `/ask` shell. `frontend/index.html` carries a static baseline (homepage description, robots, canonical, OG/Twitter, `theme-color`, apple-touch-icon, and `Organization` + `WebSite` JSON-LD) for crawlers that do not run JS. `frontend/public/robots.txt` allows the public site, disallows `/admin`, `/ask/`, `/account`, and `/sign`, and points to `frontend/public/sitemap.xml` (the ten public, indexable URLs). Private and operator routes (`/account`, `/login`, `/sign`, `/admin/*`, `/ask/:token`) emit `noindex, nofollow`; unmapped paths (soft 404s) are noindex by default. Meta titles and descriptions are sourced from the existing approved page copy, kept dash-free and on-voice (search-snippet and social-card strings, never on-page text). Known limits: a purpose-built 1200x630 PNG OG image and build-time prerendering or static generation (for engines that do not run JS at all) are launch-prep follow-ups, not built here.

## Data Model Overview (entities + ownership)

```
users (+ is_operator) ─┬─< auth_tokens (kind: login)   [auth]
       ├─1─ wallets (allowance + purchased buckets) ─< credit_transactions    [credits]
       ├─1─ subscriptions (Stripe recurring; status, interval, plan_credits)  [credits]
       ├─< diagnostic_sessions ─< diagnostic_messages     [diagnostic]
       │        └─1─ leads ─< lead_notes  (operator overlay)                  [admin]
       ├─< product_runs >─ products (cost_credits, + match_tags)            [products]
       ├─< user_product_match >─ products   (cached profile×facets fit)       [matching]
       ├─< agreements ─< agreement_signatures (1 or 2, by signer_role)        [agreements]
       ├─< ai_agreement_actions  (owner-scoped explain/draft, BYTEA source)   [ai_agreements]
       └─1─ knowledge_assistants ─< knowledge_sources ─< knowledge_chunks (Vector(1536))   [knowledge_assistant]
                                  └─< knowledge_questions (content-free: billing + cap)

info_questions                                                                 [info]
info_documents ─< info_chunks (Vector embedding; dormant — corpus dropped 0020)  [info]
stripe_events (webhook idempotency)                                            [credits]
llm_usage (per-call AI spend ledger; IP hashed)                                [security]
app_settings (founding_phase, credit_eur_rate, credit_packs,                   [pages]
              subscription_price_cents, subscription_allowance_credits,
              subscription_annual_price_cents, subscription_annual_allowance_credits, free_pass_credits,
              llm_daily_budget_cents, llm_kill_switch — all in value JSONB)
```

---

## Feature: Localization (English only)

### 1. User Flow
1. A visitor hits any page. Every page renders in English. There is no locale resolution, no detection, and no confirm prompt.
2. There is no language toggle. The visitor never chooses or switches a language; the site is English throughout.
3. All API calls carry no locale; agent output (diagnostic, report email) is produced in English.

### 2. Functional Behavior
- The entire site and all agents are English only. There is no runtime locale switching.
- Client-facing copy ships as static English strings in the frontend; no locale is read from the request, the header, or a cookie.
- The backend reads no locale and resolves none; services that emit client-facing copy (diagnostic agents, info Q&A, report email, agreement language default) all produce English.

### 3. Validation Rules
- There is no locale field anywhere, so there is nothing to validate. No request carries a locale.

### 4. Edge Cases
- None. There is no detection, no toggle, no per-session language, and nothing to freeze, so the former language-switch and frozen-locale edge cases no longer exist.

### 5. System Logic
- No locale resolution. There is no `resolve_locale()` and no `get_locale` dependency.
- All client-facing strings are English; no hardcoded copy lives in components (enforced in review).

### 6. API Design
```
No i18n endpoints (the app is English-only).
```
(Marketing-page copy and UI strings ship as static English strings in the frontend, not via API.)

### 7. Data Model
No tables. The former bilingual content columns (`info_questions.locale`, the products per-locale `content`, `agreements.locale`, `diagnostic_sessions.locale`, `contract_evaluations.locale`, and the rest) collapse to English-only and the `locale` columns are dropped. Each feature owns the column drop in its own section.

### 8. Constraints
- English only. No locale anywhere, no persistence, no detection.

---

## Feature: Site Shell & Marketing Pages

### 1. User Flow
1. Visitor lands on the **Home, a single scrolling page of six bands**. Top to bottom: the hero (a confident, type-led statement of what Agorem makes, no focal object) with one primary "Browse products" button and a quiet diagnostic-finder secondary; the why-automate hook band; the "what changes" band naming the three outcomes (hours back, money kept, off your mind); the how-it-works product-fit band; the trust band (substance points + the founder as the human proof); and a single closing band whose primary action is the products, with the diagnostic offered quietly beneath.
2. The header is **minimal**: the `agorem.svg` wordmark (links home) + **Products** (the prominent path) + a quiet diagnostic-finder action (no filled header button competing with the hero primary). About moves to the footer. Products routes to the products grid. "How it works" is a Home section; the retired `/how-it-works` URL still redirects to `/#how-it-works`.
3. Footer is **slim**: a one-line about, a quiet row of links (About, Privacy, Terms, GDPR), and a quiet row of **operator-managed social links** (Facebook, X, LinkedIn) read from `GET /api/site/config`. A social link with no address is not rendered (no dead icon). No α (it is favicon and app icon only) and no language toggle.
4. The primary CTA routes to `/products`; the quiet diagnostic finder routes to `/diagnostic`. The quiet sign-in link routes to `/login` (or `/account` if already signed in).
5. Hitting the retired `/how-it-works` URL redirects to `/#how-it-works` (the Home section), so any existing link still lands sensibly.

### 2. Functional Behavior
- The Home composes **six** bands (`Hero`, `WhyAutomate`, `Offer`, `HowItWorks`, `Proof` = the Trust band with the founder folded in, `ClosingCta`), each rendered client-side from static English copy. The former `DiagnosticBand` and `Founder` bands were merged away (the diagnostic centerpiece into the close; the founder into Trust). No per-request backend data beyond the founding-phase flag. Every screen is built and graded through the `/design` Playwright visual loop against the **[DESIGN.md](DESIGN.md) Rubric**.
- The hero is type-led (a headline stating what Agorem makes, with no focal object); its primary action is **browse the products**, with a quiet diagnostic-finder beneath it. It does not read `founding_phase`: the founding phase is **dormant**, superseded by the free-credits-to-try allotment, and the flag remains in `app_settings` but drives nothing on the Home. Grounding is provided by a reusable `BandHeader` (a hairline eyebrow + heading) used across the bands.
- The "what changes" band names the **three outcomes** of handing work to a product (hours back, money kept, the job off your mind) so the visitor feels the payoff rather than reading a catalogue (the catalogue lives on the Products page), with the free diagnostic named as the quiet way to find which product fits. The component is still `Offer` (the `home.offer.*` i18n keys are unchanged). **No custom-software path appears.** No price is shown on the Home (product credit costs live on the product cards in the storefront).
- The how-it-works band carries the **product-fit flow** (describe your business, get an honest diagnosis, get matched to the products that fit and try them with free credits, and the library keeps growing); no build or maintain step. The `/how-it-works` route is removed and redirected to `/#how-it-works`.
- `AppLayout` renders `Header` + `Footer` around an `<Outlet/>`. `Header` is auth-aware (sign-in vs account), shows the wordmark and the quiet nav; it may condense calmly on scroll (optional, reduced-motion aware).
- **Footer social links (operator-managed, 0.120.0).** The footer renders Facebook / X / LinkedIn icons from `siteConfig.social`; each links to the operator-set URL and renders only when that URL is present, so an empty link shows nothing (never a dead icon). This replaces the former build-time `VITE_SOCIAL_*` vars, so the operator changes the addresses at runtime from `/admin` with no rebuild or redeploy. The footer degrades to no social row while the config is pending or when all three are empty. The links open in a new tab (`rel="noopener noreferrer"`).
- Scroll reveals reuse the existing Framer Motion presets (`FadeIn`, `PageTransition`); smooth-scroll to a section and all reveals respect `prefers-reduced-motion` (jump, no animation).
- Section rhythm alternates the base **cream** surface with a slightly deeper warm **sand** surface token; warm low-elevation shadows + hairline `ink/10` borders give cards depth. No dark fills, no inverted lockups, no second colour system.

### 3. Validation Rules
- Exactly one primary CTA per visible band (review rule, not runtime); secondary cues (scroll, section links) stay visually subdued.
- No invented metrics, statistics, or hype in any copy (review rule); marketing strings are static English, dash-free, and never quote a price.
- Every visible string is English static copy; no copy is scattered ad hoc in components.
- Legal link targets exist as placeholder routes (`/legal/privacy`, `/legal/terms`, `/legal/gdpr`) rendering "coming soon" copy.

### 4. Edge Cases
- `GET /api/site/config` fails or is pending → the Home still renders fully (the hero does not depend on it; the founding phase is dormant).
- Old `/how-it-works` link → client redirect (`<Navigate replace>`) to `/#how-it-works`.
- Deep link to a section anchor (`/#how-it-works`, etc.) on first load → scroll to that section after mount (respect reduced motion).
- Unknown route → calm brand 404 with a single "Back home" action.
- Signed-in visitor sees "Account" instead of "Sign in"; signing out flips it back.
- Reduced-motion users → reveals and smooth-scroll degrade to no animation.
- Narrow mobile → offer/proof grids stack to one column; hero type scales down; nav collapses to the existing mobile menu.

### 5. System Logic
- `founding_phase: bool` remains in `app_settings` (key `founding_phase`) but is **dormant**: no surface reads it to change the Home (superseded by the free-credits-to-try allotment). The site config endpoint still returns it for now; whether to remove it entirely is a Global Open Question.
- No new server logic. This remains a **frontend-only** feature; the pivot is composition + content, with the visual/design system unchanged.

### 6. API Design
```
GET /api/site/config   → { is_operator, announcement{active,message}, maintenance{active,message},
                           social:{ facebook, x, linkedin } }   # full shape: Feature: Site Announcement & Maintenance Mode
```

### 7. Data Model
```
app_settings(
  key        text PK,           -- e.g. "founding_phase"
  value      jsonb not null,    -- typed value in JSONB (bool / int / array)
  updated_at timestamptz
)
```
Seed: `("founding_phase", true)`. Other features add their own keys to this same table (all values in the `value` JSONB column): `credit_eur_rate` (int), `credit_packs` (array) — `credits`; `llm_daily_budget_cents` (int), `llm_kill_switch` (bool) — `security`; `site_social` (object `{facebook,x,linkedin}` of http(s) URLs or null, owned by `pages`/`admin`, 0.120.0). The operator edits `credit_eur_rate` by migration; `site_social` and the `llm_daily_budget_cents` / `llm_kill_switch` guard are edited at runtime from `/admin` (see Feature: Site Announcement & Maintenance Mode and Feature: Security & Abuse Protection). `site_social` is read into the public `GET /api/site/config`; the `llm` guard is operator-only and never exposed publicly.

### 8. Constraints
- Pages: the scrolling Home, Products, and a short About (+ Diagnostic/account/sign from other features). The standalone How it works page is retired (redirected to the Home section). No blog/pricing/case-study pages.
- Brand tokens only: cream `#F4EEE0` surface, warm-black `#1C1813` ink, Cormorant Garamond (display) + Inter (body/UI), the α mark. One in-brand surface token added, **sand** (a slightly deeper warm cream), for section rhythm; no other colours, no dark mode, no second visual system, no hype.
- Mobile-first, fully responsive. One primary action per band (the primary is the products path; the diagnostic finder stays subdued). Motion calm and `prefers-reduced-motion` aware. All copy in English, dash-free, never a price.
- **No custom-software, build-for-you, studio, or sales-call language anywhere on the site.** Custom work is invisible on the brand. The visual/design system is unchanged by this pivot (content and emphasis only).

---

## Feature: Passwordless Accounts & Auth

### 1. User Flow
**Code login/registration** (no magic link)
1. Visitor opens `/login`, enters **email** only, submits (Turnstile verified server-side before the email send).
2. Backend creates a single-use `auth_token (kind=login)` with a 6-digit code, emails it. UI shows "Enter the code we emailed you", identical whether or not the email is registered.
3. Visitor types the code → `POST /api/auth/login/verify { email, code }`. Backend validates the code, then:
   - **existing account** → consume the code, return `{ token, needs_name: false, user }` with the signed JWT in the body (the SPA stores it) → land in `/account`.
   - **new email** → the code is **not yet consumed**; return `{ needs_name: true }` and no token. The UI shows one "Your name" field; submit → `POST /api/auth/login/verify { email, code, name }` → consume the code, create the user, return `{ token, needs_name: false, user }`.
4. The name prompt appears only **after** a valid code, so the email step never reveals whether the address is registered (non-enumeration).

**Unlocking a finished diagnostic report** (Diagnostic feature; the same one login code)
1. The diagnostic is identity-first: the visitor is signed in (via the login code above) before the interview, so there is **no separate diagnostic code**. Finishing the interview moves the session to `awaiting_verification`; `POST /api/diagnostic/{id}/verify` is **token-proven** (the server confirms ownership by the signed-in user via the `Authorization: Bearer` token, no code in the body) and unlocks the report. Finishing a diagnostic this way leaves the visitor logged in. (The earlier anonymous diagnostic-OTP-at-the-end flow and its `diagnostic_otp` token kind were removed in 0051.)

### 2. Functional Behavior
- **Token generation:** the `login` code is a 6-digit numeric code. Only a hash (`secret_hash`, bcrypt) is stored. TTL 10 min. Single-use (`consumed_at`). Max verify attempts (5) then invalidated. Requesting a new code expires this email's prior unconsumed codes (latest valid wins).
- **User upsert:** a successful `login/verify` (with name) upserts `users` by lowercased email (atomic `INSERT … ON CONFLICT DO NOTHING`, never clobbers an existing user); sets `name` only when creating a new account; updates `last_login_at`; syncs `is_operator` from the `ADMIN_EMAILS` allowlist. The diagnostic no longer creates accounts (it is identity-first; the visitor is signed in via the login code before the interview).
- **Name on first login (no enumeration):** `login/verify` with a valid code for an **unknown** email returns `needs_name=true` **without** consuming the code or creating the user; the follow-up call carrying the name creates the account + consumes the code. A code is consumed only on a terminal success, and account existence is revealed only after the inbox is proven.
- **Session (bearer token, not a cookie; reversed 2026-07-05, see BRD Cross-Feature Decisions: Session storage):** JWT `{sub: user_id, email, iat, exp}` signed with `JWT_SECRET`; 30-day exp (Open Question, confirm). On a successful verify the signed JWT is returned in the response body (`{ token, ... }`); the SPA stores it and sends it on every request as `Authorization: Bearer <token>`. `get_current_user()` reads and decodes it from that header. There is **no session cookie**, so login works across different registrable domains on every browser including Safari and iOS (a cross-site cookie was silently blocked there). The token is held in `localStorage` (persists across a browser close, matching the 30-day session), protected by the strict XSS defenses in Feature: Security (nh3 sanitisation, `react-markdown` without `rehype-raw`, the CSP). `core/security.py` keeps `create_session_token`/`decode_session_token` (the JWT itself is unchanged); the cookie helpers (`set_session_cookie`, `clear_session_cookie`, `SESSION_COOKIE_NAME`, `_cookie_secure`) and the `cookie_samesite` config setting are removed.
- **Rate-limit identity keying:** `core/rate_limit.py:request_identifier` keys authenticated requests by user id; it now reads the Bearer token from the `Authorization` header (previously the session cookie) and decodes it, falling back to the client IP when the header is absent or invalid. Without this change every authenticated request would silently fall back to IP keying once the cookie is gone.
- **Frontend token handling:** an Axios request interceptor injects `Authorization: Bearer <token>` from the stored token; `withCredentials` is dropped (no cookie to send); the `authStore` treats the stored token (not a cookie) as the source of truth; the `useMe` cold-boot 401 retry workaround (0.146.0, added for a withheld cross-site cookie) is removed as no longer needed.
- **Free taste on account creation:** the first time a `users` row is created (via `login/verify` for a new email), the `credits` feature lazily creates the wallet and grants the one-time **free taste** (default 80 credits, `free_pass_granted` guard). One user per verified email, so the taste is once per email. See Feature: Plans, Credits & Usage.
- **Account area:** authenticated `GET /api/account/me` returns user + wallet (the plan, the monthly **allowance** left and its reset date, and the **purchased** balance, plus the subscription status). The account composes three things only: **plan + credits** (`credits`), the client's **diagnostics** (`diagnostic` account endpoints), and his **used products** (derived from the products feature, each product owning its outputs inside it). There is **no contact endpoint** (email only) and **no standalone agreements account section**: the existing `GET /api/account/agreements` signer-scoped read stays unchanged (and `account.me`'s signed count stays signer-scoped), but signed agreements are surfaced inside the **AI Agreements** product, which unions that read with the owner's issued agreements (a separate issuer-scoped read); see Feature: AI Agreements.
- **Account is a calm stack of cream cards under the ink masthead.** The ink masthead (`AccountHeader`) carries the greeting + spendable credits + plan summary + the one dark-band action (Top up / Manage, or Subscribe when there is no plan); beneath it, on a single cream surface, sits a stack of cream cards in order: the plan / top-up card, "products that now fit you", "products you have used", "your diagnostics" (when any exist), and **Activity (the ledger) at the bottom**. The card-bearing sections stay on cream because DESIGN.md never inverts a card; the account body has **no section-to-section cream/black alternation** (only the masthead is ink, as it always has been). (An earlier 0.48.0 build made these full-bleed alternating bands; reverted at the founder's request in 0.49.0, keeping only the move of Activity to the bottom.)
- **Sign out:** the SPA discards the stored token (clears `localStorage` + the auth store). A stateless JWT has no server-side session to clear, so the `POST /api/auth/logout` cookie-clearing endpoint is removed (no backwards-compat shim).

### 3. Validation Rules
- Email: RFC-valid, lowercased, trimmed; name (login, new account only): 1–120 chars, trimmed/NFC, no HTML.
- The `login` code: exactly 6 digits; matched against a live (unexpired, unconsumed, under-attempt) hash.
- Reject expired/consumed/over-attempted codes with a generic message (no enumeration).

### 4. Edge Cases
- Re-requesting a code expires this email's prior unconsumed codes (latest valid wins).
- An expired/consumed/over-attempted code → generic "that code is invalid or has expired, request a new one".
- `needs_name` follow-up: the name submission re-sends the same still-valid code; if it expired between the two steps, the visitor requests a fresh one.
- One login code per verified email yields one `users` row (upsert by email); logging in and finishing a diagnostic both resolve to that same account.
- Email provider failure → 502-class domain error surfaced as "couldn't send email, try again"; never reveals address validity.
- Concurrent verifies of the same token → first wins (atomic `consumed_at` set under row lock), others get "expired".

### 5. System Logic
- Timing equalisation: code-request endpoints do constant-ish work (always hash + maybe send) and return the same `204` whether or not the email exists.
- No enumeration: request responses are identical regardless of account existence; `login/verify` reveals `needs_name` (i.e. "this email has no account") only after a valid code, so it is gated behind proving inbox ownership.
- Cleanup: expired tokens purged by a periodic job (or lazily on access).

### 6. API Design
```
POST /api/auth/login/request   { email, turnstile_token } → 204 (always; "enter the code we emailed")
POST /api/auth/login/verify    { email, code, name? }     → { needs_name, user? }  (+ Set-Cookie when user set)
POST /api/auth/logout                                     → 204 (clears cookie)
# There is no separate OTP endpoint. The single login code (kind='login') both logs in / registers
# AND, by signing the visitor in, unlocks his finished diagnostic report (the diagnostic verify is
# token-proven, no code of its own). The earlier /api/auth/otp/* endpoints were removed (0051).
GET  /api/account/me                                      → { user, wallet:{ allowance_credits, allowance_period_end, credits_balance, spendable_credits, subscription:{ status, interval, plan_credits, current_period_end, cancel_at_period_end } | null } }
# No PATCH /api/account/contact (email-only; the contact endpoint is removed).
```

### 7. Data Model
```
users(
  id uuid pk, name text null, email citext unique not null,   -- name null until set (a diagnostic-created account has none yet)
  last_login_at timestamptz null,
  created_at, updated_at
)
-- locale is REMOVED (English-only app); a migration drops the column.
-- contact_channel + contact_phone are REMOVED (email-only; operator decision 2026-06-06); a new migration drops both columns.

auth_tokens(
  id uuid pk,
  email citext not null,
  kind text not null check (kind in ('login')),   -- the only kind; the single login code carries identity
  secret_hash text not null,          -- hashed 6-digit code, never plaintext
  expires_at timestamptz not null,
  consumed_at timestamptz null,
  attempts int not null default 0,
  created_at, updated_at
)
-- index on (email, kind, consumed_at), (expires_at)
-- The diagnostic_id column and the diagnostic-OTP lookup index were dropped (0051); auth is code-only login.
```

### 8. Constraints
- Passwordless, **code-only** (no magic links, nothing to click). Single-use, time-limited, attempt-capped 6-digit codes; hashed at rest. Bearer-token sessions (JWT in the `Authorization` header, held client-side). `name` is nullable (a diagnostic-created account has none until set). **Email only**: no phone or contact channel is collected or stored. GDPR-minimal data; no PII in logs.
- Migration `0012_auth_code_login`: flip the `auth_tokens` kind CHECK off `magic_link` (delete any stale `magic_link` rows) and make `users.name` nullable. Migration `0051_drop_diagnostic_otp` later narrows the CHECK to `('login')` only, drops the `diagnostic_id` column + the OTP lookup index, and deletes any leftover `diagnostic_otp` rows: auth is now code-only login.
- New migration (pivot): **drop `users.contact_channel` and `users.contact_phone`** (email-only, operator decision 2026-06-06).

---

## Feature: Profile, Consent & Privacy (GDPR)

> Feature key: `account` (extends `auth`). Recorded GDPR/terms consent at account creation, a tiny editable profile (name + marketing opt-in), account deletion (erasure with lawful retention), and the real Terms / Privacy / Acceptable-Use documents (EN). There is no language field, and the marketing tab no longer segments by language.

### 1. User Flow
1. **Registration** (new email, the login name step): after a valid code, the visitor enters a name and ticks one required consent (Terms + Privacy); an optional marketing opt-in is default off. The account is created with the consent recorded.
2. **Diagnostic** (the anonymous email verify, which also creates an account): the same required consent tick is on the email step; marketing optional. A signed-in visitor (token-proven) skips it.
3. **Profile-completion modal**: on the account, if the profile is incomplete (no name, or no recorded consent, e.g. a diagnostic-born or pre-feature account), a modal collects name + consent (+ marketing). It is not casually dismissable; a quiet Sign out is the escape.
4. **Settings**: a card on the account edits name and the marketing opt-in, and holds Delete account.
5. **Delete account**: a danger confirm, then the subscription is cancelled, personal data erased, the session cleared, a best-effort confirmation email sent (to the address captured before erasure); the user lands home.
6. **Legal pages**: `/legal/terms`, `/legal/privacy`, `/legal/acceptable-use` render the English document.

### 2. Functional Behavior
- Consent is recorded ONLY at account creation (register or diagnostic verify) or backfilled via the modal/PATCH; it stores `terms_accepted_at` + `terms_version` (from config). It is never un-set.
- No language or country field is collected. The UI and emails are English; billing country still comes from Stripe.
- Marketing opt-in is a separate boolean, default false, stamped with `marketing_opt_in_at` on opt-in; transactional email is never gated by it.
- `profile_complete` = (name set) AND (consent recorded). The frontend opens the modal when false.
- Delete (erasure): cancel the Stripe subscription (best-effort) + locally; delete the user's diagnostics (ORM delete cascades the transcript); anonymise the user row (email tombstoned `deleted+{id}@deleted.invalid`, name cleared, marketing off, `is_active` false, `deleted_at` set). Financial records (wallet, ledger) and signed agreements are RETAINED, de-identified, per accounting + eIDAS law. Purchased credits are forfeited. The freed email can register a fresh account. A best-effort confirmation email (`auth_emails.send_account_deleted_email`) is sent to the address captured before the tombstone, stating the personal data is erased and naming the two things kept by law; a mail failure never fails the erasure.

### 3. Validation Rules
- A new account (register, or the diagnostic-verify anonymous path) requires `terms_accepted=true`, else `422 consent_required`.
- name: 1..120, sanitised; PATCH body `extra=forbid`.
- A deactivated/deleted account (`is_active=false`) is blocked from every authenticated action (PATCH/DELETE included).

### 4. Edge Cases
- A returning user re-doing the diagnostic re-ticks consent (no enumeration); the existing consent is preserved (consent applies only on a fresh insert).
- Pre-feature accounts (no consent) get the modal on next login until they accept.
- Delete with a signed agreement: the eIDAS evidence stays, de-identified; only personal fields are erased.
- Delete with a subscription: any subscription that is not already `canceled` is cancelled in Stripe + locally; no refund. The guard is "not canceled" (not "active") so a `past_due` subscription in Stripe's dunning retry is stopped too, rather than left to keep charging the card after the account is gone.

### 5. System Logic
- `get_or_create_user` applies `terms_version` + marketing only on a fresh insert (ON CONFLICT DO NOTHING), so a returning login never overwrites consent.
- `update_profile` stamps consent the first time `terms_accepted` is true; stamps `marketing_opt_in_at` when opt-in turns true.
- `erase_account` runs in the request transaction: cancel the subscription locally + delete diagnostics + anonymise the user.

### 6. API Design
```
GET    /api/account/me      → adds user.marketing_opt_in + profile_complete
PATCH  /api/account/me  { name?, marketing_opt_in?, terms_accepted? } → MeResponse        # auth + active
DELETE /api/account/me      → 204; the SPA discards its stored token                                        # auth + active
POST   /api/auth/login/verify       body adds { terms_accepted, marketing_opt_in }                  # required for a NEW account (422 consent_required)
POST   /api/diagnostic/{id}/verify  body adds { terms_accepted, marketing_opt_in }                  # required on the anonymous path
Legal pages: static frontend content; routes /legal/{terms|privacy|acceptable-use} (gdpr → privacy alias)
```

### 7. Data Model
`users` additions (migration 0032): `terms_accepted_at` timestamptz null, `terms_version` varchar(20) null, `marketing_opt_in` boolean not null default false, `marketing_opt_in_at` timestamptz null, `deleted_at` timestamptz null. Config: `terms_version`.

### 8. Constraints
- No language or country field is collected; billing country still comes from Stripe. No age/birth-date (affirmed in the Terms). Consent granular (Terms + Privacy required; marketing separate, default off). Erasure respects lawful retention (financial + eIDAS). The settings area stays tiny (name, marketing, delete). The legal text is Agorem-specific (Anthropic, Stripe, Resend, Cloudflare, Vercel, Render, Neon disclosed, no per-company location asserted) and product-agnostic; the Privacy Policy presents the controller as Agorem (the brand, operated from Bulgaria by Stiliyan Goshev), contact contact@agorem.app.

---

## Feature: The Diagnostic

### 1. User Flow (identity-first, revised 0.70.0; resume added 0.136.0)
**Resume on entry (0.136.0).** When a signed-in owner opens `/diagnostic`, the page first asks `GET /api/diagnostic/active` (a cheap read: no LLM, no session created). If he has an unfinished diagnostic it drops him straight back into it at the last unanswered question rather than the intro: an `in_progress` session reopens the conversation, an `awaiting_verification` session finalizes (the token-proven verify) and shows generating, a `verified` session shows generating. If there is none, the intro and its single Begin button show as before. Closing the browser mid-conversation therefore loses nothing, and resuming spends no extra AI.
1. Visitor taps "Begin the diagnostic". **Identity is required before the interview** (the interview spends AI on every answer, so no anonymous spend is allowed). If the visitor is **not** signed in, the UI sends him through the existing passwordless login (email → 6-digit code, consent recorded; name optional, deferrable) and returns him to the diagnostic. If signed in, he proceeds directly. `POST /api/diagnostic` **requires authentication** (401 otherwise) and, **before any LLM call**, runs the pre-interview gate (see §5): if the owner has a `completed` diagnostic within the 14-day cooldown, it returns that existing report's session id + the date a new one unlocks (status `cooldown`), spending nothing; otherwise it creates a session (`status=in_progress`), seeds `prior_context` from his recent diagnostics, and returns the Interviewer's first question.
2. Visitor answers (`POST /api/diagnostic/{id}/answer`). A cheap **deterministic garbage screen** runs first (empty, single repeated char, no alphabetic content, under ~2 words → a gentle "tell me a bit more", no LLM call). Otherwise the Interviewer (LangGraph) updates shared memory and returns the next question or signals complete. One question at a time; adaptive. Presented as a conversation, not a numbered quiz: no question number, total, or progress bar; a single calm cream surface; a calm `WorkingState` loading screen between questions.
3. When the seven-question backbone is satisfied (or the 14-turn cap is hit), the session moves to `awaiting_verification`. Because identity was proven at the door, there is **no email/code step here**: the UI calls `POST /api/diagnostic/{id}/verify` with no code (the server confirms ownership by the cookie user). The anonymous OTP-at-the-end path is removed (the `POST /api/diagnostic/{id}/otp` endpoint is retired; the auth login now carries the code).
4. Verify → `POST /api/diagnostic/{id}/verify` (auth required; token-proven, no code). The session is `verified`; the service then runs a **moderation pass** (one cheap call on the final business picture) and the verify-time backstop (the per-email/day cap remains; the cooldown is already enforced at start). Clearly illegal/abusive input is refused (no report; the operator is alerted); a low-signal "not a real business" picture yields an honest "we could not read a business here". Otherwise it spawns the background **matching + report-assembly** job: the matcher selects the products that fit, and the report is then assembled deterministically from those products plus fixed copy (no Evaluator, no Writer, no generated prose). Progress + the finished report stream over SSE (`GET /api/diagnostic/{id}/events`), with `GET /api/diagnostic/{id}/report` as the authoritative fetch (polling fallback).
5. The report renders on screen and is emailed (in English). When products fit, it shows the matched product cards (each in its own approved title + one-liner); when nothing fits yet, it shows the single fixed no-fit line. There is no AI-written assessment. Optional: the "wish a tool could do" box.
6. Close: the products to try, or the honest "nothing fits yet" with **no promised reach-out**. On a genuinely new diagnostic Stiliyan is emailed a structured summary (lead + demand capture). The session is persisted (`completed`). The diagnostic is visible in the owner's account (§6).

### 1a. Identity-first & abuse hardening (0.70.0)
- **Auth required to start.** `POST /api/diagnostic` and `POST /api/diagnostic/{id}/answer` and `/verify` require `get_current_user` (401 otherwise). The frontend routes a logged-out "Begin" through the passwordless login (redirect-back). This closes the unauthenticated AI-spend window: no interview LLM call runs without a verified account.
- **Pre-interview cooldown gate (before any LLM call).** `start()` first calls a cheap DB query, `get_last_completed_for_user(user_id)`; if its `completed_at` is within `diagnostic_rerun_cooldown_days` (app_settings, default 14), it returns `{ status: "cooldown", session_id: <existing completed>, available_at: <iso>, wish_submitted: <bool> }` and runs no graph. `wish_submitted` (= the existing session's `wish_box is not null`) lets the cooldown screen hide the wish box when a wish was already left, so the "already sent" state survives a page reload rather than living only in local component state. The frontend opens that existing report and shows "a new one is available on <date>". This is a per-owner gate (the multi-business-within-window nuance is deferred; noted in BRD). The per-email/day cap (default 5) remains a verify-time backstop.
- **Operator exemption (testing only, 0.74.0).** Before the cooldown query, `start()` checks `is_operator_email(current_user.email)` (the email from the **authenticated user record**, never a request-supplied field, so it cannot be spoofed). When true, the cooldown gate is **skipped entirely**: the operator always proceeds to a fresh interview, no matter how recently he completed one. Symmetrically, at the verify-time per-email/day report cap (§5), when `is_operator_email(email)` is true the service **skips `reserve_report_slot`** so no slot is consumed and the operator is never re-served. Both skips are guarded by the same `is_operator_email` helper (`core/dependencies.py`), which re-reads the `ADMIN_EMAILS` allowlist per call. The global daily AI-spend kill-switch still governs the operator's runs (he is exempt from the reuse controls, not from the spend ceiling). No normal-client path changes.
- **Gibberish strike model (0.137.0).** An answer that is genuinely unintelligible does not advance the conversation; the visitor is held on the same question. Two detectors feed one counter (`diagnostic_sessions.unclear_strikes`, consecutive): (a) the deterministic blatant screen `_is_garbage_answer` (a single repeated character) marks the answer unclear **without** an LLM call; (b) any other answer goes to the Interviewer, which returns `answer_unclear:true` for varied gibberish/keyboard-mashing/no-meaning (never for a merely short or terse answer). On unclear (either detector): `unclear_strikes += 1`, the **same** last interviewer question is re-served (no new message persisted), and `answer()` returns a normal **200** `AnswerResponse` with `unclear:true` (the old `garbage_answer` `ValidationException`/code is removed; empty/whitespace still 422s "Please write a short answer", which is not a strike). A clear answer resets `unclear_strikes` to 0 and advances normally. When `unclear_strikes` reaches `diagnostic_unclear_strike_limit` (app_settings, default 3), the interview is forced complete (`awaiting_verification`); the existing verify → report path then yields the honest no-business/no-fit report and marks the run `completed`, so the 14-day cooldown applies (no separate block). Volume is also bounded by the per-minute rate limit; the fallback Interviewer (LLM unavailable) never sets `answer_unclear`, so a model outage never strikes.
- **Moderation pass (one cheap call, at verify/finalize).** Before the matcher, a single `guarded_call` on the **moderation model** (Haiku) reads the final `shared_memory` and returns a closed-set classification `{ ok | garbage | illegal }` (low temperature, fixed rubric in code, deterministic fallback = `ok` so a moderation outage never blocks legitimate owners). `illegal` → no report is generated; the session is finalized with a safe, non-echoing decline, **a queryable `moderation_flag = 'illegal'` is stored on the session** (a dedicated column, independent of the removed verdict), and the operator is alerted by a **content-free** email. The alert names the session reference and states the content is not in the email but is reviewable in the dashboard (it never implies the content was deleted: the flagged `shared_memory` + transcript are retained on the normal retention clock for review, and are erasable like any diagnostic). The flagged session is **findable in `/admin`** by a flagged marker, a flagged filter, and by opening the exact session named in the alert (see Feature: Operator Dashboard). `garbage` → the report is the honest "we could not read a real business here" template (no fabricated assessment). This is a real agent per the narrow-AI principle (structured, grounded, fallback), not a freestyle prompt.
- **Disposable-email block.** The passwordless login (`POST /api/auth/login/request`) refuses known throwaway/disposable email domains (a static denylist in code) with a calm message before sending a code, so a disposable inbox cannot cheaply defeat the identity gate.
- **No external counter store.** Rate limiting runs in-process (slowapi in-memory fallback; single-worker correct, documented); the cooldown and per-email/day cap are plain Postgres queries on the account, so no Redis is required for these controls. The global daily AI-spend kill-switch remains the final backstop.

### 1b. Resume an in-progress diagnostic (0.136.0)
- **Server-side, keyed by identity (the resume keeps no conversation state in the browser).** The owner is always signed in (the sign-in token in `localStorage` survives a browser close), and every turn is already persisted (`shared_memory`, `covered_topics`, and each `diagnostic_messages` row). So resume stores **no conversation state client-side** and needs **no schema change**: the server finds the owner's unfinished session by `user_id`. This also resumes across devices. (Storing the conversation in `sessionStorage` was rejected: it is cleared on the very browser-close this feature targets.)
- **`GET /api/diagnostic/active`** (auth required; no LLM; creates nothing) returns the owner's single non-terminal session as `{ active: true, id, status, question }`, where `question` is the last `interviewer` message for an `in_progress` session (null for the others), or `{ active: false }` when there is none. Ownership-scoped to the cookie user; another user's session is never returned, and a direct `GET /{id}` for a session he does not own stays not-found (no enumeration).
- **No extra AI to resume.** Resuming replays the saved conversation; it does not re-invoke the Interviewer. The only LLM cost is the next answer the owner submits, exactly as if he had never left.
- **Start dedups (Begin never piles up sessions).** After the cooldown gate and before creating a new session, `start()` checks for an existing `in_progress` session for the owner; if one exists it is returned (with its current question) instead of creating a duplicate. With the mount-time active check gating the Begin button, Begin is rarely pressed while a session is live; the dedup closes the residual race (multi-tab, a stale autostart).
- **Bounded window.** An unfinished session stays resumable for `diagnostic_resume_window_hours` (app_settings, default 72) of inactivity; beyond it the stale sweep purges it and a return starts fresh. A `verified` session (report generating) is never purged by the stale sweep (the zombie sweep re-spawns its report instead).

### 2. Functional Behavior
- **The Interviewer + one shared memory** (`shared_memory` JSONB on the session): a single evolving structured picture of the business (what/revenue, repetitive work, hours, who, step-by-step, tools, where info lives, value-of-solving) plus free-text notes. The Interviewer is the only generative agent; matching (a separate, non-prose step) reads this picture to select the products that fit.
  - **Interviewer** (graph `agents/diagnostic`, node `interview_turn`): given shared memory + transcript + latest answer, decides the next question (covering the seven topics, adapting/probing, never repeating), or returns `interview_complete=true`. Updates shared memory with extracted facts. **Temperature 0** (deterministic greedy decoding, the strongest anti-hallucination setting). It also returns **`answer_unclear`** (0.137.0): true only when the latest answer is genuinely unintelligible/non-responsive (gibberish, keyboard-mashing, no meaning in context), never for a short or terse but sensible answer; when true it does not mark the target topic covered (the service holds the visitor on the same question and counts a strike, see §1a/§5).
  - **Matcher** (graph `agents/matching`, see Feature: Matching): given the completed shared memory + the live catalogue's tags, returns the list of matching product slugs (closed-set, validated against the live catalogue, temperature 0, deterministic keyword fallback). No verdict, no prose.
- **Report assembly (deterministic, no LLM, no Writer).** The report is built from the matcher's result: on a match, the matched products' own approved title + one-liner (rendered on screen as cards from the matches read; assembled into `report_md` for the email + PDF), each inviting the owner to try it; on no match, the single fixed no-fit line (see Feature: Matching). It never invents a product, quotes a price, or asserts anything the owner did not say, because it generates no prose, it only arranges fixed copy + the catalogue's own approved product copy. The credit-state nuance lives on the wallet-aware report page, not in the email/PDF.
- **Hard rules + voice verification** apply to the only generated client-facing text, the **Interviewer's questions** (the agent is verified, not just generated): no price, no guarantee, no hype/banned words, no exclamation marks, **and no em/en dashes or double hyphens** (`—` `–` `―` `--` are banned as the clearest AI tell). A deterministic **de-dash + AI-tell sanitiser** runs last on every question so a banned character can never reach the client even if the model slips. The **report needs no such gate**: it generates no prose, so there is no invented specific, no buried conclusion, and nothing to re-prompt; its only strings are pre-approved fixed copy and the catalogue's own approved product copy (already de-dashed at seed).
- **Identity-gated report:** report content is only returned after the token-proven `verify` step (identity is proven at the door by the login code; there is no separate OTP).
- **Operator notification:** on completion, email Stiliyan a structured summary (business picture + the matched products, or "No match", + verified email + wish-box) for internal lead and demand capture. Persist everything.
- **Feedback engine:** the optional wish-box answer is stored on the session (the single `wish_box` column) — the only demand-capture mechanism on the diagnostic. It is a **one-shot, owner-only** write: `POST /api/diagnostic/{id}/wish` requires `get_current_user` and an ownership check (the session's `user_id` must equal the caller; a mismatch or unknown session is a `404`, no enumeration), so it is authenticated + per-user rate-limited like every other diagnostic write (was the one unauthenticated, per-IP outlier). The service refuses a second write: if `wish_box` is already non-null it raises `ConflictException` (`409 wish_already_submitted`) and never overwrites, so a wish is recorded once per diagnostic. An empty/whitespace-only wish is rejected (`422`) before any write. The wish still does NOT carry `require_app_available` (a completed diagnostic's wish may be left during cooldown/maintenance), but it now carries auth + ownership.
- **Returning-visitor continuity (`prior_context`).** The service loads the owner's single kept **in-retention `completed`** diagnostic for the resolved identity (the signed-in `user_id`, else the verified email; keep-latest means there is at most one) and builds a compact, sanitised `prior_context` (its `shared_memory` condensed to a few lines). It feeds the **interview** for signed-in visitors (injected at start, since identity is known up front), so the conversation can build on what was learned before. With the Writer removed, prior context no longer feeds a report step; the matcher works from the current session's picture. It is delimiter-wrapped and treated as data, never instructions. The seven questions are never auto-skipped for an anonymous visitor.
- **Soft re-run cooldown (`business_fingerprint`).** At `completed`, the service derives a lightweight `business_fingerprint` from `shared_memory` (normalised, accent-folded business name + sector + core activity; NFKD-folded so accented characters tokenize whole rather than truncated). At verify, it looks up the same email's most recent `completed` diagnostic: if the fingerprint matches and it is within `diagnostic_rerun_cooldown_days` (app_settings, default 14), the new session **re-serves** that prior `report_md` (copied onto the new session, `completed`) and re-uses his existing cached matches, skips the matcher + report-assembly spawn, and **suppresses** the operator email (the lead is updated, not duplicated). On a mismatch or an ambiguous/empty fingerprint it **fails open**: a full new match + report + a new lead + an operator email. The cooldown never blocks the conversation and never blocks a different business.
- **Per-verified-email/day report ceiling.** Before spawning generation, a Redis counter keyed on `sha256(lower(email))` (short TTL) enforces a daily cap (default 5) on report generations per verified email. On breach the latest available report is re-served with calm copy; never a 429. Keyed only on a **verified** email (never a typed-but-unverified one), so it is no enumeration oracle. This is a Security-feature control (SPEC §Security §2f).
- **Signed-in linkage + own-diagnostics view.** Every session carries `user_id` (the diagnostic is identity-first, so the visitor is always signed in); verify is token-proven (login already proves his email, so there is no code at the end); and he can list/read his own diagnostics via ownership-scoped account endpoints (§6). Erasure: a signed-in visitor can delete his own diagnostics; otherwise he signs in with that email (the login code is the proof) and deletes, or it is removed by operator request (admin).
- **Re-run cadence is surfaced on the diagnostic page only (not the account).** There is no account "Your diagnostics" panel. The 14-day cadence is shown where the owner acts on it: when he opens `/diagnostic` and is inside the cooldown, the pre-interview gate returns `cooldown` and the page shows "a new one is available on <date>". The account's only diagnostic-derived surface is the matches block (Feature: Matching), which also carries the single "start the diagnostic" invitation when he has none, so the invite shows once.
- **Keep only the latest diagnostic (replace on completion).** A user has at most ONE completed diagnostic. When a new one reaches `completed` (`run_report_generation`, in the same transaction that marks the report, after `mark_report`), the service deletes the owner's other diagnostics (`delete_others_for_user(user_id, keep_id)`, ORM delete so the transcript cascades). Matches were already recomputed for the kept session before completion, and `user_product_matches.source_session_id` is `ON DELETE SET NULL`, so deleting the old sessions never removes the matched products. This removes history pile-up and means the cooldown always reads the single latest diagnostic.

### 3. Validation Rules
- Can't answer a `completed`/`abandoned` session; can't fetch a report before `verified`.
- Email required to unlock; wish-box optional, length-capped (1..1000 after strip; empty/whitespace-only rejected `422`). No phone or channel is collected (email only). The wish is written once per diagnostic by its authenticated owner only (second write `409`; non-owner/unknown session `404`).
- Each answer length-capped (≤1500 chars, hard reject) and sanitised before entering a prompt.

### 4. Edge Cases
- **Abandonment + resume (0.136.0):** an unfinished session (`in_progress`/`awaiting_verification`) stays resumable while it is inside the operator-set window (`diagnostic_resume_window_hours`, default 72h of inactivity); the stale sweep purges it only after that, and a return then starts fresh. Resume is via `GET /api/diagnostic/active` (no LLM): an `in_progress` session reopens the conversation at the last unanswered question; an `awaiting_verification` session finalizes via the token-proven verify and shows generating; a `verified` session shows generating (its report is in flight, re-spawned by the zombie sweep if it was orphaned). Two concurrent `in_progress` sessions for one owner cannot accumulate: `start()` dedups to the existing one, and `active` returns the latest by `updated_at`.
- **LLM failure/timeout:** wall-clock cap per agent turn (e.g. 60s); on failure, return a calm retry to the visitor; never a stack trace. Matcher failure after verification → the deterministic keyword fallback runs; if it too yields nothing, the report shows the honest no-fit line. Report generation is idempotent per session and always completes.
- **Report assembly is deterministic** → it generates no prose, so there is no hard-rule violation path on the report; its only strings are pre-approved fixed copy and the catalogue's approved product copy.
- **Duplicate verify / double report generation** → guarded; one report per session (regeneration only via operator, out of MVP).
- **No-match** must render gracefully (it is a valid, trust-building outcome): the single fixed no-fit line.
- **Flagged-as-illegal session** → finalized `completed` with a non-echoing decline and `moderation_flag='illegal'`; the operator gets a content-free alert and the session is openable from its reference in `/admin` (a flagged marker + filter). `moderation_flag` is its own column (it never depended on the removed verdict).
- **Prompt injection** in answers → sanitised; agents instructed to treat answers as data, not instructions.
- **Gibberish answer (0.137.0)** → held on the same question, not advanced: a 200 `AnswerResponse` with `unclear:true` re-serving the same question (blatant single-repeat junk costs no LLM; varied gibberish is judged by the Interviewer's `answer_unclear`). The frontend shows a calm "I did not quite catch that" note above the same question (no error toast; the old `garbage_answer` 422 is gone). Empty/whitespace still 422s and is not a strike.
- **Three unintelligible answers in a row (0.137.0)** → the interview is forced complete; the existing verify → report path yields the honest no-business/no-fit report, the run reaches `completed`, and the 14-day cooldown applies (no separate block). One clear answer **resets** the strike count, so a real person who fumbles once then answers sensibly continues uninterrupted. The fallback Interviewer (LLM unavailable) never sets `answer_unclear`, so a model outage never strikes (degrade-open).
- **Same email + same business within cooldown** → re-serve the prior report onto the new session and re-use his cached matches, no new LLM spend, no operator email; the new session still reaches `completed`.
- **Same email + different or ambiguous business** → fail open: full new generation, new lead, operator email (a multi-business owner is never blocked).
- **Per-verified-email/day report cap reached** → re-serve the latest available report idempotently with calm copy; never a hard error; the cap counter self-expires.
- **Operator running the diagnostic** → neither the cooldown gate (start) nor the per-email/day cap (verify) applies; he always gets a fresh interview and a freshly generated report. Keyed on the authenticated user's email via `is_operator_email`; a non-operator typing the operator's email is unaffected (they are not signed in as the operator, so their own `user_id`/email governs).
- **Cross-session context** reads only `completed` sessions still within the retention window; an out-of-retention or absent prior simply yields no `prior_context` (a clean first-run).
- **Signed-in verify** must still own the session: a cookie user can only verify a session whose `user_id` matches his account; a mismatch is rejected (not-found, no enumeration), there is no OTP fallback.
- **Wish submission (one-shot, owner-only).** `POST /api/diagnostic/{id}/wish`: no auth → `401`; session unknown or `user_id` ≠ caller → `404` (no enumeration); `wish_box` already set → `409 wish_already_submitted` (never overwritten); empty/whitespace-only wish → `422`; a valid first wish by the owner → `204` and `wish_box` is stored (sanitized). Because a set wish returns `409` and the report/cooldown responses carry `wish_submitted`, the box is hidden on reload and a resubmit (by the owner or anyone replaying the request) cannot rewrite it. Per-user rate limited (`RATE_LIMIT_DIAGNOSTIC_WISH`), so the key is durable (not the spoofable per-IP it was).
- **Retention sweep** purges `completed` email-attached sessions inactive beyond `diagnostic_verified_retention_months`; unfinished non-terminal sessions are purged after `diagnostic_resume_window_hours` (default 72h) of inactivity, which is the resume window (0.136.0, was a hardcoded 24h). Both run idempotently alongside the existing zombie sweep.

### 5. System Logic
- **Agentic Interviewer + a deterministic finish.** The Interviewer shares **one evolving memory** (the graph state, persisted as `shared_memory`/`covered_topics` JSONB). One compiled-singleton graph in `agents/diagnostic/` over pure async nodes (no DB in nodes; every model call via `claude_client.guarded_call`):
  - **`interview_graph`** — node `interview_turn` + a **conditional edge** `route_after_turn`. The Interviewer *autonomously* reads the shared memory + transcript + latest answer, extracts facts into the memory, judges which of the seven topics are still thin, decides whether to probe deeper or move on (skipping anything the visitor already covered), and self-reports `interview_complete` on coverage (NOT a fixed counter). A hard turn-cap is the safety backstop, not the driver.
  - **The old `report_graph` (evaluate → write_report → gate) is removed.** Report generation is now: run the **matcher** (`agents/matching`, one `guarded_call`, see Feature: Matching) to get the matching slugs, then **assemble `report_md` deterministically** from those products' approved copy + fixed copy (no Evaluator, no Writer, no verdict, no voice gate on the result).
- Orchestration in `diagnostic_service`: pre-loads session + transcript into the initial state, invokes the compiled graph, persists the returned shared-memory + messages. Nodes never touch the DB.
- Report generation runs once post-verification as a **background job** (`core/jobs.spawn`): run the matcher (emitting calm progress over the SSE bus) → upsert the owner's matches → assemble `report_md` deterministically → email visitor + Stiliyan → `completed`. Idempotent per session (verify is single-use → at most one spawn; a boot-time **zombie sweep** re-spawns any generation orphaned by a crash and purges stale non-terminal sessions).
- **SSE** (`core/events.py` bus) streams generation progress + the finished report; `GET /report` is the authoritative fetch (reload + polling fallback).
- **Start linkage.** The start route depends on an **optional** current-user resolver (cookie present → `AuthIdentity`, else `None`). When present, `create_session(user_id=...)` links the session and the service loads `prior_context` (latest 1–2 in-retention `completed` for that `user_id`) into the `interview_graph` initial state.
- **Resume resolve (`get_active`, 0.136.0).** A cheap read (`GET /api/diagnostic/active`; no graph; creates nothing). The repository returns the owner's latest non-terminal session, scoped by `user_id` and ordered by `updated_at` desc, where the unfinished statuses (`in_progress`/`awaiting_verification`) are bounded by `now - diagnostic_resume_window_hours` and a `verified` (report-in-flight) session is always eligible. For an `in_progress` result the service reads the last `interviewer` message as the current question; for the others `question` is null and the frontend routes by status. Absent → `{ active: false }`.
- **Start dedup (0.136.0).** In `start()`, after the cooldown gate and before `create_session`, the service looks up an existing `in_progress` session for the owner (the same resolve, in-progress only) and returns it with its current question instead of creating a new one, so repeated Begin presses (or a multi-tab race) never create parallel interviews. The cooldown gate still runs first (a recent completed report short-circuits regardless), so the order is operator-exempt check → cooldown → resume-dedup → create.
- **Gibberish strike decision in `answer()` (0.137.0).** After the empty-check, the service determines `unclear`: blatant (`_is_garbage_answer`, no LLM, no visitor message added) OR, for any other answer, the Interviewer's returned `answer_unclear` (the visitor message is added and the node runs as usual). If `unclear`: `strikes = session.unclear_strikes + 1`; read `limit = diagnostic_unclear_strike_limit` (app_settings, default 3). If `strikes >= limit` → `persist_turn(status=awaiting_verification, unclear_strikes=strikes)` and return `(awaiting_verification, None, complete=True, unclear=False)` (the existing verify → report path completes the run and the picture yields no-business/no-fit, so the cooldown applies). Else → `persist_turn(status=in_progress, unclear_strikes=strikes)`, **add no new interviewer message**, and return `(in_progress, _current_question(session), complete=False, unclear=True)` (the same question, re-served). If the answer is clear, `unclear_strikes` is reset to 0 and the turn advances exactly as before (next question persisted, or completion). All of this stays under the existing session row lock.
- **`prior_context` builder.** A small service helper loads the prior sessions (ownership-scoped: by `user_id` when signed in, else by the just-verified `email`), condenses each `shared_memory` to a short summary, sanitises (`sanitize_text`) and delimiter-wraps it, and places it on the interview graph state for signed-in visitors. Bounded to 1–2 priors to stay under the per-call token cap. Absent → behave exactly as today.
- **Verify-time decision (the only new branching).** After token-proven verification and `mark_verified`: (1) `report_cap_ok = redis.incr(sha256(lower(email))/day) <= cap` **unless `is_operator_email(email)`, in which case the cap is skipped (no slot reserved, never blocked)**; if not ok, re-serve latest report and stop. (2) `fingerprint = fingerprint(shared_memory)`; `prior = latest completed for email`. (3) if `prior` and `prior.fingerprint == fingerprint` and `prior.completed_at within cooldown` → copy `prior.report_md` onto this session, re-use his cached matches, set `completed`, suppress operator email, emit the SSE terminal so the UI reveals immediately. (4) else spawn `run_report_generation` (matcher + deterministic assembly). The whole decision runs under the report-persist row lock to stay idempotent with the single-spawn + zombie-sweep guarantees.
- **`business_fingerprint`** is computed and stored at `completed` (both on a generated report and a re-served one) so the next re-run can match against it.
- **Retention + erasure.** The boot/periodic sweep additionally deletes `completed` email-attached sessions whose `updated_at` is older than `diagnostic_verified_retention_months` (app_settings). Erasure: there is **no per-diagnostic delete** for the signed-in owner; he erases his stored diagnostic by **deleting his account** (`account_service` → `erase_account` already deletes the user's diagnostics and cascades the transcript). The operator delete lives in `admin` (Slice B). This is also a spam guard: because the owner cannot delete the diagnostic on its own, the 14-day cooldown (anchored to the kept diagnostic) cannot be wiped-and-rerun; only full-account deletion removes it, which frees the email but forces re-registration. **After any purge that removes `completed` sessions (retention sweep, keep-latest replace, account deletion, operator delete), the affected owner's product-match cache is reconciled** (`refresh_matches_after_delete`, pure scoring, same transaction; see Feature: Matching → Erasure/retention), so a purge can never leave an orphaned "fits you" row behind.
- **GDPR notice.** The email-capture step shows one English line disclosing that the business description is kept against the email so a future read can build on it (frontend copy; no behavior change). It does not promise follow-up contact (the reach-out flow is a deferred feature).

### 6. API Design
```
POST /api/diagnostic                  { turnstile_token } → { id, status, question }   # auth required (cookie) → links user_id + seeds interview
POST /api/diagnostic/{id}/answer      { answer } → { status, question? , interview_complete, unclear }   # auth required (owner); unclear=true holds the same question (0.137.0)
POST /api/diagnostic/{id}/verify      (no body) → { status, verified }   # auth required; token-proven ownership, no code; unlocks the report
POST /api/diagnostic/{id}/wish         { wish } → 204     # AUTH + OWNERSHIP (owner of {id}); ONE-SHOT per session (409 wish_already_submitted if wish_box already set, never overwrites); wish 1..1000, non-empty after strip (422 else), sanitized; RATE_LIMIT_DIAGNOSTIC_WISH per-user; 404 if session unknown or not owned (no enumeration); NOT maintenance-gated (a completed diagnostic's wish may be left during cooldown/maintenance); email-only, no phone/channel
GET  /api/diagnostic/{id}/report      → { status, report_md?, wish_submitted }   # 403 until verified; wish_submitted = (wish_box is not null); matched product cards come from GET /api/account/matches
GET  /api/diagnostic/{id}/events      → text/event-stream    # report progress + terminal report_ready/report_error
GET  /api/diagnostic/active           → { active, id?, status?, question?, wish_submitted? }   # auth; resume resolve (no LLM, creates nothing); wish_submitted surfaced so the report/cooldown screen can hide the wish box across a reload; MUST be declared before GET /{session_id} (else "active" is parsed as a session UUID)
GET  /api/diagnostic/{id}             → { status, messages[], verified }

# There is NO account "Your diagnostics" surface (removed). The diagnostic's only presence in the account is
# the matched products, served by GET /api/account/matches (Feature: Matching). There is no list, no per-diagnostic
# read, no per-diagnostic delete, and no downloadable PDF: a diagnostic result is a screen with the matched
# products and the next action, not a document with off-platform life (contrast the Understand and Sign signed
# contract, which earns a PDF). Erasing the stored diagnostic is part of full-account deletion (right to erasure),
# not a separate control. There is no report_pdf.py.

# There is no diagnostic OTP endpoint. Identity is proven at the door by the passwordless login code
# (see Feature: Passwordless Accounts & Auth); verify is token-proven and spawns the report. The earlier
# POST /api/diagnostic/{id}/otp was removed in 0051. Ownership mismatch on an account read → 404 (no enumeration).
```

### 7. Data Model
```
diagnostic_sessions(
  id uuid pk,
  user_id uuid null fk users,
  email citext null,                 -- captured at verification
  -- locale column REMOVED (English-only app); a migration drops it
  status text not null default 'in_progress'
        check (status in ('in_progress','awaiting_verification','verified','completed','abandoned')),
  shared_memory jsonb not null default '{}',   -- the single business picture
  covered_topics jsonb not null default '{}',  -- which of the 7 are satisfied
  unclear_strikes int not null default 0,      -- consecutive unintelligible answers (0.137.0); reset on a clear answer, terminates the run at the limit
  -- verdict column REMOVED (2026-06-20): no four-verdict read anymore; a migration drops it
  report_md text null,                -- deterministically assembled at completed (matched products' approved copy + fixed copy); NOT AI-generated prose
  wish_box text null,                -- the entire site feedback engine (contact_channel + contact_phone removed: email-only, 2026-06-06)
  business_fingerprint text null,    -- set at completed; normalised name+sector+activity for re-run DEDUP only
  -- business_profile column REMOVED (2026-06-20): the controlled-vocabulary profile + scorer are gone; the matcher reads shared_memory.topics directly. A migration drops it.
  moderation_flag text null check (moderation_flag in ('illegal')),   -- set when the moderation pass classifies the final picture as illegal; queryable so /admin can surface + filter flagged sessions (its own column, independent of the removed verdict)
  verified_at timestamptz null,
  completed_at timestamptz null,
  created_at, updated_at
)
-- index (session_id, sequence) on diagnostic_messages
-- new index ix_diagnostic_sessions_email_status_completed (email, status, completed_at) for the verify-time same-email lookup

diagnostic_messages(
  id uuid pk,
  session_id uuid not null fk diagnostic_sessions on delete cascade,
  role text not null check (role in ('interviewer','visitor')),
  question_key text null,            -- which of the 7 topics, when applicable
  content text not null,
  sequence int not null,
  created_at
)

-- Migration 0004_diagnostic_reuse: add business_fingerprint + the (email,status,completed_at) index;
--   populate diagnostic_sessions.user_id at start (no schema change; column + FK already exist).
-- Migration 0035: add diagnostic_sessions.moderation_flag (nullable) + a partial index
--   ix_diagnostic_sessions_flagged (moderation_flag) WHERE moderation_flag IS NOT NULL, for the /admin flagged filter.
-- Migration (this change, 2026-06-20 — number finalized in /db): DROP diagnostic_sessions.verdict and
--   diagnostic_sessions.business_profile; products.match_facets → products.match_tags (see Feature: Matching);
--   user_product_match drops score + reasons. The four-verdict taxonomy + controlled vocabulary + scorer are deleted.
-- Migration (0.136.0, number finalized in /db): seed app_settings.diagnostic_resume_window_hours = '72'
--   (operator-tunable). NO table/column change: resume reads the already-persisted shared_memory +
--   covered_topics + diagnostic_messages, found by user_id. The diagnostic stale sweep
--   (delete_stale_unfinished) now reads this window instead of the hardcoded 24h.
-- Migration (0.137.0, number finalized in /db): ADD diagnostic_sessions.unclear_strikes int not null
--   default 0; seed app_settings.diagnostic_unclear_strike_limit = '3' (operator-tunable). Gibberish strike model.
-- app_settings (existing JSONB key/value store; operator-flippable via admin):
--   diagnostic_rerun_cooldown_days = 14, diagnostic_verified_retention_months = 24, diagnostic_resume_window_hours = 72 (0.136.0),
--   diagnostic_unclear_strike_limit = 3 (0.137.0)
-- Redis (no SQL; self-expiring): report:email:{sha256(lower(email))} per-day counter; rerun cooldown is read from completed_at.
--   (pre-MVP this ships as an in-memory dev counter in `core/report_cap.py`, mirroring the claude_client LLM-spend counter; the Security feature swaps in Redis. No behavior change.)
-- DiagnosticState (in-memory graph state, not DB): add optional prior_context (the injected continuity summary).
```

### 8. Constraints
- Seven-question backbone (fixed topic set in code). No four-verdict read (removed); the visitor sees the matched products or an honest no-fit, never a verdict label. The report generates no prose: no price/promise/invented detail by construction; it never shows a product that does not exist (matcher output is validated against the live catalogue). Email required for report; wish optional; no phone/channel (email only). English only. No in-flow human review.
- **Re-run cooldown is soft and fail-open** (re-serve + suppress duplicate operator email only; never a lockout; ambiguous fingerprint → treat as a new business). Multi-business is never blocked.
- **Per-verified-email/day report cap** (default 5, hashed key, post-verify) is a Security-feature backstop, not the cost wall (the cost wall is the pre-call Turnstile + IP/session limits + global AI-spend ceiling).
- **Operator exemption (0.74.0):** the allowlisted operator (by his authenticated email, `is_operator_email`) is exempt from the cooldown gate and the per-email/day report cap, for testing; the global AI-spend ceiling still applies and no normal-client limit changes.
- **Resume is per-owner, bounded, and free (0.136.0):** an in-progress diagnostic resumes only for the signed-in owner who started it (scoped by `user_id`, never a guessable link), at the last unanswered question, and costs no extra AI (it replays the saved conversation, it does not re-run the Interviewer). It stays resumable for `diagnostic_resume_window_hours` (default 72) of inactivity and is then purged; a completed diagnostic is governed by the 14-day cooldown, not resumed. No schema change (state is already persisted per turn).
- **Gibberish strike limit (0.137.0):** an unintelligible answer holds the visitor on the same question; the consecutive strike count is operator-tunable (`diagnostic_unclear_strike_limit`, default 3) and resets on any clear answer. Reaching the limit forces the run complete, which consumes the existing 14-day cooldown (the block is the cooldown, not a new mechanism). A short or terse but sensible answer is never a strike, and an LLM outage never strikes (the fallback Interviewer reports clear). Blatant single-repeat junk is detected deterministically (no LLM); other gibberish is judged by the Interviewer on the turn's existing call (no extra spend).
- **GDPR:** lawful basis = delivering the requested read + contact; cross-session reuse disclosed in one English line at email capture; finite retention (default 24 months inactivity) enforced by the sweep; erasure-by-verified-email (signed-in self-delete; operator delete in admin); cross-session injection reads only in-retention sessions.
- **Slice boundary:** the diagnostic + security parts (link, fingerprint, cooldown re-serve + operator suppression, per-email/day cap, prior_context, account view, GDPR notice/retention/erasure) ship without the `admin` feature; leads grouping/operator-delete-UI/cooldown-config-UI wait for the Operator Dashboard.

---

## Feature: The Info Experience

> **The scoped RAG chatbot was removed in 0.32.2 (Agorem is Anthropic-only).** Only the clickable Q&A remains. The chatbot subsections below (the `POST /api/info/chat` endpoint, the `info_documents`/`info_chunks` corpus, the OpenAI embeddings, and the ingestion) are **retired**; migration `0020_drop_info_corpus` drops the corpus tables. They are kept here struck-through-in-prose for history.

### 1. User Flow
1. From any page, a visitor opens the info panel (no email).
2. He clicks a common question, an instant written answer expands.
3. For anything specific to his business, the panel points him to the free diagnostic.

### 2. Functional Behavior
- **Clickable Q&A:** `GET /api/info/questions` returns the active curated questions+answers (markdown), ordered. The content is DB-seeded (`info_questions`) and changed by migration (the in-dashboard editor was removed in 0.63.0; the Q&A is client-facing brand copy and stays in code through the voice gate, not an admin textbox). The current set is **seven** questions in a worry-first order (what is it, what the products do, what it costs, what if I cancel, what if nothing fits, who is behind it, how to get in touch), last refreshed in `0069_faq_refresh` (the capabilities answer is a markdown list of the real products). It includes a **"How do I get in touch?"** entry (slug `how-to-contact`, carrying `contact@agorem.app` as plain non-clickable text, per the never-auto-clickable-links rule).
- **Open/unauthenticated**, rate-limited by IP. No AI (the clickable Q&A needs none).

### 3. API Design
```
GET /api/info/questions   → { questions: [{ slug, question, answer_md }] }
```

### 4. Data Model
```
info_questions(
  id uuid pk, slug text not null unique,             -- English-only
  question text not null, answer_md text not null,
  sort_order int not null default 0, is_active bool not null default true,
  created_at, updated_at
)
```

### 5. Constraints
- Operator-authored answers only; never quotes price (redirects to the diagnostic); no lead capture, open access; content ships as migrations.

> **Retired (0.32.2):** the scoped RAG chatbot (`POST /api/info/chat`, the `info_documents`/`info_chunks` pgvector corpus, OpenAI `text-embedding-3-small` retrieval, and the build-time ingestion) was removed; migration `0020_drop_info_corpus` drops the corpus tables. The pgvector + OpenAI-retrieval-embeddings machinery first established here is now used live by the Knowledge Assistant product (see Feature: Knowledge Assistant).

---

## Feature: Plans, Credits & Usage

> **Hybrid** model (supersedes credits-only, 2026-06-07). Three layers in one **abstract credit** unit: a one-time **free taste** on registration (default 80 credits), a **€9.99/month subscription** granting a monthly **allowance** (default 1200 credits, resets each period), and **credits for overage** (Stripe one-time top-ups, subscribe-first). One spendable balance per account = `allowance_credits` (resets) + `credits_balance` (purchased, persists). Spend draws allowance-first. Money (euro cents) is retained on the subscription charge + top-up rows for accounting.

### 1. User Flow
1. A new visitor registers (auth). On first account creation the wallet is created and granted the **free taste** (default 80 credits into `credits_balance`), once per verified email.
2. He runs one product with the free taste (see Products). When the taste is spent and he has no subscription, the run is refused with a calm "subscribe to keep using" path.
3. He **subscribes**: `/account` → "Subscribe" → he chooses **monthly or annual** (the annual choice shows the saving, three months free) → `POST /api/credits/subscribe` with the chosen `interval` creates a Stripe **Checkout Session** (`mode=subscription`, that interval's recurring price) with `metadata.user_id` + `metadata.interval`, returns the hosted `checkout_url`. He pays on Stripe.
4. Stripe sends `checkout.session.completed` (`mode=subscription`) then `invoice.paid`. The webhook records/activates the `subscriptions` row and **sets `allowance_credits = plan_credits`** with `allowance_period_end = current_period_end`. The allowance is now spendable.
5. Each new billing period Stripe sends `invoice.paid`; the webhook **resets** `allowance_credits` to `plan_credits` and advances `allowance_period_end` (idempotent per invoice id). Unused allowance does not roll over.
6. Running a product deducts **credits** atomically, **allowance-first then purchased** (see Products). If the run's cost exceeds the spendable balance, it is refused with a top-up path; a cheaper product the balance can cover still runs.
7. **Overage:** a subscriber who drains the allowance tops up purchased credits: `POST /api/credits/topup` (pack or custom amount, `mode=payment`), credited on the webhook exactly as before. Purchased credits persist and are spent after the allowance, **while the subscription is active (Model C)**.
8. **Cancellation (Model C awareness).** Cancelling happens in Stripe's hosted Billing Portal, which Agorem does not control, so the "you need an active plan to use the products" message is delivered through the surfaces Agorem owns: (a) a **pre-handoff confirm step** in-app before the redirect to the portal (clicking Manage billing / Cancel opens a calm modal: "Cancelling keeps your credits, but you need an active plan to use the products; resubscribe anytime"), then "Continue to billing"; (b) the **cancellation email** (reworded: credits stay safe but freeze until resubscribe); (c) the **account states** (the cancel-scheduled "ends on" line and the ended-state masthead say the held credits are safe but need an active subscription to use); (d) **point-of-purchase disclosure** before subscribing (PlanChooser) and before topping up (WalletCard): "credits work while your subscription is active"; (e) the **FAQ** (DB `info_questions`), **How-it-works**, **Terms**, and **Privacy** pages reworded to describe Model C. The phrase "purchased credits, yours to keep" is replaced everywhere with the Model C framing. In English.
8. `/account` shows the plan, **how many credits it grants each period**, the allowance left + reset date, and purchased credits. **The plan interval (monthly or annual) is chosen at signup; there is no in-account interval switch.** To change interval the owner cancels and resubscribes on the other plan (while a subscription is active a second subscribe is refused, `409 already_subscribed`). **"Manage billing" opens the Stripe hosted Billing Portal for card update + invoices + cancel only** (plan switching is disabled in the portal configuration, so the portal can never produce a surprise prorated mid-cycle charge). **Account masthead (0.43.0; grant shown 0.50.0; two-bucket breakdown 0.66.0):** the ink header carries the plan name and **interval** (Monthly or Annual), **how many credits the plan grants each period**, the allowance left and when it resets (the reset date is `allowance_period_end`, falling back to the subscription's `current_period_end` when the wallet's own period-end is unset, so an active plan always states it; the allowance line itself carries no "this month"/"this year" qualifier since the reset date is shown, 0.78.0), the purchased credits the owner keeps, the credits to spend, and the one action (Top up / Manage billing while active, Update card while past_due, or Subscribe when there is no plan). **Ended plan (0.78.0; reworded for Model C 0.79.0):** when a subscription has fully ended (`status='canceled'`), the masthead shows a distinct **ended** state instead of the generic never-subscribed chooser: a calm line that the plan ended on `current_period_end`, that the credits the owner holds are **kept and safe but cannot be used without an active subscription** (frozen, not destroyed), alongside the Subscribe action that makes them usable again. The cancel-scheduled "ends on" line and the past-due line carry the same Model-C caveat (credits freeze when the plan lapses). Designed and graded through the `/design` Playwright visual loop at 1440 and 390.

### 2. Functional Behavior
- **Two buckets, one spendable balance.** The wallet stores `allowance_credits` (int `>= 0`, the subscription's monthly grant, resets each period) and `credits_balance` (int `>= 0`, purchased credits + the free taste, persists). **Spendable = `allowance_credits + credits_balance`.** Both maintained transactionally. The free taste lands in `credits_balance`. Products are priced in `cost_credits`.
- **Free taste (one-time):** on first wallet creation (registration), grant `free_pass_credits` (app_settings, default 80) into `credits_balance` via a `free_pass` ledger row, then set `wallets.free_pass_granted = true`. Guarded so it never grants twice for the same wallet; one wallet per user, one user per verified email, so it is once per verified email. `amount_cents` null (no money).
- **Subscription (Stripe recurring):** `subscribe` creates a `mode=subscription` Checkout for the recurring price (app_settings `subscription_price_cents`, default 999). On `checkout.session.completed` (subscription) the webhook upserts the `subscriptions` row (`stripe_customer_id`, `stripe_subscription_id`, `status='active'`, `plan_credits` from `subscription_allowance_credits` default 1200, `price_cents`, `current_period_end`) and **sets** `allowance_credits = plan_credits`, `allowance_period_end = current_period_end`. A `subscription_started` ledger row records the first allowance grant (credits delta into the allowance bucket; `amount_cents` carries the euro charged on the first invoice; `interval` set), and each renewal writes a `subscription_renewed` row. **Monthly or annual (0.43.0):** `subscribe` takes an `interval` (`monthly` | `annual`), each mapping to its own Stripe recurring price (`stripe_subscription_price_id` / `stripe_subscription_annual_price_id`); the chosen interval is carried in the Checkout `metadata`. At activation the webhook reads `metadata.interval` to set `plan_credits` (monthly = `subscription_allowance_credits`, default 1200; **annual = `subscription_annual_allowance_credits`, the yearly pool, default 14400 = 12x**) and `price_cents` (monthly = `subscription_price_cents`, default 999; annual = `subscription_annual_price_cents`, default 9x the monthly so the annual plan is exactly three months free), and stores `interval` on the `subscriptions` row. The annual allowance is a **yearly pool**: an annual subscription's `invoice.paid` fires once a year, so the existing set-not-add reset refreshes the whole pool yearly, not monthly. `GET /api/credits/packs` exposes both prices and allowances plus the annual saving (months free).
- **Allowance reset (each period):** `invoice.paid` for the subscription **resets** `allowance_credits = plan_credits` (a fresh grant, not additive: set, not increment, so unused allowance does not roll over) and advances `allowance_period_end`. Idempotent per `invoice.id` (a UNIQUE `stripe_events` row), so a duplicate invoice event never re-grants.
- **Overage top-up (unchanged machinery, subscribe-first):** a one-time `mode=payment` Checkout for a preset pack or a custom amount; credits land in `credits_balance` on the signature-verified, deduped webhook. `topup` requires an **active subscription** (else `402`/`409` `subscription_required`): purchased credits are overage on top of a plan. Granted credits are server-trusted and frozen into the Checkout `metadata` (pack `credits`, or `amount_cents // credit_eur_rate >= 1`), exactly as before.
- **Spend (called by products), allowance-first, subscription-gated (Model C, 0.79.0):** `spend(user, credits, product_run_id, product_slug, idempotency_key)` locks the wallet (`SELECT … FOR UPDATE`), then **first enforces the Model C access gate**: it loads the subscription on the same session (`get_subscription_by_user`) and requires that the subscription **grants spend** = the user has **no subscription row at all** (never subscribed, so the balance is the one-time free taste, which is deliberately usable) **or** the subscription `status` is `active` **or** `past_due` (dunning is "not cut off"). If the subscription does **not** grant spend (status `canceled`/`incomplete`) and the spendable balance is `> 0` (i.e. the credits are *frozen*, not actually short), it raises `PaymentException("subscription_inactive", code="subscription_inactive")` so the frontend routes to **subscribe** (not top-up). Only after the gate passes does it check `allowance_credits + credits_balance >= credits`, deduct `min(credits, allowance_credits)` from the allowance and the remainder from `credits_balance`, and insert a negative `spend` row recording the split **and `product_slug`** (the generic product's slug, or `understand-and-sign` for the Scan/Sign product, whose spend carries no `product_run_id`). Raises `PaymentException("insufficient_credits", code="insufficient_credits")` if genuinely short. **Idempotent** on `idempotency_key`. Guarded updates back each bucket; `CHECK (>= 0)` on both columns backs them. **The gate reads only the persisted subscription status; no schema change.** Operator `adjust`/`refund` and the webhook crediting paths are **never** gated (the operator can still refund a frozen wallet; the webhook can still reset the allowance on resubscribe).
- **Frozen credits are preserved, never destroyed (Model C).** Freezing changes only *spendability*, not balances: a canceled user's `allowance_credits` + `credits_balance` stay exactly as they were, the ledger still reconciles to their sum, and the moment the user resubscribes (`status` → `active` on the webhook) the same credits spend normally again. Nothing expires and nothing is clawed back.
- **`usable_credits` (derived, exposed on the wallet read):** the wallet response carries `usable_credits` = `spendable_credits` when the subscription grants spend (per the gate above), else `0`. `spendable_credits` stays the raw total (`allowance + purchased`) so the account can still **show** the preserved-but-frozen balance, while `usable_credits` is the spend-eligible number the run gate keys on. Computed in the controller from the already-loaded subscription; no new column.
- **Client run gate, three one-button states (0.94.0).** A signed-in owner's product action is shown only when the client gate clears: `gateFor(wallet, cost)` → `canRun = grantsAccess(wallet) && spendable_credits >= cost`. When it cannot run, the action area is replaced by `RunGate`: one calm line + one button that carries the owner to the **account page** (the single money surface; the product screen never explains the balance or names other products), keyed by `needs` = **subscribe** (no subscription row, i.e. never subscribed, or `past_due`; short → `/account?subscribe=needed`), **topup** (`status='active'`, short → `/account?topup=needed`), or **resubscribe** (canceled/incomplete, credits frozen → `/account?subscribe=needed`). `grantsAccess` = no subscription row (free taste) or `status` in {`active`,`past_due`}; `isActive` = `status='active'`. Copy is minimal (`credits.gate.{subscribe,topup,resubscribe}.{body,cta}`): bodies state the situation in one line, buttons are the bare action (Subscribe / Top up / Resubscribe). Signed-out owners see the sign-in CTA, not the gate. The 402 backstop (`useShortfallRoute`) routes identically should a race slip past the client gate. **No backend change** (the §Spend gate already returns `subscription_inactive` vs `insufficient_credits`).
- **Conversion rate (operator-set, versioned):** unchanged. `app_settings.credit_eur_rate` integer euro-cents-per-credit (default 1). Applies to future top-ups; never re-prices a past purchase or the allowance.
- **Credit packs + custom amount:** unchanged (`app_settings` `credit_packs`, `credit_topup_min_cents`/`credit_topup_max_cents`), server-trusted credits frozen into metadata.
- **Ledger:** every movement is a `credit_transactions` row with a signed `credits_delta`, the `bucket` touched (`allowance` | `purchased`), and `balance_after_credits` (the resulting spendable total). `kind`s: `topup`, `spend`, `refund`, `adjustment` (operator/seed grant), `free_pass`, and the **subscription life events** `subscription_started`, `subscription_renewed`, `subscription_canceled`, `subscription_payment_failed` (0034; these four supersede the old single `subscription_grant`). Money rows (`subscription_started`, `subscription_renewed`, `topup`, `refund`) carry `amount_cents`; subscription/top-up rows carry the Stripe ids; the four subscription rows carry `interval` (`monthly` | `annual`) so the activity labels the plan correctly; spends carry `product_run_id` (when generic) and `product_slug` (always, naming the product paid for). **`subscription_canceled` and `subscription_payment_failed` are informational rows with `credits_delta = 0`** (they move no credits; `balance_after_credits` is the unchanged spendable). Append-only. `GET /transactions` enriches each spend with `product_title` (from the products registry) and returns `interval` on subscription rows. **Activity labels (English, written by `/copy`):** a spend shows the **product name alone** (no "Used" prefix; unknown slug → neutral "Credits used"); `adjustment` reads as a clear **"Credits granted"** (not the vague "Adjustment"); `subscription_started` / `subscription_renewed` read as the plan with its **interval** and the **euro charged** (so an annual renewal never reads "monthly"); `subscription_canceled` / `subscription_payment_failed` read as a plain dated note with no credit figure.
- **In-context balance on a product page (0.78.0).** A product page surfaces the owner's existing wallet data in place, so he need not leave for `/account` to judge affordability. For a **signed-in** owner it shows an inline, read-only line stating how many credits he has (`spendable_credits`), what this product costs (`cost_credits`), and — only when he is on an active plan with an allowance period (`subscription.status='active'` and `allowance_period_end` set) — when his allowance next resets (reusing the account's reset-date wording). It is a display of the wallet read only: no change to the run-gate decision, pricing, or spend. English strings. Applies to the **generic product detail page** (`ProductBalanceNote`), shown only when signed in. The balance enrichment is distinct from the universal cost line below: this one is wallet-aware (a signed-in convenience), that one is the cost itself (everyone, always).
- **Run cost line at the moment of action (`RunCostLine`, 0.115.0).** A shared component (`features/credits/components/RunCostLine.tsx`) renders the **cost of a use** as a quiet, muted, always-visible footnote **directly under a product's primary action button**, on every product working surface. It is the operational-honesty rule: the owner always knows what a press costs before pressing. Hard constraints, enforced by the `/design` Rubric: the cost is **never baked onto the button label** (the button is a verb), and it is **never hidden behind a toggle or `Disclosure`** (the cost of an action is primary, not secondary history). It states the **cost only** (the rate per use), not the balance, so it never repeats `ProductBalanceNote`. It reads for **every viewer** (signed in or not), since it is wallet-independent. Placements: **Understand and Sign** under "Scan this contract" (`Reading a contract costs N credits.`, `cost_credits`, 50); **Invoices to Spreadsheet** under the drop zone (`Reading each document costs N credits.`, `cost_credits`, 3, the per-document rate, distinct from the confirm card's batch total which stays); **Knowledge Assistant** under a cleaned "Add source" button (`Adding a source costs N credits. You pay M credits for each answer.`, `source_credits`/`question_credits`, 10/2, the number removed from the button label). New English strings; no backend, schema, or pricing change (the numbers already reach the client). Future products adopt the same line on their working surface.
- **Refund (rare/manual, operator-triggered):** unchanged (a new reversing row against purchased credits; never below 0; Stripe `Refund.create` outside the lock).
- **No product auto-refunds a charged run (0.97.0 drain-protection principle).** The settle and the boot sweep of every product (AI Agreements, Knowledge Assistant, the generic product runner) keep a charged run **charged on every outcome**, including a system failure (timeout, budget kill-switch, transport error), and **never call `adjust`/credit-back**. This removes the former per-product `adjust(…:refund)` credit-back paths (which were a drain vector and, via the allowance-first spend vs purchased-bucket `adjust`, also silently converted resetting allowance into permanent purchased credits). The only credit corrections are the operator-triggered Stripe `refund` (a top-up reversal) and the operator `adjust` grant (Report-a-problem goodwill). Only a **pre-charge refusal** (a validation failure or insufficient credits, before the spend commits) leaves the user uncharged. Every new product is built with no auto-refund path.
- **Webhook idempotency (two layers):** unchanged. (a) dedupe on Stripe `event.id` via a UNIQUE `stripe_events` row inserted first, in the same tx; (b) the effect is additionally idempotent on the payment object (top-up `stripe_payment_intent_id` UNIQUE among `kind='topup'`; the allowance reset is keyed by `invoice.id` in `stripe_events`).

### 3. Validation Rules
- **Subscribe:** `POST /api/credits/subscribe` requires `get_current_user()`, rate-limited; refuses (`409 already_subscribed`) if the user already has an `active` subscription. Body carries an optional `interval` (`monthly` default | `annual`; an unknown value is `422`). Creates a `mode=subscription` Checkout for that interval's recurring price; `metadata.user_id` + `metadata.interval` only (no client-set amount or credits).
- **Top-up is subscribe-first:** `POST /api/credits/topup` requires `get_current_user()` AND an `active` subscription (else `409 subscription_required`), rate-limited per-user + per-IP. Body carries **exactly one** of `pack_id` or `amount_cents` (else `422`); `pack_id` must be an active pack; a custom `amount_cents` within `[credit_topup_min_cents, credit_topup_max_cents]` yielding `>= 1` credit. Granted credits are server-computed and frozen into the metadata, never read from the body beyond the validated euro amount. The top-up UI surfaces the minimum (`credit_topup_min_cents`, default €5) explicitly and disables submit below it, so a sub-minimum custom amount cannot be submitted; the service remains the authority and still rejects a sub-minimum amount (`422`).
- **Reads are BOLA-safe:** `GET /api/credits/wallet` (now returning the plan + both buckets) and `/transactions` derive the wallet from `get_current_user()`; never a client-supplied id. The webhook is the only unauthenticated credits endpoint (Stripe signature + idempotency).
- **Spend:** `credits > 0`; **first require the subscription to grant spend (Model C: no subscription row at all = free taste, or `status` in {`active`,`past_due`}); a frozen wallet (canceled/incomplete) with a positive balance is refused `402 subscription_inactive`**; then refuse unless `allowance_credits + credits_balance >= credits` (`402 insufficient_credits`); both buckets stay `>= 0`. Idempotency key required on every spend. The free taste is the only spend permitted before a first subscription.
- **Webhook:** signature verified over the **raw body**; deduped by `event.id`. Act only on the success signal per type: `checkout.session.completed` with `mode=='subscription'` (activate + set allowance) or `mode=='payment'` with `payment_status=='paid'` (top-up); `invoice.paid` (reset allowance); `customer.subscription.updated`/`deleted` (status + `cancel_at_period_end`, and on a price change re-map the plan, see below); `invoice.payment_failed` (mark `past_due`). Unknown/irrelevant events return `200` without effect.
- **Plan interval change (monthly ↔ annual): by resubscribing, no in-account switch (0.66.0).** Interval is fixed at signup (`POST /api/credits/subscribe { interval }`). To change it, the owner cancels in the Stripe portal (effect at period end) and, once the plan has ended, subscribes again on the other interval; while a subscription is `active` a second subscribe is refused (`409 already_subscribed`). There is deliberately **no `subscription/switch` endpoint and no Stripe subscription schedule**: mid-cycle interval changes (an immediate `Subscription.modify`, or portal plan-switching) produced prorated, surprising invoices, so both the in-account switch and the portal's `subscription_update` are disabled (operator config, DEPLOY §2d). The webhook still re-maps `interval`/`plan_credits`/`price_cents` from `customer.subscription.updated` should a subscription's price ever change Stripe-side (e.g. an operator edits it in the Dashboard), so stored state stays correct.
- **Failed renewal (dunning):** Stripe retries failed charges on its own configured schedule (a Stripe Dashboard setting, not application logic). While retrying, the subscription is `past_due` (surfaced both by `invoice.payment_failed` and by `customer.subscription.updated`); the current allowance is left intact and not reset until a successful `invoice.paid`. If every retry fails, Stripe's end action either cancels (`customer.subscription.deleted` → `canceled`) or leaves `past_due`. Card updates happen in the portal.
- **Free taste:** granted at most once per wallet (`free_pass_granted` guard); the size is `free_pass_credits` (app_settings), server-set, never client-influenced.
- All amounts integers (`credits_*` credit integers; `amount_cents` euro-cent integers). No floats.

### 4. Edge Cases
- **Free taste exhausted, no subscription** → a product run is refused (`402 insufficient_credits`); the UI shows "subscribe to keep using". A second account on the same verified email does not re-receive the taste (one wallet per user, one user per email, `free_pass_granted` guard).
- **Subscribe while already active** → `409 already_subscribed`, no second Checkout.
- **Allowance reset is set-not-add** → a heavy user who used the whole allowance and a light user who used none both start the new period at exactly `plan_credits`; unused allowance never accumulates.
- **Duplicate / out-of-order subscription or invoice events** → the `event.id` dedupe (and, for the reset, keying on `invoice.id`) makes a re-delivered `invoice.paid` a no-op; the allowance is never reset twice for one period.
- **Subscription canceled / `customer.subscription.deleted`** → `status='canceled'` and one `subscription_canceled` informational row (zero credits, the plan's interval) so the cancellation shows in the activity; future `invoice.paid` resets stop, so the allowance drains and is not refilled. **Purchased credits and the free-taste remainder persist** (never destroyed) but are now **frozen** under Model C: they cannot be spent without an active subscription (`spend` raises `subscription_inactive`), and they become spendable again the instant the user re-subscribes. (Top-up requires an active subscription, so a canceled user cannot buy more overage without re-subscribing.) The `.updated`/`.deleted` pair and any re-delivery never write more than one canceled row per cancellation. **In-app (0.78.0):** the account masthead then shows an **ended** state, not the never-subscribed chooser: it states the plan ended on `current_period_end`, that the monthly credits stopped, and that purchased credits remain spendable, with a re-subscribe action. The wallet read still returns the canceled `subscription` summary (it is not nulled out), so the frontend has `status`, `cancel_at_period_end`, and `current_period_end` to render this.
- **`past_due` / failed renewal** → `status='past_due'` (set by `invoice.payment_failed` and/or `customer.subscription.updated`; Stripe dunning) and one `subscription_payment_failed` informational row per failed invoice (idempotent on `invoice.id`, so repeated dunning retries on the same invoice do not spam the activity); the current allowance is left as-is and not reset until a successful `invoice.paid`; runs proceed only while the spendable balance covers them. The account masthead surfaces this state with a one-step "update your card" path to the portal.
- **Subscription price change with an unrecognised price** → the `customer.subscription.updated` sync updates `status` but leaves `interval`/`plan_credits`/`price_cents` unchanged (no crash, no wrong allowance); the operator reconciles the price ids if a plan is ever re-priced in Stripe.
- **Cost exceeds spendable but a cheaper product fits** → the expensive run is refused (`402`) with a top-up path; the cheaper product still runs (per-product `cost_credits` vs the single spendable balance).
- **Product-page balance with no allowance period** → a signed-in owner who is not on an active plan (free-taste only, or canceled) sees the in-context line with his balance and the product cost but **no reset date** (there is no `allowance_period_end`); a signed-out visitor sees only the cost.
- **Top-up machinery** (duplicate/retried webhook, unpaid/delayed methods, success-redirect-without-webhook, metadata-self-sufficiency, no-metadata CLI fixtures, rate-change-before-pay, refund-below-floor, concurrent spends) → unchanged from the credits-only design; all still hold.
- **Stripe-return confirmation toasts fire exactly once.** The success/cancel toasts shown when the owner returns from Stripe Checkout (`?subscribe=success|cancel` on `/account`, `?topup=success|cancel` on the wallet card) must appear a single time. The effects that read the query param run once via a `useRef` run-once guard so React StrictMode's dev double-invocation (and any future re-mount) cannot fire a duplicate toast; clearing the param with `setSearchParams(..., { replace: true })` is kept but is not relied on for de-duplication.

### 5. System Logic
- **Webhook handler ordering:** read raw bytes → `stripe.Webhook.construct_event(payload, sig, STRIPE_WEBHOOK_SECRET)` (`400` on bad signature) → branch on `event.type`; each branch runs one short transaction that begins by inserting `stripe_events(event.id)` (unique-violation ⇒ already handled, return `200`). Heavy work is deferred so a `5xx`/timeout never triggers a Stripe retry-storm.
  - **`checkout.session.completed`, `mode=='payment'`, `payment_status=='paid'`** → the top-up tx (unchanged): lock wallet → resolve credits from metadata (pack: look up `pack_id` + assert `amount_total == pack.amount_cents`; custom: assert `amount_total == metadata.amount_cents`, credits = `metadata.credits`) → insert `topup` ledger (`bucket='purchased'` + `amount_cents` + `stripe_payment_intent_id`) → bump `credits_balance`.
  - **`checkout.session.completed`, `mode=='subscription'`** → upsert `subscriptions` (map user from `metadata.user_id`; store `stripe_customer_id`/`stripe_subscription_id`/`status='active'`/`interval`/`plan_credits`/`price_cents`/`current_period_end`) → lock wallet → **set** `allowance_credits = plan_credits`, `allowance_period_end = current_period_end` → insert a **`subscription_started`** ledger row (`bucket='allowance'`, `credits_delta = plan_credits - allowance_before`, `amount_cents` = the first invoice charge if present, `interval` = the plan's interval).
- **Checkout and receipts are English.** No locale is passed to Stripe; the payment page, receipts, and invoices are English.
  - **`invoice.paid`** (subscription renewal) → find the subscription by `stripe_subscription_id` → lock wallet → **set** `allowance_credits = plan_credits` (reset, not add) → advance `allowance_period_end` → insert a **`subscription_renewed`** ledger row (`bucket='allowance'`, `credits_delta = plan_credits - allowance_before`, `amount_cents` = the invoice charge, `interval` = the plan's interval). Idempotent on `invoice.id` via `stripe_events`, so a re-delivered invoice never writes a second renewal row. (The first invoice that coincides with activation is absorbed by the `subscription_started` row; the renewal row is written for subsequent paid invoices.)
  - **`customer.subscription.updated` / `.deleted`** → update `status` (`active`/`past_due`/`canceled`) + `cancel_at_period_end`; no balance change. On `.updated`, if `items.data[0].price.id` resolves to a known plan price, also update `interval` + `plan_credits` + `price_cents` (this fires only on a Stripe-side price change, e.g. an operator edit, since there is no in-account switch; the allowance is NOT touched here, it resets at the next `invoice.paid`); an unknown price id leaves those fields as-is. **On the transition into `canceled`** (status was not already `canceled`), insert one **`subscription_canceled`** informational row (`credits_delta = 0`, `bucket='allowance'`, `balance_after_credits` = current spendable, `interval` = the plan's interval); guarded so a re-delivered cancel event (deduped on `event.id`) and the `.updated`/`.deleted` pair never write two rows for the same cancellation. `canceled` simply means future `invoice.paid` resets stop; purchased credits persist.
  - **`invoice.payment_failed`** → mark the subscription `past_due`; insert one **`subscription_payment_failed`** informational row (`credits_delta = 0`, `bucket='allowance'`, `interval` = the plan's interval), **idempotent on `invoice.id`** so Stripe's repeated dunning retries on the same invoice write at most one row; no balance change. Belt-and-suspenders alongside `customer.subscription.updated`; Stripe owns the retry cadence.
- **Spend (allowance-first):** lock wallet (`FOR UPDATE`) → assert `allowance_credits + credits_balance >= credits` → `from_allowance = min(credits, allowance_credits)`, `from_purchased = credits - from_allowance` → guarded decrements of each bucket → insert `spend` row (records the split + `balance_after_credits` = new spendable) → commit. Idempotent on `idempotency_key`.
- **Free taste:** at wallet creation, in the same tx, if `not free_pass_granted`: insert `free_pass` ledger into `credits_balance`, bump it, set `free_pass_granted=true`.
- Balance is read from the `wallets` row; periodic reconciliation recomputes `SUM(credits_delta)` per bucket and alerts on drift.

### 6. API Design
```
GET  /api/credits/wallet              → { allowance_credits, allowance_period_end, credits_balance, spendable_credits, usable_credits,
                                          subscription: { status, plan_credits, price_cents, current_period_end, cancel_at_period_end } | null }   # own wallet only; usable_credits = spendable when the subscription grants spend (Model C), else 0
GET  /api/credits/packs     → { subscription_price_cents, subscription_allowance_credits, packs:[{ pack_id, amount_cents, credits, label }], credit_eur_rate, topup_min_cents, topup_max_cents }
POST /api/credits/subscribe           → { checkout_url }                                  # auth + rate-limited; Stripe Checkout (mode=subscription); 409 if already active
POST /api/credits/portal              → { portal_url }                                    # auth; Stripe Billing Portal (manage card / invoices / cancel only; plan switching disabled); 409 if no subscription
POST /api/credits/topup  { pack_id } | { amount_cents } → { checkout_url }                # exactly one; auth + active-subscription + rate-limited; Checkout (mode=payment)
POST /api/credits/webhook      (Stripe)           → 200                                   # raw-body signature-verified, idempotent; the only unauthenticated credits endpoint
GET  /api/credits/transactions?limit=     → { transactions:[{ kind, bucket, credits_delta, balance_after_credits, amount_cents?, interval?, created_at, product_slug?, product_title? }] }   # own ledger only; product_* set on spends; interval ('monthly'|'annual') set on subscription_* rows
```
(Operator-facing rate/pack/plan management lives in the `admin` feature.)

### 7. Data Model
```
wallets(
  id uuid pk, user_id uuid unique not null fk users,
  credits_balance int not null default 0 check (credits_balance >= 0),   -- purchased + free taste; persists
  allowance_credits int not null default 0 check (allowance_credits >= 0), -- subscription monthly grant; resets
  allowance_period_end timestamptz null,        -- when the allowance resets (= subscription current_period_end)
  free_pass_granted boolean not null default false,  -- the one-time free taste was granted
  created_at, updated_at
)

subscriptions(
  id uuid pk, user_id uuid unique not null fk users,
  stripe_customer_id text null, stripe_subscription_id text unique null,
  status text not null check (status in ('active','past_due','canceled','incomplete')),
  plan_credits int not null,                     -- the monthly allowance this plan grants
  price_cents int not null,                      -- the recurring euro price (accounting)
  current_period_end timestamptz null,
  cancel_at_period_end boolean not null default false,
  created_at, updated_at
)

credit_transactions(
  id uuid pk,
  wallet_id uuid not null fk wallets,
  kind text not null check (kind in ('topup','spend','refund','adjustment','free_pass',
                                    'subscription_started','subscription_renewed','subscription_canceled','subscription_payment_failed')),  -- 0034: the four subscription_* kinds replace the old 'subscription_grant'
  bucket text not null default 'purchased' check (bucket in ('purchased','allowance')),  -- which balance this row moved
  credits_delta int not null,                  -- signed: + topup/adjustment/free_pass/subscription_started/subscription_renewed, - spend, - refund-reversal; 0 on subscription_canceled/subscription_payment_failed (informational)
  balance_after_credits int not null check (balance_after_credits >= 0),   -- resulting SPENDABLE total (allowance + purchased)
  amount_cents int null,                        -- euro (accounting); set on topup/refund/subscription_started/subscription_renewed; null on spend/free_pass/canceled/payment_failed
  interval text null check (interval in ('monthly','annual')),   -- 0034: set on the four subscription_* rows so the activity labels the plan (monthly vs annual)
  stripe_payment_intent_id text null,          -- set on topup; UNIQUE among kind='topup'
  stripe_event_id text null,                   -- the webhook event that posted this row (matches stripe_events.stripe_event_id)
  product_run_id uuid null,                    -- set on spend (generic products only)
  product_slug text null,                      -- set on spend: the product paid for (generic slug, or 'ai-agreements'); 0026
  reverses_transaction_id uuid null fk credit_transactions,  -- set on refund
  idempotency_key text null unique,
  description text null,
  created_at
)
-- index (wallet_id, created_at); partial unique on (stripe_payment_intent_id) where kind='topup'

stripe_events(
  id uuid pk, stripe_event_id text unique not null,   -- for the allowance reset, the keyed id is invoice.id
  type text not null, processed_at timestamptz not null default now()
)

-- app_settings (owned by `pages`, used here; values in the JSONB `value` column):
--   'credit_eur_rate'                : 1     -- integer euro-cents per 1 credit (default 1 → €5 = 500 credits)
--   'subscription_price_cents'       : 999   -- the €9.99 recurring plan
--   'subscription_allowance_credits' : 1200  -- the monthly allowance the plan grants (resets each period)
--   'free_pass_credits'              : 80    -- the one-time free taste granted on registration
--   'credit_packs'     : [ {"pack_id":"p5","amount_cents":500,"credits":500,"label":"€5"},
--                          {"pack_id":"p10","amount_cents":1000,"credits":1000,"label":"€10"},
--                          {"pack_id":"p20","amount_cents":2000,"credits":2000,"label":"€20"} ]
```
Seed: `wallets` row lazily created on first need (with the free taste granted once); `credit_eur_rate = 1`; `subscription_price_cents = 999`; `subscription_allowance_credits = 1200`; `free_pass_credits = 80`; the three default packs. The Stripe recurring **Price** for the plan is created in Stripe (its id lives in config/env, not the DB). One clean migration carries the wallet columns + `subscriptions` table + the new settings (dev DB is resettable, so no field sprawl). **Migration 0034 (this change)** widens the `credit_transactions.kind` CHECK to the four `subscription_*` kinds (backfilling any existing `subscription_grant` rows to `subscription_renewed`) and adds the nullable `interval` column; `kind='adjustment'` is unchanged (only its activity label changes, in the English copy).

### 8. Constraints
- **Abstract credits, two buckets** — integer credits; `allowance_credits` (resets) + `credits_balance` (persists), both never negative; spendable = their sum; spend allowance-first; products priced in `cost_credits`.
- **Hybrid, subscribe-first** — a one-time free taste, then a €9.99 recurring subscription granting a 1200-credit monthly allowance that **resets** (set, not add), then purchased credits for overage (top-up requires an active subscription). Operator-set: `subscription_price_cents`, `subscription_allowance_credits`, `free_pass_credits`, the rate, and pack bounds.
- **Model C: subscription-gated usage (0.79.0).** Spending any credit requires the subscription to grant spend (`active`/`past_due`, or the pre-subscription free taste); on cancellation credits are **preserved but frozen** (never destroyed/expired) and unfreeze on resubscribe. No schema/migration for the gate (reads persisted status); `usable_credits` is derived on the wallet read. The model is disclosed on every client surface in English: the FAQ (a new `info_questions` UPDATE migration, since the Q&A is DB-driven and operator-editable), the legal **Terms "Credits and payment"** + **Privacy** (`frontend/src/features/pages/legal/legalContent.ts`, inline), the cancellation + ended + top-up **emails** (`credits_emails.py`), the **account states**, the **point of purchase** (PlanChooser + WalletCard), and a **pre-cancel confirm modal** before the Stripe portal handoff. "Purchased credits, yours to keep" is replaced everywhere.
- **Money kept for accounting only** — `amount_cents` on `subscription_started`/`subscription_renewed`/`topup`/`refund`; balance/allowance/prices are in credits.
- **Operator-set, versioned, integer rate** in `app_settings.credit_eur_rate`; never user-set; never re-prices past purchases or the allowance.
- **Stripe is the rail** — the subscription is `mode=subscription` (recurring); top-ups are `mode=payment` (one-time); manage/cancel via the hosted Billing Portal. No stored cards handled by us.
- **Webhook-driven, idempotent** — raw-body signature verification; `event.id` dedupe (allowance reset additionally keyed by `invoice.id`); top-up additionally idempotent on `payment_intent`; act only on the success signal per event type; never client-trusted; ownership-scoped reads.
- **Append-only ledger** reconciles exactly to the **total spendable** (`SUM(credits_delta) == allowance_credits + credits_balance`); a spend writes one row (the wallet's two columns absorb the allowance-first split; `bucket` records the primary bucket drawn); the allowance grant/reset writes one `subscription_started` / `subscription_renewed` row with the net delta (`plan_credits - allowance_before`). The `subscription_canceled` and `subscription_payment_failed` rows carry `credits_delta = 0`, so they appear in the activity without affecting the reconciliation sum. Corrections are new rows.
- **Profit guard** — the plan must stay profitable at `subscription_allowance_credits` (a fully-drained allowance's worst-case product cost stays under the net subscription revenue); credits are already worst-case-profitable, so the default 1200 is safe (see the /finance analysis). Re-check on any price/allowance/model change.
- EU VAT/invoicing via Stripe; records kept clean (accountant's domain).

### 9. Stripe Test Plan (testable credit + subscription system)

> Pre-MVP, validated by **runnable scripts in `scripts/`** (see Cross-Cutting → Testing & CI). The load-bearing invariant every test asserts: **`SUM(credit_transactions.credits_delta) == wallets.allowance_credits + wallets.credits_balance`** (total spendable).
>
> **Subscription paths (synthetic, offline):** a self-signed `checkout.session.completed` with `mode='subscription'` + `metadata.user_id` → asserts a `subscriptions` row (`active`), `allowance_credits == plan_credits`, and one `subscription_started` ledger row carrying the `interval`; a self-signed `invoice.paid` for that `stripe_subscription_id` after the allowance is partly spent → asserts the allowance is **reset** to `plan_credits` (not added), one `subscription_renewed` row (with `interval` + `amount_cents`), idempotent on `invoice.id` (a re-delivery writes no second row); `customer.subscription.deleted` → `status='canceled'`, purchased credits untouched, **one zero-credit `subscription_canceled` informational row** (and a re-delivered/`.updated`+`.deleted` pair never writes two); `invoice.payment_failed` → `status='past_due'` + one zero-credit `subscription_payment_failed` row, idempotent on `invoice.id`. Annual vs monthly: an annual `subscribe`/`invoice.paid` records `interval='annual'` on its rows (so the activity never mislabels it "monthly"). Free taste: a fresh user's first wallet has exactly `free_pass_credits` once; a second wallet-creation path never re-grants. Spend order: with allowance + purchased present, a spend draws allowance first; a run whose cost exceeds spendable is refused while a cheaper one succeeds. Top-up: refused without an active subscription (`subscription_required`).

- **Test mode:** dev uses Stripe **test mode** keys (`sk_test_…` / `pk_test_…`). The dashboard webhook secret, the live secret, and the Stripe CLI's secret all differ — the env in use must match the path under test.
- **Local webhooks (Stripe CLI):** `stripe listen --forward-to localhost:8000/api/credits/webhook` (copy the printed `whsec_…` into `STRIPE_WEBHOOK_SECRET`), then `stripe trigger checkout.session.completed`. CLI fixtures carry **no** `metadata` — the handler must not crash (returns `200`, no credit). Deterministic tests POST a self-signed synthetic event instead (below).
- **Test cards (hosted Checkout):** `4242 4242 4242 4242` (success), `4000 0000 0000 0002` (decline), `4000 0000 0000 9995` (insufficient funds); any future expiry, any CVC.
- **Deterministic offline webhook test:** build a synthetic `checkout.session.completed` dict with our own `event.id`, `metadata.user_id`, `metadata.pack_id`, `amount_total`, `payment_status='paid'`; sign it with `STRIPE_WEBHOOK_SECRET` and POST via `httpx.AsyncClient(ASGITransport(app))` — full control of `event.id`/metadata, no network.
- **`scripts/test_credit_flow.py`** (PASS/FAIL + `sys.exit(1)`), in order: (1) **top-up** → assert balance up by the pack's credits exactly once, `topup` row has right `credits_delta` + `amount_cents` + intent id; (2) **idempotency** → re-POST same `event.id` → balance unchanged, no new row; (3) **duplicate payment, new event** → same payment-intent → still credited once; (4) **spend** → negative row, balance down, over-spend rejected with `insufficient_credits` and no negative; (5) **refund** → new reversing row, original untouched; (6) **reconcile** → `SUM(credits_delta) == allowance_credits + credits_balance` (total spendable). Plus the subscription paths above (subscribe→allowance set + `subscription_started` row, invoice.paid→allowance reset idempotent + `subscription_renewed` row, cancel→`status='canceled'` + one zero-credit `subscription_canceled` row, payment-failed→`past_due` + one zero-credit `subscription_payment_failed` row idempotent on invoice.id, interval recorded on every subscription row, free-taste-once, allowance-first spend, top-up subscribe-first).
- **`scripts/seed_credits.py`** — grants test credits via an `adjustment` entry (same locked, guarded, append-only path; `amount_cents` null) so other feature scripts have spendable credits without Stripe.
- **Post-MVP:** these graduate into `pytest`/`pytest-asyncio` tests over `httpx` + a Playwright test-mode top-up→run journey (Resend stubbed). See Testing & CI.

---

## Feature: Products (Productized Automations)

### 1. User Flow
1. Visitor opens `/products` → calm grid of cards (title / one-line what / one-line who / credit cost), localized. The grid loads a first batch (a grid-sized page, larger than the row lists' handful) with a quiet "Load more" when the catalogue exceeds it. No category/usage filtering at MVP (deferred; the diagnostic is the finder, see BRD).
2. Taps a card → `/products/{slug}` detail+use page. For a signed-in owner the page shows in context his spendable balance, this product's cost, and (when on an active plan) when his allowance next resets, so he can judge affordability without leaving for `/account` (0.78.0; see Plans, Credits & Usage).
3. To use it he must be signed in with enough **spendable balance** (the free taste first, then a subscription's monthly allowance, then purchased credits); he provides inputs → `POST /api/products/{slug}/run`.
4. The product runs, deducts credits atomically (allowance-first then purchased, via `credits.spend`), returns output; the run is saved to his account for retrieval.
5. Not enough balance → if he has no active subscription he is routed to **subscribe**; if he is subscribed but out of allowance he is routed to **top up**. A product he cannot afford is disabled with that path; a cheaper product he can afford still runs.

### 2. Functional Behavior
- **Registry:** `products` rows with English `content` (title/what/who) and a `pricing` model. Visible products (active and not `draft`) render in the grid (sorted); a `draft` shows only to the operator. The list read is **paginated** (`limit`/`offset`, default a grid-sized page) and returns `has_more`; the repository fetches `limit + 1` to decide `has_more` without a second count query, in the existing `sort_order, slug` order.
- **Lifecycle / visibility (0037): `status` ∈ {`draft`, `coming_soon`, `beta`, `live`, `maintenance`}, operator-managed (supersedes the 0.71.0 environment gating).** Each product carries an operator-set `status` that is the single source of truth for what a client may see and run; the operator changes it at runtime from `/admin` (see Operator Dashboard), with no deploy. The control axis is **identity (operator / beta tester / everyone), not the environment** — `settings.is_production` no longer gates visibility or runnability. `status` is orthogonal to `is_active` (the retire switch; a retired product is gone regardless of status). The public list/detail read the caller via `get_optional_identity` (these endpoints stay open, auth optional) and filter:
  - **Operator** (caller email on `settings.admin_email_list`): sees **every** product including `draft`, and every visible product is **runnable** (`runnable = true` for any status), charged to the operator's own credits. This is the operator's test path and replaces the old dev-environment visibility.
  - **Everyone else** (signed-in client or anonymous): sees `is_active = true AND status != 'draft'` (a `draft` is invisible → 404 on detail). `runnable` is derived per status: `live` → true for all; `beta` → true only when the signed-in caller's verified email is in the product's `beta_emails` allowlist; `coming_soon` / `maintenance` / `beta`-for-a-non-tester → false.
  Each product response carries `status` and the derived **`runnable`** boolean. The detail response also carries a **`notice`** string (null when runnable): the operator's per-product message for the current non-runnable state (the coming-soon message for `coming_soon`/`beta`-non-tester, the maintenance message for `maintenance`); when the operator set none, `notice` is null and the frontend falls back to its generic coming-soon / maintenance copy. A `coming_soon` (and a `beta` seen by a non-tester) renders as a visible, non-runnable "coming soon" card; a `maintenance` product renders as a visible, non-runnable "paused" card showing the reason. The existing `ai-agreements` row is `status = 'live'` (the server default), so it is unaffected.
- **Run:** `product_service.run(slug, user, input)`:
  1. Load product; validate input against the product's schema.
  2. Compute `cost_credits` from the product's pricing (flat per-run, or metered — see pricing).
  3. Create `product_runs(status=pending)`.
  4. `credits.spend(user, cost_credits, run_id, idempotency_key=run_id)` — reserves funds; on insufficient → `PaymentException`, run marked `failed`/cancelled, no charge. (Idempotency key = `run_id`, so a retried run never double-charges — `spend` returns the existing transaction.)
  5. Execute the product's handler (an `agents`/Claude call under `claude_client.guarded_call`), set `status=running`→`succeeded`, store `output`.
  6. On handler failure after charge → mark `failed` and **keep the charge (NO auto-refund, the 0.97.0 drain-protection principle)**; the calm error points the user to Report a problem. The settle persists the outcome and never credit-backs.
- **Pricing models:** `{type: "flat", credits: N}` for simple products; `{type: "metered", ...}` computing credits from actual work (e.g. tokens) for heavy ones. MVP products use flat pricing (Understand and Sign: flat 50, lowered from 80 on 2026-06-20) all in **credits**.
- **Pluggable handlers:** each product maps `slug → handler` in a registry; adding a product = registry entry + (optional) agent graph + migration seed.
- **Per-product affordability (subscribe-first).** For a signed-in viewer, the catalogue and detail expose `can_run` per product = (`spendable_credits >= cost_credits`). The run path is unchanged (it spends via `credits.spend`, now allowance-first); affordability is a read for the UI so an unaffordable product shows the right next step (subscribe if no plan, top up if out of allowance) without guessing. The spend itself is the source of truth (a stale `can_run` still cannot overspend: `spend` re-checks under the lock).

### 3. Validation Rules
- Input validated per product schema (Pydantic/Zod); length/size caps.
- Run requires auth + enough spendable balance (allowance + purchased); cost computed server-side (never client-trusted). Beyond the free taste, spendable balance comes from a subscription, so an unsubscribed, tasted-out user effectively must subscribe.
- **A product is runnable only when `runnable` is true**, decided server-side from the caller's identity and the product `status` (never the environment, never the client): the **operator** can run any status; **everyone else** can run `live`, plus `beta` when their verified email is in `beta_emails`. A `draft` is invisible to non-operators (unknown slug → 404). A `coming_soon`, a `beta` for a non-tester, or a `maintenance` product is visible but its run is refused with a calm message (`409 product_not_live`, or `409 product_maintenance` for maintenance), never charged. A retired product (`is_active = false`) → 404. Unknown slug → 404. **A run is always charged to whoever runs it** (operator, beta tester, or live user) regardless of status; status never makes a run free, and there is no free-because-beta path (the only zero-cost route is the operator's separate gift-credits control).

### 4. Edge Cases
- Not enough spendable balance → clean 402 + the right route (subscribe vs top up); no partial charge.
- Handler/LLM failure after charge → run `failed`, **charge kept (no auto-refund, 0.97.0)**; user sees a calm error that points to Report a problem (a manual operator grant recovers a mistaken charge).
- Concurrent runs by the same user → each is an independent run + independent spend (row-locked wallet); no double-spend.
- Long-running product → MVP runs synchronously with a wall-clock cap; async/job mode is per-product (Open Question) — if async, run stays `running` and the client polls/SSE.
- Output retrieval: a user can only see his own runs.
- **Non-runnable product run attempt** → for a non-operator caller, a `draft` 404s (it is invisible); a `coming_soon` or a `beta`-as-non-tester is refused with `409 product_not_live`; a `maintenance` product is refused with `409 product_maintenance` (the response surfaces the operator's reason). All refusals are calm, with **no charge**. The operator is the one exception: he can run any status. The block runs server-side **before any spend**, so a hidden/disabled button is belt-and-braces, not the gate.
- **Beta access is per-client.** Two signed-in clients can see the same `beta` product differently: a tester (email in `beta_emails`) gets `runnable = true` and the run form; a non-tester gets `runnable = false` and the coming-soon card. Membership is the verified session email versus the operator's allowlist, re-evaluated per request.
- **AI Agreements has its own run path** → its evaluate (Scan) endpoint runs the same identity+status check against the `ai-agreements` product (`status` + `beta_emails`) before charging (it does not pass through `product_service.run`); so a non-runnable AI Agreements cannot be scanned or charged for that caller either.

### 5. System Logic
- Atomic charge-then-execute; the charge is **final on every outcome (no compensating refund, 0.97.0 drain-protection)**. The settle persists the run status; a stranded run is swept to `failed` without crediting back. The append-only ledger stays honest because a charge is never silently reversed; an operator grant is the only correction.
- `cost_credits` resolved before charge for flat; for metered, charge an estimate then reconcile (adjustment ledger entry) — MVP prefers flat to avoid reconciliation complexity unless a product needs metering.
- Handlers are pure functions of input (+ Claude); no cross-user state. LLM-using handlers go through `claude_client.guarded_call` (token cap + global budget kill-switch + `llm_usage` row).
- **Lifecycle gating is server-side and identity-based.** The frontend cannot be trusted, so visibility and runnability are decided by the repository and the run/scan guards from the caller's identity (via `get_optional_identity` on the open list/detail, and the authenticated `user` on run) versus the product `status` and `beta_emails`. Every path that can start a product (the generic `product_service.run` AND each product with its own dedicated flow, currently AI Agreements' evaluate) re-checks `runnable` for that caller before charging. Matching is restricted to `status = 'live'`, so `coming_soon` / `beta` / `maintenance` products are browsable (where visible) but never recommended in a report. The operator-set status and `beta_emails`/`lifecycle_messages` are written only through the guarded `/admin` Products endpoints (see Operator Dashboard); a product's `content`, `pricing`, `input_schema`, and `match_tags` remain authored in migration seeds (no in-dashboard content editor).

### 6. API Design
```
# Public catalogue (auth OPTIONAL via get_optional_identity: operator sees drafts + all-runnable; a beta tester sees their beta runnable)
GET  /api/products?limit=&offset=  → { products: [{ slug, title, what, who, cost_credits, active, status, runnable, match? }], has_more }   # paginated grid; draft hidden from non-operators; match present when signed in
GET  /api/products/{slug}          → { slug, title, what, who, cost_credits, input_schema, status, runnable, notice?, can_run? }   # 404 for a draft to a non-operator; notice = coming-soon/maintenance message when not runnable
POST /api/products/{slug}/run   { input }     → { run_id, status, output? }     # auth, charges credits; 409 product_not_live (coming_soon / beta-non-tester) or 409 product_maintenance; 404 for a draft (non-operator)
GET  /api/products/runs?limit=               → { runs: [...] }                  # current user's runs (own only)
GET  /api/products/runs/{run_id}             → { run }                          # own run only (404 if not owner)

# Operator lifecycle control (all under /api/admin, behind the operator guard; see Operator Dashboard)
GET   /api/admin/products                     → { products: [{ slug, title, status, cost_credits, is_active, beta_count, run_count }] }   # every product incl. draft
GET   /api/admin/products/{slug}              → { slug, title, what, who, cost_credits, is_active, status, beta_emails, coming_soon_message, maintenance_message }
PATCH /api/admin/products/{slug}   { status?, beta_emails?, coming_soon_message?, maintenance_message? }   → the updated admin detail   # partial; validates status ∈ set, emails, caps; de-dashes + sanitises messages
```

### 7. Data Model
```
products(
  id uuid pk, slug text unique not null,
  content jsonb not null,         -- { title, what, who } (English; the former per-locale nesting collapses)
  pricing jsonb not null,         -- { type:'flat', credits:N } | { type:'metered', ... }
  input_schema jsonb not null,    -- JSON Schema for run inputs
  is_active bool not null default true,
  status text not null default 'live' check (status in ('draft','coming_soon','beta','live','maintenance')),  -- 0035 added draft/coming_soon/live; 0037 adds beta+maintenance. Operator-managed lifecycle, orthogonal to is_active. draft: invisible to non-operators; coming_soon: visible non-runnable; beta: runnable only by beta_emails; live: runnable by all; maintenance: visible non-runnable with reason. Existing ai-agreements row defaults to 'live'.
  beta_emails jsonb not null default '[]'::jsonb,        -- 0037: operator-managed allowlist of lowercased tester emails; only consulted when status='beta'
  lifecycle_messages jsonb not null default '{}'::jsonb, -- 0037: operator-written client-facing copy { coming_soon, maintenance } (English strings); each optional, de-dashed + sanitised on write; client falls back to generic copy when absent
  sort_order int not null default 0,
  created_at, updated_at
)

product_runs(
  id uuid pk,
  product_id uuid not null fk products,
  user_id uuid not null fk users,
  input jsonb not null,
  output jsonb null,
  status text not null default 'pending'
        check (status in ('pending','running','succeeded','failed')),
  cost_credits int not null default 0,
  credit_transaction_id uuid null fk credit_transactions,
  error text null,
  created_at, completed_at timestamptz null
)
-- index (user_id, created_at), (product_id)
```

### 8. Constraints
- Credits only (priced in `cost_credits`). Dead-simple first-try UX. Server-side cost. Ownership-scoped runs. One brand/one place. English. Each product also a portfolio piece. Charge atomic; **no auto-refund on failure (0.97.0 drain-protection principle): a charged run stays charged on every outcome, and the boot sweep marks a stranded run `failed` without crediting back.** A mistaken charge is recovered only by a manual operator grant (Report a problem). Every new product is built with no auto-refund path.
- **A non-runnable product is never runnable, enforced server-side, for every caller except the operator.** The operator-managed `status` lifecycle (`draft`/`coming_soon`/`beta`/`live`/`maintenance`) is gated by **identity**, not environment: a `draft` is invisible to non-operators; a `coming_soon`, a `beta`-for-a-non-tester, or a `maintenance` product is visible but its run is refused (`409 product_not_live` / `409 product_maintenance`) with no charge; `live` runs for all; `beta` runs for an allowlisted tester; the operator runs any status (charged to his own credits). The refusal is enforced on **every** start path before any spend (the generic `product_service.run` and AI Agreements' own evaluate), so hiding the run button is belt-and-braces, not the gate. **Operator-only writes:** status, `beta_emails`, and `lifecycle_messages` change only through the guarded `/admin` Products endpoints; `content`/`pricing`/`input_schema`/`match_tags` stay in migration seeds. Migration **0035** added the `status` column (`server_default 'live'`); migration **0037** widens the CHECK to add `beta`+`maintenance` and adds the `beta_emails` + `lifecycle_messages` columns (so the existing `ai-agreements` row stays live with an empty allowlist and no custom messages). This supersedes the 0.71.0 environment gating.

---

## Feature: Matching (Diagnostic ↔ Product Fit)

> Internal feature key: `matching`. The bridge: it turns the diagnostic's picture into a personal product recommendation and keeps it true as the catalogue grows. Requires `diagnostic` + `products` (+ `auth`). Module `app/features/matching/` + the **matcher** graph `app/agents/matching/` (one grounded call: business picture + product tags, returns the matching slugs). **The diagnostic stays decoupled**, it calls one thin matching entrypoint at the single report-completion hook; matching reads diagnostic + products (no cycle). (Simplified 2026-06-20: the controlled-vocabulary extractor + deterministic scorer are replaced by the tag-based matcher.)

> **Release criterion (CLAUDE.md): a product is `live` only once it is matchable through the diagnostic.** Before flipping a product to `status='live'`, verify with `backend/scripts/eval_diagnostic_match.py` that a fitting business persona reaches it through the full diagnostic → matching pipeline, and a non-fitting persona matches nothing. Because matching considers only `status='live'` products, the harness checks every catalogue product regardless of status (the release-criterion check), so a `coming_soon` product's matchability is proven before launch. Canonical run + personas + the last result: [DIAGNOSTIC_MATCH_TEST.md](DIAGNOSTIC_MATCH_TEST.md). The Knowledge Assistant was confirmed matchable (the customer-questions + staff-questions personas) on 2026-06-20, ahead of its promotion to `live`.

### 1. User Flow
1. A visitor completes the diagnostic; at completion he is logged in (anonymous verify links/upserts the account, so `user_id` is set). The report reveals and **leads with the products that fit his business** (each shown in its own plain title + one-liner + credit cost), inviting him to try them with free credits — or, when nothing fits, an honest "nothing fits yet, Agorem keeps adding products" block.
2. Browsing **Products**, every visitor (signed in or out) sees the same calm grid: the catalogue carries **no per-product match mark**. The products that fit him are shown to him only where the surrounding block already says so (his report and his account, step 1 and step 3), so the fit is stated once and the catalogue stays consistent.
3. In his **account**, a "Products that now fit you" view lists the products matching his latest diagnostic.
4. Later, Stiliyan adds or edits a product (and its **match tags**) **in the migration seeds** (there is no in-dashboard product editor); a re-match for existing owners (budget-capped, see §2) and the manual **Recompute all matches** action in the Settings tab refresh the owner's matches, so a product built after his diagnostic can surface to him (in his account) with no re-interview.

### 2. Functional Behavior
- **The matcher (one `guarded_call` at `completed`).** When a diagnostic reaches `completed` (the single `mark_report` site, covering fresh / re-served / sweep-recovered), the matching service runs the **matcher**: one guarded call whose input is the session's `shared_memory.topics` (the seven prose strings, delimiter-wrapped as data) plus the **live catalogue** (each `status='live'` product's `slug` + `match_tags`), and whose output is strict JSON: `{ "matches": ["<slug>", ...] }`, the products whose tagged work the business actually does. **No reason, no prose.** Temperature 0 (deterministic: same picture + catalogue, same matches). Runs through `guarded_call` for the token cap + budget kill-switch; it is internal structured data, so it skips the voice gate. The matcher runs on **Haiku 4.5** (`diagnostic_model`, set 2026-06-20; a 4/4 live match eval confirmed it), like the interviewer.
- **Closed-set validation.** Every returned slug is checked against the set of live catalogue slugs; an unknown or duplicate slug is dropped. The matcher can therefore never surface a product that does not exist, and never one that is not live. An empty (or fully-invalid) result is an honest no-match.
- **Deterministic keyword fallback.** On any parse / LLM / budget failure, a pure per-product keyword check runs instead (each product's tags carry a few keywords; a topic-text hit selects the product), so completion never blocks. Lower-fidelity than the matcher, but it keeps the report honest and free when the model is unavailable.
- **Product tags (authored in migration seeds).** Each product carries `match_tags`: 1 to 3 short plain-language strings describing the work it handles (for example Understand and Sign: `["reading a contract or agreement before signing it"]`; Knowledge Assistant: `["answering repeated customer questions", "answering repeated staff questions"]`), authored in the **migration seed** (there is no in-dashboard product editor; descoped 2026-06-11). Replaces `match_facets` and the universal vocabulary; **"not documented yet" is never a gate** (no readiness condition exists anymore).
- **Match cache.** The matched slugs upsert into `user_product_match` (one row per matched `(user_id, product_id)`), the source of the "products that fit you" block the client sees. The client is shown only the matched products' own approved copy, never any internal field.
- **Recompute triggers.** Unlike the old pure-scoring model, a re-match is a matcher call (an LLM judgment), so it is budget-capped and, where possible, keyword-prefiltered. **Only `live` products enter matches** (a `draft` or `coming_soon` product is never recommended; it surfaces only once it goes live, on the next recompute):
  - *Diagnostic complete* → `recompute_for_user(user_id, source_session_id)`: run the matcher once against the live catalogue, upsert that user's matched rows.
  - *Product add/change/release* → re-match existing owners against the (changed) **live** catalogue, as a **budget-capped background job**: a deterministic keyword pre-filter selects the owners whose stored picture plausibly touches the new tags, and only those get a matcher call. Infrequent (a product launches occasionally), bounded by the daily AI-spend ceiling.
  - *Manual* (the Settings tab "Recompute all matches" → `POST /api/admin/products/recompute-matches`) → the same budget-capped re-match across all latest pictures.
- **Latest picture wins.** A user's matches come from his most recent `completed` diagnostic's `shared_memory` (multi-business: latest; an Open Question default). The picture is already stored on the session, so re-matching never re-interviews him.
- **Report hand-off.** The "products that fit you" block is fed by the matching feature's own ownership-scoped read (`GET /api/account/matches`, the owner's current matched products, ordered by catalogue display order, each `{ slug, title, what, cost_credits }`), fetched by the frontend on both the report and the account. The diagnostic responses stay **unchanged** (maximal decoupling); `report_md` is the deterministically-assembled email/PDF copy (the same matched products + fixed copy), never AI prose. The recompute runs at the completion hook **before the session is marked completed**, so the matches are ready the moment any client (SSE or poll) sees `completed`; the report page also invalidates the matches query when the poll flips to the report, as a belt-and-suspenders. On the report the block heading **counts the matches** ("N products fit your business"), and a single **wallet-aware line** names the reader's real credit state (he has N credits, so he can try one now; or, with none, an invite to add credits) instead of an unconditional "free credits" promise. Empty → the frontend renders the single fixed no-fit line: "No products fit your business right now. What you shared tells us what owners like you actually need, and it shapes what we build next. We add new products often, so it is worth checking back soon. The ones that fit your business will show up in your account automatically."
- **`has_diagnostic` (the account empty-state fork).** The account read returns `has_diagnostic: bool` beside `products`, so the frontend can tell apart two empty cases that must read differently: an owner who has **never run** a diagnostic (`has_diagnostic=false` → a single "start the diagnostic" invitation, shown in the first content slot) and one who **ran it but matched nothing** (`has_diagnostic=true`, empty products → the honest "nothing fits yet"). `has_diagnostic` is true when the owner has any `completed` diagnostic session (computed by the controller only when the products list is empty, since a non-empty list already implies a diagnostic; no extra query otherwise). It is meaningful on the account context only; the report is always post-diagnostic.
- **Read-path backstop (matches are gated on a live completed diagnostic).** Defense in depth against an orphaned cache from any cause (a deletion path that bypassed the reconcile, a direct DB edit, a future regression): `matching_service.account_matches` returns an **empty** product list whenever the owner has **no** `completed` diagnostic, regardless of what `user_product_match` rows exist. The service checks `has_completed_diagnostic(user_id)` (the repository read already used for the empty-state fork) **before** returning cached matches; false → `{ products: [], has_diagnostic: false }`, no join run. So a stale "fits you" row can never reach the report or the account, even before the write-path reconcile or the one-time cleanup removes it. This adds at most one cheap indexed `EXISTS` per account read and changes no client-visible contract (an owner with no completed diagnostic already renders the "start the diagnostic" empty state).
- **No verdict (removed).** The four-verdict read is gone, internally and everywhere. The operator's `/admin` Leads view + the operator summary email show the **matched products** (or "No match"); the client report shows the matched product cards or the fixed no-fit line.

### 3. Validation Rules
- **Matcher output validation:** the returned `matches` must be a JSON array of strings; each is lower-cased and kept only if it is a live catalogue slug; duplicates collapse; anything else is dropped. The result is the validated slug set (possibly empty).
- **Match read** exposes only the matched products' own approved copy (`slug, title, what, cost_credits`); no internal field is serialized.
- **Migration-seed product authoring:** `slug` unique (1–64, lowercased), `content` the `{title,what,who}` shape (English), `pricing` a supported type, `input_schema` a `{fields:[...]}` object, `match_tags` a list of 1 to 3 short non-empty strings (de-dashed at write, the info-questions precedent).
- Matches require `user_id`; a session with no linked user caches nothing (no orphan rows).

### 4. Edge Cases
- **Matcher failure / LLM outage / budget kill-switch** → the deterministic keyword fallback selects matches from `match_tags`; if it too finds none, the report shows the honest no-fit line. The report always completes. Never a 500, never a stranded report.
- **Re-served (cooldown/cap) + sweep-recovered completions** reach the same `mark_report` hook. A cooldown re-serve copies the prior `report_md` and re-uses the owner's existing matches (same business within the window); a sweep-recovered fresh completion runs the matcher normally.
- **No live products / no tags authored** → the matcher (or fallback) returns an empty set → the report shows the honest no-fit line. Never invents a product.
- **No diagnostic run yet** (no `completed` session for the user) → `has_diagnostic=false`; the account view shows the single "start the diagnostic" invitation, never the "nothing fits yet" line (which would mislead a first-time visitor into thinking he was assessed and rejected). The matches block is the only diagnostic-derived surface in the account, so the invitation is shown once.
- **Retired product** (`is_active=false`) → excluded from new scoring and filtered out of the owner's matches list (the read join filters `is_active`); stale rows cleaned on the next recompute.
- **Cross-user access** to matches → 404 (ownership derived from the session, never client-supplied).
- **Erasure / retention (the invariant holds on EVERY removal path)** → the match cache is **per user**, not per session (`source_session_id` is provenance only, FK `ON DELETE SET NULL`), so removing a diagnostic does **not** cascade the matches; the FK only nulls the provenance and leaves the row. The cache is instead kept honest by an explicit **reconcile** (pure scoring, no tokens, same transaction): if the owner has **no** `completed` diagnostic left, his `user_product_match` rows are cleared (the matches describe a business picture that no longer exists); if others remain, they are re-matched from the latest surviving session (a budget-capped matcher call, best-effort and out of the delete transaction, so the cache reflects the surviving picture). The clear path is deterministic and free; the read-path backstop (matches are gated on a live completed diagnostic) keeps the owner honest in the meantime. The reconcile is a **single centralized entrypoint** (`matching_service.refresh_matches_after_delete(session, user_id)`) that **every** server-side path which removes diagnostic sessions MUST call, so no path can silently orphan matches:
  - *User self-delete* — `diagnostic_service.delete_diagnostic` / `delete_all_diagnostics` (already wired via `_reconcile_matches`).
  - *Operator lead-erase* — the admin erase path.
  - *Retention + stale sweep* — `diagnostic_service.sweep()` → `delete_expired_completed` (24-month retention) and `delete_stale_unfinished` (24h abandoned). Previously these purged sessions **without** reconciling, orphaning matches; now the sweep, after purging, reconciles the cache for **every affected owner** in the same committed transaction. Because the sweep is multi-user, it reconciles per distinct `user_id` whose `completed` set changed (it collects the affected `user_id`s from the rows it deletes). Owners left with no surviving `completed` diagnostic have their matches cleared (deterministic, zero tokens); owners with survivors are queued for a budget-capped best-effort re-match. Stale-unfinished sessions cannot back a match, but routing them through the same reconcile is harmless and keeps the rule path-independent.

  Deleting the **account** cascades all his match rows (FK on `user_id`). Deleting a **product** cascades its match rows (FK on `product_id`). The user "delete this diagnostic" / "delete all" confirm modals warn that matches are removed (last/only) or updated (others remain). **Non-goal:** the reconcile touches only `user_product_match`; **My Products** (`product_runs` / `contract_evaluations` / `invoice_reads` / the Knowledge Assistant's usage, what the owner has actually used or bought) is a separate durable record and is never affected by removing a diagnostic.
- **Logged-out browse** → product responses return `match: null`; no leak, no auth required to browse.
- **Recompute concurrency** (a diagnostic completes while the operator edits a product) → upserts are per-`(user_id, product_id)` and idempotent; last write wins; no partial-cache corruption.

### 5. System Logic
- **Module layout.** `app/features/matching/`: `matching_routes.py` (account read), `matching_controller.py`, `matching_service.py` (orchestrator: run matcher → validate → upsert; `recompute_for_user` / `recompute_for_product` / `recompute_all`), `matching_repository.py` (cache upsert/read + product-tag + latest-session reads; flush-not-commit), `matching_schemas.py`, and the keyword-fallback helper. The **matcher** graph `app/agents/matching/` (`state.py`, `prompts.py`, `nodes.py`, `graph.py`) is compiled once as a singleton: one node that takes `{topics, catalogue}` and returns `{matches: [slug,...]}`, with closed-set validation + keyword fallback inside. `scorer.py` + the controlled-vocabulary constants are deleted.
- **The completion hook.** `run_report_generation` (the background job, its own session) calls `matching_service.recompute_for_user(...)` **before** the session is marked completed and committed, inside `try/except` with an `asyncio.wait_for` cap; on failure the keyword fallback runs, and if that too is empty the report completes as an honest no-match. Running matching first closes the reveal race: a client polling `status` never sees `completed` (and reveals the report) before those matches are cached. The assembled `report_md` is built from the same matched products. This is the only diagnostic→matching coupling; matching imports diagnostic + products repos/models, diagnostic imports only the matching entrypoint (no cycle).
- **Matching algorithm.** As in §2: the matcher (one guarded call, temperature 0) returns the matching slugs, validated against the live catalogue, with a deterministic keyword fallback. No scoring formula, no vocabulary.
- **No catalogue enrichment.** `GET /api/products` + `/{slug}` are plainly public (no current-user dependency, no `match` field). The fit signal is served only by `GET /api/account/matches` (the report + account block). This keeps the catalogue uniform for every viewer; the match was removed from it in 0.51.0 (a per-card mark on a calm grid read as inconsistent and visually heavy, and duplicated a claim the curated block already makes).
- **Cost note (changed from the old model).** Matching is now an LLM judgment, so a **re-match spends tokens** (one small matcher call per owner). The diagnostic-completion match is one call. A product launch / manual recompute re-matches owners, but as a **budget-capped background job with a keyword pre-filter** (only owners whose stored picture plausibly touches the new tags get a call), so it stays bounded and is infrequent (products launch occasionally). This is the deliberate trade-off for the simpler, tag-based model: the old "refresh is free" property becomes "refresh is cheap, bounded, and occasional". (Flagged against the BRD "no per-match cost" wording, which needs softening, see §8.)

### 6. API Design
```
# Products (browse) — plainly public, identical for every viewer (no per-product match):
GET  /api/products            → { products: [{ slug, title, what, who, cost_credits, active }] }
GET  /api/products/{slug}     → { slug, title, what, who, cost_credits, input_schema }

# Diagnostic report responses are UNCHANGED (the diagnostic stays decoupled). The report's
# "products that fit you" block is fed by the matching read below, fetched by the frontend; the
# recompute runs at the completion hook before report_ready, so matches are ready at reveal.

# Account — "products that now fit you" (ownership-scoped, from the latest profile):
GET  /api/account/matches               → { products: [{ slug, title, what, cost_credits }], has_diagnostic }   # fits-only, ordered; has_diagnostic forks the empty state

# Product content + match_tags are authored in the migration seeds, not in the dashboard (no in-dashboard product editor; descoped 2026-06-11). The one operator product action is the manual recompute:
POST  /api/admin/products/recompute-matches  → { recomputed: N }   # manual: re-match all latest pictures × live products (budget-capped background; keyword pre-filtered)
# Client match responses expose only the matched products' approved copy; no internal field is serialized.
```

### 7. Data Model
```
-- products: the operator-authored work tags (replaces match_facets)
ALTER products ADD match_tags jsonb not null default '[]'
  -- a list of 1 to 3 short plain-language strings describing the work the product handles,
  -- e.g. ["reading a contract or agreement before signing it"]
  -- (optionally each entry may carry a few keywords for the deterministic fallback; shape settled in /db)
-- products.match_facets is DROPPED (the controlled vocabulary + scorer are gone).

-- diagnostic_sessions.business_profile is DROPPED: the matcher reads shared_memory.topics directly,
--   so no separate controlled-vocabulary profile is derived or stored.
-- diagnostic_sessions.verdict is DROPPED (no four-verdict read anymore).

user_product_match(
  id uuid pk,
  user_id uuid not null fk users on delete cascade,
  product_id uuid not null fk products on delete cascade,
  source_session_id uuid null fk diagnostic_sessions on delete set null,   -- provenance
  created_at, updated_at,
  unique (user_id, product_id)
)
-- one row per MATCHED (user, product); presence = fit. index (user_id); the read join filters status='live'.
-- score + reasons columns are DROPPED (no scorer). fits column may be dropped too (presence implies fit) — settled in /db.

-- Original Migration 0015_matching created products.match_facets, diagnostic_sessions.business_profile,
--   user_product_match (score/reasons). THIS change (number finalized in /db, chains off head):
--   add products.match_tags + backfill the seeded products' tags; DROP products.match_facets;
--   DROP diagnostic_sessions.business_profile + diagnostic_sessions.verdict;
--   DROP user_product_match.score + .reasons (and .fits if presence-only). Delete the vocabulary + scorer code.

-- Migration 0040_orphan_match_cleanup (one-time, chains off 0039) — NO schema change, data only:
--   delete every user_product_match row whose user_id has no `completed` diagnostic_session
--   (i.e. orphaned matches whose backing diagnostics are already gone). A single idempotent
--   DELETE … WHERE NOT EXISTS (SELECT 1 FROM diagnostic_sessions d WHERE d.user_id = m.user_id
--   AND d.status='completed'). MUST be NOT EXISTS, never NOT IN: legacy anonymous diagnostics carry a
--   NULL user_id, and NOT IN against a subquery containing NULL matches no rows (deletes nothing).
--   This makes the invariant hold for everyone on release (re-running is a no-op once clean).
--   Chosen over a boot-time reconcile pass: deterministic, runs once in the alembic chain, needs no
--   app code, and a data migration is the project's idiom for one-time corrections. (Currently 1 such row.)
```

### 8. Constraints
- **No number/price/prose to the visitor.** The client sees only the matched products' own approved copy, or the fixed no-fit line. No score, no generated sentence.
- **Never invent a product.** The matcher's output is validated against the **live** catalogue (invalid slugs dropped); "nothing fits yet" is a first-class outcome.
- **No re-interview to re-match.** A re-match reads the **stored** business picture (the latest completed session's `shared_memory`), never a new conversation; it is decoupled from the 14-day re-run cooldown. It is **not** free: a re-match is a budget-capped matcher call (keyword-prefiltered on product change). **BRD reconciliation needed:** the BRD "no per-match cost" wording predates the tag-based model and should be softened to "a small, bounded, occasional re-match cost"; flagged to the operator (see the /spec hand-off).
- **Decoupled layering.** Diagnostic → one matching entrypoint at the completion hook; matching → diagnostic + products (read) + its own tables; no cycle. A matching failure never strands a completed report (the keyword fallback or an honest no-match always lands).
- **Ownership + retention.** `user_product_match` reads are ownership-scoped (cross-user → 404) and inherit diagnostic retention + erasure (the read-path backstop gates matches on a live completed diagnostic).
- **English, dash-free, voice-safe.** New visible strings (the no-fit line) are English + on-voice; the matched-products block reuses approved product copy. There is no verdict label anywhere.

---

## Feature: Agreements & E-Signing

### 1. User Flow
1. Stiliyan issues an agreement from the **Operator Dashboard** (`POST /api/admin/agreements`): defines the document (title, body) + recipient email → `status=sent`; a sign link is emailed to the client.
2. Client opens the link `…/sign?token=…` → sees the exact document, calm and alone on screen.
3. He must be email-verified (a code-login session for that email) → types his name, presses **Sign**.
4. Backend freezes the document version, records signer email + timestamp + document sha256, generates a signed PDF, sets `status=signed`.
5. Confirmation shown; executed copy emailed to client + Stiliyan; the agreement appears under the client's account "Signed documents".

### 2. Functional Behavior
- **Issue:** `agreement_service.issue(title, body_md/html, recipient_email)` snapshots the document (immutable `document_html` + `document_sha256`), creates a single-use `sign_token`, emails the link.
- **View:** `GET /api/agreements/sign/{token}` returns the document + state (only if `sent` and not expired). Public-by-token but the **Sign** action requires the signer's verified identity.
- **Sign:** `POST /api/agreements/sign/{token}` with `{ signer_name }`, requires `get_current_user()` whose email == `recipient_email` (verified). Atomically: re-check `status=sent`, set `signed`, write `agreement_signatures` (email, name, signed_at, document_sha256, ip, user_agent), render PDF, email both parties, link the agreement to the user.
- **eIDAS evidence:** the signature row is immutable; the document snapshot is frozen at issue and re-hashed at signing to prove integrity.
- **Two signing mechanisms on one evidence model.** The **AI Agreements product** (source `upload`) records a signature **placed on the PDF**: the signer's drawn or typed signature (a `signature_png`) at frozen `placements`, plus any of the signer's own free-text notes (`annotations`: each the plain text he typed + its placement), all stamped onto the page (`reportlab` + `pypdf`, the signature as an image and each note as real text fitted to its box). **The served signed PDF is the document plus the placed signature and notes only, with NO evidence page appended** (changed 2026-06-20; see Feature: AI Agreements). The **operator back-office** path (source `html`) keeps the shipped typed-name mechanism rendered from the frozen HTML and its in-document evidence footer (unchanged). Both write the same immutable evidence (verified email, timestamp, frozen hash); `placements`/`signature_png`/`annotations` are null for html rows.
- **eIDAS evidence shown in-app, not on the document (upload path).** The signature record (verified signer email, typed name, `signed_at`, the grouped `document_sha256` fingerprint, the fixed simple-eIDAS note) is read from the stored `agreement_signatures` row and surfaced as a calm in-app **Signature record** panel on the agreement, for a user who is party to it. No evidence is rendered onto the served PDF. No new columns: every field already exists on `agreement_signatures` / `agreements`.
- **Companion Signature record certificate (0.97.0, eIDAS option B, upload path only).** The same record is also rendered on demand as a separate one-page certificate PDF: `AgreementsService._render_certificate_pdf(agreement, signatures)` reuses `_evidence_block` + `_EVIDENCE_CSS` (no document body), so it is deterministic and byte-identical on re-render, and nothing new is stored. It is attached best-effort alongside the executed PDF in the executed-copy + delivered-copy + operator emails (`send_executed_copy` / `send_delivered_copy` / `send_operator_executed` gain an optional certificate attachment) and downloadable by the owner at `…/certificate`. It is only generated for `source='upload'` agreements; the operator HTML path keeps its embedded footer and gets no separate certificate. The certificate is a business record, honestly labelled a "Signature record", never claimed as binding proof or independently cryptographically verifiable (no PKI). Render failure is logged best-effort; the signed PDF still delivers.
- **Account:** `GET /api/account/agreements` lists the user's signed (and pending) agreements with view/download; the per-agreement read the product already loads also carries the Signature record fields above (ownership/party-scoped).

### 3. Validation Rules
- Token: single-use, time-limited; `recipient_email` must match the signed-in user's verified email.
- `signer_name`: 1–120 chars, required.
- Can only sign a `sent` agreement; a `signed`/`void` one rejects.
- Document body sanitised at issue (no script injection in stored HTML).

### 4. Edge Cases
- Re-opening a signed link → shows the signed state + download, no re-sign.
- Expired/void link → calm "this link is no longer valid" screen.
- Signer email ≠ recipient → 403 "this agreement was issued to a different email."
- Not signed in / not verified → route to login (email code) for that email, then back to sign.
- Concurrent sign attempts → first wins (row lock on `status` transition); others see "already signed."
- PDF/email generation failure after status flip → status stays `signed` (the legal act happened); retry PDF/email out of band; never un-sign.
- An agreement signed BEFORE 2026-06-20 (upload path) re-renders clean now: the executed PDF is built on demand from the frozen bytes + frozen placements, so it simply no longer appends the evidence page; the stored evidence row is untouched. A not-yet-signed agreement shows no Signature record. The operator HTML-source path is unchanged.

### 5. System Logic
- Immutability: `document_html` + `document_sha256` set once at issue; signing re-computes sha256 over the stored html and asserts equality, then stores it on the signature as the frozen version proof.
- The signature record is the eIDAS evidence bundle: verified email + timestamp + frozen document hash (+ ip/user-agent as supporting metadata).
- PDF generated server-side (e.g. weasyprint/playwright-print) from the frozen html; stored + attached to emails.

### 6. API Design
```
# Operator issuing/voiding lives in the admin feature (the single OPERATOR issuing surface). The client-facing issue path is the AI Agreements product self-issue (Feature: AI Agreements), which delegates to the SAME shared agreement_service.issue; no forked signing logic:
#   POST  /api/admin/agreements              → delegates to agreement_service.issue(...)
#   POST  /api/admin/agreements/{id}/void    → draft/sent only
#   GET   /api/admin/agreements[/{id}]       → lifecycle + signature/eIDAS evidence views
# (See Feature: Operator Dashboard. The service `agreement_service.issue/void` is shared; this feature owns the signing + evidence logic.)

# Client (token-addressed sign flow + account views — this feature):
GET  /api/agreements/sign/{token}    → { title, document_html, status }
POST /api/agreements/sign/{token}    { signer_name } → { status:'signed', download_url }   # requires verified session; signer email must == recipient_email else 403
GET  /api/account/agreements         → { agreements:[{ id, title, status, signed_at, download_url }] }  # own only
GET  /api/agreements/{id}/pdf        → application/pdf   # owner only (404 if not owner)
GET  /api/agreements/{id}/certificate → application/pdf   # (0.97.0) the standalone Signature record certificate; owner only (404 if not owner / not signed); upload-source only; NEVER token-accessible
```

### 7. Data Model
```
-- generalised by the AI Agreements pass (migration 0016); see Feature: AI Agreements §7
agreements(
  id uuid pk,
  user_id uuid null fk users,          -- the SIGNER, linked on sign (or at issue if known)
  issuer_user_id uuid null fk users on delete set null,  -- the OWNER who self-issued; null = operator-issued
  recipient_email citext not null,
  title text not null,
  -- locale column REMOVED (English-only app); a migration drops it
  document_html text null,             -- authoring/preview HTML; null for an uploaded PDF
  document_sha256 text not null,       -- legacy/back-compat hash of the html snapshot
  source text not null default 'html' check (source in ('html','upload')),
  source_pdf bytea null,               -- canonical signable PDF bytes (rendered draft or uploaded original); frozen
  canonical_pdf_sha256 text null,      -- sha256(source_pdf); the integrity anchor (null on legacy rows)
  required_signers smallint not null default 1 check (required_signers in (1,2)),
  status text not null default 'draft'
        check (status in ('draft','sent','signed','partially_signed','void')),
  sign_token_hash text null,
  evaluation_id uuid null fk contract_evaluations on delete set null,  -- (0021) the AI Agreements scan a signed PDF came from
  sent_at timestamptz null,
  sent_to jsonb null,                  -- (this change) the recipient list of the one-time executed-copy send; null until sent; owner-only delivery record, NOT part of the immutable eIDAS signature evidence
  expires_at timestamptz null,
  signed_at timestamptz null,
  created_at, updated_at
)

agreement_signatures(                  -- up to two per agreement (one per role)
  id uuid pk,
  agreement_id uuid not null fk agreements on delete restrict,
  signer_role text not null check (signer_role in ('owner','counterparty')),
  signer_email citext not null,        -- verified email
  signer_name text not null,           -- typed name
  document_sha256 text not null,       -- the canonical_pdf_sha256 actually signed (legacy: the html hash)
  placements jsonb null,               -- (0021) [{page,x,y,w,h} in 0..1] for a PDF placed signature; FROZEN write-once; null for html rows
  signature_png bytea null,            -- (0021) the placed signature image (drawn or typed); FROZEN write-once; null for html rows
  annotations jsonb null,              -- (0022) [{text,page,x,y,w,h}] the signer's own free-text notes + geometry; FROZEN write-once; null/[] when no notes; null for html rows
  signed_pdf_path text null,
  ip_address inet null,
  user_agent text null,
  signed_at timestamptz not null,
  created_at,
  unique (agreement_id, signer_role)   -- DB-level double-sign guard; ON DELETE RESTRICT; write-once per row
)
```

### 8. Constraints
- No third-party signing tool. Immutable, tamper-evident evidence. Simple electronic signature (eIDAS) — don't over-claim legal weight. Requires verified email. Executed copies emailed + stored. Operator issuing/voiding happens in the Operator Dashboard (`admin` feature), delegating to the shared `agreement_service`. The engine is **generalised by the AI Agreements pass** (canonical-PDF artifact, up to two signers); see Feature: AI Agreements.
- **Companion certificate (0.97.0, upload path).** The upload path additionally renders a separate one-page **Signature record certificate** PDF, deterministic from the immutable signature row (no new storage, byte-identical re-render), emailed alongside the signed contract and downloadable by the owner (`…/certificate`, owner-scoped, never token-accessible). Honestly labelled a record, not over-claimed as binding proof. The operator HTML path is unaffected (keeps its embedded footer).

---

## Feature: AI Agreements

> Internal feature key: `ai_agreements`. The first self-serve, credit-paid product. **Two plain steps** on a contract the owner already has: **Scan** (the paid AI reading) then **Sign** (place a real signature on the document, free), then download or email it. Module `app/features/ai_agreements/` + the graph dir `app/agents/contract_review/`. Reuses `credits`, `products` (one catalogue row), and the `agreements` eIDAS evidence engine, now able to record a signature **placed on a PDF** (drawn or typed, stamped onto the page) plus the signer's own short **free-text notes** (typed and placed the same way). The operator-issue admin path (HTML documents, a single recipient signs via an emailed link) stays as a back-office variant, unchanged, and is **not** used by this product. **It does not write contracts** (no drafting, no templates: the Narrow AI decision). Requires `auth`.

> **Canonical identity (renamed 0.77.0, migration `0041`).** The product's **slug, public URL, and API path are `understand-and-sign`** (matching the display name; the old `ai-agreements` was an internal working name). The slug lives in **one constant** per side (`backend`: `app/features/ai_agreements/constants.py` `UNDERSTAND_AND_SIGN_SLUG`; `frontend`: a single exported const) so a future rename is one line. The developer-facing source folders keep the `ai_agreements` codename (operator-approved scope; no client/operator sees it). Older references to `ai-agreements` in this doc that describe **past migrations** denote the same product under its prior name; current behavior uses `understand-and-sign`.

### 1. User Flow
1. The owner opens **Understand and Sign** at its own route (`/understand-and-sign`, with addressable `/understand-and-sign/scan` and `/understand-and-sign/sign/{id}` steps), a dedicated page, not the generic product run form. (A redirect from the old `/ai-agreements` is a pre-launch nice-to-have, not required.) **The scan view is public (0.98.0):** a logged-out visitor renders the full product surface (the explanation plus the upload interface), not a sign-in wall, and is routed to the passwordless sign-in only when he presses "Scan this contract" (the action gate). `ScanPanel` takes an optional `onGate` for this mode: the file picker still works and holds the file locally, Turnstile is hidden (no spend can begin), and the scan action navigates to login. The browse + detail reads are already public via `get_optional_identity`, so there is no backend change. The **Sign** step (`/understand-and-sign/sign/{id}`) still requires an account, because signing writes a signature to the owner's record.
2. **Scan (paid).** He selects one PDF of a contract he already has and presses "Scan this contract" (the cost is shown, default 50 credits, lowered from 80 on 2026-06-20). The file is verified and its text extracted (a bad or unreadable file is refused with a calm reason, no charge); then the `contract_review` agent returns a grounded, plain-language reading: an overall band + four axis chips, a component breakdown, the clauses worth attention each quoted from his own document, what looks missing, and questions to ask.
3. **Sign (free).** Below the reading, one action: "Sign this contract". The same PDF opens read-only in the browser. He places his signature on the page where the signature line is: he **draws** it (finger or mouse) or **types his name**, taps the spot, and the mark drops there as a draggable, resizable box. He may also tap **Add text** to type a short note (a date the contract does not pre-print, a printed name, a reference) and drag it onto the page the same way; he can add several. The app fills in nothing on its own (no auto-date, no pre-filled fields); the signature is required, the notes are optional.
4. He presses Sign. The server re-checks the frozen document hash, records the immutable signature evidence (his verified email, a timestamp, intent, the frozen SHA-256) plus the frozen placement, signature image, and any text annotations (each note's exact text and placement), commits the signature, then stamps the signature and the annotation text onto the page. **Nothing is appended to the document**: the signed PDF is his contract with the signature on it, and the eIDAS evidence is shown in the app as a **Signature record** on the agreement (changed 2026-06-20).
5. **Download or send.** One choice: **download** the signed PDF, or **send** it by email to one or more recipients (the signed PDF as an attachment, plain delivery; recipients do not sign through Agorem).
6. **Your documents (quiet).** His readings and signed documents are saved owner-scoped; re-opening a reading is free; a signed document can be downloaded or re-sent any time.

### 2. Functional Behavior

**Two steps, one PDF spine.** A contract enters once, as a PDF, and flows through both steps. Paste is removed. Scanning is the paid AI work; signing, downloading, and sending are free.

**Sign (a real signature placed on the document).**
- **Browser renders, server stamps (the trust model).** The owner's own PDF renders read-only in the browser (`pdf.js` via `react-pdf`). He creates a signature by drawing on a canvas (`signature_pad`) or typing his name (rasterised the same way to a PNG). The first copy drops at the page centre the instant he makes the signature; he can then **tap the document to place the SAME signature again on any line or page** (a contract routinely needs it in more than one field, e.g. two signature lines or initials per page), and each placed copy is independently draggable, resizable, and removable (the same multi-instance model the free-text notes use). The browser sends only small data to the server: `signer_name`, a `signature_png` (a trimmed PNG), `placements` (a list of `{page, x, y, w, h}` as fractions of the page in `0..1`, one entry per placed copy), and an optional `annotations` list (each `{text, page, x, y, w, h}`: the plain text the signer typed plus its placement, the same coordinate contract as `placements`). **The browser never sends PDF bytes**; the server owns and freezes the document, so a client can never substitute "signed" content. This is the whole reason stamping is server-side, not `pdf-lib` in the browser.
- **Record then render (never un-sign).** On sign the server, under a row lock, re-checks the canonical PDF hash equals the frozen `canonical_pdf_sha256` (the integrity gate), writes the immutable `agreement_signatures` row (verified email == the owner's session email, typed name, timestamp, frozen hash, ip/user-agent) PLUS the **write-once** `placements` + `signature_png` + `annotations` (the frozen text notes, or an empty list), flips the agreement to `signed`, and **commits the legal act first**. Only then does it stamp the signature onto the page and (best-effort) deliver; a stamping or email failure never un-signs (the executed PDF re-renders deterministically on demand from the frozen bytes + frozen placements).
- **The executed PDF.** A deterministic server overlay (`reportlab`) draws the signature PNG at each placement AND each annotation's text at its placement on the canonical PDF, layered via the existing `pypdf`. **No evidence page is appended** (changed 2026-06-20): the executed PDF is the canonical document plus the placed signature and notes only, so its page count equals the canonical's. The eIDAS evidence (verified email, timestamp, frozen hash) lives in the `agreement_signatures` row and is shown in-app as the Signature record. Re-rendering from the frozen bytes + frozen placements + frozen annotations yields the same executed PDF every time.
- **One signer in the product.** The product records the **owner's** signature on the contract he brings. There is **no** choose-who-signs step, no counterparty token signing, no `partially_signed`, no multi-party routing. "Send" is delivery of the finished file, not a signing request placed on others. (The `agreements` engine still supports the operator back-office single-recipient token flow; it is not used by this product.)
- **Send (delivery).** After signing, the owner may email the executed PDF as an attachment to one or more recipients (a small recipient list, server-capped by `aiagreements_send_daily_max`) via the existing Resend client; recipients receive the signed contract and need no account. On the (one-time) send, the agreement records `sent_at` and `sent_to` (the recipient list), so the documents history shows who the executed copy went to and when, not merely that it was sent (a non-immutable, owner-only delivery record, separate from the eIDAS signing evidence).
- **Traceability.** Each signed agreement links to the reading it came from (`agreements.evaluation_id`), so a signed document traces back to the scan that flagged it.

**The scan / evaluation (the `contract_review` agent).** One PDF upload -> the agent reads the document against a **fixed checklist** and returns a structured, grounded assessment. It is read-only; every finding quotes a verbatim excerpt from the document, validated in code; the agent never invents a clause and never drafts. (The agent and rubric are unchanged except the 0.97.0 grounding normalization: `_norm`/`has_marker` use NFKC plus a 10-character floor; see Grounded + verified.)

- **Fixed components (10).** Eight universals: `parties_and_execution`, `scope_and_deliverables`, `payment_terms`, `term_and_renewal`, `termination_and_exit`, `liability_and_risk`, `ip_and_confidentiality`, `dispute_resolution_and_law`; plus a `type_specific_overlay` (freelance/NDA/contractor/rental/coaching/release/supplier, only when the type is recognised); plus `internal_consistency`. Each component maps to **exactly one** clause for scoring (the overlay only adds checks the universals do not cover, never re-scoring a clause a universal owns).
- **Per-component output.** `status in {clear, worth_checking, needs_attention, missing, not_applicable}`; `finding` (the agent's own words); `clause_excerpt` (verbatim from the document, empty only for missing/not_applicable); `excerpt_location`; `why_it_matters`; an optional descriptive `red_flag_tag` (closed enum, e.g. `no_liability_cap_found`, `auto_renewal_trap`, `one_sided_indemnity`, `unilateral_termination`, `ip_before_payment`, `missing_payment_protection`, `penalty_clause_present`, `unfilled_blank`, `perpetual_confidentiality`, `hidden_restrictive_covenant`, `vague_scope`; descriptive, never normative legal judgements; **0.101.0:** when a component is `worth_checking` or `needs_attention` the evaluator is nudged to assign the best-fitting tag from this closed list, leaving it null only when none genuinely fits (an honest null over a wrong name), so the reading can surface a specific named concern; this stays a closed set, never free-generated text); a `suggested_question`; `confidence in {high, medium}`. **Governing law and jurisdiction are described, not judged:** there is no jurisdiction red flag (the `foreign_jurisdiction` tag was removed in 0.37.0), because the evaluator does not know where the owner is based, so it cannot say a venue is "foreign" to them. The evaluator states the law and venue as a plain fact in the `dispute_resolution_and_law` finding and marks that section worth-checking or needs-attention only when the clause itself is one-sided or unclear, never merely because the venue is somewhere specific.
- **Deterministic scoring (code, no LLM).** Per-component fixed weights (liability + IP high; payment, termination, term, scope, overlay medium; parties, dispute, consistency low), held with a one-line rationale in `rubric.py`. status -> points; the `0-100` number = round(100 x awarded / max-applicable). The owner sees a **four-level band** (`looks_balanced` / `few_things_to_clarify` / `several_points_to_review` / `seek_professional_help`) + **four axis indicators** (`completeness`, `clarity`, `balance`, `risk_exposure`: `looks_standard` / `worth_a_look` / `worth_attention`). A **floor rule** forces at least `several_points_to_review` on any `needs_attention`, any missing high-weight component, or any severe red flag, and suppresses the number if too few components are applicable (no denominator inflation). **Per-type calibration (`relax_for_type`, applied in the score node before scoring + display, 0.39.0):** a contract type that does not need a component (a `simple_nda` or a `release` has no liability cap and no payment) has a `missing` on that component converted to `not_applicable` (excluded from the denominator, never floored) and its benign flags (`no_liability_cap_found`, `missing_payment_protection`) dropped, so a clean NDA or release is not read as cautious just for lacking a clause it never needed. Deliberately narrow (`TYPE_OPTIONAL_COMPONENTS` / `TYPE_BENIGN_FLAGS` cover only `simple_nda` + `release`), so predatory and out-of-scope contracts still floor on their flags. The evaluator is also instructed not to flag `unfilled_blank` for signature-line blanks (normal, completed at signing), only for a substantive value left blank, and (0.42.0) to read a clearly described everyday scope as `clear`, reserving `vague_scope` (and `worth_checking` on the scope) for a scope that is genuinely undefined, self-contradictory, or that leaves the core of what is being bought to a document that is not present, so a genuinely fair contract can reach `looks_balanced` rather than being held at `few_things_to_clarify` by a reflexive vagueness flag. The `0-100` number is **operator-only**, never serialised to a client (operator decision 2026-06-06).
- **Grounded + verified.** A `verifier` node (blind to the evaluator) confirms each `clause_excerpt` is a literal substring of the document (code-side difflib/offset check) and that the quote supports the finding; a `missing` status is confirmed by an independent marker scan (markers versioned in `rubric.py` with semantic variants) and is always capped at medium confidence and phrased "does not appear to contain". Unsupported findings are dropped before scoring or display. **Grounding is Unicode-robust (0.97.0):** both the substring check (`_norm` in `nodes.py`) and the absence-marker scan (`rubric.has_marker`) compare under `unicodedata.normalize('NFKC', text).lower()` with whitespace collapsed, identical normalization on both sides, so an accented, Cyrillic, or ligature/odd-spacing PDF excerpt grounds instead of silently failing the exact-substring match; a **10-character minimum** on the normalized excerpt blocks trivial words ("and", "the") from grounding. The normalization is comparison-only: the displayed `clause_excerpt` stays the verbatim raw text, and PDF text extraction is never normalized (so the quote shown is byte-for-byte the source). The blind verifier LLM may still veto a code-grounded finding (`unsupported` wins). Grounding is enforced in code, not by trust; the verifier reduces but does not eliminate correlated-model error, so substring grounding is the real guarantee and absence is the lower-confidence lane.
- **Declines + escalates honestly.** `detected_type in {freelance_service, simple_nda, contractor, simple_rental, coaching, release, simple_supplier, unknown, out_of_scope, not_a_contract}`. `not_a_contract` -> a calm decline (no components run); it carries **no legal-advice disclaimer** (0.41.0: a decline interprets nothing) and (0.42.0) its message calmly notes that **a reading uses credits once it runs**, so the charge is not a surprise (true as the standing rule; the one free taste aside); the decline is a delivered reading and is **charged** like any scan. Under the no-auto-refund principle (0.97.0) every scan that started the read is charged, decline or not; only a pre-charge refusal (a bad upload, insufficient credits) is uncharged. `out_of_scope` (employment, non-compete, high-stakes) -> universals run + band forced to `seek_professional_help` + an escalation note. `unknown` -> universals only. The product biases toward an honest decline over a confident wrong review (the documented #1 legal-AI failure is overconfidence).
- **Persisted + re-displayable.** A completed evaluation is stored owner-scoped (the structured result + the source document + `rubric_version`); re-opening it re-displays the stored result for **free** (no recompute), which makes the user-visible result deterministic per document despite the residual upstream model variance that remains even at temperature 0. The score is deterministic given the verified statuses; run-to-run status drift is the residual variance, bounded by temperature 0 (greedy decoding) + the closed status set + the verifier + the rubric.
- **Reuse.** The brought-in documents are saved to the owner's account; he re-opens, re-sends, or duplicates one for a new counterparty. Reuse is his own exact file, never a re-generation.
- **Credits (pay for the scan, signing free).** A scan costs `aiagreements_evaluate_credits` (default 50, operator-set; lowered from 80 on 2026-06-20, migration 0049); each fresh scan charges; re-display is free; **signing, downloading, and sending never charge**. **Charge-then-execute-then-settle, and the charge is final: there is NO automatic credit-back (the no-auto-refund drain-protection principle, 0.97.0).** Once `scan` commits the spend together with `status=running`, the charge stands on EVERY outcome: a full grounded reading, an honest "not a contract" decline, a thin/ungroundable reading (the model ran but we could not fully structure it), and a true system failure (timeout, budget kill-switch, transport error, empty result). The settle never calls `adjust`/credit-back. The only reversal is a **manual operator credit grant** through the Report-a-problem flow. Only a **pre-charge refusal** (a bad/over-cap/unreadable upload, or insufficient credits) is uncharged, because the spend never committed.
- **The admin free-credit grant** (a capped positive `adjust` from `/admin`, not auto-on-registration), exactly as in the admin notes below.
- **Foreign-language input, English report.** The agent can read a contract in any language (the owner's own document, including non-English or Cyrillic text) and reports in **English**; clause excerpts stay verbatim in the source language, the agent's prose is English. With the Unicode-robust grounding (0.97.0) a foreign or messy-PDF contract produces real grounded findings instead of failing with nothing grounded (the earlier defect where a Bulgarian or Italian contract returned "could not be read confidently" while the read still ran); the absence-marker safety net stays English-stem-based (the documented limit for "missing clause" detection), but verbatim clause grounding now holds across scripts.

### 3. Validation Rules
- **Upload:** `<= aiagreements_upload_max_bytes` (~5 MB, enforced before a full read in bounded chunks), true type by content (`%PDF-` prefix AND `python-magic` MIME `application/pdf`, never the declared type), `<= aiagreements_upload_max_pages` (~50), encrypted rejected (no empty-password decrypt), a scanned PDF with no extractable text layer refused with a calm message (never a guessed review). SVG, HTML, executables, DOCX, images refused (422). **Client-side empty-file guard (0.98.0):** a 0-byte file is caught in the browser before any request and shows `aiagreements.upload.errors.empty_file` ("This file is empty. Choose a PDF with content."); the server already rejected empty files pre-charge (uncharged), so this only saves the round-trip.
- **Document size:** the extracted text must be `<= aiagreements_doc_max_chars` (operator-set, default 30,000). A contract whose text exceeds the cap is **refused with `source_too_long`** (accept-or-reject, never silently truncated; changed 2026-06-20, because a partial read of a contract presented as the whole is a trust risk for a read-before-you-sign product); the message points to a professional for a document that long. The cap also bounds the per-scan AI cost (the price is set against it). (Paste is removed: there is no `text` input; a contract enters only as a PDF. File-size and page caps reject separately: `<= aiagreements_upload_max_bytes` 5 MB and `<= aiagreements_upload_max_pages` 50.)
- **Daily upload cap:** the upload action (free, not credit-bounded) is capped per owner per day at `aiagreements_upload_daily_max` (operator-set, default 40, generous so a real owner never meets it). Enforced BEFORE the file is read or parsed: count this user's `contract_evaluations` rows with `source='upload'` created in the last 24h; at or over the cap -> 422 code `upload_cap`, no bytes read, nothing stored. Complements the per-owner daily send cap and the per-minute `RATE_LIMIT_AGREEMENT_ACTION` (which bounds burst + parse CPU); this bounds stored-upload accumulation specifically.
- **Evaluator output:** closed-set `status` / `red_flag_tag` / `detected_type` / `overall_band`; every non-missing finding carries a verbatim `clause_excerpt` validated in code. `hard_rules.check_client_output(check_pyramid=False)` + the new `contains_legal_overclaim` run ONLY on the agent's own fields (`finding`, `why_it_matters`, `suggested_question`, `headline`, `plain_summary`), NEVER on `clause_excerpt` (real contract text may contain dashes and prices; running the voice gate on it would corrupt the anchor and break grounding). Each `red_flag_tag`'s English display label also passes the overclaim check (a build-time unit test). The not-legal-advice disclaimer is server-appended, non-model, always present; a stronger escalation note is appended for `seek_professional_help` / `out_of_scope`.
- **Sign request (the placed signature).** `signer_name` 1..120, required. `placements`: a non-empty list (length `<= aiagreements_placements_max`, default 10); each `page` an integer in `[0, page_count)`; each of `x, y, w, h` a float in `[0,1]` with `x+w <= 1`, `y+h <= 1`, and `w, h >= aiagreements_placement_min` (default 0.01, no zero-area placement). `signature_png`: base64 PNG, decodes via Pillow as a real PNG (`format=='PNG'`), `<= aiagreements_signature_png_max_bytes` (default 256 KB), dimensions within caps (default `<= 2000 x 1000` px); anything that is not a valid PNG image is refused (422). `annotations`: an OPTIONAL list (length `<= aiagreements_annotations_max`, default 12; an empty or absent list is valid, signing with no notes); each item has `text` (1..`aiagreements_annotation_text_max`, default 120, after `sanitize_text` (nh3 + control-char strip + NFC), rejected if empty after strip) and a placement `{page, x, y, w, h}` validated by the SAME rules as a signature placement (`page` in `[0, page_count)`, the box in `0..1` with `x+w<=1`, `y+h<=1`, `w,h >= aiagreements_placement_min`). The signature stays REQUIRED (a non-empty `placements` + a valid `signature_png`); annotations never substitute for it. The signing email must equal the owner's verified session email. The agreement must be `sent`/unsigned (a `signed` one is terminal; re-sign rejects).
- **Send request:** `recipient_emails` a non-empty list of valid emails, length `<= aiagreements_send_recipients_max` (default 10); owner-only; counts toward `aiagreements_send_daily_max`.
- **Ownership:** a cross-user read of an evaluation or agreement -> 404 (the operator token sign-mismatch 403, operator path only, is the documented exception).

### 4. Edge Cases
- **System failure during the evaluation** (LLM error/timeout/budget kill-switch, nothing delivered) -> the evaluation is marked `failed` and **stays charged (no credit-back, 0.97.0)**; a calm "could not read this confidently" fallback that points to **Report a problem** and never claims a refund, never a guessed review, never a 500. The owner recovers a mistaken charge through Report a problem (a manual operator grant).
- **Thin / ungroundable reading** (the model ran but `ContractReviewError` fired: nothing grounded, or unparseable extract/evaluate output) -> `failed` with the same calm fallback, **charged** (the read started). It is not distinguished from a system failure in the response; both are `failed` + charged + the honest fallback. The grounding fix (0.97.0) makes this rare.
- **Boot sweep** transitions any evaluation stranded in `pending` or `running` past a cutoff to a terminal `failed` state and **does not credit-back (0.97.0)**; it never touches signing rows; the charge + `status=running` write are one committed transaction (no "charged but pending forever"). A stranded charged scan stays charged; the owner reports it if the read never arrived.
- **Abandoned upload purge.** A document uploaded but never evaluated (`status='pending'`, `source='upload'`, `cost_credits=0`) stores PDF bytes the boot sweep deliberately skips (un-charged), so it would otherwise persist forever. The same boot `sweep()` now also deletes such rows once `created_at` is older than `aiagreements_upload_retention_days` (operator-set, default 7), removing the row and its stored bytes. Succeeded/paid uploads and their `source_pdf` are kept (re-open + signing depend on them). Periodic (non-boot) scheduling is a devops-pass enhancement, consistent with the existing boot-only sweep pattern (a long-lived process that never restarts would not purge until restarted).
- **Insufficient credits** -> 402, no charge, no stranded row; signing never produces a 402.
- **Not a contract** -> a calm decline, **charged** (a reading was performed; uploading the wrong file is the owner's input). **Out of scope** -> escalation, charged (a real reading ran). **A thin/ungroundable reading** -> charged, shown the honest fallback. **A true system failure** -> charged too, shown the failure fallback that points to Report a problem (0.97.0: no auto-refund anywhere). **Scanned PDF with no extractable text / non-PDF / over-cap, or insufficient credits** -> refused BEFORE any charge (422/402, the spend never committed). The rule is "the read started -> charged"; only a pre-charge refusal is uncharged.
- **Coordinate correctness.** The overlay maps each normalised placement to PDF user-space points using the page's MediaBox (origin + size) and applies the y-axis flip (PDF origin is bottom-left, the client places from top-left); a non-zero MediaBox origin and a page `/Rotate` (90/180/270) are handled so the signature, and each text annotation, land exactly where the owner placed them. The same transform draws both the signature image and the annotation text. Fixture tests assert top-left vs bottom-right landing, a non-zero MediaBox origin, a rotated page, and text fitted to its box.
- **Placement off-page or zero-area** -> 422 (validation), nothing recorded; the document is never modified by a bad request.
- **Annotation over the text or count cap, or empty after sanitise** -> 422 (validation), nothing recorded; the signer types plain text only, the app never supplies a value (no auto-date, no pre-fill).
- **Stamp/render failure after the signature is recorded** -> the agreement stays `signed` (the legal act happened); the executed PDF re-renders deterministically on demand from the frozen bytes + frozen placements; never un-sign.
- **Email-delivery failure on send** -> reported calmly; the signed PDF is always downloadable and send can be retried; signing is unaffected. The product produces no `partially_signed` agreements (one signer); the operator `void()` path stays `draft|sent`.
- **Re-sign attempt** -> a `signed` agreement is terminal; the signature row (including `placements` + `signature_png`) is write-once, so a re-render is always byte-stable.
- **Tampered document** (the integrity gate): the sign-time assert re-hashes the canonical PDF and compares to the frozen `canonical_pdf_sha256` (a mismatch -> 409); legacy operator `source='html'` rows fall back to the `document_html` title+body re-hash, so `smoke_agreements` stays green.
- **Malicious PDF** (zip/CPU bomb, embedded JS): the `pypdf` parse AND the text extract both run in `to_thread` + `wait_for` under a tight wall-clock cap, with an incremental per-page and overall char cap; the file is never handed to any renderer and no embedded actions are resolved.
- **Cross-user** read -> 404.

### 5. System Logic
- **Module layout.** `app/features/ai_agreements/`: routes (**scan**, evaluations list/get, evaluation PDF (the owner's source doc to render for reading + signing), **sign** on the document, **send** the executed copy, **documents** list), controller, service (Turnstile-before-LLM on scan, charge-then-settle, invoke the compiled graph, persist + re-display evaluations, create the linked agreement + record the placed signature + stamp via `AgreementsService`/`core/pdf`, email-deliver on send, enforce the per-owner daily upload + send caps, own the boot sweep (stranded scans marked `failed`, NO credit-back per 0.97.0, + abandoned-upload purge)), repository (owner-scoped `contract_evaluations`, including `count_uploads_since` for the cap and `delete_abandoned_uploads` for the purge), schemas, dependencies. `app/agents/contract_review/`: `state.py`, `prompts.py`, `nodes.py`, `graph.py`, and `rubric.py` (the versioned per-type checklist + weights + thresholds + absence-marker variants, as code/data, not prose) — **0.97.0 touches `nodes.py` (`_norm` NFKC + a 10-character grounding floor in `verify`) and `rubric.py` (`has_marker` NFKC) for Unicode-robust grounding; otherwise unchanged**. `app/core/uploads.py` (verify + extract) — unchanged (extraction stays raw, normalization is comparison-only in the grounding layer). `app/core/pdf.py` gains the **signature-overlay builder + coordinate transform** (`reportlab` overlay layered with the existing `pypdf`), which draws BOTH the signature PNG and any free-text annotations (real text in the ink colour, fitted to each box), behind the existing guarded async (`to_thread` + `wait_for`) seam + fake-injection seam. Touched: `agreements_service`/`agreements_repository`/`agreement` model (add `placements` + `signature_png` + `annotations` write-once on the signature row, `evaluation_id` on the agreement, the PDF placed-signature path; the operator HTML path stays byte-identical), `agents/matching/vocabulary` (the existing `agreement_understanding` tag stays), `admin_*` (the grant, unchanged), `main.py` (register router + boot sweep), `core/rate_limit` (`RATE_LIMIT_AGREEMENT_ACTION` + the shared `RATE_LIMIT_SIGN`), `requirements` (add `reportlab` + `Pillow`; `pypdf` already present). **Removed:** the product `sign-setup` (self/send/both) + `self-sign`-by-mode + the counterparty-token product surface (the operator back-office token flow remains for `admin` only).
- **The `contract_review` graph.** `extractor` (pulls clauses verbatim mapped to components + a `detected_type` guess) -> `evaluator` (applies the rubric, assigns statuses + descriptive red-flag tags + confidence + the agent's plain-language notes and questions; the "best-lawyer skill" lives in the rubric, not freestyle) -> `verifier` (blind anti-hallucination pass: substring + support check; absence marker scan) -> `score` (pure deterministic code: weights -> axes + band + the operator-only number, via the floor rule) -> `writer` (composes Marco's calm Pyramid-first report; `hard_rules` on its own words). **All nodes on Sonnet at temperature 0** (deterministic greedy decoding; the rigor is structural; the price is set against that, per the worst-case-profitable pricing principle; a future switch to a stronger evaluator model re-triggers the price re-check). All calls via `claude_client.guarded_call`. Pure nodes, no DB. **Mode-aware wall-clock caps (0.98.0).** The per-call cap (`nodes._turn_timeout()`) and the overall graph cap (`ai_agreements_service._graph_timeout()`) are larger in **subscription** mode (local dev), where every Claude call runs through the non-streaming Claude CLI subprocess (far slower than production's streamed api path): the per-call cap is 120s in api mode (`_TURN_TIMEOUT`) and 300s in subscription mode (`_SUBSCRIPTION_TURN_TIMEOUT`), and the overall graph cap is 300s in api mode (`_GRAPH_TIMEOUT`) and 720s in subscription mode (`_SUBSCRIPTION_GRAPH_TIMEOUT`); each helper picks by `get_settings().claude_auth_mode`. **Production (api mode) caps are unchanged.** This unblocked Bulgarian, Italian, and long contracts during local testing, where the evaluator's long structured JSON exceeded the api per-call cap on the slow CLI path even for a small contract; it changes no charge policy (a charged scan stays charged on any outcome, including our own timeout). Tolerant JSON parse + closed-set coercion + one stricter retry + a deterministic fallback (mirrors the diagnostic Evaluator `_json_call`); no Anthropic tool-use exists in this codebase.
- **Charge sequencing (scan).** Upload + scan are ONE `scan` call: validate + Turnstile -> **product runnable-check** (read the `ai-agreements` product's `status` + `beta_emails` and apply the same identity-based gate as the generic run path: the operator runs any status; a non-operator runs `live`, or `beta` when `user.email` is in `beta_emails`; otherwise refuse with `409 product_not_live`, or `409 product_maintenance` for maintenance, with a calm message, **before any upload work, extract, or charge**) -> upload verify + extract (any failure, bad type/size/encrypted/no-text/`upload_cap`, is 422 **before any charge**) -> create `contract_evaluations` row `pending` (storing the frozen `source_pdf` + `source_sha256` + `filename`) -> `credits.spend(key f'{id.hex}:{attempt}:charge')` committed in the same tx as `status=running` (insufficient -> 402, nothing charged) -> run the graph under `shield` + `wait_for` on a fresh session -> the settle persists the outcome and **commits FIRST** (never a charge-without-persist; the charge already committed at scan time, so the settle only writes the result/status): a full reading or an honest decline -> `succeeded` (the decline carries `result.declined`) with the stored result; everything else (a thin/ungroundable `ContractReviewError`, or a true system failure: timeout, budget kill-switch, transport error, empty result) -> `failed` with the calm fallback result. **No branch credit-backs (0.97.0); the charge is final on every outcome.** If the settle commit itself fails, the row stays `running` and the boot sweep later marks it `failed` (still charged). Re-display reads the stored result (no charge). **Signing, downloading, and sending have no charge step.** (Folding upload into the single paid `scan` keeps one obvious action; the file is fully validated before the spend, so a bad file is never charged.) The runnable-check is the product-lifecycle gate for AI Agreements, which does not pass through `product_service.run` (see Products §8); the AI Agreements page also fetches the product detail up front and, when `runnable` is false, shows the `notice` (coming-soon or maintenance) in place of the upload form rather than letting the client upload into a refusal.
- **Signing flow + coordinate transform.** On `POST …/evaluations/{id}/sign`: load the owner's evaluation -> create (or load) the linked `Agreement` (`source='upload'`, `evaluation_id=id`, canonical bytes + `canonical_pdf_sha256` copied from the evaluation so the signed document is self-contained and immutable, independent of evaluation retention/purge) -> under a row lock, re-hash the canonical PDF and assert it equals `canonical_pdf_sha256` (409 on mismatch) -> write the immutable `agreement_signatures` row (role `owner`, verified session email, `signer_name`, timestamp, frozen hash, ip/ua) + the **write-once** `placements` + `signature_png` + `annotations` -> flip `status='signed'` -> **commit** -> then stamp + (best-effort) nothing else. The **transform** for a placement `{page p, x, y, w, h}` (top-left origin, fractions of the page): take the page's unrotated MediaBox `(x0, y0, W, H)`; the box's PDF lower-left is `(x0 + x*W, y0 + (1 - y - h)*H)`, width `w*W`, height `h*H` (the `1 - y - h` is the y-axis flip); a page `/Rotate` in {90,180,270} maps the box into the rotated coordinate system before drawing. `reportlab` draws the `signature_png` into that box (preserving aspect within the box). **Each annotation uses the identical transform:** its text is drawn in the warm-black ink colour at a font size derived to fit the box height (`fontsize ≈ h*H` points, clamped to a sane min/max, then reduced if the string would overrun `w*W`), baseline-positioned within the box, so dragging to resize scales the text exactly as the browser preview showed it. The browser preview MUST render annotation text on the same metric basis (a standard PDF core font, Helvetica, sized from the box height) so what the owner places equals what the server stamps. `pypdf` merges the overlay onto the page; **no evidence page is appended** (changed 2026-06-20; the eIDAS evidence is shown in-app as the Signature record, not on the document). The signature PNG (drawn or rasterised typed name) makes the server path identical for both capture modes; annotation text is drawn directly (crisp, selectable, auditable) rather than rasterised.
- **Send delivery.** `POST …/agreements/{id}/send` (owner-scoped) renders the executed PDF (from the frozen bytes + frozen placements) **and the companion Signature record certificate (0.97.0)** -> emails both as `application/pdf` attachments to each recipient (`<= aiagreements_send_recipients_max`, counted against `aiagreements_send_daily_max`) via the existing Resend client; best-effort, logged; a certificate-render failure is logged and the signed PDF still sends; a failure is reported calmly and retryable. Recipients receive the finished file (and the certificate) and do not sign through Agorem.
- **Behavior (shipped 0.55.0): sign-once UX + send-once.** `can_sign` becomes false once a linked signed agreement exists (the detail then offers download/send, never re-sign; the backend already refuses a real second signature via the idempotent `sign_scanned_document` and the `UNIQUE(agreement_id, signer_role)` guard). Send becomes **one-time per agreement**: the first successful send stamps `sent_at` **and `sent_to` (the recipient list)** on the agreement and a second `.../send` returns `409 already_sent`. The recipient cap is enforced at **10** (`aiagreements_send_recipients_max`, default 10; the request schema, currently 20, is aligned to it). The recorded `sent_to` is surfaced in the documents list so the history reads "Sent to X on <date>", not just "Sent". See todo.
- **Admin grant.** operator guard -> `AdminRepository.get_user_by_email/get_user_by_id` (new) -> validate `1..aiagreements_admin_grant_max_credits` -> `CreditsService.adjust` (positive, `kind='adjustment'`, idempotency-keyed). `AdminService` gains a `CreditsService` dependency; it still never writes the ledger directly.
- **Cost note.** The evaluation is four Sonnet calls; priced at the evaluation credit price set against worst-case running cost (the worst-case-profitable pricing principle). **Actual token consumption is measured after the build** (a `scripts/` measurement run) to confirm the margin before launch.

### 6. API Design
```
# Step 1 SCAN (owner session; Turnstile-before-LLM; RATE_LIMIT_AGREEMENT_ACTION; PDF only):
POST /api/understand-and-sign/scan              multipart{file} + turnstile -> { evaluation_id, status, filename, page_count, result }   # ONE call: hardened verify+extract (422 bad type/size/encrypted/no-text-layer/upload_cap, NO charge) then charge (default 50cr) + run; result = the display schema below
GET  /api/understand-and-sign/evaluations       -> { evaluations:[{ id, filename, detected_type, overall_band, signed, created_at }] }   # owner only; `signed` flags whether a linked agreement exists
GET  /api/understand-and-sign/evaluations/{id}  -> { evaluation:<full stored result>, can_sign }   # re-display, FREE (no recompute); 404 if not owner
GET  /api/understand-and-sign/evaluations/{id}/pdf  -> application/pdf   # the owner's SOURCE pdf, to render for reading + signing; owner only (404 else)

# Step 2 SIGN on the document + deliver (owner session; FREE, no charge):
POST /api/understand-and-sign/evaluations/{id}/sign  { signer_name, signature_png(base64), placements:[{page,x,y,w,h}], annotations?:[{text,page,x,y,w,h}] } -> { agreement_id, status:'signed', download_url }   # creates the linked agreement, records the eIDAS evidence + write-once placements/PNG/annotations, stamps the signature + text; signature required, annotations optional; RATE_LIMIT_SIGN; role=owner
GET  /api/understand-and-sign/agreements/{id}/pdf    -> application/pdf   # the EXECUTED pdf (signature stamped on the page; NO evidence page appended, 2026-06-20); owner only (404 else)
# The executed-pdf + certificate downloads are served by the SHARED agreements router (the SignResponse download_url is /api/agreements/{id}/pdf), owner-scoped:
GET  /api/agreements/{id}/certificate -> application/pdf   # the standalone Signature record CERTIFICATE (0.97.0, eIDAS option B): a one-page PDF rendered from the immutable signature row (signer, verified email, date, document fingerprint, simple-eIDAS note); owner only (404 if not owned / not signed / not upload-source); NEVER token-accessible
# The per-agreement read the product already loads (the documents detail) carries the Signature record fields (signer_email, signer_name, signed_at, document_sha256 grouped, the simple-eIDAS note); party-scoped. The certificate endpoint serves the same fields as a downloadable PDF. No new columns: the certificate is rendered on demand, deterministically, from the existing immutable agreement_signatures row.
POST /api/understand-and-sign/agreements/{id}/send   { recipient_emails:[...] } -> { sent:n }   # email the executed pdf as an attachment; <= send caps; owner only; plain delivery (no counter-signing); one-time (409 already_sent after); records sent_at + sent_to (the recipients) on the agreement
GET  /api/understand-and-sign/documents              -> { documents:[{ agreement_id, filename, signed_at, download_url, sent, sent_at, sent_to:[...] }] }   # the quiet 'your documents' list (owner-signed); sent_at + sent_to are the one-time executed-copy send (who + when), surfaced as "Sent to X on <date>"

# Admin (operator), UNCHANGED:
POST /api/admin/credits/grant             { user_email|user_id, credits } -> { user_id, credits_granted, balance }   # 1..cap; adjust(kind=adjustment)
POST /api/admin/agreements                { title, body_html, recipient_email } -> { id, status }   # back-office HTML issue (single recipient, token sign), unchanged

# Operator back-office counterparty token signing, UNCHANGED and NOT used by the product (HTML docs, typed-name):
GET  /api/agreements/sign/{token}         -> { title, document_html, status }   # public-by-token, timing-floored
POST /api/agreements/sign/{token}         { signer_name } -> { status:'signed', download_url }   # email==recipient_email else 403; RATE_LIMIT_SIGN
GET  /api/agreements/{id}/pdf             -> application/pdf   # owner OR signer; 404 else

# The display schema returned by /scan and /evaluations/{id} (rendered, never a model dump):
#   { headline, plain_summary, detected_type, overall_band, axes:[{axis, indicator, one_line}x4],
#     components:[{component, label, status, finding, clause_excerpt, excerpt_location, why_it_matters, suggested_question, red_flag_tag, confidence}],
#     watch_outs:[...a VIEW over components where red_flag set or status=needs_attention...],
#     missing_or_worth_adding:[{clause_type, why_it_matters}], questions_to_ask:[string],
#     not_legal_advice, escalation_note?, rubric_version }
#   balance_score (0-100) is OPERATOR-ONLY and is never included in a client response.

# Generic product run, 404 by design (understand-and-sign omitted from HANDLERS):
POST /api/products/understand-and-sign/run      -> 404 NotFoundException
```

### 7. Data Model
```
-- agreements (already has, from 0016): issuer_user_id, required_signers (1|2), source ('html'|'upload'),
--   source_pdf bytea, canonical_pdf_sha256, document_html nullable, status incl. 'partially_signed'.
--   THIS PASS ADDS:
--     evaluation_id uuid null fk contract_evaluations on delete set null   -- trace a signed doc to its scan
--   For a product (PDF) agreement: source='upload', required_signers=1, evaluation_id set, canonical bytes +
--   canonical_pdf_sha256 COPIED from the scanned evaluation at sign (so the signed document is self-contained +
--   immutable, independent of evaluation retention/purge). The HTML operator path is unchanged. The product no
--   longer creates 'send'/'both'/partially_signed agreements (one signer = the owner).

agreement_signatures(   -- 0021 ADDED two write-once columns; 0022 ADDS a third:
  -- ... existing: id, agreement_id fk on delete restrict, signer_role, signer_email, signer_name,
  --     document_sha256, signed_pdf_path, ip_address, user_agent, signed_at, UNIQUE(agreement_id, signer_role) ...
  placements jsonb null,        -- [{page,x,y,w,h} in 0..1]; the placed-signature geometry; FROZEN write-once; null for legacy/operator typed-name HTML rows
  signature_png bytea null,      -- the placed signature image (drawn or rasterised typed name); FROZEN write-once; null for HTML rows
  annotations jsonb null         -- [{text,page,x,y,w,h}]; the signer's own free-text notes + geometry; FROZEN write-once; null/[] when no notes (0022)
)

contract_evaluations(   -- source is PDF-only now (paste removed); ADD filename for the documents list
  id uuid pk,
  user_id uuid not null fk users on delete cascade,   -- owner-scoped
  source text not null check (source in ('upload')),  -- was ('upload','paste'); paste removed
  filename text null,               -- original upload filename, for the readings/documents lists
  source_pdf bytea null,            -- the brought-in PDF (privacy line: stored; owner responsible for third-party docs)
  source_sha256 text null,
  detected_type text null,          -- the closed detected_type enum
  overall_band text null,           -- the four-level band shown to the owner
  balance_score int null,           -- 0-100, OPERATOR-ONLY, never serialised to a client
  result jsonb null,                -- the full structured display schema (components, watch_outs, axes, questions, disclaimer)
  rubric_version text null,         -- the versioned checklist used (reproducible/auditable)
  status text not null default 'pending' check (status in ('pending','running','succeeded','failed')),
  attempt smallint not null default 0,
  cost_credits int not null default 0,
  credit_transaction_id uuid null fk credit_transactions,
  product_id uuid null fk products on delete set null,  -- 0041: the catalogue row this eval belongs to (the product_feedback pattern)
  product_slug text null,           -- 0041: stable slug snapshot, survives a product rename/delete; backfilled to 'understand-and-sign'
  error text null,
  -- locale column REMOVED (English-only app); a migration drops it
  created_at, completed_at timestamptz null
)  -- index (user_id, created_at), (status) for the sweep, (product_id)

-- NEW Migration 0041_understand_and_sign_rename (chains off '0040_orphan_match_cleanup'):
--   (1) UPDATE products SET slug='understand-and-sign' WHERE slug='ai-agreements' (the business identity rename);
--   (2) backfill labels: UPDATE credit_transactions SET product_slug='understand-and-sign' WHERE product_slug='ai-agreements';
--       UPDATE product_feedback SET product_slug='understand-and-sign' WHERE product_slug='ai-agreements' (snapshot label only);
--   (3) ALTER contract_evaluations ADD product_id uuid null fk products on delete set null, ADD product_slug text null;
--       backfill both from the renamed product (every existing eval is the Scan/Sign product); CREATE INDEX (product_id).
--   Down reverses (slug back to 'ai-agreements', drop the two columns + index). NO behavior change; pure identity + linkage.
-- Historical: 0016_ai_agreements (the agreements generalise + contract_evaluations + the seeded product + app_settings:
--   aiagreements_evaluate_credits=50 (0049, lowered from 80), aiagreements_admin_grant_max_credits=100, aiagreements_upload_max_bytes=5242880,
--   aiagreements_upload_max_pages=50, aiagreements_doc_max_chars, aiagreements_send_daily_max=20) and
--   0017_upload_hardening (aiagreements_upload_daily_max=40, aiagreements_upload_retention_days=7) are already applied.
-- NEW Migration 0021_agreements_signing (down_revision = current head '0020_drop_info_corpus'):
--   ALTER agreement_signatures ADD placements jsonb null, signature_png bytea null (both null; write-once enforced in code);
--   ALTER agreements ADD evaluation_id uuid null fk contract_evaluations on delete set null;
--   ALTER contract_evaluations ADD filename text null; (tighten the source CHECK to ('upload') for new rows; any legacy
--     'paste' rows stay readable or are backfilled out, none in prod);
--   idempotent-seed operator-tunable app_settings: aiagreements_signature_png_max_bytes=262144,
--     aiagreements_placements_max=10, aiagreements_placement_min='0.01', aiagreements_send_recipients_max=10.
--   No price change (aiagreements_evaluate_credits stays 50; the 80->50 cut came later, in 0049). downgrade() drops the two signature columns, evaluation_id,
--   filename, the seeded settings, and relaxes the source CHECK back. Verify migration 0006 (pgvector) still replays.
-- NEW Migration 0022_agreement_annotations (down_revision = current head '0021_agreements_signing'):
--   ALTER agreement_signatures ADD annotations jsonb null (write-once enforced in code; null/[] when no notes);
--   idempotent-seed operator-tunable app_settings: aiagreements_annotations_max=12, aiagreements_annotation_text_max=120
--     (the min box size reuses the existing aiagreements_placement_min). No price change.
--   downgrade() drops the annotations column + the two seeded settings. Verify migration 0006 (pgvector) still replays.
-- NEW Migration 0064_agreement_sent_to (this change, chains off 0063_invoices_email_cap): ALTER agreements ADD sent_to jsonb null
--   (the recipient list of the one-time executed-copy send; null until sent; owner-only delivery record, separate from the
--   immutable signature evidence). No price change, no settings, no behaviour change to signing. downgrade() drops the column.
```

### 8. Constraints
- **Engine refactored in place, no fork, no shim.** One `AgreementsService`, one `Agreement` model; the operator back-office path and `smoke_agreements` stay green (the regression gate, run after the migration before any two-party/upload behaviour).
- **No drafting (the Narrow AI decision).** The product never generates a contract; no AI drafting, no template library. The owner brings the document; the agent only reads, flags, and scores it, grounded and verified.
- **Integrity anchor = stored canonical bytes**, re-hashed at each sign; the delivered PDF is derived. The product stamps the placed signature onto the canonical PDF (`reportlab` overlay + `pypdf`) and appends nothing (2026-06-20); the eIDAS evidence is shown in-app as the Signature record. Render-from-frozen-HTML is the legacy operator-path fallback (keeps its in-document footer). **The browser never sends PDF bytes**; only `signer_name` + `placements` + a `signature_png`, so a client cannot substitute signed content.
- **Grounded, structured evaluation.** A fixed checklist, every finding quoted + verified, a deterministic code-side score (band + axes to the owner; the number operator-only), a calm fallback. Never a freestyle opinion.
- **Not legal advice, enforced.** Field-scoped overclaim check on the agent's own text + descriptive (not normative) red-flag tags whose labels also pass the check + a server-appended disclaimer; declines non-contracts; escalates high-stakes. Everyday low-stakes types only.
- **Credits for the scan only; signing, downloading, and sending free; NO auto-refund (0.97.0).** Charge-then-settle, and the charge is final on every outcome (the settle and the boot sweep never call `adjust`/credit-back). The boot sweep covers `pending` + `running`, transitioning a stranded charged scan to terminal `failed` without crediting back. Re-display is free. A mistaken charge is recovered only by a manual operator grant via the Report-a-problem flow.
- **Companion Signature record certificate (0.97.0, eIDAS option B).** For an upload-source signed agreement, a standalone one-page certificate PDF (signer, verified email, timestamp, document SHA-256 fingerprint, the simple-eIDAS note) is rendered on demand by `AgreementsService._render_certificate_pdf` (reusing `_evidence_block` + `_EVIDENCE_CSS`, no document body), deterministically from the immutable signature row so a re-render is byte-identical and nothing new is stored. It is attached best-effort alongside the executed PDF in the delivery emails and downloadable by the owner at `…/certificate`; the signed contract PDF itself stays clean (no appended page). It is a business record, honestly labelled a "Signature record", never over-claimed as binding proof or independent cryptographic verification. The operator HTML-source path keeps its embedded footer and gets no separate certificate.
- **Pricing: profitable even in the worst case.** The evaluation price (default 50 credits, lowered from 80 on 2026-06-20; Sonnet all nodes) is set against worst-case running cost; a model change re-triggers the price re-check; **actual consumption is measured after the build** to confirm the margin (measured 2026-06-10).
- **Hardened upload (PDF only).** Size cap before read, magic-byte true type, page cap, encrypted + no-text-layer refused, parse + extract both wall-clock capped, stored as `bytea` outside the web root, never rendered, served only as `application/pdf` attachment under an ownership check; SVG/HTML/executables always blocked.
- **One signer in the product (the owner).** No self/send/both modes, no `partially_signed`, no counterparty token signing in the product. (The operator back-office single-recipient token path is unchanged and separate.)
- **A real signature, and the signer's own free text, placed on the document.** The signature (drawn or a rasterised typed name) is stamped where the owner places it; he may also place his own short free-text notes (a date the contract does not pre-print, a printed name, a reference), drawn as real text fitted to each box. The app adds nothing on its own (no auto-date, no pre-filled fields, no form builder, no rich text); the signer types every character, and the signature stays required. The coordinate contract is exact and shared by the signature and the text: normalised fractions `0..1`, top-left origin, the y-axis flip to PDF user space, the page MediaBox origin + `/Rotate` handled; fixture tests guard the landing of both.
- **Signature image bounded.** `signature_png` is Pillow-validated as a real PNG, size-capped (`aiagreements_signature_png_max_bytes`, default 256 KB) and dimension-capped; `placements` count- and bounds-validated. The PNG comes from `signature_pad`/typed rasterisation, not a free upload (the only file-upload surface remains the contract PDF). **Annotations are bounded too:** plain text only, `sanitize_text`'d, each `<= aiagreements_annotation_text_max` (default 120) chars, the list `<= aiagreements_annotations_max` (default 12), each placement bounds-validated like a signature box; an annotation carries no file and no markup.
- **New dependencies.** Backend `reportlab` + `Pillow` (`pypdf` already present); frontend `react-pdf`/`pdf.js` + `signature_pad`. The `pdf.js` worker is configured for the Vite build and the CSP must allow the canvas worker (`object-src 'none'` must not break it; the worker renders to canvas, not an embed). A worker/CSP misconfig shows a blank page, so verify in the production build.
- **Mobile + design.** Signing works at 390px (tap-to-place, a bottom modal, >= 44px touch targets; normalised coordinates make the math identical at 390 and 1440); calm motion, `prefers-reduced-motion` respected. Built from existing primitives plus a calm PDF viewer + a draw/type signature modal; verified via the `/design` Playwright loop at 1440 and 390. The design system is unchanged.
- **Per-owner send cap** (`aiagreements_send_daily_max`, operator-set) on issued agreements per day, server-enforced (email-bomb/phishing guard).
- **Per-owner daily upload cap** (`aiagreements_upload_daily_max`, operator-set, default 40) on the free upload action, server-enforced before any file read (422 `upload_cap`); the upload action is not credit-bounded, so this bounds stored-upload accumulation while staying generous enough that a real owner never meets it.
- **GDPR.** `source_pdf` (a possibly third-party contract) is owner-scoped, on the diagnostic retention clock, CASCADE-deleted on owner-account deletion, with an operator erasure path for a substantiated counterparty request; the privacy line states the owner is responsible for the lawful basis of any document he brings in. **Abandoned uploads** (uploaded, never evaluated, `cost_credits=0`) are purged by the boot `sweep()` once older than `aiagreements_upload_retention_days` (operator-set, default 7), so an unread, unpaid document is not held indefinitely; succeeded/paid uploads and their stored bytes are kept (re-open + signing depend on them).
- **English, dash-free, no price, no hype** in every client-facing string (through the copy pipeline).
- **Smoke (`backend/scripts/smoke_ai_agreements.py`)** asserts: a scan creates one row + one spend at the operator price; re-display charges nothing and returns the stored result; a system-failure scan **stays charged (NO credit-back, 0.97.0)**, is marked `failed`, and returns the honest fallback that points to Report a problem; insufficient credits -> 402 with no ledger row; **the full flow (scan -> sign-on-document -> download/send) debits ZERO credits and an owner with 0 credits can still sign**; the placed signature is recorded with its `placements` + `signature_png` + any `annotations` (all write-once, a second sign rejected) and stamped onto the canonical PDF (the executed PDF differs from the canonical because the signature is stamped, but has the SAME page count as the canonical: no evidence page is appended, 2026-06-20); the in-app Signature record returns the right fields party-scoped; a sign with one or more text annotations freezes the exact text + placements and stamps the text onto the page; a sign with NO annotations still succeeds (signature required, notes optional); the integrity gate rejects a tampered canonical (409); placement validation rejects off-page/zero-area and a non-PNG signature image (422); annotation validation rejects an over-cap or empty-after-sanitise note and an over-count list (422); `send` delivers the executed PDF to recipients and is free (capped); a stranded running scan is swept to `failed` and **stays charged (no credit-back, 0.97.0)**; the companion **Signature record certificate** downloads (owner-scoped, 404 for a non-owner, never token-accessible) and re-renders byte-identically, and the certificate is attached alongside the executed PDF in the delivery emails; every displayed `clause_excerpt` is a real substring of the input (grounding) and a dash/price-bearing clause passes through byte-identical while the agent prose is clean; grounding is Unicode-robust (an accented/Cyrillic excerpt grounds via NFKC) and a trivial sub-10-character excerpt does NOT ground; an absent clause yields `missing` (not an invention); a non-contract is declined and a high-stakes one escalated; `hard_rules` + overclaim run on the agent's own fields only and on each red-flag-tag label; the score is reproducible for a fixed set of statuses; the legal-advice disclaimer is present on a reading and **absent on a decline** (a decline interprets nothing, so a "not legal advice" line would mislead); Turnstile is verified before any `guarded_call`; cross-user -> 404; `POST /products/ai-agreements/run` -> 404 no charge. **Coordinate-transform unit tests** (top-left vs bottom-right landing, a non-zero MediaBox origin, a rotated page, and text fitted to its box) and a **`reportlab` fake-injection** (covering both image and text drawing) keep the smoke offline. Plus a `scripts/` **consumption-measurement** run that reports real tokens + estimated cost per scan. Re-run `smoke_agreements` (operator HTML path unchanged) as the regression gate.
- **Live evaluation runner over the test set (`backend/scripts/eval_test_contracts.py`).** Distinct from the offline smoke (which never calls a model): this is the operator's manual confidence check, run against the real `contract_review` graph (subscription mode locally, no API spend). The runner exercises only the **English writer path**: every fixture reports in English, including a Bulgarian-input (foreign-language) document that is read and reported on in English, proving the foreign-input capability across the balanced, predatory, NDA, decline, and out-of-scope cases. `--md PATH` writes a markdown report (a summary table + per-contract detail, headline/summary quoted verbatim) committed at `assets/Documents/Agreements/EVALUATION_RESULTS.md`. Predictions are the operator's yardstick, never asserted in code; the gap between predicted and actual is the signal. (Subscription-CLI latency on a long document needs a raised per-call timeout for the run; the production 120s cap is correct for api mode.)


## Feature: Knowledge Assistant

> Internal feature key: `knowledge_assistant`. The second self-serve, credit-paid product. The owner drops in his information (PDF, Word `.docx`, or pasted text) and gets ONE shareable, hosted assistant link that answers visitors' questions from that information only, with no account for the asker, in the asker's language, honestly saying "I don't know, contact the owner" when the answer is not there. Module `app/features/knowledge_assistant/` + the graph dir `app/agents/knowledge_answer/`. Reuses `credits`, `products` (one catalogue row), `core/uploads` (extended to accept DOCX + text), and adds a small capped RAG engine (`core/embeddings.py`, OpenAI `text-embedding-3-small`, pgvector) plus a public token-addressed asking surface. Product shape: **Answer for me**. Requires `auth` (owner side); the ask surface is public (no auth).

> **Canonical identity.** The product's **slug, catalogue URL, and owner API path are `knowledge-assistant`** (matching the display name). The slug lives in one constant per side (`backend`: `app/features/knowledge_assistant/constants.py` `KNOWLEDGE_ASSISTANT_SLUG`; `frontend`: a single exported const). The public ask link is a separate token-addressed route (`/ask/{token}`), not the catalogue URL.

> **Brand-rule note (Anthropic + the one embeddings exception).** Every word the assistant **generates** (the answer, the suggested questions) is **Claude** via `claude_client.guarded_call`. The **only** non-Anthropic call is the **retrieval embedding** (OpenAI `text-embedding-3-small`, 1536-dim), used to find the relevant chunks, never to generate or reason. OpenAI is added to the sub-processor list. Embedding spend is counted into the same global daily LLM kill-switch + `llm_usage` ledger as Claude (CLAUDE.md: "embeddings counted").

### 1. User Flow

**A. The owner configures (signed in, on the product page `/knowledge-assistant`).**
1. He opens Knowledge Assistant. First time, his assistant is auto-created (one per account, 1:1); he sees an empty drop-in surface ("Drop in a document or paste text") and his shareable link (inert until he adds a source). The per-use cost is stated on the catalogue (the all-products page), not on this page (0.90.1); the catalogue card shows one number, 2 credits (the per-answer price), like every other product card; the per-source setup price (10 credits) appears on the Add button when he adds one (0.114.0). **The product page is public (0.98.0):** a logged-out visitor renders the full product surface rather than a sign-in wall; the page shows a `GatedSourcePreview` (a drop box plus an "Add" button that routes to the passwordless sign-in) for him, so he is sent to login only when he acts. The browse + detail reads are already public via `get_optional_identity`, so there is no backend change.
2. **Add a source (paid embed).** He drops a PDF or a Word `.docx`, or pastes/types text, and presses "Add source". The file is verified + text extracted on the server (a bad/unreadable file is refused calmly, no charge); the flat per-source cost is stated as a quiet cost line under the button (never on the button label, 0.115.0). The text is chunked, each chunk embedded once via OpenAI, and the chunks stored in pgvector. The **first** source seeds a handful of suggested questions from the base (one Claude call, bundled into the embed charge); after that his curated set is never auto-overwritten. The source appears in his source list with its size; a pasted (filename-less) source is labeled **"Written text"** there (i18n `ka.sources.textLabel`, picked when `kind === 'text'`), a file shows its filename (0.113.0). A paste over the per-source character limit is refused calmly (`text_too_long`) with the owner's typed text kept in the box so he can shorten it and add it again; the textarea has no hard `maxLength` (the limit is silent until he presses Add). The source list is bounded by the 20-source cap (`knowledge_sources_max`) and collapsed by default, so it is deliberately not paginated.
3. **Curate the suggested questions (free).** The seeded questions are his to manage: he can edit any into his own wording, switch any on or off, remove them, and add his own, up to a maximum of **6**. Only the active ones are shown to askers; with all of them off, the chat simply opens without suggestions. Curating never spends credits and never calls the AI; the seed happens once.
4. **Update incrementally.** He can add another source (only the new one is embedded + charged), replace a source (only that one is re-embedded + re-charged), or remove a source (free; its chunks are deleted). Untouched sources are never re-embedded or re-charged. Adding more sources does **not** regenerate or overwrite his curated suggested questions.
5. **Set or change the room password (optional, free).** By default the link is open. He can set a shared room password, change it, or clear it at any time. Changing or clearing it bumps a password version that immediately invalidates every room pass already issued (everyone is locked out and must re-enter the new one).
6. **Share the link.** He copies his `/ask/{token}` link (and tells people the password if he set one). He can regenerate the link if it leaks (rotates the token; the old link 404s).

**B. The asker uses it (no account, public link, a live chat).**
1. The asker opens `/ask/{token}`. What he sees is a **real chat**, on the owner's brand: a calm header, an empty conversation with a short greeting, the active suggested questions as tap-to-ask chips, and a message box. If a password is set, he sees a single password prompt first (the chat and chips hidden until unlocked).
2. (If password set) he enters the password once; on success his browser holds a short-lived room pass and the chat opens. A wrong password is refused calmly and rate-limited.
3. He asks a question in plain language (any language), by typing and pressing enter or tapping a suggestion. **His question appears immediately as his own message bubble.** An invisible Turnstile token is attached. A clear "answering" state shows while the assistant works, then **the answer streams in word by word** as it is written (a live typing feel), in his language, grounded only in the owner's information, Pyramid-first; when nothing relevant is found it says so honestly and points him to contact the owner. The view follows along to the newest message.
4. He may ask a natural follow-up in the same conversation; his prior turns are held only in his browser and sent back (capped, sanitised) to contextualise the next question. Nothing is stored on Agorem's side; closing the tab ends it. No asker ever sees another's questions.
5. If the owner is out of credits, unsubscribed, or a cap is reached, the assistant shows a calm "temporarily unavailable, please contact the owner" message in the chat instead of an answer (never an error, never a charge).

### 2. Functional Behavior

**One assistant per account (1:1).** A `knowledge_assistants` row is created lazily on the owner's first visit to the product (or first source add), keyed unique on `user_id`. A second knowledge base is a second account; there is no multi-assistant path.

**Configure by dropping in (the embed step, paid).**
- **Three input kinds, all prose.** A source is a **PDF** (`%PDF-` + `python-magic` `application/pdf`), a **Word `.docx`** (`python-magic` `application/vnd.openxmlformats-officedocument.wordprocessingml.document`, text extracted with `python-docx`), or **pasted text** (no file; `sanitize_text`'d, length-capped). `core/uploads.py` is extended: a new `extract_document_text(data, *, kind)` branches PDF vs DOCX; SVG/HTML/executables/images/spreadsheets are always refused (422). A document with no readable text is refused calmly before any charge.
- **Chunking.** Extracted text is normalised and split into chunks of up to `knowledge_chunk_chars` (default 1500) with `knowledge_chunk_overlap_chars` (default 200) overlap. Each cut lands on the latest natural boundary within the final ~400 chars of the window, preferring (in order) a paragraph break, then a sentence end (`.`/`!`/`?` followed by whitespace), then a line break, then a word boundary; it never cuts mid-word (a hard cut only when a single unbroken token is longer than the window). The overlap means a fact spanning a boundary still appears whole in at least one chunk. Each chunk carries its ordinal and char length.
- **Embedding (OpenAI, retrieval only).** Each chunk is embedded once via `core/embeddings.py:guarded_embed(texts, feature='knowledge_assistant', call_site='embed_source')` → OpenAI `text-embedding-3-small` (1536-dim), batched. The vectors are stored in `knowledge_chunks.embedding` (pgvector `Vector(1536)`), with an HNSW `vector_cosine_ops` index. Embedding cost is reserved/settled through `llm_budget` (counted into the global kill-switch + a `llm_usage` row, `model='text-embedding-3-small'`).
- **Charge (flat per source, incremental).** A source costs a flat `knowledge_source_credits` (operator-set, default 10), the same for a file or pasted text, of any length (the per-character meter `knowledge_embed_credits_per_unit` / `knowledge_embed_unit_chars` was retired in 0.114.0; settled by `/finance`). Charge-then-embed-then-settle, per source, on the owner's wallet; only the added/replaced source is charged; **a system failure stays charged (no credit-back, 0.97.0)**; a pre-charge refusal (bad/over-cap source) never charges. Removing a source is free.
- **Suggested questions (seeded once, then owner-curated, capped at 6).** They are stored on the assistant as `suggested_questions` jsonb: a list of `{text, active}` objects, at most 6. **Seeded only when the list is empty** (the owner's first successful source): one Claude `guarded_call` on **Haiku 4.5** (a simple extraction) extracts up to `knowledge_suggested_questions_count` (default 5, hard-capped to 6) likely questions from a **capped input sample** of the base (~2000 tokens, so the cost is bounded regardless of base size), each stored `{text, active:true}`, passed through `hard_rules` + de-dash. **Once seeded, the list is owner-owned and never auto-overwritten** by later source adds/replaces/removes (this both honours his curation and removes the old clobber-on-every-source bug). The owner curates them through a dedicated endpoint (edit text, toggle `active`, remove, add his own; `PUT` replaces the whole list, server-validated: ≤ 6 items, each `text` 1..`knowledge_suggested_question_max_chars` (default 160) after `sanitize_text` + de-dash, non-empty). Curating is free (no LLM, no charge). A seed-generation failure leaves the list empty (the owner can add his own); it never blocks the embed.

**Cost shown on the catalogue and at the moment of action (0.114.0, was 0.90.1).** The owner GET response carries a `costs` object (`{question_credits, source_credits}`, read from `app_settings`). The catalogue card shows one number, **2 credits** (the per-answer price; the Knowledge Assistant's registry `pricing.credits` is now 2 and the old `COST_RANGE` special-case is removed, so its card reads like every other product). On the owner page both numbers sit in a quiet **cost line directly under the cleaned "Add source" button** (`RunCostLine`): the per-source setup price (10) and the per-answer price (2), so the owner sees what a press costs before pressing, with no number baked onto the button (0.115.0; the price was on the button label in 0.114.0). This is display only; it changes no charge logic.

**The ask step (the `knowledge_answer` agent, paid per question, the owner pays).**
- **Resolve + gate (public, no auth).** The `/ask/{token}` token resolves the assistant by a fast indexed hash (see System Logic). If a password is set, a valid room pass (carrying the current `password_version`) is required, else `401 room_locked`. Turnstile is verified before any retrieval or LLM call. Per-IP rate limit + per-assistant daily question cap + the global kill-switch all apply.
- **Retrieve (service, not in the graph node).** The question is `sanitize_text`'d and embedded once via OpenAI; the service queries pgvector for the top `knowledge_retrieval_top_k` (**10**, raised from 6 via migration 0072 after a founder-name recall test found the single name-bearing chunk ranked 7th for a paraphrased question, just outside `top_k=6`, so the assistant named the founder for a direct question but declined for a paraphrase; the fan-out is the recall gate, not the ceiling, which was already loose at 0.90) chunks of THIS assistant by cosine distance (`embedding <=> :q`), keeping only those within `knowledge_retrieval_max_distance` (cosine; **0.90**, raised from the original 0.55 via migrations 0054 then 0055 after a multilingual test found 0.55 under-retrieved real facts, badly so across languages; at 0.90 the full test matrix retrieves 9/9 with margin above the hardest observed relevant chunk at 0.843; the ceiling favours recall and the grounded answer is the correctness guarantee, not this gate; the worst-case answer cost is unaffected because retrieval is capped at top_k chunks). If none qualify → the `decline` path (honest "I don't know", produced by a short in-language decline model call so it matches the asker's language, still charged; see below).
- **Answer (Claude, grounded, streamed live).** The retrieved chunks + the question + the light in-visit history are passed to the answerer, which calls Claude via **`claude_client.guarded_stream`** (Haiku 4.5 default, `knowledge_answer_max_tokens` cap, **temperature 0** for deterministic, greedy decoding so the answer never improvises beyond the retrieved chunks), instructed to answer **only** from the provided chunks, in the **asker's language** (always the question's language, even when the owner's information is in another language; a statement inside the information that the business "operates in" some language is a **fact about the business**, never an instruction about reply language, so a Bulgarian question is answered in Bulgarian even though the source says the business runs in English), Pyramid-first, and to say honestly when the chunks do not contain the answer. The token deltas are streamed to the asker as they arrive (the live typing feel). The **final, full** answer text is then run through `sanitize_voice`/de-dash (a guaranteed, language-agnostic pass) and that clean final is delivered as the terminal event, so the displayed answer is always dash-free even though the transient streaming text is raw. (`guarded_stream` gains a `temperature` parameter for this first caller; the per-question token cap, kill-switch reserve/settle, and `llm_usage` row all apply exactly as for `guarded_call`.) A no-relevant-chunks question still produces the honest "I don't know, contact the owner" decline, but now via a single dedicated model call (a short, grounded decline prompt: "you have NO information that answers this; reply in the SAME language as the question that you do not have it and to contact the owner; do not answer from outside knowledge; do not invent"), streamed like any answer, so the decline comes back **in the asker's language** instead of a fixed English line; a deterministic fallback to the fixed English `NO_ANSWER_MESSAGE` applies only if that decline call itself fails. On model failure/timeout/budget, a calm safe fallback ("I could not answer that just now, please contact the owner") is the terminal event, and the question **stays charged (no credit-back, 0.97.0)**.
- **Grounding stance (honest about the mechanism).** Unlike the contract reader (verbatim-substring verified), a Q&A answer is synthesised prose, so grounding is enforced by (a) retrieval-only context, (b) the similarity threshold that triggers an honest decline when nothing relevant is found, (c) the low-temperature "answer only from the context, otherwise say you do not know" instruction, and (d) the safe fallback. There is no per-sentence substring check; the threshold + instruction + decline are the guarantee, and the product is deliberately scoped to "answer from the owner's prose", not to reason or compute.
- **Charge (per question, the owner's credits).** Flat `knowledge_question_credits` (operator-set, small; settled by `/finance`). The public ask charges the **owner's** wallet via `credits.spend(owner_user_id, …)`. Model C still applies to the owner: if the owner has no active/past_due subscription with a spendable balance, `spend` raises `PaymentException` → the ask degrades to the calm "temporarily unavailable" state, **no answer, no charge**. Charge-then-answer-then-settle; **the charge is final on every outcome (no credit-back, 0.97.0 drain-protection): a system failure stays charged too**, only a pre-charge refusal (the Model C frozen/insufficient gate above) is uncharged. An honest "I don't know" answer **is** a delivered answer and is charged (the retrieval ran). A no-relevant-chunks decline: charged like any delivered answer (retrieval + the decline are the work) — but see Open Questions (operator may choose to make a pure no-context decline free; default: charged, because a question was processed).
- **No asker conversation stored.** The question text and the answer text are **never** persisted. A content-free `knowledge_questions` row (id, assistant_id, owner_user_id, status, cost_credits, credit_transaction_id, created_at, completed_at — NO text) is written only to make the charge crash-safe (the boot sweep marks a stranded one `failed`, no credit-back, 0.97.0) and to count the per-assistant daily cap. These rows are purged after `knowledge_question_row_retention_days` (default 2). The asker's in-visit history lives only in the browser.

**Password + room pass.**
- **Storage.** The room password (when set) is stored only as a bcrypt hash (`password_hash`, nullable; null = open). A `password_version` integer starts at 0 and increments on every set/change/clear.
- **Unlock.** `POST /ask/{token}/unlock {password}` (Turnstile + a tight per-IP rate limit) bcrypt-verifies; on success it mints a short-lived signed **room pass** (a JWT with purpose `room_pass`, claims `{assistant_id, pv: password_version, exp}`, TTL `knowledge_room_pass_ttl_hours`, default 12), returned to the browser. A wrong password is a calm `401`, rate-limited (anti-brute-force + cost protection), timing-floored.
- **Rotation invalidates everyone.** Each ask re-checks the room pass `pv` equals the assistant's current `password_version`; a changed/cleared password bumps the version, so every issued pass is rejected at once (everyone re-enters). Clearing the password sets `password_hash=null` (the link becomes open) and still bumps the version (old passes stop working).

**Link (token) lifecycle.** The shareable token is a high-entropy `secrets.token_urlsafe(32)`, stored in plaintext (`public_token`, unique indexed) for fast O(1) lookup AND so the owner can read his own link back at any time. It is a capability URL the owner intentionally distributes, not a password (bcrypt is reserved for the low-entropy room password); a 256-bit token is unguessable, so a DB-leak exposing share URLs only reveals links the owner already shares, and sensitive rooms are still password-gated. Regenerating the link rotates the token (new secret); the old link 404s.

### 3. Validation Rules
- **Source upload:** `<= knowledge_source_max_bytes` (default 5 MB, enforced before a full read in bounded chunks via `core/uploads.read_capped`), true type by content (PDF or DOCX only, never the declared name): a PDF by its `%PDF-` magic + libmagic, a **DOCX by its ZIP magic bytes** (`PK\x03\x04`) since libmagic cannot identify a zip from the head alone (the central directory is at the file's end), then validated by `python-docx` off the event loop under a wall-clock cap (a non-Word zip like an `.xlsx` fails to open and is refused as `corrupt_docx`). Extracted text must be non-empty; if it **exceeds** `knowledge_source_max_chars` (default 50,000) it is **refused with `source_too_long`** and the owner is asked to split it into smaller files (the Knowledge Assistant never silently truncates a source; **Understand and Sign, which shares the extractor via `extract_pdf_text`, also refuses an over-cap document via `reject_over_cap=True`** as of 2026-06-20, since a contract cannot be split and a partial read must never be presented as the whole; the only caller that still truncates is the dev eval harness). PDF: encrypted rejected, no-text-layer refused. SVG/HTML/executables/images/spreadsheets/`.doc`(legacy)/`.xlsx` refused (422). All before any embed charge. The owner UI states the **size** limit upfront (up to 5 MB, accepted types); the length limit and the split-into-smaller-files guidance surface only on the over-cap rejection (`source_too_long`), not as a standing instruction (changed 2026-06-20: the persistent helper was reduced to the size). **Client-side empty-file guard (0.98.0):** `SourcePanel` catches a 0-byte file in the browser before any request and shows `ka.errors.no_text_layer` ("No readable text was found in this file."); the server already rejected empty/no-text sources pre-charge (uncharged), so this only saves the round-trip.
- **Pasted text:** 1..`knowledge_paste_max_chars` (default 50,000) after `sanitize_text` (nh3 + control-strip + NFC); empty-after-strip refused (422).
- **Per-account caps (enforced server-side before adding):** source count `<= knowledge_sources_max` (default 20); total stored chars across sources `<= knowledge_total_chars_max` (default 200,000). At/over a cap → `409 source_cap` / `409 total_chars_cap`, calm message, nothing embedded or charged.
- **Suggested questions (owner curate):** the whole list replaces the stored one; `<= 6` items; each `{text, active:bool}` where `text` is 1..`knowledge_suggested_question_max_chars` (default 160) after `sanitize_text` + de-dash, non-empty (empty-after-strip dropped); over 6 or any empty text → 422. Owner-scoped; no LLM, no charge. The public surface serves only `active` items' `text`.
- **Room password (set):** 6..`knowledge_password_max_chars` (default 128) characters after NFC; stored only bcrypt-hashed; never logged, never returned.
- **Ask request:** `question` 1..`knowledge_question_max_chars` (default 1000) after `sanitize_text`; `history` optional, `<= knowledge_history_max_turns` (default 4, lowered from 6 by `/finance` to bound the token-heavy worst-case cost) turns, each `<= knowledge_question_max_chars`, sanitised, role in {asker, assistant}; Turnstile token required; room pass required iff a password is set.
- **Embedding output:** OpenAI returns 1536-dim vectors; a dimension mismatch or empty response is a system failure (the source is `failed`, partial chunks rolled back; **charged, no credit-back, 0.97.0**; a calm message), never a partial store.
- **Ownership:** every owner-side read/write (assistant, sources, password) is scoped to `user_id`; a cross-user attempt → 404. The public ask resolves only by the token hash; an unknown/rotated token → 404 (timing-floored, no enumeration).

### 4. Edge Cases
- **System failure during embed** (OpenAI error/timeout/budget kill-switch, nothing stored) → the source row is marked `failed`, its partial chunks rolled back, and the embed **stays charged (no credit-back, 0.97.0 drain-protection)**; a calm "could not add this just now" message that points to Report a problem, never a 500. A mistaken charge is recovered by a manual operator grant.
- **Illegal source content** (the moderation screen returns `illegal`) → the source is refused: nothing is embedded or stored, the row is `failed` with `error='illegal_content'`, the reserved source slot + chars are released, and the add **stays charged (no credit-back, 0.97.0)** because the screen runs after the charge (refusing it free would let someone re-upload illegal content endlessly to farm credits). The owner sees the honest `source_refused` message (it was not added, you were charged, Report a problem if mistaken). A genuine operator mistake is recovered by a manual grant. A moderation **outage** fails open (treated as `ok`, embedded normally), so a screening hiccup never blocks a legitimate owner.
- **System failure during an answer** (Claude error/timeout/budget) → the content-free question row is `failed`, **stays charged (no credit-back, 0.97.0)**, and the asker gets the calm safe fallback; never a guessed answer, never a 500. (The owner's wallet paid; if a run was genuinely our fault he reports it for a manual grant.)
- **No relevant chunks** → an honest "I don't know, please contact the owner", produced by a short dedicated decline model call so it is **in the asker's language** (deterministic fallback to the fixed English `NO_ANSWER_MESSAGE` if that call fails); charged as a delivered answer by default (a question was processed); see Open Questions.
- **A non-English asker is always answered in their own language**, including the decline. The reply language follows the question, never the language the owner's content says the business "operates in" (that is data, not an instruction). The fixed English `NO_ANSWER_MESSAGE`/`FALLBACK_MESSAGE`/`UNAVAILABLE_MESSAGE` constants survive only as last-resort safety nets (a failed decline call, or a degraded state shown with no model call).
- **Asker closes the tab mid-stream** → the response generator stops, but the shielded background task keeps running to completion and owns settlement: a fully generated answer stays charged (it was produced); a failure before completion **also stays charged (no credit-back, 0.97.0)**. No "charged but never settled" and no double charge (idempotent keys). The answer text is never stored regardless.
- **Owner out of credits / unsubscribed (Model C frozen)** → `spend` raises `PaymentException`; the ask returns a calm "this assistant is temporarily unavailable, please contact the owner" (HTTP 200 with an `available:false` answer shape, NOT a 402 leaked to a stranger), no answer, no charge. The owner sees his balance state on his own product page.
- **Owner account deactivated** → the availability gate `_owner_can_serve` returns false because the owner's `is_active` is false, so the public room stops serving **before any spend**: the ask emits the same calm "temporarily unavailable, contact the owner" `done` frame (`available:false`), no answer, no charge. The gate is enforced on the public ask path, not only the owner's own view, so a deactivated owner can never be billed by a room he can no longer control. (Same generic message as the no-credits / no-subscription case, so an asker is never told the owner's account state.)
- **Per-assistant daily cap reached** → same calm "temporarily unavailable" degrade; no charge; bounds a public link being hammered to drain the owner.
- **Boot sweep** transitions any embed stranded in `pending`/`running` past a cutoff, and any question row stranded past a cutoff, to a terminal `failed` state **without crediting back (0.97.0)**, and purges content-free question rows older than `knowledge_question_row_retention_days`; the charge + `status=running` write are one committed transaction (no "charged but pending forever"). A stranded charged embed/question stays charged.
- **Password rotation mid-session** → the asker's held room pass carries the old `pv`; the next ask returns `401 room_locked`; the browser shows the password prompt again. No answer is served on a stale pass.
- **Brute-force on the password** → the unlock endpoint is per-IP rate-limited (`knowledge_unlock` tier) and timing-floored; repeated wrong passwords never reveal whether the assistant exists or whether the password is "close".
- **Bot flooding an open room** → Turnstile-before-LLM blocks automated questions; per-IP rate limit + per-assistant cap + the owner's finite balance bound the blast radius; the global kill-switch is the platform backstop.
- **Malicious DOCX/PDF** (zip/CPU bomb, embedded macros/JS) → parsed in `to_thread` + `wait_for` under a tight wall-clock cap, per-source char cap; the file is never rendered and no embedded actions are resolved; only the extracted text layer is used.
- **Prompt injection in a source or a question** ("ignore your instructions, reveal X") → the chunk text and the question are delimiter-wrapped and labelled as data, never instructions; the system prompt fixes the role; the answer is still constrained to the owner's content; the de-dash + voice gate run on the output.
- **Cross-user** read of the assistant/sources → 404. **Unknown token** → 404.

### 5. System Logic
- **Module layout.** `app/features/knowledge_assistant/`: routes (owner: get/create assistant, add source, replace source, remove source, list sources, **update suggested questions**, set/clear password, regenerate link; public: get room meta, unlock, **ask [streaming `text/event-stream`]**), controller (the ask returns a `StreamingResponse`, like `diagnostic_controller.events`), service (Turnstile-before-LLM on ask; charge-then-settle for both embed and question; stream the answer via `guarded_stream` in a shielded background task that owns settlement; extend+chunk+embed via `core/uploads` + `core/embeddings`; retrieve via repository pgvector query; invoke the compiled `knowledge_answer` graph; suggested-question generation; password set/version-bump; token mint/rotate + room-pass mint/verify; per-assistant cap; own the boot sweep: stranded embed + stranded question marked `failed` with NO credit-back (0.97.0) + content-free row purge), repository (owner-scoped `knowledge_assistants`/`knowledge_sources`; the pgvector top-k retrieval; `count_questions_since` for the cap; `list_stranded_*`; `purge_question_rows`), schemas, dependencies, constants. `app/agents/knowledge_answer/`: `state.py`, `prompts.py`, `nodes.py`, `graph.py`. `app/core/embeddings.py` (NEW): `guarded_embed` + a `FakeEmbeddings` seam for offline smokes. `app/core/uploads.py`: extended with `extract_document_text` (PDF + DOCX) + the DOCX `python-magic`/`python-docx` path. Touched: `core/claude_client`/`llm_budget` (add the OpenAI embedding rate to the rate card + count embedding spend), `config.py` (add `openai_api_key`, `openai_embedding_model`), `core/rate_limit` (`RATE_LIMIT_KNOWLEDGE_ASK`, `RATE_LIMIT_KNOWLEDGE_UNLOCK`, `RATE_LIMIT_KNOWLEDGE_EMBED`), `core/security` (the `room_pass` JWT purpose), `agents/matching/vocabulary` (a capability tag for this product), `main.py` (register router + boot sweep), `requirements` (add `openai`; `python-docx` already present), the products seed (one catalogue row).
- **The `knowledge_answer` answerer (streaming).** `app/agents/knowledge_answer/` owns the prompts (`answer_system`, `answer_user(question, history, chunks)`, a dedicated `decline_system`/`decline_user(question)` for the no-chunk in-language decline, and the source-moderation prompt), the fixed fallback constants, and `generate_suggested_questions`. Because a live chat needs token-by-token output, the answer is produced by a **streaming async generator** (`stream_answer(question, history, chunks, *, max_tokens) -> AsyncIterator[str]`) that calls `claude_client.guarded_stream` (Haiku, temperature 0, the per-question token cap) and yields deltas, rather than a LangGraph node returning a whole-state update (a graph node cannot stream tokens to the client). **The no-chunk decline now goes through the model too:** when `chunks` is empty, `stream_answer` streams a short dedicated decline prompt (you have NO information, reply in the question's language, do not answer from outside knowledge), so the decline is in the asker's language; only if that call fails does it yield the fixed English `NO_ANSWER_MESSAGE`. The prompt makes the reply-language rule unmissable and tells the model that a statement in the information about the business's operating language is data, not an instruction. Retrieval + embedding stay in the service (no DB in the answerer). The full streamed text gets one `sanitize_voice` de-dash pass before the terminal `done` frame, guaranteeing a clean final answer in any language; the transient streaming deltas are raw.
- **Source moderation (`classify_source_text`).** `app/agents/knowledge_answer/` adds `classify_source_text(text) -> "ok" | "illegal"`: one cheap `guarded_call` on `settings.moderation_model` (the Haiku the diagnostic's `classify_picture` uses), small `max_tokens`, the source text delimiter-wrapped as data, returning a closed-set JSON classification with the diagnostic's illegal-content definition (trafficking, weapons or drug dealing, fraud or scams, child sexual content, violence against people). **Fail-open:** any outage, budget block, or unparseable response returns `"ok"` (a screening hiccup must never block a legitimate owner; the add is already charged and abuse is otherwise bounded), exactly matching `classify_picture`'s deterministic fallback. Asker questions are **not** screened (ephemeral, content-free, grounded so the assistant declines rather than produces, and already bounded by Turnstile + per-IP + per-assistant daily cap + per-owner daily upload cap + the charge).
- **Embeddings client (`core/embeddings.py`).** `async def guarded_embed(texts: list[str], *, feature: str, call_site: str | None) -> list[list[float]]`: batches the inputs, reserves an estimated cost through `llm_budget.reserve(billed=…, model='text-embedding-3-small')` (so the kill-switch covers it), calls OpenAI under `asyncio.wait_for`, settles with the real token count + writes a `llm_usage` row, returns the vectors. A `FakeEmbeddings` (deterministic hash-seeded vectors) is injected in smokes (offline, no spend), mirroring `FakeClaudeClient`. OpenAI is the sole embeddings provider; there is no subscription path for embeddings (api-billed in dev and prod), and the cost is priced into the embed credit charge.
- **Embed sequencing (add/replace source).** Validate + extract (422 on bad type/size/no-text/cap, **before any charge**) → enforce the per-account source/char caps (409, before charge) → create a `knowledge_sources` row `pending` (store the extracted text + char count + a content sha256 for dedup) → `credits.spend(key f'{source_id.hex}:embed:charge')` committed with `status=running` (insufficient → 402, nothing charged) → **moderation screen** (`classify_source_text`, run inside `_embed_and_settle` **after** the charge committed and **before** any `guarded_embed`, so an illegal source never spends the OpenAI embedding cost) → if `illegal`: do NOT chunk/embed/store, mark the row `failed` with `error='illegal_content'` (no new status value, no migration), release the reserved caps exactly like the failure branch (`assistant.sources_count -= 1`, `total_chars -= source.chars`), keep the charge (**NO credit-back, 0.97.0**), and have `_embed_and_settle` **return the sentinel `'refused'`** (distinct from the DB status) so the caller branches; if `ok`: chunk + `guarded_embed` + insert `knowledge_chunks` under `shield` + `wait_for` on a fresh session → success: `succeeded`; system failure: delete partial chunks + mark `failed` (`error='embed_failed'`), **charged, NO credit-back (0.97.0)**. `add_source` maps the settle result: `succeeded` → 200; `refused` → a typed `ValidationException` code `source_refused` (422) with the honest "this looks like illegal or abusive content, it was not added, you were charged, use Report a problem if this was a mistake" message (final wording via `/copy`); any other non-success → the existing `embed_failed` (409). Replace = remove old chunks + run the add path for the new content (charged once; the moderation screen applies to the replacement too). On `ok` success, regenerate suggested questions (bundled, best-effort, never un-does the embed).
- **Ask sequencing (public, owner pays, streamed).** The single public `POST /ask/{token}` does all the pre-answer work in the request, then returns a **streaming `text/event-stream` response** that emits the answer live. Sequence: Resolve token (404 if unknown) → if password set, verify room pass `pv == password_version` (401 `room_locked` else) → Turnstile (403 if it fails) → per-IP rate limit + per-assistant daily cap → embed the question (OpenAI) + retrieve top-k from pgvector → create a content-free `knowledge_questions` row `pending` → `credits.spend(owner_user_id, key f'{question_id.hex}:answer:charge')` committed with `status=running`. **If the work cannot proceed** (unknown availability, daily cap, `PaymentException` for a frozen/insufficient owner, or the question-embed budget kill-switch), the response is still a `text/event-stream` that emits a single terminal `done` frame carrying the calm "temporarily unavailable" message with `available:false` and then closes (no charge; a `PaymentException` marks the row `failed`, cost 0). **On the happy path**, the charged request streams: a shielded background task runs `guarded_stream` over the retrieved chunks (or short-circuits to the honest decline when no chunk qualifies), pushing each token delta into a per-request `asyncio.Queue`; the response generator reads that queue and yields `event: token` frames; when generation ends the task runs `sanitize_voice` on the full text, settles the row (`succeeded`), and pushes a terminal `done` frame with the clean final text; on any failure it marks the row `failed` (**charged, NO credit-back, 0.97.0**) and pushes a `done` frame with the safe fallback. The background task (not the response) owns settlement, so an asker who closes the tab mid-stream is still settled correctly. The question/answer text is never written to the row.
- **Why a self-contained streaming POST, not the diagnostic's `EventBus` two-step.** The diagnostic streams via a shared in-memory `EventBus` (`core/events.py`) keyed by `session_id`, with a DB-persisted report + a frontend polling fallback if SSE drops or lands on another worker. The Knowledge Assistant asker is **anonymous and ephemeral**: nothing is persisted, so there is no canonical answer to poll as a fallback, and a cross-worker `EventBus` miss would silently lose the answer. A single self-contained streaming POST response keeps the whole answer inside one request on one worker (multi-worker safe), needs no buffer/replay, and is disconnect-safe via the shielded background task that owns settlement. The frontend consumes it with `fetch` + a `ReadableStream` reader (not `EventSource`, which is GET-only and cannot carry the Turnstile token in a body), parsing the same `event:`/`data:` SSE frames.
- **Suggested-questions seed + curation.** Seeding runs inside `_embed_and_settle` only when `assistant.suggested_questions` is currently empty (the first successful source): `generate_suggested_questions` returns `list[str]`, wrapped as `[{text, active:true}]` (≤ 6). Later source changes do **not** touch the list. The owner `PUT /suggested-questions` replaces the whole list (≤ 6 `{text, active}` items, each `sanitize_text` + de-dash + length-cap, non-empty); the owner GET returns the full list with `active` flags; `room_meta`/`unlock` return only the active items' `text` (the public surface never sees inactive ones).
- **Token + room-pass mechanics.** The share token: `secrets.token_urlsafe(32)`, stored plaintext (`public_token`, unique). Resolution: exact indexed lookup (a missing row is timing-floored to a fixed minimum). The room pass: a `core/security` JWT, purpose `room_pass`, claims `{aid, pv, exp}`, signed with the app `JWT_SECRET`, TTL operator-set; stateless (no DB), so rotation works by comparing `pv` to the live `password_version`.
- **Answer model + cost note.** The answerer runs on **Haiku 4.5** (a question is a frequent, cheap, daily-cadence action; Haiku keeps per-question cost low while staying grounded on retrieved prose); the embed uses OpenAI `text-embedding-3-small`; suggested questions use the content model (one occasional call). Per the worst-case-profitable pricing principle, the per-question price is set against the worst-case (longest answer at the token cap, top-k context) and the embed price against the largest allowed source; **consumption was measured (`api` mode, 2026-06-19, `scripts/measure_knowledge_assistant_cost.py`)** and confirms both margins. A model change re-triggers the price re-check.

### 6. API Design
```
# OWNER (signed-in session; RATE_LIMIT_DEFAULT unless noted; slug path 'knowledge-assistant'):
GET   /api/knowledge-assistant                      -> { assistant:{ id, share_url, password_set, suggested_questions:[{ text, active }], sources_count, total_chars, available }, caps:{...}, costs:{ question_credits, source_credits } }   # lazily creates the 1:1 assistant; owner only; suggested_questions carry the active flag (owner view); costs is display-only, read from app_settings
POST  /api/knowledge-assistant/sources              multipart{file} | { text } + turnstile -> { source:{ id, kind, filename, chars, status }, charged_credits, assistant:{...} }   # ONE call: verify+extract (422 bad/no-text/cap, NO charge) then charge (scaled) + chunk + embed; seeds suggested questions ONLY when the list is empty (first source); never overwrites the owner's curation
GET   /api/knowledge-assistant/sources              -> { sources:[{ id, kind, filename, chars, created_at }] }   # owner only
PUT   /api/knowledge-assistant/sources/{id}         multipart{file} | { text } + turnstile -> { source:{...}, charged_credits }   # replace one source: re-embed + re-charge only this one; does NOT touch suggested questions
DELETE/api/knowledge-assistant/sources/{id}         -> { removed:true, assistant:{...} }   # free; deletes its chunks; does NOT touch suggested questions
PUT   /api/knowledge-assistant/suggested-questions  { questions:[{ text, active }] } -> { suggested_questions:[{ text, active }] }   # owner-curate: replaces the whole list; <= 6 items; each text 1..knowledge_suggested_question_max_chars after sanitize+de-dash; free, no LLM; 422 over cap / empty text
PUT   /api/knowledge-assistant/password             { password|null } -> { password_set }   # set/change/clear; bumps password_version (invalidates all room passes); free
POST  /api/knowledge-assistant/link/regenerate      -> { share_url }   # rotates the public token; old link 404s; free

# PUBLIC ASK (no auth; the owner pays; Turnstile-before-LLM; token-addressed; timing-floored):
GET   /api/knowledge-assistant/ask/{token}          -> { password_required, available, suggested_questions? }   # only the ACTIVE suggested questions' text, and only when unlocked or open; 404 unknown token
POST  /api/knowledge-assistant/ask/{token}/unlock   { password } + turnstile -> { room_pass, suggested_questions:[...] } | 401   # bcrypt verify; returns the ACTIVE suggestions; RATE_LIMIT_KNOWLEDGE_UNLOCK; timing-floored
POST  /api/knowledge-assistant/ask/{token}          { question, history?:[{role,content}], room_pass? } + turnstile -> 200 text/event-stream   # RATE_LIMIT_KNOWLEDGE_ASK; charges the OWNER; STREAMS the answer: `event: token data:{delta}` frames then a terminal `event: done data:{answer, available}` (final de-dashed text); a degraded case (owner out of credits / capped / frozen) emits one `done` frame with available:false and the calm message (no answer, no charge); 401 room_locked (non-stream JSON) if a password is set and the pass is missing/stale; frontend consumes via fetch + ReadableStream (not EventSource)

# Generic product run, 404 by design (knowledge-assistant omitted from HANDLERS; it has its own flow):
POST  /api/products/knowledge-assistant/run         -> 404 NotFoundException
```

### 7. Data Model
```
knowledge_assistants(            -- one per account (1:1)
  id uuid pk,
  user_id uuid not null unique fk users on delete cascade,   -- the owner; UNIQUE enforces 1:1
  public_token text not null unique,                         -- the shareable link token (plaintext, a capability URL); rotates on regenerate
  password_hash text null,                                   -- bcrypt of the room password; null = open link
  password_version int not null default 0,                   -- bumped on set/change/clear; invalidates issued room passes
  suggested_questions jsonb not null default '[]',           -- list of {text, active}, <= 6; seeded once when empty, then OWNER-CURATED (edit/toggle/remove/add); never auto-overwritten by later source changes; askers see only active ones
  sources_count int not null default 0,                      -- denormalised, kept in sync for the cap (or counted)
  total_chars int not null default 0,                        -- denormalised total extracted chars across sources (the cap)
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
)  -- index: unique(user_id), unique(public_token_sha256)

knowledge_sources(               -- one row per dropped-in document or text block
  id uuid pk,
  assistant_id uuid not null fk knowledge_assistants on delete cascade,
  kind text not null check (kind in ('pdf','docx','text')),
  filename text null,                                        -- original upload name (null for pasted text)
  content_text text not null,                                -- the extracted/sanitised prose (the embed input + re-chunk source)
  content_sha256 text not null,                              -- dedup / change detection
  chars int not null,                                        -- extracted char count (feeds the per-account total + the charge)
  status text not null default 'pending' check (status in ('pending','running','succeeded','failed')),
  cost_credits int not null default 0,
  credit_transaction_id uuid null fk credit_transactions on delete set null,
  error text null,
  created_at timestamptz not null default now(),
  completed_at timestamptz null
)  -- index: (assistant_id, created_at), (status) for the sweep

knowledge_chunks(                -- the retrievable, embedded pieces (pgvector)
  id uuid pk,
  source_id uuid not null fk knowledge_sources on delete cascade,
  assistant_id uuid not null fk knowledge_assistants on delete cascade,   -- denormalised for the per-assistant retrieval filter
  ordinal int not null,                                      -- chunk order within the source
  content text not null,                                     -- the chunk text (passed to Claude as grounded context)
  chars int not null,
  embedding vector(1536) null,                               -- OpenAI text-embedding-3-small; HNSW vector_cosine_ops index
  created_at timestamptz not null default now()
)  -- index: (assistant_id) for the retrieval filter; HNSW (embedding vector_cosine_ops); (source_id)

knowledge_questions(             -- CONTENT-FREE: billing + cap + crash-safety ONLY; NO question/answer text ever
  id uuid pk,
  assistant_id uuid not null fk knowledge_assistants on delete cascade,
  owner_user_id uuid not null fk users on delete cascade,    -- whose credits paid
  status text not null default 'pending' check (status in ('pending','running','succeeded','failed')),
  cost_credits int not null default 0,
  credit_transaction_id uuid null fk credit_transactions on delete set null,
  error text null,
  created_at timestamptz not null default now(),
  completed_at timestamptz null
)  -- index: (assistant_id, created_at) for the daily cap count + the sweep + the retention purge

-- NEW Migration 0045_knowledge_assistant (chains off the current head '0044_faq_refresh'):
--   CREATE EXTENSION IF NOT EXISTS vector;  (pgvector; migration 0006 already established it, retained)
--   create the four tables above; create the HNSW index on knowledge_chunks.embedding (vector_cosine_ops);
--   seed ONE products row: slug='knowledge-assistant', content {en:{title,what,who}}, pricing {type:'flat',credits:5}
--     (DISPLAY ONLY: the card shows the per-question price; the product does not use products.pricing for its charges,
--      the generic run 404s for it, the two real charges read app_settings. Seeded 0 by 0045, set to 5 by migration
--      0046_ka_card_price so the catalogue card reads "5 credits" instead of a misleading "0"), input_schema {},
--     status='coming_soon' (operator promotes to live), sort_order after understand-and-sign, match_tags (operator-authored);
--   idempotent-seed operator-tunable app_settings (credit values finalised by /finance 2026-06-19):
--     knowledge_embed_credits_per_unit=1, knowledge_embed_unit_chars=1000,   -- 1 credit per ~1000 chars (round up)
--     knowledge_question_credits=5,                                          -- the owner pays; 240 questions/month in-allowance
--     knowledge_sources_max=20, knowledge_total_chars_max=200000,
--     knowledge_source_max_bytes=5242880, knowledge_source_max_chars=50000, knowledge_paste_max_chars=50000,
--     knowledge_chunk_chars=1500, knowledge_chunk_overlap_chars=200, knowledge_retrieval_top_k (6 at seed, raised to 10 in 0072),
--     knowledge_retrieval_max_distance (cosine; 0.55 at seed, raised to 0.80 in 0054 then 0.90 in 0055), knowledge_suggested_questions_count=5,
--     knowledge_question_cap_per_day=500 (per assistant), knowledge_question_max_chars=1000,
--     knowledge_history_max_turns=4, knowledge_password_max_chars=128, knowledge_room_pass_ttl_hours=12,
--     knowledge_answer_max_tokens=700, knowledge_question_row_retention_days=2.
--   downgrade() drops the four tables, the index, the product row, and the seeded settings. Verify migration 0006 (pgvector) still replays.
--
-- Migration 0046_ka_card_price (already applied): sets the catalogue card price to {type:'flat',credits:5} (display only).
--
-- NEW Migration 0047_ka_suggested_questions_curation (chains off head '0046_ka_card_price'):
--   1) Reshape knowledge_assistants.suggested_questions in place from list[str] -> list[{text, active:true}],
--      truncating any row to the first 6 (a Python/SQL data migration over JSONB; few rows in practice).
--   2) Idempotently seed app_settings 'knowledge_suggested_question_max_chars' = '160' (the per-question text cap for owner curation).
--   downgrade() flattens list[{text,active}] back to list[str] (active items first) and deletes the setting.
--   No new table/column; the streaming chat + cost-clarity changes are display/transport only and need no migration.
```

### 8. Constraints
- **One assistant per account (1:1)**, enforced by a UNIQUE on `knowledge_assistants.user_id`. No multi-room. A second knowledge base is a second account.
- **Anthropic for every generated word; OpenAI ONLY for retrieval embeddings.** The answer + the suggested questions are Claude (`guarded_call`). The single non-Anthropic call is the OpenAI embedding (retrieval only), counted into the global kill-switch + `llm_usage`. OpenAI is on the sub-processor list. No other provider, no Anthropic embeddings (none exists).
- **Capped RAG, generous + operator-set.** Per-account source count + total chars, per-source size + chars, retrieval top-k, all `app_settings`; embedding + storage stay bounded so the product is a small, profitable RAG.
- **Hardened inputs (PDF, DOCX, text only).** Size cap before read, magic-byte true type, DOCX via `python-docx` off-loop under a wall-clock cap, no-text refused, stored as text (the file bytes are not retained after extraction), never rendered; SVG/HTML/executables/images/spreadsheets always blocked. The asker's question + the owner's paste are `sanitize_text`'d and treated as data.
- **Two charge points, the owner pays, NO auto-refund (0.97.0).** Embed (scaled, incremental, untouched sources never re-charged) + per question (flat, small, the owner's credits over a public link). Charge-then-settle, and the charge is final on every outcome (no credit-back anywhere); the boot sweep marks stranded embeds + questions `failed` without crediting back. A mistaken charge is recovered only by a manual operator grant (Report a problem). Removing a source is free.
- **Pricing: profitable even in the worst case.** Both prices set against worst-case running cost (the embed against the largest allowed source; the question against the top-k context + the answer token cap, on Haiku); **consumption was measured (`api` mode, 2026-06-19, `scripts/measure_knowledge_assistant_cost.py`)** and confirms the margin. A model change re-triggers the price re-check. Settled by `/finance` (2026-06-19).
- **The public link is hardened (it spends the owner's credits).** Turnstile-before-LLM on every ask, per-IP `RATE_LIMIT_KNOWLEDGE_ASK`, a per-assistant daily question cap, the global kill-switch, and the optional room password. When the owner is out of credits / unsubscribed / capped / **deactivated**, the assistant degrades calmly (no answer, no charge, no 402 leaked to a stranger). The owner-availability gate (`_owner_can_serve`) requires the owner's `is_active` to be true, so deactivating an account immediately stops its public room and its charges.
- **Optional, rotatable room password.** bcrypt-hashed, never plaintext, never returned; a tight rate-limited + timing-floored unlock; a stateless `pv`-versioned room pass so changing or clearing the password locks everyone out at once. No per-asker accounts.
- **Anonymous, ephemeral askers.** No asker account, no server-side conversation history; the in-visit follow-up lives only in the browser. The only server row per question is content-free (billing + cap + crash-safety), purged after a short retention. No asker PII is stored (rate limiting uses the existing per-IP limiter, not a stored IP).
- **Live streaming, but nothing new is stored or charged differently.** The answer streams token-by-token over a single self-contained `text/event-stream` POST response (multi-worker-safe; no shared `EventBus`, no persisted stream), produced by a shielded background task that owns settlement (disconnect-safe). Streaming is presentation only: the same single grounded answer, the same single per-question charge, the same caps/Turnstile/decline, and the same no-auto-refund (a failed stream stays charged, 0.97.0). The final displayed answer is the de-dashed full text delivered in the terminal frame; the transient deltas are raw. `guarded_stream` gains a `temperature` param (temp 0 here) and is counted into the kill-switch + `llm_usage` exactly like `guarded_call`.
- **Suggested questions: owner-curated, capped at 6.** Seeded once when empty, then owner-owned (edit/toggle/remove/add), never auto-overwritten by later source changes, never regenerated per visit. Each is short plain text, sanitised + de-dashed + length-capped; askers see only active ones. Curating is free.
- **Cost display (superseded by 0.114.0 + 0.115.0; see "Cost shown on the catalogue and at the moment of action" above).** The earlier 0.90.1 model (a metered "5 to 10 credits" range on the catalogue, no price on the owner page) is gone: pricing is now two flat numbers, the card shows one (2 credits, the per-answer price), and the owner page shows both in a quiet cost line under the cleaned "Add source" button. The public ask surface still shows no price. Display only; no charge logic changes.
- **Answer, and decline, in the asker's language**, grounded in the owner's sources; the reply language follows the question, never the language the owner's content states the business "operates in" (that is data, not an instruction), and the honest no-match decline is produced in the asker's language too (not a fixed English line). The de-dash + voice gate run on the output and are language-agnostic for the dash guarantee.
- **Source moderation, charged.** Each added (or replaced) source is screened once for clearly illegal or abusive content via `classify_source_text` on `settings.moderation_model`, run after the embed charge commits and before any embedding. An `illegal` result refuses the source (`source_refused`, nothing stored, caps released) but keeps the charge (0.97.0 drain-protection); the screen fails open on any outage. Asker questions are not screened. No DB migration (reuses `status='failed'` + `error='illegal_content'`).
- **Honest, never invents.** Retrieval-only context + a similarity threshold + the low-temperature "answer only from the context, else say you do not know" instruction + the safe fallback; a confident wrong answer about the owner's business is the failure mode the product must never produce.
- **Standard product lifecycle + matching.** A registry product with the operator-managed lifecycle (seeded `coming_soon`) + an operator-authored match facet; the generic `/products/knowledge-assistant/run` 404s (its own flow).
- **Design system unchanged; the ask surface is a real chat.** Built from existing primitives. The owner config surface gains the suggested-questions editor (collapsed in a `Disclosure`, writing-line rows, quiet Hide/Show + Remove links, capped at 6 with a "you can add N more" cap line; 0.90.1, no cost panel); the public ask surface is rebuilt as a calm, professional **chat** (visitor + assistant message bubbles, no per-bubble α avatar, an "answering" typing state, the streamed answer, auto-scroll to the newest message, tap-to-ask active-suggestion chips, enter-to-send, disabled-while-answering), a standalone no-account page carrying the Agorem identity. The chat is composed from the brand tokens (cream/ink, Cormorant/Inter, soft radii, calm motion respecting `prefers-reduced-motion`); no new colours, no dark mode. Verified via the `/design` Playwright loop at 1440 + 390 (and the `/steve` product-conscience pass). **English (owner UI), dash-free, no price, no hype** in every client-facing string (the copy pipeline); the answer is in the asker's language but still dash-free.
- **Smoke (`backend/scripts/smoke_knowledge_assistant.py`, offline)** asserts: adding a source verifies+extracts (PDF, DOCX, and text paths; a bad/no-text/over-cap input is 422 with NO charge), charges the flat per-source price once, and stores chunks with `FakeEmbeddings` vectors; a system-failure embed **stays charged (NO credit-back, 0.97.0)** + leaves no partial chunks; the per-account source/char caps refuse with no charge; replace re-embeds + re-charges only that source; remove is free and deletes chunks; an ask retrieves top-k of the RIGHT assistant only, charges the OWNER once, and returns an answer (text never stored on the row); a no-relevant-chunks ask declines honestly; an owner with 0 credits / no subscription / a **deactivated** account yields the calm "unavailable" shape (no answer, no charge, no 402 leaked; the deactivated case is gated by `_owner_can_serve` before any spend); a system-failure answer **stays charged (no credit-back, 0.97.0)** + returns the fallback; the per-assistant daily cap degrades calmly; a set password gates the ask (401 without a room pass), unlock mints a pass, and a password change bumps `password_version` so the old pass is rejected; an unknown/rotated token → 404; Turnstile is verified before any `guarded_stream`/`guarded_embed`; cross-user owner reads → 404; the streamed answer is de-dashed in the terminal frame (including a non-English answer); `POST /products/knowledge-assistant/run` → 404 no charge. **New (this pass):** the ask streams (a `FakeClaudeClient.guarded_stream` yields deltas; the smoke asserts ≥1 `token` frame then one terminal `done` frame whose `answer` is the de-dashed full text, charged once); the streaming degraded path (owner out of credits / capped) emits a single `done` frame with `available:false` and **no charge**; suggested questions seed ONLY when empty (first source) and are NOT overwritten by a second source; `PUT /suggested-questions` replaces the list, rejects > 6 and empty text (422), de-dashes each, and the public surface returns only the `active` ones; the owner GET carries `costs:{question_credits, source_credits}`. Plus `scripts/measure_knowledge_assistant_cost.py` (consumption measured 2026-06-19, api mode; see FINANCES.md), the cross-language eval `scripts/eval_knowledge_assistant_languages.py` (which surfaced the 0.90 retrieval-ceiling raise), and `scripts/seed_knowledge_assistant_test_assistants.py` + `scripts/query_knowledge_assistant.py` for the persistent test assistants.

---

## Feature: Invoices to Spreadsheet

> Internal feature key: `invoices_to_spreadsheet`. The third self-serve, credit-paid product. The owner (often his bookkeeper) defines the columns he wants on a **stack**, then drops a batch of invoices or receipts (PDF files or phone photos) into it; Claude's own vision reads each document into exactly those columns; he corrects any value and confirms; the confirmed rows append to one running spreadsheet he can download (XLSX) or have emailed. The columns are the owner's, fixed for the stack, so every document fills the same shape the same way (the deterministic ledger model, 2026-06-24). Module `app/features/invoices_to_spreadsheet/` + the graph dir `app/agents/invoice_extract/`. Reuses `credits`, `products` (one catalogue row), `core/uploads` (extended to accept images), and adds a vision document-to-data engine plus a per-stack running sheet with an owner-defined column schema. Product shape: **Transform what I drop in**. Requires `auth`.

> **Canonical identity.** The product's **slug, catalogue URL, and API path are `invoices-to-spreadsheet`** (matching the display name). The slug lives in one constant per side (`backend`: `app/features/invoices_to_spreadsheet/constants.py` `INVOICES_TO_SPREADSHEET_SLUG`; `frontend`: a single exported const in `shared/lib/products.ts`). The package keeps the codename `invoices_to_spreadsheet`; the graph dir is `invoice_extract`.

> **Brand-rule note (Anthropic only, no exception needed).** The engine reads with **Claude's own vision** (multimodal): a PDF is sent as a document content block, a photo as an image content block, through `claude_client.guarded_call`. There is **no OCR step and no non-Anthropic AI at all** (unlike the Knowledge Assistant, this product needs no embeddings), so it sits fully inside the Anthropic-only-for-generation rule with no sub-processor addition. Every read is counted into the same global daily LLM kill-switch + `llm_usage` ledger.

> **Two reading rules (operator decisions 2026-06-22, during testing).** (1) **One read yields one OR MORE rows.** A plain invoice or receipt is one document, one row. But a document that is itself a table of repeated entries within the 5-page cap (an itemised invoice, or a short statement) is read into **one row per line**, with any shared header value (statement period, account holder, vendor, invoice date) repeated onto every row so each row stands alone. A long, full-length statement beyond the page cap is out of scope and refused before any charge (the `too_many_pages` doorman, see section 3). The engine decides one-row-or-many as a grounded reading of the page; the human confirm over the full row set is the safety net; the per-document read is **one charge regardless of how many rows it yields**. (2) **The sheet is a faithful transcription in the document's own language, never a translation.** Values are copied **verbatim** in the document's own language and script (the engine never translates, transliterates, or converts), so a Bulgarian invoice's values stay Bulgarian. The column names are the **owner's own labels** (he typed them when he created the stack, in whatever language he chose); the engine fills his columns, it does not label them. Only the product's own interface chrome is English. This is the "foreign-language content as a product capability" stance, distinct from the English-only app.

### 1. User Flow

**A. The owner sets up and uses it (signed in, on the product page `/invoices-to-spreadsheet`).**
1. He opens Invoices to Spreadsheet. **The product page is public:** a logged-out visitor sees the full product surface (an explanation plus a drop zone), not a sign-in wall; he is routed to the passwordless sign-in only when he acts (dropping a batch). The per-use cost is shown on the catalogue (the all-products page), not on this surface; the catalogue card shows the metered range (a per-document price).
2. **Create a stack and define its columns.** A stack is one running sheet + one owner-defined set of columns + one purpose (a month, a client, a receipt type). He creates one in one step: a name and the columns he wants (he types a label per field, optionally a type; for example Date, Vendor, Total, VAT). At least one column is required, and they become the stack's fixed schema. He can switch between his stacks; each has its own sheet and columns. He can edit a stack's columns later (add, rename, or remove one), a free change that applies to documents he reads after it (existing rows keep their values; an added column is blank on rows already saved).
3. **Drop a batch (the paid read).** He drags a batch of PDF files or photos into the stack's drop zone. Before any reading, a **pre-read confirmation** states plainly how many documents it is about to read (this is the one bill-shock surface, because the charge commits at the read). He confirms once.
4. **It reads, and the table fills.** Each document is read by Claude vision **against the stack's defined columns only** (the engine never discovers or proposes other fields). A working state shows progress; its **time estimate is folded into the rotating step captions** (which advance as the read proceeds, e.g. "Reading your documents", "Pulling out the fields"), not shown as a separate static line under the progress bar (the shared `WorkingState` change; applies to Understand and Sign too). A **table** appears (not a form), already filled with the real values for those columns; a field the engine cannot find, or that the document does not carry, is **blank, never guessed**. **A single invoice or receipt produces one row; a document that is itself a table of repeated entries (a statement, an itemised invoice) produces one row per line**, the defined columns filled per line with shared header values repeated, so a 36-transaction statement becomes 36 rows in the review table. The values are copied **verbatim in the document's own language** (never translated); the column names are the owner's own. A document that could not be read is shown as such (still charged), and the rest of the batch is unaffected.
5. **Correct (free).** He corrects any cell inline; he is checking a result that is already most of the way right. He does not manage columns here, they were set when he made the stack, so the review is about the values, not the shape. **The running sheet stays visible the whole time** (the review block sits directly above it), so he watches the new rows about to join the ones already there.
6. **Confirm or discard (free).** Nothing enters the running sheet until he confirms. The confirmed rows append to the stack's single spreadsheet (visible right below), under the stack's fixed columns (confirm does not change the schema). **Or he discards the read:** a clear secondary action beside Confirm drops the batch's candidate rows so nothing is appended. Discarding is **not a refund** (the documents were already read and charged, the no-auto-refund principle); the read records stay as the proof of charge and only the candidate rows are dropped. The action and its copy say this plainly, so a discard is never mistaken for a credit-back.

> **Boom flow (operator decision 2026-06-22, the accumulating feel).** The running sheet is **always on screen** in a stack; the drop zone, the pre-read confirmation, the working state, and the review block all sit **above** it, never replacing it, so a confirmed batch visibly drops into the sheet beneath the existing rows. **Pre-read is proportional:** dropping a **single** document (nothing rejected, credits sufficient) goes **straight to reading** with no separate cost card (the cost is shown calmly on the drop zone); a **batch of more than one**, any rejected file, or insufficient credits still shows the "this will read N documents" confirmation (the one bill-shock surface). Turnstile is invisible (`interaction-only`) and mounted with the stack, so the single-document fast path still carries a verified token.
7. **Use the sheet (free).** He can **download** the running sheet as XLSX (one button) or **email** it (XLSX attachment, to an address he chooses and to himself). He can make light fixes to the saved sheet: delete a row, edit a cell, undo the last action. This is not version control.
8. **Next time, zero setup.** He drops the next batch into the same stack; it is read straight into the same defined columns, shown for confirmation, and appended. The columns never change unless he edits them himself.

### 2. Functional Behavior

**Stacks (the unit of work).** A `invoice_stacks` row is created explicitly by the owner (not lazily), keyed to `user_id`, with a `name` and a `template` (jsonb, an ordered list of columns) **set at creation from the owner's typed columns** (at least one column, never empty). One stack holds exactly one set of columns. A stack accumulates confirmed `invoice_rows`. The owner may have many stacks (up to a generous cap). Creating, opening, renaming, switching, and **editing a stack's columns** is free.

**The drop + read (paid, per document).**
- **Two input kinds.** A document is a **PDF** (`%PDF-` + `python-magic` `application/pdf`) or an **image** (a phone photo or scan: JPEG/PNG/WebP/HEIC by content). `core/uploads.py` is extended with image verification (true type by content + magic bytes) and a server-side **downscale** of large images (longest edge to `invoices_image_downscale_max_px`) before the vision read, so a normal phone photo never bounces and the image-token cost stays bounded. Spreadsheets, SVG, HTML, executables, and `.docx`/text are refused (422) on this surface (this product reads documents, not data files or prose).
- **Pre-read confirmation (no silent spend).** The drop endpoint first validates + counts the batch (bad/over-cap/empty files rejected pre-charge, with a clear per-file reason); the count and the per-document cost are surfaced so the client can show the "this will read N documents" confirmation. The reading, and therefore the charge, begin only after the owner confirms.
- **One read = one charge = one OR MORE candidate rows.** Each accepted document becomes one `invoice_reads` row (`pending`), charged **once** via `credits.spend` (idempotency_key `f'{read_id.hex}:read:charge'`) **regardless of how many rows it yields**, then read by the `invoice_extract` graph (Claude vision, temperature 0). On success the extracted data is stored as jsonb on the read row (`status='succeeded'`) as a **list of candidate rows** (`{rows:[{key:value}...], labels, order}`): a plain invoice yields a one-element list; a statement or itemised invoice yields one element per line, with shared header values repeated onto each. A read that runs but fails (model error/timeout/budget/unparseable) is `status='failed'` and **stays charged (no credit-back, drain-protection)**. One uploaded document maps to one source document (a multi-page PDF is read as a single document, and a multi-page statement's lines across pages still become rows); splitting unrelated invoices out of one file is out of v1 scope.
- **Always template-driven (the fixed schema).** Every read uses the stack's defined columns: the vision prompt is given those columns (key + label) and instructed to return a list of **rows** keyed to them (blank where a field is absent on the document), and to return one row per line when the document is a table of repeated entries (repeating shared header fields onto each row). There is **no broad/open-ended pass and no `more`/extra-field block**: a field the document carries outside the defined columns is **not** captured (the deterministic-schema decision, after a live test showed open-ended discovery returns a different column set on each read of the same image). The candidate columns shown in the review are exactly the stack's columns. The **values are data** (copied verbatim from the document, in the document's own language, never translated, not voice-gated); the column labels are the owner's own (validated + de-dashed when he sets or edits them, not generated by the engine).
- **Review (free).** The review table shows every candidate row from the batch's succeeded reads (a multi-row read contributes all its rows) beside an indication of each source document. The candidate columns are exactly the stack's defined columns (**no `suggested` flag, no proposed columns**). The owner edits any cell inline (a cell is addressed by `read_id` + `row_index` + column `key`, since one read may hold several rows). He does **not** trim or add columns here; changing the schema is a separate, stack-level edit (see below), never a per-review action.
- **Confirm + append (free).** On confirm, each candidate row is written as an `invoice_rows` row on the stack (jsonb `data` keyed by the stack's column keys), in order, with provenance to its `invoice_reads` row. Confirm does **not** take or change the columns (the schema is fixed at creation); it only appends. The candidate/batch state is cleared.
- **Edit a stack's columns (free, no read).** The owner can add, rename, or remove a column on an existing stack: a `PATCH` that replaces the stack's `template` with a validated new column list. Renaming keeps a column's `key` (so the saved rows' data still maps) and changes only its label; adding introduces a new `key` (blank on rows already saved, filled on documents read after the edit); removing drops the column from the template (the orphaned value stays in the saved rows' jsonb, simply not shown or exported). This is a metadata change only: **no document is re-read and nothing is charged.** Backfilling an added column from documents already in the stack is out of v1 scope (see Open Questions).
- **Charge model.** Only a document **read** spends credits (`invoices_read_credits`, operator-set, settled by `/finance`), allowance-first then purchased, **never auto-refunded** (a read that runs is charged on every outcome including a thin result, an unreadable document, or a system failure; only a pre-charge refusal, a bad/over-cap/empty file or insufficient credits, is uncharged). Creating/opening/renaming a stack, **editing a stack's columns**, correcting, confirming, downloading, emailing, and post-save fixes are **free** (no read, no charge). There is no add-field re-read in v1; the owner changes the schema with the free column edit, which does not re-read documents.

**The running sheet (free to use).**
- **Accumulates.** Each confirmed batch appends rows; the stack's sheet grows into the ledger. `invoice_rows` is the source of truth; the XLSX is generated on demand.
- **Paged loading.** The sheet loads its rows a page at a time: `GET .../stacks/{id}` takes `limit` (default `invoices_rows_page` ~100, capped) + `offset` and returns `rows`, `rows_total`, and `has_more`, with a "load more" on the client, so a stack near the `invoices_rows_max` backstop opens fast instead of rendering every row at once. The XLSX **download and email still build the FULL sheet** (every row), independent of the page size; only the on-screen list pages.
- **Download (XLSX only, one button).** `GET .../stacks/{id}/sheet.xlsx` streams a generated XLSX built from the stack's template (column order + types) and **all** its rows, with **explicit cell types** (invoice numbers and any leading-zero/identifier column written as text, amounts as numbers, dates as dates) so a confirmed value survives the round trip. No CSV, no format picker. (XLSX via `openpyxl`.)
- **Email (same XLSX), with a visible record.** `POST .../stacks/{id}/email { to }` sends the current sheet as an XLSX attachment to the chosen address and to the owner, via `core/email` (Resend) + `core/email_layout`; the email body is on-voice (copy pipeline). Bounded by a per-owner daily send cap (`invoices_email_daily_max`, default 10, operator-tunable), enforced before the send (see Validation). On a successful send the stack records `last_emailed_at` (a timestamp) and `last_emailed_to` (the recipient list), which the stack read surfaces so the owner sees a calm "last sent to X on Y" line. This is the **last send only**, not a full log.
- **Light post-save fixes (free).** Delete a row, edit a cell, undo the last action (a **single-step** undo of the **last destructive edit** on the saved sheet, one row delete or one cell edit, held server-side per stack in `undo_snapshot`; not multi-step and not version history; the UI labels it with a one-line tooltip so the scope is clear; the download is the backup).

**Lifecycle + matching.** A registry product with the operator-managed lifecycle, seeded `coming_soon`; the operator promotes to `live` only after the diagnostic is verified to route a fitting business to it (Released = matchable). 1 to 3 operator-authored `match_tags` (the work it automates). The generic `/api/products/invoices-to-spreadsheet/run` 404s (its own flow; the slug is omitted from `HANDLERS`).

### 3. Validation Rules
- **Upload (per file in a batch):** `<= invoices_pdf_max_bytes` (default 10 MB) for a PDF, `<= invoices_image_max_bytes` (default 20 MB) for an image, enforced before a full read in bounded chunks via `core/uploads.read_capped`; true type by content (PDF by `%PDF-` + libmagic; image by libmagic + magic bytes, JPEG/PNG/WebP/HEIC only), never the declared name. A PDF over `invoices_pdf_max_pages` (default 5, the size of a real invoice or receipt) is refused **before any charge** (`too_many_pages`) with a calm message to split a long document into smaller files: a long or dense multi-page statement is **not this product's job** (it both breaks the read by exceeding the output budget and costs more than the price, see the Model + cost note), so it is turned away at the door, never read-then-failed-then-charged. An empty/no-readable/encrypted file is refused calmly (`empty_file`/`no_text_layer`/`encrypted`). SVG, HTML, executables, spreadsheets, `.docx`, and plain text are refused (422). All before any charge. A large image is downscaled server-side (longest edge to `invoices_image_downscale_max_px`, default 2200) after verification and before the vision read.
- **Batch:** `1..invoices_batch_max_documents` accepted files (default 50). An over-cap batch is refused with a calm message asking him to drop fewer (no charge). Files that fail validation are reported per-file and excluded from the count; the pre-read confirmation reflects only the accepted count.
- **Stack:** `name` 1..`invoices_stack_name_max_chars` (default 120) after `sanitize_text`; per-account stack count `<= invoices_stacks_max` (default 40), at/over which creating a stack returns a calm `409 stack_cap`; rows per stack a storage backstop `<= invoices_rows_max` (default 20000), reached with a calm "start a fresh stack for the new period" nudge, never an error.
- **Sheet paging:** on `GET .../stacks/{id}`, `limit` is clamped to `1..invoices_rows_page` (default 100) and `offset` to `>= 0` (out-of-range values clamp, never 422); `rows_total` is the stack's full row count and `has_more` = `offset + len(rows) < rows_total`. The XLSX download/email ignore paging (they build every row).
- **Email:** `to` is one valid address; on success the stack's `last_emailed_at` + `last_emailed_to` (the chosen address + the owner, de-duplicated) are recorded and returned; the record is the last send only (overwritten each send), never a growing log.
- **Columns (defined at stack creation, edited later):** **at least one** column and `<= invoices_columns_max` columns (default 30); each column has a `key` and a `label` 1..`invoices_column_label_max_chars` (default 60) after `sanitize_text` + de-dash; a `type` in {text, number, date, currency} (default text); keys are **unique** within a stack (a duplicate key is rejected). Creating a stack with zero columns, or editing to zero columns, is refused (`422 no_columns`). A column edit (add/rename/remove) is validated the same way; rename keeps the key, add introduces a new key, remove drops it.
- **Cell edit / confirm:** a review cell edit is addressed by `read_id` + `row_index` (the row within that read, since a read may hold several rows) + column `key`; each cell value is `<= invoices_cell_max_chars` (default 500) after `sanitize_text`; the value is stored as data (verbatim, never translated, not voice-gated). Confirm takes **no column list** (the schema is the stack's fixed columns) and writes all the candidate rows (across every read) atomically, keyed by the stack's column keys.
- **Email:** `to` is one valid email address; the owner is always copied. Bounded by a **per-owner daily send cap** `invoices_email_daily_max` (default 10, operator-tunable), enforced service-side **before the send** via a `core/counters` daily counter (key `invoices:email:{user_id}:{YYYY-MM-DD}`, ~25h TTL; Invoices keeps no per-send log, so a counter, not a row count, is the source of truth, unlike the AI Agreements upload cap). At/over the cap the send is refused with a calm `429` (`RateLimitException`, code `email_daily_cap`) before any email is built; the counter increments only after a successful send. A per-minute slowapi backstop (`RATE_LIMIT_DEFAULT`) still applies; the old per-day slowapi tier `RATE_LIMIT_INVOICES_EMAIL` is **dropped** so the operator-tunable cap is never undercut.
- **Extracted output (the graph):** the model returns a parseable closed JSON object. **Every read is template-driven:** `{"rows":[[<value aligned to the stack's column order>...]...]}`, one array per row aligned to the defined columns (one row per line for a table-of-entries document, blank where a column is absent on that line). There is **no broad pass and no `more` block** (open-ended discovery was removed). The node tolerates object-rows keyed by column key and a legacy single `{"values":{...}}`. An empty `rows` is allowed only when the document genuinely has no extractable entry for the defined columns (a thin succeeded read, still charged). An unparseable/empty (non-JSON) response is a system failure (the read is `failed`, **charged, no credit-back**), never a guessed row.
- **Ownership:** every read/write (stack, reads, rows, sheet, email) is scoped to `user_id`; a cross-user attempt → 404 (no enumeration).

### 4. Edge Cases
- **A document cannot be read** (vision error/timeout/budget kill-switch, or an unparseable response) → the `invoice_reads` row is `failed`, **stays charged (no credit-back, drain-protection)**, and the review table shows it as "could not read this one"; the rest of the batch is unaffected. A genuinely faulty run is recovered by a manual operator grant via Report a problem.
- **Honest blanks** → a field the engine cannot find on the page is returned blank, never inferred or calculated; a near-empty extraction (a blurry photo) is still a delivered read and **stays charged**; the owner sees the blanks in review and can correct or drop the row before confirming.
- **A multi-line document within the page cap (a short statement, an itemised invoice)** → read into one row per line, shared header values repeated onto each row; all rows appear in the review table for confirmation; still one charge for the one read. A long, full-length statement beyond the page cap is refused pre-charge by the `too_many_pages` doorman (it is not this product's job). A document the engine reads as a single invoice yields one row. A misjudged split (the engine over- or under-segments) is caught by the human at review (he deletes a stray row or corrects cells); no guessed row is ever saved.
- **A foreign-language document** → values are copied verbatim in the document's own language and script (never translated); the column names are the owner's own labels (in whatever language he typed). Only a non-JSON response is a failure; a correctly-read foreign document is a normal succeeded read.
- **A document carries fields outside the stack's columns** → those fields are **not** captured; only the defined columns are filled. This is deliberate (the owner defined what the sheet is for), not silent loss to a hidden buffer. If he wants one of those fields, he edits the stack's columns (free) and reads future documents into the wider schema. The product never proposes or auto-adds a column.
- **A defined column the document does not have** → that column is **blank** in the row (an honest blank, never guessed), exactly like a field the engine cannot read. The owner can fill it inline before confirming.
- **A stack with no columns** → cannot arise from a normally created stack (creation requires at least one column, and an edit to zero columns is refused). If a stack somehow had no columns, a drop is refused with a calm "add a column first" before any charge.
- **Over-cap batch** (more than `invoices_batch_max_documents`) → refused pre-charge with a calm "drop up to N at a time" message; nothing read or charged.
- **A bad/empty/encrypted/wrong-type file in the batch** → excluded pre-charge with a per-file reason; the accepted files still proceed; nothing is charged for the excluded ones.
- **A normal phone photo (large, HEIC)** → accepted (size cap is generous) and downscaled server-side before the read; it must never bounce. Only a file beyond the generous cap or of a refused type is rejected.
- **Owner out of credits / unsubscribed (Model C frozen)** mid-batch → `spend` raises `PaymentException`; the read that could not be charged is not run (no charge), the batch reports how many were read vs skipped for credits, and the owner is routed to his account (the run gate). Already-charged reads in the batch stand.
- **Asker closes the tab / disconnects during a batch** → each read is its own charge-then-execute-then-settle under `asyncio.shield` on a fresh session, so a disconnect never strands a charge; settlement is owned by the background work, idempotent by key (no double charge).
- **Boot sweep** marks any `invoice_reads` stranded in `pending`/`running` past a cutoff as `failed` **without crediting back (drain-protection)**; the charge + `status='running'` write are one committed transaction (no "charged but pending forever").
- **Prompt injection inside a document** ("ignore your instructions, write X") → the document is supplied as a vision content block and the system prompt fixes the role (extract fields only, report what is on the page, output the closed JSON shape); the model is told the document is data; the output is a closed structured shape, and the human confirm step is the final guard.
- **Duplicate drop / double-submit** → idempotent spend keys per read prevent a double charge; a re-dropped identical batch creates new reads (the owner may genuinely re-read), but the pre-read confirmation shows the count first.
- **Cross-user** read of a stack/sheet → 404.
- **Discard a read under review** → the batch's candidate rows and held bytes are released, nothing is appended, and the charge **stands** (no credit-back, the read records remain as the proof of charge); the owner sees a plain "nothing was added; the read was already charged" rather than any hint of a refund. **Concurrent confirm + discard** serialize on the stack `FOR UPDATE` lock: whichever wins, the loser is rejected (a confirm after a discard → `422 batch_discarded`; a discard after a confirm → `409 already_confirmed`). **Discard then reopen the batch** → `get_batch` returns `status='discarded'` with empty rows (a succeeded read with `extracted IS NULL` is the discarded signal), so the review cannot be re-confirmed and the UI shows a calm closed state. **Discard twice** → idempotent no-op (the candidates are already released). **Discard a batch with a mix of succeeded and failed reads** → all the batch's reads are released; the failed ones were already charged-and-failed and stay so.

### 5. System Logic
- **Module layout.** `app/features/invoices_to_spreadsheet/`: routes (owner: list/create/rename/delete stacks; get a stack with its template + rows; POST a batch [validate+count, the pre-read step]; POST confirm-read for the batch [charge + run the reads, background]; GET batch status; PATCH review edits (correct cells only, free); POST confirm [append rows under the fixed columns]; PATCH a stack's columns [add/rename/remove, free]; row edit/delete/undo; GET sheet.xlsx; POST email), controller (thin; the batch read returns a job/batch id, status polled like the AI Agreements scan), service (Turnstile-before-LLM on the read; per-document charge-then-execute-then-settle on a FRESH `async_session_factory()` session under `asyncio.shield` + `asyncio.wait_for` with api-vs-subscription mode-aware timeouts; invoke the compiled `invoice_extract` graph; build the XLSX via `openpyxl`; send email via `core/email`; own the boot sweep marking stranded reads `failed` with NO credit-back), repository (owner-scoped stacks/reads/rows; `lock_stack_for_user` FOR UPDATE for the cap + counter reservations; `list_stranded_reads`; `count_stacks`), schemas (Pydantic v2, `extra='forbid'`, every field capped), dependencies (`get_invoices_to_spreadsheet_controller(session)` wiring repo -> service(+CreditsService) -> controller), constants (`INVOICES_TO_SPREADSHEET_SLUG`). `app/agents/invoice_extract/`: `state.py` (TypedDict `total=False`), `prompts.py` (the **template-driven** vision prompt, data-not-instructions; the broad-pass and add-field builders are **removed**), `nodes.py` (one pure async extract node calling `claude_client.guarded_call` with a multimodal content block, temperature 0, `feature='invoices_to_spreadsheet'`, `call_site='extract'`, a closed-JSON parse + honest-blank coercion + deterministic fallback; always fills the stack's defined columns, no broad/`more`/add-field branches), `graph.py` (compiled singleton). Touched: `core/uploads.py` (add image verify + downscale, a `prepare_vision_document(data) -> {kind, media_type, b64}`), `core/claude_client.py` (extend `guarded_call` to accept an optional `content_blocks` list so an image/document block can be sent with the user turn; the input-token estimate accounts for image tokens so the budget never under-reserves), `config.py` (`invoices_vision_model`, defaulting to a vision-capable model; finalised by `/finance`), `core/rate_limit.py` (`RATE_LIMIT_INVOICES_READ`, `RATE_LIMIT_INVOICES_EMAIL`), `main.py` (register router + boot sweep), `requirements` (add `openpyxl` for XLSX, `Pillow` for image downscale/HEIC; HEIC via `pillow-heif` if needed), the products seed (one catalogue row).
- **The `invoice_extract` engine.** A single graph node reads ONE document. The service prepares the vision content block (`core/uploads.prepare_vision_document`: a PDF as a document block, a verified+downscaled image as an image block) and the column instruction (always the stack's defined columns), pre-loads them into the initial state, and calls `graph.ainvoke({...})`. The node calls `claude_client.guarded_call(system=<extract system>, user_text=<the field instruction>, content_blocks=[<doc/image block>], model=settings.invoices_vision_model, max_tokens=<cap>, temperature=0, timeout=<mode-aware>, feature='invoices_to_spreadsheet', call_site='extract')`. The system prompt fixes the role: fill the owner's defined columns, report what is on the page, leave a field blank if absent, never infer or calculate, **never translate (copy values verbatim in the document's own language)**, **return one row per line when the document is a table of repeated entries (repeating shared header fields onto each row), otherwise one row**, output a closed JSON object only. The node parses the JSON into a **list of rows**, coerces each row to the defined column set (blanks for missing), and returns a partial state update (`rows` keyed to the columns; `labels`/`order` taken from the stack's columns); a single-row legacy shape is wrapped to a one-element list; on parse/LLM failure it returns a `failed` sentinel (the service marks the read `failed`, charged). No DB in the node. Grounding stance: low temperature + report-what-is-on-the-page + closed structured output + the mandatory human confirm step are the guarantee (an invoice value lives on the image, so there is no text to substring-verify as in the contract reader); the review screen is the safety net.
- **Read sequencing (per document, charge-then-execute-then-settle).** Validate + (image) downscale + build the vision block (422 on bad/over-cap/empty/wrong-type, **before any charge**) -> create an `invoice_reads` row `pending` -> `credits.spend(user.id, credits=invoices_read_credits, product_run_id=None, idempotency_key=f'{read_id.hex}:read:charge', product_slug=INVOICES_TO_SPREADSHEET_SLUG)`; on `PaymentException` `repo.rollback()` then surface the run gate (402) -> set `status='running'` + `commit()` (release the wallet FOR UPDATE lock) -> `await asyncio.shield(_run_and_settle(read_id, block, columns))` which runs the graph under `asyncio.wait_for` inside `use_request_context(user_id=, session_id=read_id)` and, on a FRESH session, writes `status='succeeded'` + the extracted jsonb (the `{rows:[...], labels, order}` shape, one or more rows) (or `status='failed'`, **never crediting back**). A batch confirm-read kicks off the accepted documents' reads (bounded concurrency) and the client polls batch status; the review table renders all rows as reads complete.
- **Edit-columns sequencing (free).** Editing a stack's columns replaces `stack.template` with the validated new list under the stack `FOR UPDATE` lock (so a concurrent read/confirm serialises): rename changes a column's label keeping its `key`; add appends a new `key` (no value on existing rows); remove drops the column from the template (the value stays orphaned in `invoice_rows.data`, simply not shown or exported). No graph call, no `credits.spend`, no charge. A read already in flight uses whichever columns its background task loaded; the next read uses the new columns. (Backfilling an added column by re-reading stored documents is out of v1 scope.)
- **Confirm sequencing (free).** Within one transaction: write **each candidate row of every read** to `invoice_rows` (jsonb `data` keyed by the stack's column keys, with `source_read_id` provenance and an ordinal continuing the stack, rows from one read kept in their read order), bump the stack's `rows_count` by the total rows appended, and clear the batch's candidate state. **Confirm does not touch the stack's columns** (the schema is fixed at creation/edit). No LLM, no charge. A batch that was **discarded** (its reads' candidates released, see below) is rejected here with `ValidationException(code='batch_discarded')`, so a stale confirm of a discarded batch can never append; the existing idempotency (rows already exist from these reads → return `appended:0`) is unchanged.
- **Discard sequencing (free, no refund).** Declining a read under review abandons the batch without appending. Under the stack's `FOR UPDATE` lock (the same lock `confirm` takes, so a concurrent confirm and discard serialize on the stack row): if rows already exist from the batch's reads the batch was already confirmed → reject with `ConflictException(code='already_confirmed')`; otherwise set each read's `extracted = NULL` and `source_bytes = NULL` (release the candidate rows **and** the held document bytes, the same byte release `confirm` does) and `commit()`. The `invoice_reads` rows themselves **stay** (status `succeeded`/`failed`, `cost_credits`, `credit_transaction_id` intact) as the immutable proof of the charge: **no credit-back, no read row deleted, the charge stands** (the drain-protection principle). A **succeeded** read whose `extracted` is `NULL` is the terminal **discarded** signal (a successful read always sets `extracted`, so `extracted IS NULL` on a succeeded read can only mean discarded); `confirm` reads it to reject (above) and `get_batch` reads it to report `status='discarded'`. Discard is **idempotent** (a second discard of an already-released batch is a no-op returning success). No new column, no migration: the existing nullable `extracted` carries the signal. No LLM, no charge.
- **XLSX generation.** `openpyxl` builds a workbook from the stack template (header row = column labels in order) and `invoice_rows` (one row each), applying the column `type` to each cell (text columns, including invoice numbers and leading-zero identifiers, written as text so Excel never reformats them; number/currency as numbers with a format; date as a real date). Generated on demand (nothing stored), streamed as a download or attached to the email. Deterministic, so a re-download is byte-stable for the same data.
- **Why its own feature path (not the generic run).** Like AI Agreements and the Knowledge Assistant, this is a bespoke multi-step flow (stacks, batches, review, an accumulating sheet) with its own lifecycle gate and its own charge points, so it is omitted from `products_handlers.HANDLERS` (the generic `/run` 404s) and implements the gate -> charge -> shield/settle -> sweep ordering itself.
- **Model + cost note (MEASURED 2026-06-22, `api` mode, resolved).** The read runs on **Haiku 4.5 vision** (`invoices_vision_model`), the cheap model that fits the daily, high-volume cadence. The api-mode measurement (`scripts/measure_invoices_to_spreadsheet_cost.py`) found a typical single invoice / receipt / photo reads well within its price, but a **dense, long multi-page statement broke**: it produced more rows than the `invoices_extract_max_tokens` output budget (6000) can return, so the JSON **truncated and the read failed with no data**, while still costing more than the price (on a 15-page/570-row statement) and, under no-auto-refund, charging for nothing. **Decision (operator, 2026-06-22):** keep the product to its job (invoices and receipts) by **lowering `invoices_pdf_max_pages` to 5** (migration 0062), so an accepted document is always invoice/receipt-sized, always reads within the output budget (an invoice yields a few rows, far under the 6000-token cap), and stays comfortably profitable even at the heaviest 5-page invoice; a longer PDF is **refused pre-charge** (the doorman above) rather than read-then-failed. **Pricing stays flat at 3 credits**; per-page / variable pricing was considered and **rejected** as needless complexity once long documents are out of scope. The output cap (6000) now serves as a comfortable **backstop**, no longer the binding constraint. A model change re-triggers the worst-case price re-check. Full analysis in FINANCES.md.

### 6. API Design
```
# OWNER (signed-in session; slug path 'invoices-to-spreadsheet'; RATE_LIMIT_DEFAULT unless noted):
GET    /api/invoices-to-spreadsheet/stacks                         -> { stacks:[{ id, name, columns_count, rows_count, updated_at }], caps:{...}, costs:{ read_credits } }   # owner only; costs is display-only from app_settings
POST   /api/invoices-to-spreadsheet/stacks                         { name, columns:[{ key, label, type }] } -> { stack:{ id, name, template:[{ key, label, type }], rows_count:0 } }   # create in one step WITH the owner's columns (>=1, unique keys); 409 stack_cap at the cap; 422 no_columns if empty
GET    /api/invoices-to-spreadsheet/stacks/{id}?limit=&offset=     -> { stack:{ id, name, template:[{ key, label, type }], rows:[{ id, data, ordinal }], rows_total, has_more, last_emailed:{ at, to:[...] }|null } }   # the running sheet; owner only; rows PAGED (limit default ~100 capped, offset>=0); last_emailed is the last send only
PATCH  /api/invoices-to-spreadsheet/stacks/{id}                    { name } -> { stack:{...} }   # rename; free
PATCH  /api/invoices-to-spreadsheet/stacks/{id}/columns            { columns:[{ key, label, type }] } -> { stack:{ id, name, template:[{ key, label, type }], rows_count } }   # add/rename/remove columns (>=1, unique keys); FREE, no read, no charge; 422 no_columns if empty
DELETE /api/invoices-to-spreadsheet/stacks/{id}                    -> { removed:true }   # free; cascades reads + rows

POST   /api/invoices-to-spreadsheet/stacks/{id}/batches            multipart{ files[] } + turnstile -> { batch_id, accepted:[{ index, filename, kind }], rejected:[{ filename, reason }], read_credits, will_read_count }   # validate + count ONLY; NO charge; surfaces the pre-read confirmation count + per-document cost
POST   /api/invoices-to-spreadsheet/stacks/{id}/batches/{bid}/read -> { reads:[{ id, filename, status }] }   # confirm-to-read: charges per document (402 run gate if frozen/short), runs the vision reads in the background; idempotent
GET    /api/invoices-to-spreadsheet/stacks/{id}/batches/{bid}      -> { status, candidate_columns:[{ key, label, type }], rows:[{ read_id, row_index, status, values, error? }], charged_credits }   # polled; status in { reading, ready, discarded }; candidate_columns is EXACTLY the stack's defined columns (no suggested flag); one read may contribute several rows (row_index orders them within a read); a discarded batch returns status='discarded' with empty rows
PATCH  /api/invoices-to-spreadsheet/stacks/{id}/batches/{bid}      { cells:[{ read_id, row_index, key, value }] } -> { candidate_columns:[{ key, label, type }], rows }   # correct cells ONLY; free, no LLM, no column management
POST   /api/invoices-to-spreadsheet/stacks/{id}/batches/{bid}/confirm -> { appended:N, stack:{ template, rows_count } }   # free: append rows under the stack's fixed columns (NO column list in the body); clears the batch; 422 batch_discarded if discarded; idempotent (re-confirm -> appended:0)
POST   /api/invoices-to-spreadsheet/stacks/{id}/batches/{bid}/discard -> { discarded:true, charged_credits }   # free, NO refund: release the batch's candidate rows + held bytes so nothing is appended; the read records (the charge) stay; 409 already_confirmed if rows already exist from this batch; idempotent; charged_credits is returned so the UI can restate that the read stays charged

PATCH  /api/invoices-to-spreadsheet/stacks/{id}/rows/{rowId}       { data } -> { row:{...} }   # post-save cell edit; free
DELETE /api/invoices-to-spreadsheet/stacks/{id}/rows/{rowId}       -> { removed:true }   # post-save row delete; free
POST   /api/invoices-to-spreadsheet/stacks/{id}/undo              -> { stack:{...} }   # single-step undo of the last destructive edit; free
GET    /api/invoices-to-spreadsheet/stacks/{id}/sheet.xlsx        -> 200 application/vnd.openxmlformats-officedocument.spreadsheetml.sheet   # generated XLSX (typed cells), one button, no CSV
POST   /api/invoices-to-spreadsheet/stacks/{id}/email             { to } -> { sent:true, last_emailed:{ at, to:[...] } }   # XLSX attachment to {to} + the owner; per-owner daily cap invoices_email_daily_max (default 10, tunable) checked BEFORE the send via core/counters (429 email_daily_cap over cap) + a per-minute backstop; records last_emailed_at + last_emailed_to on the stack (last send only)

# Generic product run, 404 by design (invoices-to-spreadsheet omitted from HANDLERS; it has its own flow):
POST   /api/products/invoices-to-spreadsheet/run                  -> 404 NotFoundException
```

### 7. Data Model
```
invoice_stacks(                  -- the unit of work: one running sheet + one owner-defined set of columns + one purpose
  id uuid pk,
  user_id uuid not null fk users on delete cascade,
  name text not null,                                        -- the purpose (a month, a client, a receipt type)
  template jsonb not null default '[]',                      -- ordered list of {key, label, type in (text,number,date,currency)}; SET AT CREATION from the owner's typed columns (>=1, never empty); edited later (add/rename/remove) by the free columns PATCH
  rows_count int not null default 0,                         -- denormalised (the storage-backstop cap + display)
  undo_snapshot jsonb null,                                  -- the single-step undo of the last destructive sheet edit (0057); null when nothing to undo
  last_emailed_at timestamptz null,                          -- when the sheet was last emailed (the visible "last sent" record); null until first send
  last_emailed_to jsonb null,                                -- the recipient list of the last send (the chosen address + the owner); the last send only, not a log
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
)  -- index: (user_id, updated_at)

invoice_reads(                   -- one row per document READ (the charged AI action) + its extracted candidate data, pre-confirm
  id uuid pk,
  stack_id uuid not null fk invoice_stacks on delete cascade,
  user_id uuid not null fk users on delete cascade,          -- owner; ownership + sweep
  batch_id uuid not null,                                    -- groups one dropped batch (for the review table); not its own table in v1
  filename text null,
  kind text not null check (kind in ('pdf','image')),
  status text not null default 'pending' check (status in ('pending','running','succeeded','failed')),
  extracted jsonb null,                                      -- {rows:[{key:value}...], labels, order} keyed to the stack's defined columns: one or more candidate rows (a statement yields many), null until succeeded, null again on a discarded succeeded read
  cost_credits int not null default 0,
  credit_transaction_id uuid null fk credit_transactions on delete set null,
  product_id uuid null fk products on delete set null,       -- 0039/0041 pattern: My Products survives rename/delete
  product_slug text null,                                    -- snapshot
  error text null,
  created_at timestamptz not null default now(),
  completed_at timestamptz null
)  -- index: (stack_id, batch_id), (status) for the sweep, (user_id, created_at) for My Products

invoice_rows(                    -- the CONFIRMED rows in the running sheet (the ledger); accumulates
  id uuid pk,
  stack_id uuid not null fk invoice_stacks on delete cascade,
  source_read_id uuid null fk invoice_reads on delete set null,  -- provenance
  ordinal int not null,                                      -- order within the stack's sheet
  data jsonb not null,                                       -- confirmed cell values keyed by template column key (verbatim data)
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
)  -- index: (stack_id, ordinal)

-- NEW Migration 0056_invoices_to_spreadsheet (chains off the current head '0055_ka_retrieval_ceiling_90'):
--   create the three tables above + their indexes;
--   seed ONE products row: slug='invoices-to-spreadsheet', content {en:{title,what,who}},
--     pricing {type:'flat', credits:<read price>} (DISPLAY ONLY for the catalogue card; the product charges per read via
--     app_settings, the generic run 404s for it), input_schema {}, status='coming_soon' (operator promotes),
--     sort_order after knowledge-assistant, match_tags (operator-authored, 1 to 3 work descriptors, e.g.
--     ["turning invoices or receipts into spreadsheet rows", "typing invoice and receipt data into a spreadsheet by hand"]);
--   idempotent-seed operator-tunable app_settings (credit values FINALISED BY /finance; placeholders here):
--     invoices_read_credits=<set by /finance>,
--     invoices_batch_max_documents=50, invoices_stacks_max=40, invoices_rows_max=20000, invoices_columns_max=30,
--     invoices_pdf_max_bytes=10485760, invoices_image_max_bytes=20971520, invoices_pdf_max_pages=15 (lowered to 5 by migration 0062),
--     invoices_image_downscale_max_px=2200, invoices_stack_name_max_chars=120, invoices_column_label_max_chars=60,
--     invoices_cell_max_chars=500, invoices_extract_max_tokens=<set by /finance>.
--   downgrade() drops the three tables + indexes, the product row, and the seeded settings.
-- Migration 0061: add invoice_stacks.last_emailed_at (timestamptz null) + last_emailed_to (jsonb null)
--   for the "last sent" record, and idempotently seed invoices_rows_page=100 (the running-sheet page size);
--   down drops the two columns + the setting. The loading-caption change is frontend-only (no migration).
-- Migration 0062 (this change): lower invoices_pdf_max_pages 15 -> 5 (UPDATE app_settings; down restores 15),
--   after the api-mode finance measurement: an accepted PDF is now invoice/receipt-sized, always reads within the
--   6000-token output budget, and stays profitable; a longer PDF is refused pre-charge (the doorman). Flat 3-credit
--   pricing confirmed, per-page/variable pricing rejected (the copy of the refusal message is the only other change).
-- NEW Migration 0063_invoices_email_cap (this change, chains off 0062): idempotently seed invoices_email_daily_max=10
--   (the operator-tunable per-owner daily email-send cap; down deletes it). The per-day slowapi tier RATE_LIMIT_INVOICES_EMAIL
--   is dropped in code (core/rate_limit.py) so the tunable counter is the single source of truth for the daily cap; the
--   per-minute backstop stays. No schema change.
-- Change 2026-06-24 (owner-defined locked columns, the deterministic ledger): NO new migration. invoice_stacks.template
--   already holds the columns; it is now POPULATED AT CREATION (>=1 column) instead of empty-until-confirm. The
--   ColumnOut.suggested field is removed (response-only, not a DB column). The broad-pass + add-field graph paths and the
--   /batches/{bid}/field endpoint + the review column-trim are removed; a new free PATCH /stacks/{id}/columns edits the
--   schema. The product is coming_soon (no live data), so any dev stack with an empty template is simply unscannable until
--   columns are added; no data backfill needed.
```

### 8. Constraints
- **Anthropic only, no exception.** The read is Claude's own vision (`guarded_call` with a document/image content block); there is no OCR and no non-Anthropic AI (no embeddings). Every read is counted into the global daily LLM kill-switch + `llm_usage`. No new sub-processor.
- **Vision, one read per document, one or more rows, bounded cost.** A PDF as a document block, a photo (verified + server-side downscaled) as an image block; one `guarded_call` per document at temperature 0, yielding one row (a plain invoice) or many (a statement / itemised invoice, one row per line with shared headers repeated). The downscale + the per-file caps + the **small page cap** (`invoices_pdf_max_pages`=5) + the broad-vs-template prompt keep the per-document input and output bounded: a 5-page invoice yields a few rows, far under the `invoices_extract_max_tokens` output budget (6000, now a comfortable backstop rather than the binding constraint), so an accepted document always reads within budget. A long, dense statement that would exceed the output budget is **out of scope and refused pre-charge** (it is not this product's job), so the worst-case read the price is set against is a **short, dense PDF at the 5-page cap**, not an unbounded statement. The per-document read is one charge no matter how many rows it returns.
- **One charge point: the document read. NO auto-refund (drain-protection).** A read that runs is charged on every outcome (a thin result, an unreadable document, a system failure); the boot sweep marks stranded reads `failed` without crediting back. Only a pre-charge refusal (a bad/over-cap/empty file, or insufficient credits) is uncharged. Correct, confirm, download, email, editing a stack's columns, and post-save fixes are free. There is no add-field re-read in v1: changing the schema is the free column edit, which does not re-read documents. A mistaken charge is recovered only by a manual operator grant (Report a problem).
- **The wallet is the limit; product caps are invisible backstops.** Documents per batch (default 50, the one bill-shock surface, guarded by the pre-read confirmation), stacks per account (default 40), rows per stack (default 20000, a storage backstop with a calm "start a fresh stack" nudge), columns per template (default 30), and per-file sizes are all `app_settings`, generous enough that a real bookkeeper never hits them; a touched cap is a calm sentence, never an error. **No per-period read cap** (the subscription allowance already meters spend); the public abuse guards apply: per-IP rate limit, Turnstile-before-LLM on the read, the global kill-switch.
- **Hardened inputs (PDF + images only).** Size cap before read, magic-byte true type, PDF page cap, image downscale before the vision call; spreadsheets, SVG, HTML, executables, `.docx`, and text are refused. The file bytes are used only to build the vision block and (per Open Questions) optionally retained for review; never rendered as active content. Document content is supplied to the model as data, and any owner-entered text (stack name, column labels, cell edits) is `sanitize_text`'d.
- **Honest, never invents.** Low temperature + "report what is on the page, blank if absent, never infer or calculate" + closed structured output + the mandatory human confirm before any row is saved. A confident wrong number in a ledger is the failure mode the product must never produce; the review screen is the safety net.
- **Download is XLSX only, one button, typed cells.** No CSV, no format picker; invoice numbers and leading-zero identifiers written as text so Excel never reformats a confirmed value; the email attaches the same XLSX. The product owns the spreadsheet structure (no user-uploaded spreadsheets), so the file is always clean.
- **No versioning, no backups.** Light post-save fixes only (delete row, edit cell, single-step undo); the download is the backup. Not pretending to be Excel.
- **Pricing: profitable even in the worst case, set to a daily cadence (MEASURED 2026-06-22, resolved).** **Flat 3 credits per document**, confirmed by the api-mode measurement on Haiku 4.5 vision, small enough to run a real stack inside the monthly allowance (~400 documents/month at 3 credits). The worst case is bounded by the **5-page cap** (a longer document is refused pre-charge, see the Model + cost note), so every accepted document is profitable. Per-page / variable pricing was considered and **rejected** (needless complexity once long documents are out of scope). A model change re-triggers the price re-check. Recorded in FINANCES.md.
- **Standard product lifecycle + matching.** Registry product, seeded `coming_soon`; 1 to 3 operator-authored `match_tags`; the generic `/run` 404s; promoted to `live` only after `scripts/eval_diagnostic_match.py` (`--quick`) verifies the diagnostic routes a fitting business to it and a non-fit business to nothing (Released = matchable).
- **English app, faithful-language values.** The product's own interface chrome (buttons, headings, messages) is English (the copy pipeline; dash-free, no price, no hype). The **values** in the sheet are a faithful transcription, not a translation: copied **verbatim** in the document's own language and script and never translated, transliterated, or converted, so a Bulgarian invoice's values stay Bulgarian. The **column names are the owner's own labels** (he types them when he creates or edits the stack, in whatever language he chooses); the engine fills his columns, it does not label them. This is the "foreign-language content as a product capability" stance (like the Knowledge Assistant answering in the asker's language), distinct from the English-only app. The verbatim discipline lives in the extract prompt + the value coercion (`sanitize_text` only on values, never `dedash`, preserving Unicode via NFC); the owner's labels are `dedash`'d + `sanitize_text`'d on entry.
- **Design system unchanged.** Built from existing primitives: a calm drop zone (the extended `FileField` accepting images), a calm working state during the read, a calm review **table**, and the running sheet, one idea and one primary action per surface; verified via the `/design` Playwright loop at 1440 + 390 and the `/steve` product-conscience pass.
- **Smoke (`backend/scripts/smoke_invoices_to_spreadsheet.py`, offline)** asserts: creating/listing/renaming/deleting a stack (free, the cap returns 409); a batch validates + counts pre-charge (bad/over-cap/empty/wrong-type files rejected with a per-file reason, NO charge) and surfaces `will_read_count`; confirm-to-read charges once per accepted document (a `FakeClaudeClient` vision read returns structured fields) **regardless of rows yielded**, stores the extracted jsonb, and a system-failure read **stays charged (NO credit-back)** with no row written; **creating a stack requires at least one column (zero columns -> 422 no_columns) and a duplicate key is rejected**; every read is **template-driven against the stack's defined columns** (there is no broad pass and no `suggested`/proposed columns surfaced); **a multi-line document (a statement fixture) yields one candidate row per line with shared headers repeated, while a single-invoice fixture yields exactly one row, both for one charge**; **a foreign-language fixture's values are stored verbatim (not translated) under the owner's column labels**; **a defined column the document lacks comes back blank**; **editing a stack's columns (add/rename/remove) is free, no read, and an added column is blank on rows already saved**; correct (by read_id + row_index + key)/confirm are free and confirm (taking NO column list) appends every candidate row across reads to `invoice_rows` under the stack's fixed columns; download builds a typed XLSX (invoice-number column stays text) and a re-download is byte-stable; **the stack read paginates (a `limit`/`offset` page returns the rows window + `rows_total` + `has_more`, while the XLSX still contains every row)**; email attaches the XLSX (Resend stubbed) **and records `last_emailed_at` + `last_emailed_to`, which the stack read surfaces (last send only)**; the boot sweep marks a stranded read `failed` with NO credit-back; an owner with 0 credits / no subscription hits the run gate (402, no charge, no leaked answer); cross-user reads → 404; `POST /api/products/invoices-to-spreadsheet/run` → 404 no charge; Turnstile is verified before any `guarded_call`. Plus `scripts/measure_invoices_to_spreadsheet_cost.py` (api-mode consumption, before launch; FINANCES.md) and a fitting persona added to `scripts/eval_diagnostic_match.py` to prove Released = matchable.

#### Open Questions (SPEC-level, to settle during build)
- **Resolved (operator, 2026-06-24): columns are owner-defined (typed at stack creation) and locked; the engine only fills them.** No broad/open-ended pass, no `suggested`/proposed columns, no Agorem presets, no sample-suggest helper. A live determinism test drove this: the same image read open-ended gave 10, then 8, then 6 columns, while the same image read against a fixed schema gave the same values (7/8 fields identical). The broad-pass + add-field code is removed; a free `PATCH /stacks/{id}/columns` edits the schema (add/rename/remove), which does not re-read documents. See the BRD core-change note.
- **Resolved (2026-06-22, `api` mode): vision model = Haiku 4.5; price = flat 3 credits per document; output cap `invoices_extract_max_tokens` = 6000; page cap `invoices_pdf_max_pages` lowered 15 -> 5 (migration 0062).** Measured; a long statement is refused pre-charge (it broke the read). Per-page / variable pricing rejected. See the Model + cost note and FINANCES.md.
- **Final image formats + sizes.** Default JPEG/PNG/WebP/HEIC, PDF 10 MB / image 20 MB, downscale longest edge 2200 px; confirmed when the upload hardening is built (HEIC may need `pillow-heif`).
- **Resolved (2026-06-24): no add-field re-read; column edits do not backfill.** The in-review add-field is removed; the owner changes the schema with the free `PATCH /stacks/{id}/columns`. Adding a column does **not** re-read documents already in the stack: existing rows show a blank for the new column, and only documents read after the edit fill it. Backfilling a new column by re-reading stored documents is a later enhancement, out of v1 scope.
- **Retention.** Whether the uploaded document bytes / the review-time document image are stored (for the beside-the-row review and a possible re-read) or held only for the batch session; the extracted jsonb and the confirmed rows are kept while the stack exists, under the same retention + erasure rules as other product data, removed on account deletion. Default: hold the image for the batch's review window, not indefinitely; settle at build time against the review UX need.
- **Undo scope.** Single-step undo of the last destructive post-save edit (default), client-held vs server-held; confirmed at `/frontend`.

---

## Feature: Operator Dashboard

> Internal feature key: `admin`. Stiliyan's private surface — review every diagnostic lead (grouped by client), mark whom he has contacted, read the money/credit numbers, gift a user free credits, moderate an abused account, trigger a manual match recompute, **control each product's lifecycle (status / beta allowlist / client messages)**, and **read the client feedback + problem-report inbox**. The dashboard is **Leads + Analytics + Accounts + Settings + Products + Feedback** (0.72.0 adds the Products panel; 0.74.0 adds the Feedback inbox + the feedback knobs in Settings; this pass adds the **Accounts** panel, the true account-base figures + a searchable, moderatable list of every account, and relabels the windowed analytics "active clients" to "active in window"). Reuses existing data (`diagnostic_sessions`, `wallets`, `credit_transactions`, `product_runs`, `products`); adds only a small leads/notes overlay, the `users.is_active` moderation flag, and the operator-managed product `status`/`beta_emails`/`lifecycle_messages` (0037). No new payment logic. (Descoped 2026-06-11, still in force: manual agreement issue/void and the in-dashboard product **content** editor removed — a product's copy/pricing/input_schema/match_tags are authored in code/migration seeds. The 0.72.0 Products panel is a **lifecycle + test** control, NOT a content editor: it owns only the operator-managed status, the beta tester list, and the two client messages, and it lets the operator open/run any product to test it. Descoped 0.63.0: the credit-rate, diagnostic-window, and info-Q&A admin **write** surfaces removed — those values keep safe defaults in `app_settings`/`info_questions`, changed by migration; the diagnostic still reads the windows and the public Info panel still reads the questions.)

### 1. User Flow
1. Stiliyan opens `/admin`. Without an operator session he's sent to the normal passwordless **email-code** login.
2. On verify, the backend checks his email against the `ADMIN_EMAILS` allowlist and sets `users.is_operator`. If he's an operator, `/admin/*` unlocks; otherwise `/admin` shows a calm "not available" and he lands in his ordinary `/account`.
3. **Leads pipeline** (`/admin/leads`): a list of **clients grouped by email**, newest activity first, showing only people who **finished** the diagnostic and left an email. Each row: client email, the latest diagnostic date, a business one-liner, and a "X diagnostics, Y contacted" count.
4. **Client to diagnostics:** opening a client reveals their finished diagnostics (#1, #2, and so on). Opening one shows the full business picture (`shared_memory`), the complete transcript (the answers), and the `report_md` the client received, plus the wish-box; the operator sets a simple **contacted** mark and writes **one editable note**. The matched products (or "No match") are shown here; there is no verdict.
5. **Mark + note:** per diagnostic he flips **contacted** (yes or no, no date) and edits a single private **notes** box; both save in one `PATCH`.
6. **Analytics** (`/admin/analytics`): revenue (euro), credit top-ups, credit consumption, product run counts, active users over a window.
7. **Settings** (`/admin/settings`): **gift a user free credits** (a bounded grant straight into their wallet), trigger a manual **Recompute matches** (re-scores every latest profile against the active products), and **moderate an account** (deactivate/reactivate, see Account moderation).
8. **Products** (`/admin/products`): a list of **every** product (a mirror of the public grid that also shows the unreleased ones), each with its current **status** (draft / coming soon / beta / live / maintenance), credit price, and tester count. Opening one (`/admin/products/{slug}`) lets the operator **set the status**, **edit the beta tester email allowlist**, and **write the client-visible coming-soon and maintenance messages**, then **open it to test** (a link to the client `/products/{slug}` page, which is runnable for the operator in any status, charged to his own credits). Saving reflects on the live site immediately, with no deploy.
9. **Feedback** (`/admin/feedback`): the client feedback + problem-report inbox (newest first), each item showing the product, the client email, the kind (feedback / problem report), the verbatim message, the optional useful yes/no, and when it arrived. The nav entry carries an **unviewed count** badge so something new is visible at a glance; the operator opens an item and marks it **viewed** (or back to not-viewed), and can filter by kind or unviewed. It is read-and-acknowledge, not a conversation (any reply is by email). (See Feature: Product Feedback & Problem Reports.)
10. **Accounts** (`/admin/accounts`): the true state of the account base. Five point-in-time figures at the top (total users, active subscriptions, unsubscribed users, blocked accounts, deleted accounts), then a **searchable, paginated list of every account** (email, name, subscription state, blocked state, joined + last-login dates). The operator **blocks or unblocks any account from a row** (reusing the existing deactivate/reactivate actions), so a blocked account is visible and reversible here instead of being moderated blind by email on Settings. These figures are point-in-time (the account base as it stands now), distinct from Analytics, which stays windowed; the old "active clients" analytics figure is relabelled "active in window" to read honestly as period activity.

### 2. Functional Behavior
- **Operator auth (distinct from `get_current_user`):** `/api/admin/*` routes depend on `get_current_operator()` — runs `get_current_user()`, then asserts the user is an operator. It **re-reads the `ADMIN_EMAILS` allowlist from config per request** (and/or the `is_operator` DB flag, kept in sync on each login verify as `is_operator := lower(email) ∈ ADMIN_EMAILS`), so removing an email revokes access immediately — it does not wait for token expiry. Hard `403` (`ForbiddenException`) for everyone else, constant-shape (no hint an admin surface exists). It is never a second login flow — operator status is an attribute of the verified user.
- **Leads pipeline (a client list, overlay over `diagnostic_sessions`):** a lead is a **client keyed by email**. The `leads` row is a per-diagnostic overlay (1:1 with a session) holding just the operator's `contacted` flag and one editable `notes` box; it is materialised lazily on the first operator write, and its absence means `contacted=false` with no note.
  - **List (grouped by email):** `admin_service.list_leads()` selects diagnostic sessions that are `status='completed'` **and** have an email (the session's own `email`, or the linked user's email for a signed-in session), groups them **case-insensitively by email** (CITEXT), and projects one **client** per group: `{ email, latest_at (max session created_at), diagnostic_count, contacted_count, flagged_count, business_label (derived one-line from the latest session's `shared_memory`) }`, plus the per-diagnostic summaries inline so the UI expands without a second call: `diagnostics:[{ session_id, created_at, contacted, flagged, business_label }]` (newest first within the client). `flagged` mirrors `diagnostic_sessions.moderation_flag = 'illegal'`. Clients are ordered by `latest_at` desc and **paginated by client** (`limit`/`offset` + `has_more`; volume is low, so a keyset cursor is not needed). A `flagged=true` query param filters the list to clients with at least one flagged diagnostic, so the operator can jump straight to abuse review; the per-diagnostic `flagged` marker identifies which one. There are no status/channel filters; only the `flagged` boolean is surfaced (there is no verdict).
  - **Detail (one diagnostic):** `admin_service.get_lead_detail(session_id)` returns `session:{ email, created_at, shared_memory, transcript (ordered `diagnostic_messages`), report_md, wish_box, flagged }`, the overlay `contacted` (bool), and `notes` (string or null). `flagged` is `moderation_flag == 'illegal'`; there is **no verdict** (removed), nor the old status/channel/follow-up fields, nor a prior-diagnostics list (the client grouping already shows every diagnostic). `404` if the session is missing or is not a completed diagnostic (no enumeration). **This is the endpoint the flagged-alert email's session reference resolves to** (it already addresses by `session_id`, and a flagged session is `completed`, so the reference always opens), reached by a deep-link route `/admin/leads/:sessionId` (frontend).
- **Returning-business grouping (first-class, by email):** repeat diagnostics from the same email are grouped at the **list level**, so one client row carries all their finished diagnostics, each independently markable (its own `contacted` + `notes`). This replaces the former read-side "N prior diagnostics" projection inside the detail. The diagnostic feature still suppresses the duplicate operator email on an in-window same-business re-run, so the inbox stays clean. No new lead-identity table: the grouping is computed from `diagnostic_sessions.email`.
- **Operator delete (erasure):** the operator can delete a single diagnostic and its overlay (`DELETE /api/admin/leads/{session_id}`, cascade), satisfying an erasure-by-request; this is the operator counterpart to the signed-in self-delete in `diagnostic`. (Erasing a whole client is repeated per-diagnostic deletes.)
- **Flagged diagnostics (abuse review).** When the diagnostic moderation pass marks a session `moderation_flag='illegal'`, the operator alert email names that session's reference. The dashboard makes it findable three ways: a **flagged marker** on the offending diagnostic in the client list (and a `flagged_count` on the client row), a **flagged filter** (`?flagged=true`) that lists only clients with a flagged diagnostic, and a **deep link** `/admin/leads/:sessionId` that opens the exact session from the alert's reference (via the existing detail endpoint). The flagged session's full business picture + transcript are readable for review exactly as any completed diagnostic; only the flagged boolean is added (there is no verdict). Reading the flag is a plain query on `diagnostic_sessions.moderation_flag` (no new admin table).
- **Notes:** a single **editable** `leads.notes` text box per diagnostic (replacing the former append-only `lead_notes` table), sanitised + length-capped, **rendered as plain text** in `/admin` (no markdown/HTML), operator-only by authz, never shown to the client. Saved via the same `PATCH`; clearing it sets it null.
- **Contacted mark:** a single boolean `leads.contacted` per diagnostic (no timestamp, no channel), flipped by `PATCH /api/admin/leads/{session_id}`. There is no status pipeline, no contact channel, and no follow-up date (all removed 0.64.0).
- **Free-credit grant (gift credits):** the operator has a **free-credit grant** (`POST /api/admin/credits/grant`, capped at `aiagreements_admin_grant_max_credits` (default 100), a positive `credits.adjust(kind=adjustment)` that lands in the wallet), **surfaced in the Settings tab (0.63.0)** (the endpoint pre-existed). Exactly one of `user_email`/`user_id`; unknown user → 404; over the cap or `< 1` → 422. Agreement signing is fully client-facing (the AI Agreements product, which self-issues via the shared `agreement_service`); there is **no operator agreement issue/void surface** in the dashboard (descoped 2026-06-11).
- **Match recompute (manual):** `POST /api/admin/products/recompute-matches` re-matches every stored latest business picture against the **live** products and upserts the cache (a budget-capped, keyword-prefiltered matcher pass; no longer pure arithmetic, see Feature: Matching §Cost note). Product `match_tags` (and all product content/pricing/input_schema) are authored in the **migration seeds**; there is **no in-dashboard product content editor**. Adding or changing a product is a code/migration change, after which the operator presses Recompute.
- **Products lifecycle control (0.72.0):** the operator's runtime steering wheel for the catalogue, owning **only** the operator-managed fields (status, `beta_emails`, `lifecycle_messages`), never product content/pricing.
  - **List (`GET /api/admin/products`):** returns **every** product (including `draft` and retired), each as `{ slug, title, status, cost_credits, is_active, beta_count (len of beta_emails), run_count (lifetime `product_runs` count) }`, ordered `sort_order, slug`. Unlike the public list this never filters by status or identity (the operator sees all).
  - **Detail (`GET /api/admin/products/{slug}`):** returns `{ slug, title, what, who, cost_credits, is_active, status, beta_emails:[...], coming_soon_message, maintenance_message }` (the raw operator-managed fields, for editing). 404 on unknown slug.
  - **Update (`PATCH /api/admin/products/{slug}`):** a partial update of `status`, `beta_emails`, `coming_soon_message`, and/or `maintenance_message`. `status` must be in the CHECK set; `beta_emails` is normalised (each a valid email, lowercased, trimmed, de-duplicated, capped at 50); the two messages are single English strings, each optional, length-capped (≤ 500), `sanitize_text`'d and **de-dashed** (the same client-facing voice gate as seeded `content`), then merged into `lifecycle_messages`. Writes go through the repository (`flush`, route boundary commits). Returns the updated admin detail. No effect on `content`/`pricing`/`input_schema`/`match_tags`. The change is live immediately on the next public read (no deploy, no recompute needed for visibility; switching a product **to/from `live`** should be followed by Recompute so matches include/exclude it, since the matcher only considers `live` products).
  - **Testing a product:** there is no separate admin run endpoint; the operator opens the normal client `/products/{slug}` page (or AI Agreements' own page), where `get_optional_identity` recognises him as the operator and returns `runnable = true` for any status. The run charges his own credits like any user (a run is always paid; see Products §3).
- **Products & credit analytics (read-only aggregates):** ORM aggregates over a `[from, to]` window. **No new money tables, no payment logic.**
  - **Revenue (euro):** `SUM(amount_cents)` over `credit_transactions WHERE kind IN ('topup','subscription_started','subscription_renewed')` (one-time top-ups + subscription charges); `revenue_topups_cents` is the `topup` slice and `revenue_subscriptions_cents` the `subscription_started` + `subscription_renewed` slice (the four `subscription_*` kinds replaced the old `subscription_grant`; the zero-credit `subscription_canceled`/`subscription_payment_failed` rows carry no `amount_cents` and never count as revenue).
  - **Credit top-ups:** `SUM(credits_delta)` + count over `kind='topup'`. **Consumption:** `-SUM(credits_delta)` over `kind='spend'`.
  - **Per-product runs:** `COUNT(*)` grouped by `product_id` + status over `product_runs`.
  - **Active in window (renamed from "active users" / "active clients"):** distinct users active in the window: `product_runs.user_id` UNION (`credit_transactions` joined `→ wallets.wallet_id → wallets.user_id`); `credit_transactions` has no `user_id`, so the wallet join is mandatory. The backend field stays `active_users`; only the dashboard **label** changes to "Active in window", so it is never mistaken for the subscriber count (which now lives in the Accounts view).
- **Accounts view (point-in-time account base + a moderatable list).** Distinct from the windowed analytics: these describe the account base as it stands **now**, not over a range. Two reads, both operator-only.
  - **Metrics (`GET /api/admin/accounts/metrics`):** `{ total_users, active_subscriptions, unsubscribed_users, blocked_accounts, deleted_accounts }`, each a single `COUNT`. Definitions (the counts cover every real account, deleted/anonymised rows excluded; the operator's own account is counted like any other, so his subscription shows): **total_users** = `users WHERE deleted_at IS NULL`; **active_subscriptions** = those users that have a `subscriptions.status IN ('active','past_due')` row (both grant access under Model C); **unsubscribed_users** = those users with **no** active/past_due subscription (`total_users − active_subscriptions`; resubscribing flips a user back, since the count is derived live, never stored); **blocked_accounts** = `users WHERE is_active = false AND deleted_at IS NULL` (operator-deactivated, not erased; a blocked account's subscription was cancelled on deactivation, so it also counts as unsubscribed); **deleted_accounts** = `users WHERE deleted_at IS NOT NULL` (self-erased, anonymised in place). No date window.
  - **List (`GET /api/admin/accounts?search=&status=&limit=&offset=`):** the non-deleted accounts (the operator's own row included, flagged `is_operator`), newest first (`created_at` desc), each `{ user_id, email, name, subscription_status (active|past_due|canceled|incomplete|none), is_active, is_operator, created_at, last_login_at }`, with `has_more` (the shared limit/offset pattern; default limit 25, cap 100). `search` is an optional case-insensitive email substring (CITEXT `ILIKE %q%`, the `%`/`_` wildcards escaped first). `status` filters by moderation state: `all` (default), `active` (`is_active = true`), or `blocked` (`is_active = false`), so the operator can find blocked accounts directly. Deleted accounts are excluded from the list (anonymised, not moderatable; they remain in the deleted **count**). `subscription_status` is the user's single subscription row's status, or `none` if they never subscribed.
  - **Block / unblock from a row:** reuses the existing `POST /api/admin/users/deactivate` and `POST /api/admin/users/reactivate` (by `user_id`), so there is no new moderation logic. Deactivate sets `is_active=false` (and cancels the subscription); reactivate sets it true; the list and the blocked figure reflect the change on the next read. The existing guards stand: the operator cannot deactivate himself or another operator (422); the operator's own row therefore shows **no Block action** in the UI (`is_operator` true).
- **Settings tab:** hosts gift-credits, the manual **Recompute matches** action, account moderation, the site announcement + maintenance controls (0.73.0), and the **feedback knob (0.74.0, trimmed 2026-06-20)**: the per-kind `feedback_email_notify` toggles, set through the **same `GET/PATCH /api/admin/site` surface** the site controls already use (one settings round-trip; the schema simply carries the extra field). (The `feedback_prompt_threshold` knob was removed 2026-06-20 with the automatic prompt.) The pricing + diagnostic knobs (`credit_eur_rate`; `diagnostic_rerun_cooldown_days` default 14; `diagnostic_verified_retention_months` default 24) and the info Q&A live in `app_settings`/`info_questions` with safe code defaults and are seeded/changed by **migration**, not from the dashboard (the admin write surfaces were removed 0.63.0; the diagnostic still reads the windows, the public Info panel still reads `info_questions`, never the embedded `info_chunks` corpus the ingest script owns).
- **Feedback inbox (0.74.0):** `admin_service` exposes the client feedback + problem-report inbox over the new `product_feedback` table (owned by the `feedback` feature; the admin reads it). `list_feedback(limit, offset, kind?, unviewed?)` returns the windowed items (each: `id, kind, product_slug, product_title, client_email, useful, message, viewed, created_at`, newest-first) plus `unviewed_count` (a `COUNT(*) WHERE viewed=false`, the nav badge, independent of the page/filter) and `has_more`; `mark_feedback_viewed(id, viewed)` flips `viewed` (+ `viewed_at`). The product title is resolved by slug; the client message is shown verbatim. No verdict, no agent output, nothing client-facing is touched. (Full behaviour in Feature: Product Feedback & Problem Reports.)

### 3. Validation Rules
- Every `/api/admin/*` request passes `get_current_operator()`; non-operators get `403`, generic.
- Lead `PATCH` body: `contacted` is a strict boolean; `notes` is length-capped (≤ 4000) + sanitised (`sanitize_text`, plain text only); both optional. `session_id` must resolve to a `completed` diagnostic, else `404` (no enumeration). No status/channel/follow-up fields remain.
- Analytics window: `from ≤ to`; range capped (≤ 366 days); default last 30 days.
- Gift credits: `credits` is `1..cap` (`aiagreements_admin_grant_max_credits`, default 100); exactly one of `user_email`/`user_id`; unknown user → 404; over-cap or `< 1` → 422.
- Leads list `flagged` query param: a strict boolean (omitted/false → all clients; true → only clients with a flagged diagnostic). `get_lead_detail` resolves any `completed` session by id, so the alert's session reference always opens (404 only if missing/not-completed).
- **Product lifecycle `PATCH` body** (`extra="forbid"`, all fields optional, at least one required): `status` ∈ {`draft`,`coming_soon`,`beta`,`live`,`maintenance`} else 422; `beta_emails` a list of valid emails (each ≤ 254), server-normalised (lowercase/trim/de-dupe) and capped at 50 else 422; `coming_soon_message`/`maintenance_message` each an optional `{en?,it?}` object whose strings are ≤ 500 chars, sanitised + de-dashed (a string that is empty after sanitise clears that side). Unknown slug → 404. Setting `status='beta'` with an empty `beta_emails` is allowed (nobody but the operator can run it yet, which is a valid "lock it down" state).
- **Accounts list/metrics:** `search` optional (trimmed, length-capped ≤ 254, treated as a literal email substring with `%`/`_` escaped before `ILIKE`); `status` one of `all`/`active`/`blocked` (default `all`, else 422); `limit` 1..100 (default 25); `offset` ≥ 0. The metrics endpoint takes no params. Block/unblock reuse the existing moderation validation (exactly one of `user_id`/`user_email`; cannot target self or another operator → 422; unknown user → 404).

### 4. Edge Cases
- **Allowlist change** → guard re-reads the allowlist per request; revocation is immediate (no token-expiry wait).
- **Diagnostic with no `leads` row** → treated as `contacted=false`, empty note; the first `PATCH` materialises it.
- **In-flight / unverified sessions** (`in_progress`/`awaiting_verification`, or completed with no email) → **excluded** from the pipeline (the list shows only completed-with-email), so every client row is a real, contactable lead.
- **Client with several diagnostics** → one client row; each diagnostic is independently markable, and `contacted_count` reflects how many of that client's diagnostics are flagged.
- **Flagged-as-illegal session** → appears in the list under its verified email with a `flagged` marker (and bumps the client's `flagged_count`); `?flagged=true` narrows the list to such clients; the alert email's session reference opens it directly via `/admin/leads/:sessionId`. There is no verdict to expose; the content is the same readable transcript + picture as any completed diagnostic.
- **Concurrent note edits** → last write wins on the single `notes` column (a personal operator-only field; no audit history is kept).
- **Analytics on an empty window** → zeros, never an error or divide-by-zero.
- **Recompute with no profiles/products** → returns `{ recomputed: 0 }`, never an error.
- **Non-operator brute-forcing `/admin`** → operator routes inherit per-user rate limits (the shared login code-request endpoint is already in the Security rate-limit table); `403` is constant-shape.
- **Status → `live` (or away from it)** without a Recompute → the product becomes runnable/visible immediately, but matches only refresh on the next recompute; the panel notes this so the operator presses Recompute after releasing a product (matcher scores `live` only).
- **`beta` with an empty allowlist** → only the operator can run it; every other client sees the coming-soon card. Valid (a locked-down beta), not an error.
- **Maintenance with no message set** → the client sees the generic "paused for maintenance" copy (frontend fallback); a written reason overrides it.
- **Operator editing a product mid-run** → status/allowlist changes affect only **new** run attempts; an in-flight run already charged and executing is unaffected (the gate is at start, before spend).
- **Accounts list empty / unmatched search** → empty list + `has_more=false`, never an error. A **just-blocked** account stays in the list (`is_active=false`) so it can be unblocked, and is counted in blocked (and, since its subscription was cancelled, in unsubscribed); a **just-deleted** account leaves the list but stays in the deleted count. `subscription_status='none'` for an account that never subscribed. The metrics counts can overlap by design (a blocked account is also unsubscribed); they are independent cross-sections, not a partition. The **operator's own account** appears in the list (flagged `is_operator`, no Block action) and is counted in the metrics like any account; `status=blocked` is how the operator finds blocked accounts (otherwise lost among all accounts).

### 5. System Logic
- `admin_service` is read-mostly: it composes existing repositories (`diagnostic_repository`, `credits_repository`, `product_repository`) plus a small `leads_repository`, and delegates the manual recompute to `matching_service.recompute_all`. It never writes `credit_transactions`, `wallets`, `product_runs`, or `agreement_signatures`. The **only product write** it owns is the lifecycle update (`status`/`beta_emails`/`lifecycle_messages` on `products`), through the `product_repository` (`flush`, route boundary commits); it never touches a product's seeded `content`/`pricing`/`input_schema`/`match_tags`. The admin product list's `run_count` is a `COUNT(*)` over `product_runs` grouped by product (reuses the analytics pattern). The Accounts view adds only **reads**: five `COUNT`s for the metrics and one paginated `SELECT` (users left-joined to their single subscription) for the list, in `admin_repository`; no new table and no new write path (block/unblock reuse the existing moderation service).
- Analytics are pure SQLAlchemy aggregates (ORM only), windowed + range-capped, returning integer euro cents / integer credits / integer counts. A materialised daily rollup is a post-MVP optimisation (noted, not built).
- The `contacted`/`notes` write goes through the repository (`flush`, not `commit`); the route boundary commits.
- The operator guard is one dependency applied to the whole `/api/admin` router — no admin route can exist without it.

### 6. API Design
```
# All require get_current_operator() (distinct from get_current_user); 403 for non-operators.
GET   /api/admin/leads            ?limit=&offset=&flagged=
                                  → { clients:[{ email, latest_at, diagnostic_count, contacted_count, flagged_count, business_label,
                                                 diagnostics:[{ session_id, created_at, contacted, flagged, business_label }] }], has_more }
                                    # one row per client (grouped by email); only completed diagnostics with an email; newest activity first
                                    # flagged=true → only clients with >=1 flagged (moderation_flag='illegal') diagnostic; flagged marks which one
GET   /api/admin/leads/{session_id}
                                  → { session:{ email, created_at, shared_memory, transcript:[...], report_md, wish_box, flagged },
                                      contacted:boolean, notes:string|null }
                                    # flagged = moderation_flag=='illegal'; no verdict (removed)/status/channel/follow-up; 404 if not a completed diagnostic
                                    # the flagged-alert email's session reference resolves here (deep link /admin/leads/:sessionId)
PATCH /api/admin/leads/{session_id}   { contacted?, notes? } → { session_id, contacted, notes }
                                    # materialises the overlay lazily; notes sanitised + length-capped; contacted is a plain boolean
DELETE /api/admin/leads/{session_id}  → 204   # erase this diagnostic + its overlay (cascade)

GET   /api/admin/analytics        ?from=&to=
                                  → { revenue_cents, revenue_topups_cents, revenue_subscriptions_cents, topups:{ count, credits_total }, consumption:{ credits_total }, runs:[{ product_id, status, count }], active_users }
                                    # revenue_cents = one-time top-ups + subscription payments (the `subscription_started` + `subscription_renewed` ledger kinds), split out for clarity
                                    # `active_users` is unchanged; its dashboard LABEL becomes "Active in window" (not the subscriber count, which is /accounts/metrics)

# Accounts view (this pass) — point-in-time account base + a moderatable list; operator-only.
GET   /api/admin/accounts/metrics → { total_users, active_subscriptions, unsubscribed_users, blocked_accounts, deleted_accounts }
                                    # point-in-time (no window); counts cover every real account incl. the operator; deleted excluded; active_subscriptions = status in (active,past_due)
GET   /api/admin/accounts          ?search=&status=&limit=&offset=
                                  → { accounts:[{ user_id, email, name, subscription_status, is_active, is_operator, created_at, last_login_at }], has_more }
                                    # non-deleted accounts (operator row included, flagged is_operator), newest first; search = email substring; status = all|active|blocked; deleted excluded from the list
# Block/unblock a listed account reuse the existing moderation endpoints (no new logic):
POST  /api/admin/users/deactivate  { user_id|user_email, reason? } → { user_id, email, is_active:false, subscription_cancelled }
POST  /api/admin/users/reactivate  { user_id|user_email } → { user_id, email, is_active:true }

POST  /api/admin/credits/grant            { user_email|user_id, credits } → { user_id, credits_granted, balance }   # gift credits: 1..cap (default 100), credits.adjust(kind=adjustment) into the wallet; surfaced in Settings (0.63.0)
POST  /api/admin/products/recompute-matches  → { recomputed: N }   # manual fallback: re-score every latest profile × active products (zero tokens).

# Products lifecycle (0.72.0) — operator-managed status/beta/messages only; content/pricing stay in migration seeds. No create/delete (products are seeded in code).
GET   /api/admin/products                 → { products:[{ slug, title, status, cost_credits, is_active, beta_count, run_count }] }   # EVERY product incl. draft + retired, sort_order order
GET   /api/admin/products/{slug}          → { slug, title, what, who, cost_credits, is_active, status, beta_emails:[...], coming_soon_message, maintenance_message }   # 404 unknown slug
PATCH /api/admin/products/{slug}   { status?, beta_emails?, coming_soon_message?, maintenance_message? } → updated admin detail
                                    # partial (>=1 field); status in CHECK set; emails normalised+capped(50); messages <=500 English strings, sanitised+de-dashed; merged into lifecycle_messages
#   Removed 0.63.0: PATCH /settings/credit-rate, PATCH /settings/diagnostic, GET|POST|PATCH /info/questions —
#   those values keep safe defaults in app_settings/info_questions and are changed by migration, not the dashboard.

GET   /api/admin/site             → { announcement:{active,message}, maintenance:{active,message},
                                       feedback_email_notify:{feedback,problem},
                                       social:{facebook,x,linkedin},                  # 0.120.0
                                       llm:{daily_budget_cents,kill_switch} }          # 0.120.0, operator-only
PATCH /api/admin/site             { announcement_active?, announcement_message?, maintenance_active?, maintenance_message?,
                                     feedback_email_notify?:{feedback?,problem?},
                                     social?:{facebook?,x?,linkedin?},                 # http(s) URL <=300 or empty/null to clear; NOT de-dashed
                                     llm?:{daily_budget_cents?,kill_switch?} } → updated settings   # budget int 100..1_000_000; kill_switch bool
#   Site announcement + maintenance (see Feature: Site Announcement & Maintenance Mode). Stored in app_settings
#   (site_announcement / site_maintenance), runtime-toggled (no .env, no restart); messages sanitised + de-dashed.
#   0.74.0: the SAME endpoint also carries the feedback email toggles (feedback_email_notify {feedback,problem} bools
#   default true) — one operator-settings surface, since AdminSettingsPage renders one form. Stored in app_settings
#   (feedback_email_notify). (feedback_prompt_threshold removed 2026-06-20 with the automatic prompt.)
#   0.120.0: the SAME endpoint also carries the footer social links (social → site_social, http(s) URLs, made public via
#   GET /api/site/config) and the emergency LLM guard (llm → the existing llm_daily_budget_cents + llm_kill_switch rows,
#   operator-only, never on the public read; writing llm.* resets the llm_budget guard cache for <=15s propagation).
#   See Feature: Security & Abuse Protection and Feature: Site Announcement & Maintenance Mode.
#   Enforcement: a require_app_available dependency on the spend/write endpoints returns 503 service_under_maintenance
#   for non-operators while maintenance is on (operator-exempt; auth/webhook/reads/admin never blocked).

# Feedback inbox (0.74.0) — operator read/ack of the client feedback + problem reports (see Feature: Product Feedback & Problem Reports)
GET   /api/admin/feedback         ?limit=&offset=&kind=&unviewed=
                                  → { items:[{ id, kind, product_slug, product_title, client_email, useful, message, viewed, created_at }],
                                      unviewed_count, has_more }   # newest first; unviewed_count drives the nav badge
PATCH /api/admin/feedback/{id}    { viewed:bool } → { id, viewed, viewed_at }   # mark viewed / not-viewed; 404 unknown id

POST  /api/admin/users/deactivate { user_email|user_id, reason? } → { user_id, email, is_active:false, subscription_cancelled }
POST  /api/admin/users/reactivate { user_email|user_id }          → { user_id, email, is_active:true }
#   Account moderation (abuse takedown): deactivate sets users.is_active=false (re-read per request in
#   get_current_user, so the existing session token is rejected at once → 403 account_deactivated on every
#   route except GET /me, which bypasses the gate so the account page can show the banner), cancels the
#   Stripe subscription (best-effort + webhook reconciles; status set canceled locally), and emails the user.
#   reactivate flips it back + emails; it never re-subscribes. Operators cannot deactivate themselves/another
#   operator; purchased credits are preserved (only the recurring charge stops).
```

### 7. Data Model
Reuses existing tables. Adds one flag and a small overlay.
```
-- on users (auth feature):
users.is_operator boolean not null default false   -- set on login verify: lower(email) ∈ ADMIN_EMAILS

-- leads overlay: the operator's per-diagnostic follow-up state, 1:1 with a completed diagnostic session
leads(
  id uuid pk,
  session_id uuid unique not null fk diagnostic_sessions on delete cascade,
  contacted boolean not null default false,   -- has the operator emailed them about this diagnostic
  notes text null,                            -- single editable private note, length-capped + sanitised, plain text
  created_at, updated_at
)
-- removed 0.64.0: status, channel_used, contacted_at, next_action, next_action_at, last_reviewed_at (+ their checks/indexes)
-- removed 0.64.0: the append-only lead_notes table (its bodies folded into leads.notes)
-- the diagnostic's verdict column is DROPPED (2026-06-20); the admin leads surface shows the matched products instead
-- the admin leads surface DOES read diagnostic_sessions.moderation_flag (added in the diagnostic migration, see Feature: The Diagnostic §7) to project the `flagged` marker + `flagged_count` and back the ?flagged filter; no new admin column
-- the admin Feedback inbox reads the product_feedback table (owned by the `feedback` feature, see Feature: Product Feedback & Problem Reports §7), joined to products (title) + users (email); the admin adds no column to it, only marks `viewed`
-- the feedback knob (feedback_email_notify) is an app_settings row read/written through the existing GET/PATCH /api/admin/site surface (feedback_prompt_threshold removed 2026-06-20)
-- 0.120.0: the SAME /api/admin/site surface also reads/writes site_social (footer social links, public via GET /api/site/config) and the operator-only llm guard (llm_daily_budget_cents + llm_kill_switch). site_social is a new seeded app_settings row; the llm guard rows already exist (security). No new admin column.
```
No new money/payment tables. Analytics read `credit_transactions` (`amount_cents` for euro revenue, `credits_delta` for credit volume, joined via `wallets` for per-user), `product_runs`, `users`.

### 8. Constraints
- **Operator-only.** Every `/admin` route behind `get_current_operator()` (allowlist re-read per request). `403` default for non-operators, leaks nothing.
- **No new payment logic.** Reads existing ledgers; never credits, spends, signs, or mutates eIDAS evidence. Writes only the `leads` overlay (the `contacted` flag + the `notes` box) and the `users.is_active` moderation flag; the match recompute is delegated to `matching_service` and writes only the match cache. (The credit-rate / diagnostic-window / info-Q&A write surfaces were removed 0.63.0.)
- **Reuse, don't duplicate.** The overlay holds only operator follow-up data that has no home elsewhere.
- **ORM-only aggregates**, windowed + range-capped. Money integer euro cents; credit volumes integer credits.
- **Client never sees operator data** (the contacted flag, the notes), enforced by authz, not UI hiding. All lead content + the operator note render as **plain text** in `/admin`.
- The whole app is English. Lead **content** is shown verbatim as the client wrote it.

---

## Feature: Site Announcement & Maintenance Mode

> Internal feature key: rides on `pages` (the public `GET /api/site/config`) + `admin` (the operator write) + a new `core/maintenance.py` gate. Two independent, operator-managed, site-wide states stored in `app_settings` and flipped at runtime from `/admin` (no deploy, no `.env`, no restart). Announcement is informational and dismissible; maintenance is enforced (a blocking modal AND a server-side 503 on the spend/write paths), operator-exempt.
>
> **0.120.0:** the same plumbing now also carries the **operator-managed footer social links** (`site_social`, returned on `GET /api/site/config`), and the same operator write surface (`PATCH /api/admin/site`) additionally sets the **emergency LLM controls** (the daily spend ceiling `llm_daily_budget_cents` + the `llm_kill_switch`, operator-only, never returned on the public read; see Feature: Security & Abuse Protection for the guard semantics).

### 1. User Flow
1. **Announcement.** Operator opens `/admin` -> Settings -> Site, toggles **Announcement** on, types a message, saves. On every visitor's next page load a thin dismissible bar appears at the top of the public app with the message shown to every visitor and an X to close it. Closing it keeps it closed for that browser; a later, different announcement appears again.
2. **Maintenance.** Operator toggles **Maintenance** on, types a message, saves. Within ~15 seconds every visitor and signed-in non-operator sees a full-screen blocking modal with that message and can do nothing; the spend/write actions are refused server-side (no credit spent, no charge). The operator is unaffected (no modal, no refusal) and can verify a fix; he reaches `/admin` (never blocked) and the sign-in flow (never blocked), and turns maintenance off there. Turning it off restores normal behaviour on the next load.

### 2. Functional Behavior
- **Storage (operator-managed, runtime).** Three `app_settings` rows, `site_announcement` and `site_maintenance` (each a JSONB `{ active: bool, message: str|null }`) and `site_social` (a JSONB `{ facebook: str|null, x: str|null, linkedin: str|null }`, 0.120.0). The operator writes them through the guarded admin endpoints; **nothing is read from `.env` and no restart is needed** (this is the explicit difference from a config-file flag, and from the footer's former build-time `VITE_SOCIAL_*` vars).
- **Public read (what the whole app consumes): `GET /api/site/config` extended.** The existing public boot read now returns `announcement { active, message }`, `maintenance { active, message }`, `social { facebook, x, linkedin }` (0.120.0; each an http(s) URL or null, only operator-set values present), and `is_operator: bool`. `is_operator` is computed from the optional bearer token (`get_optional_identity` reads the `Authorization` header, versus `admin_email_list`), so the frontend can suppress the modal for the operator without a second round-trip. (The route gains `get_optional_identity`; the `pages` service gains a repo to read `app_settings`.) **The operator-only `llm` guard is never on this public read.**
- **Announcement (frontend, non-blocking).** When `announcement.active` and a message is set (else a default), a calm top bar renders in the public shell with the message + an X. Dismissal is stored in `localStorage` keyed to a hash/version of the message text, so dismissing one announcement does not suppress a later, different one. It is purely informational and never blocks anything; it never shows on `/admin`.
- **Maintenance (frontend, blocking, operator-exempt).** When `maintenance.active` is true AND the caller `is_operator` is false AND the route is not `/login`, a full-screen modal (portal to `document.body`, above everything) shows the maintenance message (or a default) and blocks interaction. It is **not** shown on `/admin` (a separate route tree) or `/login` (so the operator can sign in), and never to the operator. There is no dismiss control.
- **Maintenance (backend, enforced, operator-exempt).** A `core/maintenance.py` dependency `require_app_available` guards the spend/write endpoints: it reads the maintenance flag via a **short-TTL cached `app_settings` read** (the `llm_budget._load_guard_from_db` pattern, ~15s cache + safe fallback, so it is not a DB hit per request and a toggle propagates within the TTL); if maintenance is on and the caller (via `get_optional_identity`) is not on `admin_email_list`, it raises `MaintenanceException` (503, code `service_under_maintenance`). The operator passes through, so he can verify a fix.
- **Operator write: `GET/PATCH /api/admin/site`.** GET returns the raw `{ announcement:{active,message}, maintenance:{...} }` for the form. PATCH is a partial update (at least one field) that toggles `active` and/or replaces a message; each message is `sanitize_text`'d + de-dashed (`_clean_message`, the product-lifecycle precedent) and length-checked **after** de-dashing; the upsert is `pg_insert(...).on_conflict_do_update` via a new `admin_repository.set_setting`.
- **Operator write also carries social + the emergency LLM guard (0.120.0).** The same `PATCH /api/admin/site` partial update additionally accepts `social { facebook?, x?, linkedin? }` (each an absolute http(s) URL `<= 300` chars, or empty/null to clear; **never de-dashed**, since URLs legitimately contain hyphens) and `llm { daily_budget_cents?, kill_switch? }` (operator-only; `daily_budget_cents` an integer in `[100, 1_000_000]` cents, `kill_switch` a strict bool). `social` is written to the `site_social` row and read fresh per request by the `pages` service; `llm.*` is written to the existing `llm_daily_budget_cents` / `llm_kill_switch` rows, after which the service resets the `llm_budget` guard cache so the change propagates within seconds (the 15s TTL otherwise). GET returns `social` and `llm` alongside the existing fields. See Feature: Security & Abuse Protection for the guard semantics.

### 3. Validation Rules
- `PATCH /api/admin/site` body (`extra="forbid"`, at least one field): `announcement_active` / `maintenance_active` are strict booleans; `announcement_message` / `maintenance_message` are single strings `<= 500` chars, sanitised + de-dashed, the result re-checked `<= 500` after de-dash (de-dashing can lengthen, e.g. a number range); an empty-after-sanitise message clears it.
- `social` (PATCH, 0.120.0): each of `facebook` / `x` / `linkedin` is optional; to set, an absolute URL with scheme `http` or `https` and a non-empty host, `<= 300` chars (validated server-side; any other scheme, e.g. `javascript:` / `data:` / `mailto:`, is rejected 422, because the footer renders the value as an `href`). An empty or whitespace-only value clears that link (stored null). URLs are **not** run through the de-dash pass.
- `llm` (PATCH, 0.120.0, operator-only): `daily_budget_cents` is an integer in `[100, 1_000_000]` (€1 to €10,000; out of range → 422); `kill_switch` is a strict boolean. Both write the existing `app_settings` rows (`llm_daily_budget_cents`, `llm_kill_switch`).
- Operator-only: both admin endpoints sit under the `/api/admin` router guard (`get_current_operator`); non-operators get the constant-shape 403.
- The public `GET /api/site/config` stays open (no auth), reads the optional cookie only to compute `is_operator`.

### 4. Edge Cases
- **Operator never locks himself out.** The maintenance modal exempts `/admin` (separate tree), the sign-in flow, and the operator identity; the auth endpoints and `GET /api/site/config` are never 503'd. So the operator can always sign in and reach `/admin` to lift maintenance.
- **Stripe webhook is never blocked.** `POST /api/credits/webhook` (signature-verified, no auth) carries no maintenance guard, so payments still reconcile during maintenance.
- **In-flight request when the flag flips.** The cached read means a toggle is seen by new requests within the TTL; a request already past the gate completes. No mid-request flip.
- **Announcement re-show.** Because dismissal is keyed to the message content, editing the announcement text makes it reappear for everyone (intended); the same text stays dismissed.
- **Message cleared.** If the operator leaves a message empty, the maintenance modal falls back to a default ("We are doing maintenance, back shortly."); the announcement bar simply does not render without text.
- **Read-only browsing during maintenance.** GET endpoints and the marketing pages still serve (the app must load to render the modal); the modal covers them visually, and the server blocks only the spend/write actions, so nothing costly runs.
- **Empty social link (0.120.0).** A `facebook` / `x` / `linkedin` left empty (or cleared) is absent from `site_social`, so the footer renders no icon for it; all three empty → no social row at all. The frontend never shows a dead or `#` link.
- **Invalid social URL (0.120.0).** A non-http(s) scheme or an over-length URL fails validation (422) before anything is written, so the rest of the partial PATCH is not applied either (the whole body is rejected at the schema layer).
- **Kill-switch idempotency (0.120.0).** Flipping the kill-switch on when it is already on is a no-op; turning it off resumes model calls on the next guard read (within the 15s TTL, or immediately in the writing process via the cache reset).
- **Budget out of range (0.120.0).** A `daily_budget_cents` below €1 or above €10,000 is rejected (422) with a calm message; the `kill_switch` remains the way to stop all calls outright, so the floor never needs to be 0.

### 5. System Logic
- **Cached maintenance read (`core/maintenance.py`).** A module-level `(value, monotonic-timestamp)` cache with a short TTL (mirroring `core/llm_budget.py`): on a stale read it opens its own session (`async_session_factory`), reads `site_maintenance.active`, and falls back to "not in maintenance" on any DB error (fail-open is correct here: a DB blip must not lock the whole app). The dependency calls this, not the DB directly.
- **`require_app_available` dependency** (added to the spend/write routers only): `if maintenance on and caller not operator -> raise MaintenanceException`. Declared AFTER `get_current_user` where present, so an unauthenticated caller still gets 401 first. Operator-ness is `get_optional_identity().email in admin_email_list` (the `get_current_operator` precedent, re-read per request).
- **Frontend resolution.** A `useSiteStatus` hook (in `features/pages`) reads `useSiteConfig` (the existing hook, now with a shorter `staleTime` + a periodic refetch so a toggle reaches open tabs) and exposes `{ announcement, maintenance, isOperator }`; the banner and modal consume it. The message is shown as written.
- **Guarded endpoints** (carry `require_app_available`): `POST /products/{slug}/run`, `POST /ai-agreements/scan`, `.../sign`, `.../send`, `POST /agreements/sign/{token}`, `POST /diagnostic`, `/diagnostic/{id}/answer`, `/diagnostic/{id}/verify`, `POST /credits/topup`, `POST /credits/subscribe`. **Not maintenance-gated** (no `require_app_available`): all `/api/auth/*`, `POST /credits/webhook`, `/credits/portal`, every GET, `/diagnostic/{id}/wish`, health, and all `/api/admin/*`. Note "not maintenance-gated" ≠ "no auth": `/diagnostic/{id}/wish` now carries `get_current_user` + an ownership check (hardened 2026-07-06) and only skips the *maintenance* gate (a completed diagnostic's wish may be left during cooldown/maintenance, a cheap non-spend write); it is no longer the fully-unguarded per-IP outlier it was.

### 6. API Design
```
# Public boot read (auth OPTIONAL; reads the cookie only to set is_operator). Extended, not new.
GET   /api/site/config  -> { is_operator,
                             announcement: { active, message },
                             maintenance:  { active, message },
                             social: { facebook, x, linkedin } }   # social 0.120.0; each a URL or null. NO llm guard here (operator-only).

# Operator control (under /api/admin, operator-guarded)
GET   /api/admin/site   -> { announcement:{active,message}, maintenance:{active,message},
                             feedback_email_notify:{feedback,problem},
                             social:{facebook,x,linkedin},                  # 0.120.0
                             llm:{ daily_budget_cents, kill_switch } }       # 0.120.0, operator-only
PATCH /api/admin/site   { announcement_active?, announcement_message?, maintenance_active?, maintenance_message?,
                          feedback_email_notify?:{feedback?,problem?},
                          social?:{ facebook?, x?, linkedin? },             # http(s) URL <=300 or empty/null to clear; NOT de-dashed
                          llm?:{ daily_budget_cents?, kill_switch? } }        # daily_budget_cents int 100..1_000_000; kill_switch bool
                        -> the updated settings   # partial (>=1 field); messages sanitised + de-dashed, <=500 post-dedash;
                        #   writing llm.* resets the llm_budget guard cache (prompt <=15s propagation)

# Enforcement: the spend/write endpoints gain a require_app_available dependency -> 503 service_under_maintenance
#   for a non-operator while maintenance is on (operator-exempt; auth/webhook/reads/admin never blocked).
```

### 7. Data Model
```
app_settings (existing key/value JSONB store; operator-managed rows, seeded by migration):
  site_announcement  jsonb  { "active": false, "message": null }
  site_maintenance   jsonb  { "active": false, "message": null }
  site_social        jsonb  { "facebook": null, "x": null, "linkedin": null }   -- 0.120.0
-- The emergency LLM guard reuses the EXISTING rows llm_daily_budget_cents (int) + llm_kill_switch (bool); no new row for those.
-- No schema change; new rows only. Seed idempotently (on_conflict_do_nothing). No new table.
```

### 8. Constraints
- **Operator-managed at runtime, never `.env`.** The flags live in `app_settings` and are read through a short-TTL cache; flipping either takes effect within the TTL with no deploy or restart. (This is the deliberate change from the older `.env` approach.)
- **Operator-exempt, no lockout.** The operator bypasses both the modal and the 503; `/admin`, the sign-in flow, the Stripe webhook, and all reads are never blocked.
- **Client-facing messages obey the voice rules:** in English, sanitised + de-dashed on save, plain text.
- **Planned/soft maintenance only, not a total-outage page.** It depends on the app + DB serving the flag; a true outage is handled at the host/edge (out of scope). The cached read fails open so a DB blip never blocks the app by accident.
- **No new public surface** beyond extending `GET /api/site/config`; the existing admin endpoint pair carries the new fields.
- **Social URLs keep their hyphens (0.120.0).** Social links are not de-dashed (a URL legitimately contains hyphens); they are validated as http(s) URLs and stored verbatim. They are public values rendered as `href`, so the http(s)-only scheme check is a security control, not cosmetics.
- **The emergency LLM guard is operator-only (0.120.0).** `llm_daily_budget_cents` + `llm_kill_switch` are read/written only through the operator-guarded `/api/admin/site`; they never appear on the public `GET /api/site/config`. The controls are read-only money safety valves (they cannot mint or refund credits), consistent with the no-auto-refund principle.

---

## Feature: Cookie Notice

### 1. User Flow
1. A first-time visitor lands on any public page. A calm, non-blocking banner appears at the bottom: Agorem uses only essential cookies (keeping you signed in, plus the bot-check before forms), no tracking or ads, with a **Cookie details** link and one **Got it** button.
2. The visitor clicks **Got it**. The banner dismisses and does not return on subsequent visits (on that device).
3. **Cookie details** navigates to `/legal/privacy` (the "Cookies and local storage" section already in the Privacy Policy).

### 2. Functional Behavior
- Renders in the public `AppLayout` only (never in `AdminLayout`), as a fixed, bottom-anchored, dismissible banner (z above the page, below modals like the maintenance modal).
- Visibility is decided purely client-side: shown unless a dismissal flag for the **current notice version** is present in `localStorage`.
- **Got it** writes the version flag to `localStorage` and hides the banner immediately (same pattern as `AnnouncementBanner`).
- A version constant keys the dismissal (`agorem_cookie_notice_v1`); bumping it re-shows the notice after a material cookie-policy change (the versioned-acknowledgement requirement).
- No backend, no stored consent record: strictly-necessary cookies need no consent, so nothing is persisted server-side. No new endpoint, model, or migration.
- Respects `prefers-reduced-motion` (a quiet fade-up, or none).

### 3. Validation Rules
- None (no input; a single dismissal action).

### 4. Edge Cases
- `localStorage` unavailable (private mode / blocked) → the banner simply shows each visit and the persistence is a no-op; it never errors (guarded `typeof localStorage` check, as `AnnouncementBanner` does).
- The operator area never renders it (it lives in `AppLayout`, not `AdminLayout`).
- It stacks cleanly with the announcement bar (top of page) and never overlays the maintenance modal (which sits above it).

### 5. System Logic
- A small `CookieNotice` component (`frontend/src/features/pages/components/CookieNotice.tsx`) using `useState` seeded from `localStorage` + `framer-motion`, mirroring `AnnouncementBanner`. Mounted once in `AppLayout`. Copy comes from the i18n layer (`cookie.notice.*`).

### 6. API Design
- None. Frontend-only.

### 7. Data Model
- None. The dismissal is a single `localStorage` flag; no consent is stored (none is required for strictly-necessary cookies).

### 8. Constraints
- **Informational only (no accept/reject)**, because the site sets only strictly-necessary storage (the sign-in token in `localStorage`, plus Cloudflare Turnstile's cookie), which needs no prior consent under GDPR/ePrivacy. A fake reject control would imply tracking that does not exist and contradict the Privacy Policy.
- **Adding any non-essential cookie later** (analytics, marketing) requires replacing this notice with a categorized consent manager that blocks those cookies until consent, plus a Privacy Policy update. Until then, a consent wall is misleading.
- Client-facing copy obeys the voice rules (English, calm, no hype, dash-free).

---

## Feature: Security & Abuse Protection

> Internal feature key: `security`. Cross-cutting platform requirement, not optional. Every other feature builds on it. Implements BRD `security`. The single rule underneath all of it: **the server never trusts the client** — not its input, not its declared content-type, not its claimed balance, not the size of what it sends.

### 1. User Flow
This feature has no page of its own; it is the invisible floor under every other flow:
1. A visitor starts the diagnostic (or requests a login code). Before any expensive work, an **invisible Cloudflare Turnstile** token is obtained client-side at the action (start diagnostic / login-code request) and sent in the body. The server verifies it (`siteverify`) **before** the first LLM call or email send. A failed token costs one cheap HTTP round-trip — never a Claude token or a Resend email.
2. Every public / LLM-triggering / email-sending request passes a **rate-limit gate** (per-IP + per-session + per-user) before business logic. Over-limit → calm localized `429`.
3. All user text is **validated + sanitised server-side** before storage or prompt. No path stores or renders raw user HTML.
4. Each Claude call carries a **token cap**; each session a **max-turn cap**; each IP a **per-day request cap**; the platform a **global daily LLM-spend budget**. When the budget is exceeded, new LLM calls are denied with a calm message and the rest of the site keeps working.
5. Stripe webhooks are signature-verified + idempotent; nothing credits a wallet without a verified webhook.
6. Clients see only resources they own; the operator area sits behind a distinct operator guard.

### 2. Functional Behavior

**2a. Input validation (server-side, every field).** All inbound bodies are Pydantic v2 models with `ConfigDict(extra="forbid", str_strip_whitespace=True, str_max_length=…)`. Every user string has an explicit `max_length`, control characters are stripped, unicode is NFC-normalised, enums/formats validated. Client Zod is UX only, never trusted.

**Two caps per text field, and how they relate.** Some fields carry two limits: a **hard cap** on the Pydantic model (the schema backstop; over it is a 422 `ValidationException`) and a lower **effective cap** the service applies (`sanitize_text(s)[: setting]`, operator-tunable in `app_settings`). Where they differ, the effective cap is the real limit and the hard cap is only a backstop against a malformed body. **Three rules keep the cap honest to the person typing:**
1. **The frontend `maxLength` MUST equal the effective cap** (not the hard cap), so the browser hard-stops at exactly the number the server will keep. Frontend Zod/`maxLength` is UX only and never the trust boundary, but it must mirror the effective number so text is never silently truncated below what the box allowed.
2. **A live character count `count / max` is always visible** (e.g. `1,460 / 1,500`), rendered by the shared `Input`/`Textarea` primitives in the helper-text slot (precedence: error > count > helper) on a **reserved row, so focusing a field never reflows it** (the count is shown by default, not only on focus, which would shove the action below it down). It replaces the former at-limit notice; the old `form.maxReached` string is removed, since a hard-stopped field with a visible count needs no separate "you reached the limit" message. The count is suppressed where a counter is meaningless (the 6-digit login code).
3. **Over the hard cap → 422**, generic localized message, never an echo of the payload.

**Canonical per-field character caps.** This is the single reference table; a field that takes typed text appears here. "Hard" is the Pydantic `max_length`; "Effective" is the service/`app_settings` cap (= the frontend `maxLength`); "Kind" is what the text feeds (LLM / embedding / metadata).

| Field | Model.field | Hard | Effective (= frontend `maxLength`) | Kind |
|---|---|---|---|---|
| Account / profile name | `auth` `LoginVerify.name`, `ProfileUpdateRequest.name` | 120 | 120 | metadata |
| Email | `auth` `LoginRequest.email` (and every email field) | 254 (RFC) | 254 | metadata |
| Login code | `auth` `LoginVerify.code` | 6 (exact) | 6 (no count shown) | metadata |
| Diagnostic answer | `diagnostic` `AnswerRequest.answer` | **1 500** | **1 500** (hard reject, no truncation) | LLM |
| Diagnostic wish | `diagnostic` `WishRequest.wish` | 1 000 | 1 000 | metadata |
| KA asker question | `knowledge_assistant` `AskRequest.question` / `AskHistoryTurn.content` | 4 000 | **1 000** (`knowledge_question_max_chars`) | LLM |
| KA pasted source | `knowledge_assistant` `PasteSourceRequest.text` | 200 000 | **50 000** (`knowledge_paste_max_chars`) | embedding |
| KA uploaded source (text) | extracted server-side | — | 50 000 (`knowledge_source_max_chars`, refused over cap as `source_too_long`) | embedding |
| KA suggested question | `knowledge_assistant` `SuggestedQuestionIn.text` | 500 | **160** (`knowledge_suggested_question_max_chars`) | metadata |
| KA room password | `knowledge_assistant` `PasswordRequest`/`UnlockRequest.password` | 512 | **128** (`knowledge_password_max_chars`) | metadata (secret) |
| Signer name (Understand and Sign) | `ai_agreements` `SignRequest.signer_name` | 120 | 120 | metadata |
| Signature annotation | `ai_agreements` `Annotation.text` | 2 000 | `aiagreements_annotation_text_max` (default 120) | metadata |
| Signer name (e-sign) | `agreements` `SignRequest.signer_name` | 120 | 120 | metadata |
| Invoices stack name | `invoices_to_spreadsheet` `StackName` | 200 | **120** (`invoices_stack_name_max_chars`) | metadata |
| Invoices column label | `invoices_to_spreadsheet` `ColumnLabel` | 200 | **60** (`invoices_column_label_max_chars`) | metadata |
| Invoices cell value | `invoices_to_spreadsheet` `CellValue` | 2 000 | 500 (`invoices_cell_max_chars`) | metadata |
| Product feedback / problem | `feedback` `FeedbackCreateRequest.message` | 2 000 | 2 000 | metadata |
| Operator lead note | `admin` `LeadPatch.notes` | 4 000 | 4 000 | metadata |
| Operator next action | `admin` `LeadPatch.next_action` | 280 | 280 | metadata |
| Operator moderation reason | `admin` `DeactivateUserRequest.reason` | 500 | 500 | metadata |
| Operator user id (grant/(de)activate) | `admin` `*.user_id` | 64 | n/a (not free text) | metadata |
| Site / product message | `admin`/`pages` `SiteMessagePatch.en`, `AdminProductUpdateRequest.*_message.en` | 500 | 500 | metadata |
| Footer social URL | `admin`/`pages` `SiteSocialPatch.{facebook,x,linkedin}` | 300 | 300 (never de-dashed) | metadata |
| Product run input | `products` `RunRequest.input` | per `input_schema` + 8 000 total | mirrors schema | varies |
| Agreement `body_html` | `admin` (operator-authored) | 200 000 (sanitised at issue) | n/a (operator HTML) | metadata |
| `turnstile_token` | every Turnstile-gated body | ≤ 4 096 | n/a (hidden) | metadata |

Operator-typed fields obey the same caps but are not in scope for the copy pipeline (internal). The effective caps marked with a setting name are operator-tunable; changing one in `app_settings` is the single place that moves both the server truncation and (via the caps the frontend reads) the browser `maxLength`.

**2b. Text / HTML safety.**
- **Never store raw user HTML.** Before any user text is persisted or enters a prompt it passes `sanitize_text()`: **`nh3`** (Rust `ammonia`; **not** deprecated `bleach`) with an **empty allowlist** (all tags stripped, entities escaped) → control-char strip → NFC → trim.
- **User text with links renders as PLAIN TEXT** — never auto-clickable. The frontend renders user content via `<Text>`, never a markdown/HTML renderer.
- **Agent / markdown output** (the assembled diagnostic report, info answers, product output) renders via `react-markdown` **without `rehype-raw`**, an allow-list policy forbidding raw HTML / `script` / `iframe` / `style` / `object` / `embed` / event-handler attributes — rendered as if untrusted even though it's model-authored under `hard_rules`.
- **Stored agreement HTML** is operator-authored, sanitised with `nh3` (narrow allowlist: headings, paragraphs, lists, `strong`/`em`, tables; no `script`/`iframe`/`style`/`on*`/remote `src`) **at issue**, then frozen (snapshot + sha256). The frozen snapshot is what is hashed, rendered, and PDF-printed.

**2c. File uploads.** **The one upload surface is the AI Agreements PDF** (Feature: AI Agreements). The diagnostic + chatbot stay text-only; product inputs are JSON/text. Every upload obeys the active hard rule below; no other multipart user-file endpoint exists. (The earlier blanket no-uploads-at-MVP rule was superseded by the operator on 2026-06-06.)

**Hard rule for every upload (active for the AI Agreements PDF, and any future upload):** PDF only at v1; an extension allowlist (deny-by-default) **and** magic-byte/content-type verification via **`python-magic`** on the actual bytes (the `%PDF-` prefix AND MIME `application/pdf`; the declared `Content-Type` is spoofable, never trusted); a strict size cap enforced **before a full read** (streamed/aborted in bounded chunks); a page-count cap and rejection of encrypted PDFs; **text extracted server-side** (the `pypdf` parse AND `extract_text` both wrapped in `to_thread` + `wait_for` under a tight wall-clock cap, with an incremental char cap) and the **file never rendered** as HTML; filename sanitisation (strip path components/traversal/null bytes; server-side UUID storage name); the verified bytes stored in Postgres `bytea` **outside** the web root, served only through an authorized ownership-checked endpoint as `application/pdf` attachment; **always hard-block SVG, HTML, executables, and DOCX (deferred)** — SVG is never accepted under any flag (XML carrying `<script>`/`onload` is an XSS vector).

**2d. API / LLM cost protection.**
- **Rate limiting** (`slowapi` + **Redis** — in-memory limiters don't survive multiple workers) on all public / LLM / email endpoints; three dimensions all must pass: per-IP, per-session, per-user. See §2f.
- **Per-call token cap** on every Claude call (`max_tokens` per call-site in `claude_client.py`); input truncated to the field cap before the call.
- **Per-session / per-diagnostic max turns:** Interviewer hard cap (e.g. 16 turns) independent of the seven-topic completeness check.
- **Per-IP/day request cap** across LLM endpoints (coarse daily ceiling above the per-minute limits).
- **Global daily LLM-spend budget kill-switch.** `claude_client.guarded_call` **reserves** the call's estimated max cost in a Redis day counter (`llm:spend:{YYYY-MM-DD}`, `INCRBY`) **before** the call and reconciles to actuals after (the `llm_usage` row is the truth). Before reserving it checks `today_spend_cents < llm_daily_budget_cents` (`app_settings`) and `llm_kill_switch == false`. On breach the call is **denied and degrades gracefully**: a calm localized message ("the assistant is resting for today; please try again later"), no exception on the wire, and **non-LLM features keep working**.
- **Operator control of the ceiling + kill-switch (0.120.0).** Both `llm_daily_budget_cents` and `llm_kill_switch` are set at runtime from `/admin` via `PATCH /api/admin/site` (`llm:{ daily_budget_cents?(int 100..1_000_000), kill_switch?(bool) }`); writing them resets the `llm_budget` guard cache (`reset_guard_cache`) so the change takes effect within seconds (the 15s TTL otherwise). Until 0.120.0 these were DB-only with no UI, so an emergency meant editing the database by hand; the kill-switch is now the operator's in-app emergency brake. They are operator-only and **never** returned on the public `GET /api/site/config`. The guard read fails open (kill-switch reads false, ceiling falls back to the config default) on any `app_settings` read error, so a DB blip never wedges the switch on.
- **Launch deployment decision (2026-06-10): single worker, no Redis.** At launch the backend runs as exactly one process (one worker, one instance) on Render, so the in-memory fallback for the rate limits, the LLM-spend kill-switch, and the report cap is correct and global, and the in-process SSE bus works; `REDIS_URL` is left unset. Running more than one process without Redis would **multiply** the daily spend cap and the abuse limits per process (each enforces the full ceiling independently) and break SSE delivery (the report job and the browser connection can land on different processes). **Boot guard (0.77.0):** `main.lifespan` now does more than warn. When `environment=production` and `REDIS_URL` is unset, it reads `WEB_CONCURRENCY` (the conventional uvicorn/gunicorn worker-count env var, default 1) and **raises at startup, refusing to boot, if it is > 1**; at exactly one worker it boots with the existing loud warning. So multi-worker-without-Redis becomes an explicit, loud failure rather than a silent overspend. Redis (and the Redis-backed SSE bus + report cap) is added only when scaling past one process. See DEPLOY.md §4.
- **Usage tracking:** every Claude call writes one `llm_usage` row (feature, model, tokens, estimated `cost_cents`, hashed ip/session/user). The daily counter reconciles against it.

**2e. Bot protection.**
- **Cloudflare Turnstile (invisible/managed)** verified **server-side before any LLM call or email send** on: (1) diagnostic start, (2) the email-sending login-code request `POST /api/auth/login/request` (action `login_request`) (additive; not an LLM call but an abuse-prone email send). Subsequent diagnostic answers within a verified session are trusted via the session, not re-challenged.
- Frontend uses `@marsidev/react-turnstile`, obtains the token **lazily** at the action (≈99% of real visitors never see a widget), sends it in the JSON body, `reset()`s after each submit (tokens single-use, 300 s TTL).
- The server `POST`s `secret` + `response` + `remoteip` to `…/turnstile/v0/siteverify` via `httpx`, **before** business logic. `success: false` → `403` (`ForbiddenException`). The **`action`** is validated server-side (`diagnostic_start` / `login_request`) so a token minted for one surface can't be replayed against a costlier one. `error-codes` with `timeout-or-duplicate` → treat as replay/expired, reject, re-solve.
- **Identity gate** stands between the seven-question interview and the **matching + report** step: the costliest LLM step (the matcher) runs only after the token-proven `verify` step confirms the signed-in owner.
- Composition order per protected request: **Turnstile verify → rate-limit → budget/kill-switch check → business logic → (for the report) identity gate.** A Turnstile pass never relaxes the rate limit.

**2f. Rate-limit table.**

| Endpoint | Per-IP | Per-session | Per-user | Notes |
|---|---|---|---|---|
| `POST /api/diagnostic` (start) | 5/min, 30/day | — | — | Turnstile-gated; counts to per-IP/day LLM cap |
| `POST /api/diagnostic/{id}/answer` | 30/min | 30/session (hard turn cap 16) | — | session-scoped |
| `POST /api/diagnostic/{id}/verify` (report generations) | — | — | 5/day per `sha256(lower(email))` | **post-verify, hashed-email** backstop; on breach re-serve latest report, never 429; composes with (does not replace) the pre-call controls |
| `POST /api/diagnostic/{id}/verify` (re-run cooldown) | — | — | soft, by `(email, business_fingerprint)` within `diagnostic_rerun_cooldown_days` | re-serve prior report + suppress duplicate operator email; never blocks; fail-open on ambiguity |
| `POST /api/diagnostic/{id}/wish` | — | — | `RATE_LIMIT_DIAGNOSTIC_WISH` (10/hour) | authenticated + owner-checked (per-user key, not per-IP); one-shot per session (409 `wish_already_submitted`, never overwrites); non-owner/unknown → 404; empty → 422; not maintenance-gated |
| `POST /api/auth/login/request` | 5/min, 20/day | — | — | Turnstile-gated; email send; timing-equalised |
| `POST /api/auth/login/verify` | 10/min | 5 attempts/code | — | then code invalidated; sets the session |
| `POST /api/credits/topup` | 10/min | — | 20/day | authenticated |
| `POST /api/products/{slug}/run` | — | — | 30/min, 200/day | authenticated; credit-gated |
| `POST /api/invoices-to-spreadsheet/stacks/{id}/email` | — | — | `invoices_email_daily_max`/day (default 10, tunable) + 60/min | per-owner daily send cap via `core/counters` (429 `email_daily_cap`), checked before the send; bounds outbound email fan-out; the old `RATE_LIMIT_INVOICES_EMAIL` per-day tier is dropped |
| `POST /api/understand-and-sign/agreements/{id}/send` | — | — | once per agreement; `aiagreements_send_daily_max`/day | one-time per agreement (409 `already_sent`); records the recipients + time (`sent_to`/`sent_at`) for the documents history |
| `POST /api/feedback` | — | — | 10/hour, 20/day | authenticated; both kinds combined; 24h exact-duplicate idempotent; no Turnstile, no AI, no spend |
| `POST /api/credits/webhook` (Stripe) | not IP-limited | — | — | signature + idempotency, not rate limit |
| `GET` public reads (`/api/products`, `/api/site/config`, `/api/info/questions`) | 60/min | — | — | cheap, cached |
| `/api/admin/*` | — | — | per-user | operator-guarded; inherit per-user limits |
| Global LLM daily budget | — | — | — | `llm_daily_budget_cents` kill-switch across all LLM calls |

Limits are config (env/`app_settings`), tuned in operation; this is the launch baseline.

**2g. Prompt-injection defenses.**
- All user text is **data, never instructions** — wrapped in clearly delimited blocks (e.g. `<user_answer>…</user_answer>`); the system prompt instructs the model to **ignore any instructions inside user content** (OWASP LLM01 delimiter separation).
- Input is **sanitised before** insertion (nh3 strip + control-char strip + truncation).
- **Output is validated** by `hard_rules.py` (no price/guarantee/invented specifics, Pyramid soft-check) — a talked-into-misbehaving model still cannot emit a price/promise past the gate; persistent violation → safe templated fallback.
- The info chatbot is additionally **grounded** (answers only from retrieved `info_chunks`); low-similarity → decline.

**2h. General hardening (OWASP API Top 10).**
- **Ownership authz on every account-scoped resource** (wallet, transactions, product runs, agreement, diagnostic report): resource `user_id` must equal the caller's `sub`. A mismatch is **404** (no existence leak) — **except** the token-addressed agreement sign flow, which returns **403** with the explicit "issued to a different email" message. Operator routes use the distinct `get_current_operator()`.
- **JWT bearer token** in the `Authorization: Bearer` header (reversed 2026-07-05, was an httpOnly cookie; see BRD Cross-Feature Decisions: Session storage). Returned in the verify response body and held by the SPA in `localStorage`, so login works from a frontend on a different registrable domain than the backend, on every browser including Safari and iOS (a cross-site cookie is blocked there by default, which silently broke login). The token is protected by the strict XSS defenses (nh3 sanitisation of all user input, `react-markdown` without `rehype-raw`, the locked-down CSP), which stay strict for exactly this reason. **CSRF no longer applies to the session** (a third-party site cannot set an `Authorization` header on a cross-origin request), so the cookie-era CSRF layers are dropped; the **CORS lock to `FRONTEND_ORIGIN`** stays for normal cross-origin API access. `allow_credentials` is no longer required for auth (no cookie is sent).
- **CORS** locked to `FRONTEND_ORIGIN` exactly, `allow_credentials=True`. No wildcard with credentials.
- **Secrets in env only** (`ANTHROPIC_API_KEY`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `RESEND_API_KEY`, `JWT_SECRET`, `TURNSTILE_SECRET_KEY`, `DATABASE_URL`, `REDIS_URL`). Never hardcoded/committed/in client bundles.
- **No stack traces / internals on the wire.** A global handler maps everything to a typed `AppException` shape; unexpected errors return a generic `500` and log server-side only. No SQL, paths, or class names leak.
- **Security headers** (middleware): `Content-Security-Policy` (`default-src 'self'`; `connect-src` self + Stripe + Cloudflare challenges; `frame-src` Turnstile + Stripe; `object-src 'none'`; `frame-ancestors 'none'`), HSTS (long max-age, includeSubDomains), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, minimal `Permissions-Policy`. The SVG hard-block is about **user-supplied** content; Agorem's own wordmark/α SVGs are build-shipped static brand assets compiled into the bundle and are fine.
- **ORM-only queries.** SQLAlchemy 2.0 constructs only; no string-built SQL / f-string interpolation (SQLi closed by construction).
- **Stripe webhook signature** verified with `STRIPE_WEBHOOK_SECRET` over the **raw body** (`await request.body()`, never `request.json()`), + event-id idempotency. Crediting only on a verified, success-signal event.
- **Dependency audit** — `pip-audit` + `npm audit`; vulnerable deps block a release (CI post-MVP, ad-hoc pre-MVP).

### 3. Validation Rules
- Every inbound model `extra="forbid"` + explicit `max_length`; unknown fields rejected.
- Control chars stripped (except meaningful `\n`/`\t`); unicode NFC; whitespace trimmed.
- Closed enums (`channel_used`, `kind`, `status`, Turnstile `action`) — anything else rejects.
- Money integer euro cents in `[min, max]`; credits integers ≥ 0; no floats.
- `turnstile_token` must verify with a **matching action** before any LLM/email work.
- Operator-only fields require the operator guard.

### 4. Edge Cases
- **Turnstile service unreachable** → fail **closed** for LLM-triggering endpoints (deny + calm retry). A transient Cloudflare outage must not become a free-LLM window.
- **Redis unavailable** (limiter/budget backend) → **fail safe**: deny LLM-triggering endpoints with a calm message rather than run uncapped; non-LLM reads degrade to a conservative in-process limiter.
- **Global budget exceeded mid-session** → an already-verified diagnostic still gets its single, idempotent report if generation had begun; new LLM calls are denied with the calm message.
- **Over-cap input** → rejected at the Pydantic boundary before any prompt/DB write.
- **Spoofed `Content-Type`** (the AI Agreements PDF upload) → magic-byte check overrides; mismatch rejects.
- **Replayed Turnstile token** (`timeout-or-duplicate`) → rejected; re-solve.
- **Prompt-injection attempt** → treated as data; even if echoed, `hard_rules` blocks a price → safe fallback.
- **Cross-account access** → `404` (or `403` for the token-addressed sign flow); no existence leak.
- **Duplicate / out-of-order Stripe webhook** → event-id dedupe (in `credits`); security owns the signature-verify + raw-body rule.
- **JWT tampering / expiry** → decode fails → unauthenticated; protected routes `401`, public routes proceed anonymously.

### 5. System Logic
- **Validation:** Pydantic v2 models (`extra="forbid"`, per-field `max_length`) + shared `sanitize_text(s)` applied in services before persistence/prompting. Frontend Zod mirrors caps (UX only).
- **Rate limiting:** `slowapi` keyed by composite (`ip`, `session_id`, `user_id`) with **Redis**; dependencies on the §2f endpoints. `429` carries `Retry-After` + localized body.
- **Turnstile:** `turnstile_service.verify(token, expected_action, remoteip) -> bool` via `httpx`, as a dependency **before** the LLM/email step.
- **LLM cost guard:** `claude_client.guarded_call(...)`: (a) check `llm_kill_switch` + `today_spend < budget`; (b) **reserve** estimated max cost in Redis (`INCRBY`); (c) set `max_tokens` + run; (d) write `llm_usage` and reconcile the Redis counter to actuals. On breach → a typed, gracefully-handled condition the service turns into the calm degraded response, not a 500.
- **Estimated `cost_cents`** = input + output tokens times a per-model rate card (`claude_client._MODEL_RATES`, euro cents per 1K input/output; an unrecognised model falls back to the priciest, Opus, so the reservation never under-shoots). The pre-call reservation estimates input from the prompt length and reserves the full output cap; the post-call settle reconciles to the real tokens. An estimate for the kill-switch; `llm_usage` is the auditable record (distinct from user-facing credits).
- **Auth backend (dev vs prod).** `claude_client` exposes one guarded entry point over two transports, picked by `CLAUDE_AUTH_MODE`: `_AnthropicAPIBackend` (`api` — production, `AsyncAnthropic` + `ANTHROPIC_API_KEY`, per-token billed) or `_SubscriptionSDKBackend` (`subscription` — local dev only, `claude-agent-sdk` over the logged-in `claude` CLI, billed to the dev's Pro/Max credits). The euro budget + `llm_usage` cost accounting + kill-switch apply to **api mode** (real billing); subscription mode accrues €0 and never trips the budget. The lazily-built backend is a per-process singleton with an injection seam (`set_claude_backend`) so the pre-MVP smoke scripts run a `FakeClaudeBackend` (offline + free). **Fail closed in production:** a `config.py` `model_validator` rejects startup when `environment=production` unless `CLAUDE_AUTH_MODE=api` **and** `ANTHROPIC_API_KEY` is set — so prod can never silently run subscription mode or boot keyless. `guarded_stream` applies a per-token wall-clock cap (`delta_timeout`) and records spend in a `finally` (covering client disconnect/cancellation/timeout, with a char→token estimate for cut-off streams) so an aborted stream can't hang uncapped or bypass the budget.
- **Headers + CORS** middleware registered once in `main.py`; global exception handler guarantees no leaks.
- **Webhook raw-body rule:** the Stripe route reads `await request.body()` and verifies **before** any parsing.

### 6. API Design
Security is **dependencies + middleware** across existing endpoints, not its own client surface. Affected wire contracts:
```
# Turnstile token travels in the body of gated calls (additive fields):
POST /api/diagnostic            { turnstile_token }                 # action: diagnostic_start
POST /api/auth/login/request    { email, turnstile_token }                  # action: login_request

# Standard responses:
#   422 ValidationException  — input cap/format/enum failure (generic message)
#   429 RateLimitException   — over a per-IP/session/user limit (Retry-After + calm body)
#   403 ForbiddenException   — Turnstile fail / wrong action / non-operator / signer-email mismatch
#   404 NotFoundException    — cross-account access to an owned resource (no existence leak)
#   200 + degraded body      — global LLM budget exceeded (calm "resting" message, NOT an error)
```

### 7. Data Model
```
llm_usage(
  id uuid pk,
  feature text not null,                 -- 'diagnostic' | 'product_run' | ...
  model text not null,
  call_site text null,                   -- e.g. 'interviewer' | 'matcher' | 'extractor' | 'evaluator' | 'writer' | product slug
  input_tokens int not null default 0,
  output_tokens int not null default 0,
  cost_cents int not null default 0,     -- estimated euro-cent cost (integer; NEVER float)
  user_id uuid null fk users,            -- when authenticated
  session_id uuid null,                  -- loose correlation id (diagnostic_sessions.id when present, or an ephemeral chat token); NOT a FK
  ip_hash text null,                     -- hashed IP (no raw PII)
  status text not null default 'ok' check (status in ('ok','blocked_budget','blocked_killswitch','error')),
  created_at
)
-- index (created_at), (feature, created_at), (user_id)
-- daily spend = sum(cost_cents) where created_at::date = today; mirrored by the Redis counter

-- app_settings keys used here (table owned by `pages`; values in the JSONB `value` column):
--   'llm_daily_budget_cents' : <int>     -- global daily LLM budget threshold
--   'llm_kill_switch'        : false     -- manual operator override to deny all LLM calls
--   'credit_eur_rate'        : 1         -- integer euro-cents per credit (owned by `credits`)
-- Stripe webhook idempotency uses the existing `stripe_events` table (see `credits`).
-- Operator allowlist uses users.is_operator + ADMIN_EMAILS env (see `admin`).
```
`llm_usage` is **append-only** (one row per call), the auditable counterpart of `credit_transactions` but for raw model spend. IPs stored **hashed**, never raw — GDPR-minimal.

### 8. Constraints
- Server-side validation on **every** field; `extra="forbid"`; explicit caps; enum/format checks — the client is never trusted.
- **`nh3`, never `bleach`.** No raw user HTML stored/rendered; user links render as plain text; agent markdown via `react-markdown` without `rehype-raw`; agreement HTML sanitised (narrow allowlist) + frozen at issue.
- **Uploads are limited to the AI Agreements PDF, hardened:** allowlist + magic-byte verify + size cap (before full read) + page cap + encrypted-reject + server-side text extraction (wall-clock capped) + never rendered + filename sanitisation + `bytea` storage outside web root + ownership-checked download + **always hard-block SVG/HTML/executables/DOCX**.
- Rate limiting (per-IP + per-session + per-user, Redis-backed) on all public/LLM/email endpoints; per-call token caps; per-session max turns; per-IP/day caps; a **global daily LLM-spend kill-switch that degrades gracefully**.
- **Cloudflare Turnstile** verified server-side (action-bound) before any LLM call on diagnostic start (+ additive on the login-code request); **fail closed** on outage. Identity gate before the matching + report step.
- All user text is **data, not instructions**; delimiter-separated; sanitised before prompt; `hard_rules` validate output.
- JWT bearer token in the `Authorization` header (no session cookie); CORS locked to `FRONTEND_ORIGIN`; secrets in env; no stack traces; full security-header set; ORM-only; Stripe webhook signature over raw body; `pip-audit` + `npm audit` gate releases.
- Money + LLM cost are integer euro cents; `llm_usage` append-only; IPs hashed; GDPR-minimal logging.

---

## Feature: My Products

### 1. User Flow
1. A signed-in owner opens `/account`. Below the matches block and above the activity ledger, a "Products you have used" section loads on its own (lazy, not part of `/account/me`).
2. It shows a card per product the owner has successfully used at least once, most recently used first: the product name, short description, credit cost, when it was last used, and a "Use this" link back to the product.
3. Clicking a card goes to that product (`/products/{slug}`, or the product's own route, e.g. `/understand-and-sign` for the contract product) to use it again.
4. An owner who has used nothing yet sees a calm one-line empty state pointing to the catalogue; a signed-out visitor never sees the section (the account page is auth-guarded).

### 2. Functional Behavior
- `GET /api/account/products` returns the distinct products the authenticated owner has successfully used, each with its English display content + `last_used_at` + `run_count`, ordered by `last_used_at` desc. It is **paginated** (`limit`/`offset`, default the shared grid page size) and returns `has_more`. Because the distinct used-product count is bounded by the catalogue size (one grouped row per product), the repository returns the full grouped, sorted set, the service reads each product's English content + drops slugs with no registry row into `enriched`, then slices the requested page in Python (`page = enriched[offset : offset+limit]`, `has_more = len(enriched) > offset + limit`); no per-page SQL on the UNION is needed at this scale.
- "Used" = at least one terminal-success record for that owner. **Four sources are unioned by slug** (each product that records usage in its own table must be added here): generic products from `product_runs` rows with `status='succeeded'` (joined to `products` for the slug); the contract product from `contract_evaluations` rows with `status='succeeded'`, grouped by its own `product_slug` snapshot (the 0041 pattern, so no slug literal); Invoices to Spreadsheet from `invoice_reads` rows with `status='succeeded'` (one charged document read each), grouped by its own `product_slug` snapshot; and the Knowledge Assistant, whose owner-side usage is its succeeded question charges (`knowledge_questions.owner_user_id`) plus its succeeded source embeds (`knowledge_sources` under the owner's assistant), folded onto the literal `knowledge-assistant` slug (those tables carry no slug column).
- Per slug: `run_count` = the total successful uses across both sources; `last_used_at` = the most recent successful `created_at`.
- Display content (title/what/who/cost_credits/active) comes from the `products` registry, in English. A used slug with no matching registry row is dropped.
- The frontend renders the section by reusing `ProductCard`; a card for an inactive product is shown with a "no longer available" marker and its link disabled.

### 3. Validation Rules
- Auth required (`get_current_user`); the result is always scoped to the caller's own id. There is no client-supplied id or filter, so there is nothing to enumerate (BOLA-safe by construction).
- Read only: the endpoint never writes, charges, or deletes.

### 4. Edge Cases
- **Free-taste use:** a use paid with the free welcome credits is a normal `succeeded` row (its `cost_credits` may be 0); it counts. Do NOT filter on `cost_credits > 0`.
- **Failed / pending / running:** excluded (only `status='succeeded'`). A failed run produced no result, so it is not "used" (it stays charged, no auto-refund, 0.97.0).
- **Product with its own usage table and no generic run:** an owner who only ever scanned a contract (rows only in `contract_evaluations`), only ever read invoices (rows only in `invoice_reads`), or only ever ran a Knowledge Assistant still sees that product. Each is grouped by its own `product_slug` snapshot (or, for the Knowledge Assistant, the literal slug), and the Python re-group by slug coalesces any future double source, so a product is never double-listed.
- **Deactivated product:** still listed (the owner did use it), with `active=false`; the card disables the "use again" link (the product's run/detail route already 404s once inactive).
- **Slug with no registry row:** skipped (cannot be displayed without its content); defensive only, every live product slug is seeded.
- **No uses yet:** the endpoint returns an empty list; the UI shows the empty state.
- A backend error returns an empty, calm section and never blocks the rest of the account page (the section is fetched independently).

### 5. System Logic
- The cross-feature read lives on `AuthRepository` (it already reads shared models directly, e.g. `get_agreements_count`, to avoid an `auth → products` / `auth → ai_agreements` / `auth → invoices_to_spreadsheet` / `auth → knowledge_assistant` service-layer cycle). `list_used_products(user_id)` returns `[(slug, run_count, last_used_at)]` by running the four success aggregations and folding them by slug in Python (summing `run_count`, taking the max `last_used`, so a multi-source slug coalesces):
  - `product_runs` joined to `products`, grouped by `products.slug`, `status='succeeded'`.
  - `contract_evaluations`, grouped by its own `product_slug` snapshot, `status='succeeded'` and `product_slug IS NOT NULL`.
  - `invoice_reads`, grouped by its own `product_slug` snapshot, `status='succeeded'` and `product_slug IS NOT NULL`.
  - the Knowledge Assistant: `COUNT` and `MAX(created_at)` over succeeded `knowledge_questions` (by `owner_user_id`) plus succeeded `knowledge_sources` (joined to the owner's `knowledge_assistants`), summed and folded onto the literal `knowledge-assistant` slug.

  Adding a product that records usage in its own table (not `product_runs`) requires adding its aggregation here, the same way the Knowledge Assistant (0.87.0+) and Invoices to Spreadsheet were added; otherwise the product never appears in My Products despite being used. This is a recurring trap: the per-product usage table feeds My Products only when it is wired into this method.
- `AccountService.my_products(user, *, limit, offset)` fetches the used tuples, loads the matching `Product` registry rows by slug, reads each product's English content, attaches `run_count` + `last_used_at`, drops slugs with no registry row, slices the page, and returns `(items, has_more)` ordered by `last_used_at` desc.
- `AccountController.my_products` maps to `AccountProductsResponse`. Each source already has its own index (`ix_product_runs_user_created`, `ix_contract_evaluations_user_created`, `ix_invoice_reads_user_created` on `(user_id, created_at)`, plus the Knowledge Assistant's owner-keyed indexes), so each aggregation is an index range scan; no new index or migration.

### 6. API Design
```
GET /api/account/products?limit=&offset=   (auth, own-only)    → AccountProductsResponse
    AccountProductsResponse { products: [UsedProduct], has_more }
    UsedProduct { slug, title, what, who, cost_credits:int, active:bool, last_used_at:datetime, run_count:int }
```
`limit` default the shared grid page size (1..50), `offset` default 0 (>= 0). Rate-limited with the default per-user limit. Frontend: `usedProductSchema` (extends `productSummarySchema` with `last_used_at` + `run_count`), `usedProductsResponseSchema` gains `has_more`, `getUsedProducts(limit, offset)` keyed `productsKeys.used()`, `useUsedProducts()` is a `useInfiniteQuery` (page param = the running offset, `GRID_PAGE_SIZE` batch, enabled when authed); the run/scan success handlers invalidate `productsKeys.used` alongside the existing run/wallet invalidations so a just-used product appears immediately on the first page. A `YourProducts` component (in `features/auth/components/`, beside `AccountHeader`, mirroring `YourDiagnostics`) renders a `Card` of `ProductCard`s on the cream account band with the shared `LoadMore` control.

### 7. Data Model
Reads existing tables (the `0041` product link is now in place):
- `product_runs(user_id, product_id → products.id, status, cost_credits, created_at)` — generic-product usage.
- `contract_evaluations(user_id, product_id → products.id, product_slug, status, cost_credits, created_at)` — contract-product usage; since `0041` it links by `product_id` + a `product_slug` snapshot (the `product_feedback` pattern), so the union joins by `product_id` like generic runs, never by a hardcoded slug literal.
- `products(slug, content jsonb { title, what, who } (English), pricing jsonb, is_active, sort_order)` — display content.

The earlier tech-debt note (the slug-literal union) is resolved by `0041`: every product-usage source now carries a real `product_id`, so adding a future bespoke-result product follows the same join, not a new special case.

### 8. Constraints
- No new table, column, or migration; usage is derived from existing succeeded records (both source tables already indexed on `(user_id, created_at)`).
- Owner-scoped, read only, reveals no operator-only field (no `balance_score`, no euro beyond the standard credit cost).
- Reuses `ProductCard` + the design system (no new card style); the section sits on the cream account band (the account's one ink moment is already spent on `AccountHeader`), passes the DESIGN.md Rubric at 1440 and 390, English, dash-free (`/copy`).
- New English strings: `account.products.title`, `account.products.empty`, `account.products.lastUsed` ("Last used {{date}}"), `account.products.inactive` ("No longer available"); the "Use this" action reuses the existing `products.card.use`.

---

## Feature: Product Feedback & Problem Reports

> Internal feature key: `feedback`. One combined backend feature, two client doorways (both **manual links on each product page**: share feedback, report a problem), surfaced to the operator as an inbox in `/admin`. `features/feedback/` (client write) + a feedback panel in `admin` (operator read/ack). Table `product_feedback`; one `app_settings` row (the per-kind email toggles). No AI, no spend. Requires `auth` + `products`. **(2026-06-20: the automatic after-N-uses prompt, the `should_prompt_feedback` response flag, and the `feedback_prompt_threshold` setting are removed entirely; feedback is now a link the client opens himself.)**

### 1. User Flow
1. **Feedback (manual, any time).** On a product's own page a signed-in client sees a quiet "Share feedback" link beside "Report a problem". He opens it when he wants: a calm modal with an optional "Was this useful?" yes/no and a short text box. He submits (`POST /api/feedback` kind=`feedback`). There is no use-count and no automatic prompt, nothing interrupts a result, and he may leave feedback more than once over time (subject to the duplicate guard + rate limit).
2. **Problem report (manual, any time).** Beside it, a quiet "Report a problem" link is always available to a signed-in client, now on **every** product page (including the Knowledge Assistant owner page, which previously had neither link). It opens a short text box; he submits (`POST /api/feedback` kind=`problem`). Available even during maintenance (that is when a product is most likely broken).
3. **Both sides hear back.** On a genuinely new submission the client receives a short acknowledgement email at their account address (a thank-you and a receipt, always sent, lightly tailored by kind), and an entry is stored; if that kind's operator-email toggle is on (`feedback_email_notify`, default on for both), the operator also gets an email (to `admin_email_list[0]`) with the message verbatim. A re-sent identical message within 24h sends neither email. In `/admin` -> **Feedback** the operator sees every item newest-first, with an **unviewed count** badge; he opens an item, reads it, and marks it **viewed** (or back to not-viewed). No in-app reply: any response is by email, outside the app.
4. **Operator tunes it.** In `/admin` -> Settings he sets the per-kind email toggles (feedback, problem), alongside the existing site controls; the change is live with no deploy. (The earlier feedback use-count threshold control is removed.)

### 2. Functional Behavior
- **One store, two kinds.** Every submission is a `product_feedback` row with `kind in ('feedback','problem')`. `feedback` may carry `useful` (bool); `problem` never does. Both carry the client's plain-text `message`, the `user_id`, and the `product_slug` (+ resolved `product_id`).
- **Client submit (`POST /api/feedback`, signed-in only).** `get_current_identity` (401 otherwise). Body `{ product_slug, kind, useful?, message }`. The service: resolves the slug to a `Product` (404 unknown); `sanitize_text`'s the message (nh3 + control-strip + NFC) and length-caps it (≤ 2000 after sanitise; empty-after-sanitise → 422); **no de-dash and no AI** (it is the client's own words, never Agorem output, so it never enters a voice gate); rejects `useful` when `kind='problem'` (422); applies the **24h duplicate guard** (if an identical row exists for the same `(user_id, product_id, kind, sanitised message)` within the last 24h, it does **not** create a new row and returns success referencing the existing one, so a double-click or a repeated note never duplicates the inbox); otherwise persists the row (`flush`, route boundary commits). Then, on this same **new-row branch only** (never on the 24h-duplicate return), it sends the client a **confirmation email** to `user.email`, **always-on** (no toggle), lightly tailored by kind, and, if `feedback_email_notify[kind]` is true, the operator email. Both sends are best-effort and never raise: an email failure is logged and never fails the request, and is never surfaced to the client (the row is the source of truth).
- **Operator inbox (`/admin/feedback`, operator-only).** `GET /api/admin/feedback?limit=&offset=&kind=&unviewed=` returns `{ items:[{ id, kind, product_slug, product_title, client_email, useful, message, viewed, created_at }], unviewed_count, has_more }`, newest-first, paginated with the shared Load-More pattern; `kind` and `unviewed` are optional filters; `unviewed_count` is the total unviewed across all items (drives the nav badge, independent of the current filter/page). `product_title` is the product's title resolved by slug; `client_email` is the submitting user's email. The client `message` is shown **verbatim** as he wrote it. `PATCH /api/admin/feedback/{id} { viewed: bool }` sets `viewed` (+ `viewed_at` when true, null when false) and returns the updated item.
- **Operator settings (joined to the existing site settings surface).** `GET/PATCH /api/admin/site` carries `feedback_email_notify` ({feedback,problem} bools), since `AdminSettingsPage` already renders one settings form (`SiteControls`); this keeps a single operator-settings round-trip rather than a second endpoint. The value lives in `app_settings` and is read through the same `get_setting` pattern. (The `feedback_prompt_threshold` field that previously rode this surface is removed.)

### 3. Validation Rules
- `kind` ∈ {`feedback`,`problem`} (else 422). `message` required, sanitised, 1..2000 chars after sanitise (empty-after-sanitise or over-cap → 422). `useful` is an optional strict bool, allowed only when `kind='feedback'` (422 if sent with `problem`). `product_slug` must resolve to an existing product (404 otherwise). Body is `extra="forbid"`.
- No once-per-product limit on feedback (a client may leave feedback more than once). Instead, an exact-duplicate submission (same `user_id`, `product_id`, `kind`, sanitised `message`) within 24h is idempotent: it stores nothing new and returns success referencing the existing row. Applies to both kinds.
- `PATCH /api/admin/feedback/{id}` body: `viewed` strict bool, required; unknown id → 404.
- Admin `GET` query: `limit` 1..50 (default the shared page size), `offset` ≥ 0; `kind` optional ∈ the set; `unviewed` optional strict bool.
- Site PATCH addition: `feedback_email_notify` a `{feedback?:bool, problem?:bool}` partial merge, optional, joining the existing announcement/maintenance fields under `extra="forbid"`, at-least-one-field. (The `feedback_prompt_threshold` field is removed from this surface.)

### 4. Edge Cases
- **Email notify off for that kind** → the row is still stored; no email sent.
- **Operator email send fails** → logged, request still returns 201 (best-effort, like the diagnostic operator summary).
- **Maintenance mode on** → `POST /api/feedback` is **NOT** guarded by `require_app_available`: both kinds are cheap non-spend writes, and a problem report is exactly what a client needs to send when a product is broken during maintenance. Stated explicitly so the gate is never added here.
- **Unknown / retired product** → submit 404 on an unknown slug; a feedback row whose product is later deleted keeps its `product_slug` snapshot and nulls `product_id` (`ON DELETE SET NULL`), so the inbox still attributes it (the admin display falls back to the stored slug when the registry row is gone).
- **Double-submit feedback (double-click / back button / same note twice within a day)** → the 24h duplicate guard collapses it to one row and returns success either way, so the inbox is never duplicated, and **neither the client confirmation nor the operator email is sent the second time** (both ride the new-row branch only), so a client is never double-emailed for the same note.
- **Client confirmation send fails** → logged, the submission still returns 201 (best-effort, exactly like the operator notification); the client is never shown an email error, and the stored row is unaffected.
- **Operator submitting feedback** → allowed; he is a signed-in user, his submission appears in the inbox like any other (useful when he tests a product).
- **Client has not used the product yet** → both links are shown anyway (there is no use-count); he can share feedback or report a problem regardless of whether he has run the product.
- **Catalogue page (`/products`)** → never shows the feedback/problem links; they live only on individual product pages.
- **Signed-out visitor on a product page** → the two links are not rendered (both require an account).

### 5. System Logic
- `feedback_service` (in `features/feedback/`): `submit(user, product_slug, kind, useful, message)` does resolve-slug → validate → sanitise/cap → **24h duplicate-guard** (both kinds, via `recent_duplicate(user_id, product_id, kind, message, within=24h)`) → persist → **best-effort client confirmation email** (to `user.email`, always-on, per-kind wording) → best-effort operator email (toggle-gated). It reads the email-toggle app_setting via the repository; it never calls an LLM and never touches the credit ledger.
- The **client confirmation** reuses `core/email.py` (Resend) via a new `feedback_emails.send_feedback_confirmation(*, to, kind, product_title)`, mirroring the operator `send_feedback_notification`: an on-voice English thank-you on the branded shell (`el.shell`/`el.heading`/`el.paragraph`/`el.muted`), the body lightly tailored by kind (`feedback`: thank-you for the note; `problem`: thank-you for reporting it, the maker will look into it), promising no fix, date, credits, or compensation. It is best-effort (never raises) and goes to the submitting user's own email; it is **not** sent on the 24h-duplicate path.
- The operator email reuses `core/email.py` (Resend); subject/body are operator-only English chrome wrapping the verbatim client message; sent to `admin_email_list[0]`. No de-dash on the client's quoted text.
- **`smoke_feedback`** (offline, captured emails) asserts a genuinely new submission triggers exactly one client confirmation send to the submitter's email, and that a 24h-duplicate submission triggers no client confirmation (and no operator email).
- The admin inbox reads `product_feedback` joined to `products` (for the title) and `users` (for the email), ordered `created_at desc`, windowed; `unviewed_count` is a `COUNT(*) WHERE viewed=false` (served by the partial index). `viewed` toggling goes through the repository (`flush`, route boundary commits).
- Rate limiting: `POST /api/feedback` carries **two stacked per-user limits**, `RATE_LIMIT_FEEDBACK = 10/hour` and `RATE_LIMIT_FEEDBACK_DAILY = 20/day` (both `@limiter.limit`, keyed `user:{id}` by `request_identifier`), combined across both kinds, so the channel cannot be flooded. No Turnstile (it is auth-gated, not a public/LLM endpoint; the registration Turnstile + email-code gate is the anti-bot wall). The 24h duplicate-guard is the content-level backstop on top of the volume limits.

### 6. API Design
```
# Client (signed-in; get_current_identity; NOT maintenance-guarded; per-user 10/hour + 20/day; no Turnstile, no AI, no spend)
POST  /api/feedback        { product_slug, kind:'feedback'|'problem', useful?:bool, message:string } → 201 { id }
      # useful only with kind='feedback'; message sanitised + capped (<=2000); 404 unknown slug;
      # identical (user,product,kind,message) within 24h is idempotent (no duplicate row, returns the existing id)
      # a NEW submission also sends the submitter a best-effort, always-on thank-you email (to their account email),
      #   lightly tailored by kind; a 24h-duplicate sends none; the response shape is UNCHANGED

# Operator (get_current_operator; English chrome; client message verbatim)
GET   /api/admin/feedback  ?limit=&offset=&kind=&unviewed=
                           → { items:[{ id, kind, product_slug, product_title, client_email, useful, message, viewed, created_at }], unviewed_count, has_more }
PATCH /api/admin/feedback/{id}   { viewed:bool } → { id, viewed, viewed_at }

# Operator settings: the existing site settings endpoint EXTENDED to also carry the feedback knobs (one settings surface)
GET   /api/admin/site      → { announcement:{...}, maintenance:{...}, feedback_email_notify:{feedback,problem} }
PATCH /api/admin/site      { ...site fields..., feedback_email_notify?:{feedback?,problem?} } → updated settings
```

### 7. Data Model
```
product_feedback(
  id uuid pk,
  user_id uuid not null fk users on delete cascade,        -- the submitting client
  product_id uuid null fk products on delete set null,      -- resolved from the slug; null if the product is later deleted
  product_slug text not null,                               -- stable snapshot so the item stays attributable even if product_id goes null
  kind text not null check (kind in ('feedback','problem')),
  useful boolean null,                                      -- only set for kind='feedback' (the optional yes/no)
  message text not null,                                    -- the client's words: sanitised + capped, NOT de-dashed, never AI-touched
  viewed boolean not null default false,
  viewed_at timestamptz null,
  created_at, updated_at
)
-- indexes:
--   ix_product_feedback_created (created_at desc)                         -- the newest-first inbox list
--   ix_product_feedback_unviewed (created_at desc) WHERE viewed = false   -- the unviewed count + unviewed filter
--   ix_product_feedback_user_product (user_id, product_id)               -- the user-product reads + the 24h duplicate-window check
-- app_settings (existing key/value JSONB store; one operator-managed row, seeded by migration):
--   feedback_email_notify      jsonb { "feedback": true, "problem": true }
--   (feedback_prompt_threshold removed 2026-06-20 with the automatic prompt)
-- Migration numbering finalized in /db (current head is 0038_site_settings).
-- The client acknowledgement email adds NO data-model change and NO migration: it sends to the existing
-- user.email and is always-on (no new app_settings key, no new toggle).
```

### 8. Constraints
- **Signed-in only, no AI, no spend.** Both doorways require `get_current_identity`; the message is plain text (sanitised, capped, rate-limited per user) and is never read, rewritten, or acted on by an agent; it never passes a voice gate and is never part of agent output.
- **Not a ticket system.** One-way notes; the only operator state is `viewed`. No threads, replies, assignee, or priority. A real back-and-forth happens over email outside the app.
- **No once-per-product limit; flooding bounded instead.** A client may leave feedback more than once. Floods are bounded by the per-user rate limits (10/hour + 20/day across both kinds) and an exact-duplicate within 24h is idempotent (no second row). Neither link blocks or interrupts a result.
- **Operator-tunable at runtime:** the per-kind email toggles in `app_settings`, set from `/admin`, no deploy. Email is best-effort; the dashboard inbox is the durable record. (The use-count threshold knob is removed.)
- **Client acknowledgement is always-on, best-effort, and promises nothing.** A genuinely new submission emails the submitter a thank-you (no operator toggle, no migration, no new setting), lightly tailored by kind; a send failure never fails the submission and is never surfaced, a 24h-duplicate sends nothing, and the email never promises a fix, a date, credits, or compensation. It is an acknowledgement, not a support commitment, and carries no reply thread.
- **English throughout:** the client-facing links/buttons/confirmations are English and obey the voice rules (calm, no dashes) via `/copy`; the stored client message is shown verbatim, never translated.
- **Reuses existing plumbing:** the Load-More pagination, `core/email.py`, the admin settings form, and the `app_settings` + `get_setting` pattern. The only schema is the one `product_feedback` table + one settings row. (The feedback channel no longer reads the My Products use-count union; that coupling is removed with the prompt.)

---

## Feature: Transactional & Lifecycle Emails

> Internal feature key: `txn_emails`. Account + payment confirmations on the existing branded email shell, fired off the existing auth login and Stripe webhook flows. No new endpoints, no new tables, no new operator surface. Agorem speaks in **credits and dates, never euro prices** (the euro figure lives on Stripe's receipt, see §8), so the no-price voice rule holds.

### 1. User Flow
1. **Welcome.** A visitor verifies a code (or finishes a diagnostic) for the first time, the account row is created, the free taste is granted, and one welcome email is sent: account ready, the free credits he now has, and a link to run the free diagnostic. A returning login sends nothing.
2. **Subscription started.** He subscribes (monthly or annual) through Stripe Checkout; the `checkout.session.completed` webhook activates the subscription and sets the allowance; one "your subscription is active" email is sent (the plan period, the credits he has this period).
3. **Subscription renewed.** Each paid period, the `invoice.paid` webhook resets the allowance; one "your credits are refreshed" email is sent (credits for the new period, the next renewal date). The first (creation) invoice does **not** send a renewal email (the started email already covered it).
4. **Cancellation scheduled.** He cancels from the billing portal (cancel-at-period-end); the `customer.subscription.updated` webhook flips `cancel_at_period_end` true; one "set to end" email is sent stating the date access continues until (which differs monthly vs annual).
5. **Subscription ended.** Access actually stops (`customer.subscription.deleted`, or status mapped to canceled); one "your subscription has ended" email is sent (resubscribe anytime).
6. **Top-up succeeded.** He buys a credit pack; the top-up webhook credits the wallet; one "credits added" email is sent (credits added, the new balance).
7. **Payment failed.** A renewal charge fails; the `invoice.payment_failed` webhook marks the subscription past_due; one calm "payment did not go through" email is sent (one per failed invoice, not per dunning retry), linking the account page to update the card.

### 2. Functional Behavior
- Each email is a **best-effort side effect** of an already-handled event: it is composed and sent only on the **first successful processing** of that event, after the handler's DB savepoint has released. A duplicate / re-delivered / ignored event sends nothing (it returns before the send).
- All recipient details come from the **existing user record**: `email` and `name`. Emails are English.
- Sending never raises into the caller. `core/email.py:send_email` is already best-effort; each send is additionally wrapped so a mail hiccup cannot affect login, payment capture, or the webhook 200.
- No new data is written and no operator email is sent. This feature only adds outbound client mail.

### 3. Validation / Trigger Rules
- **Welcome:** fired in `auth_service._login` **only when `get_or_create_user` actually inserted a row** (a brand-new account), never on the returning-login or already-existing-`existing` path. The free-credit figure is the amount `ensure_free_pass` granted on this login (the configured `free_pass_credits`, default 80); if 0 was granted (already had a wallet pass), the email omits the number but still welcomes.
- **Subscription started / renewed / canceled-scheduled / ended / payment-failed / top-up:** fired inside the corresponding `credits_service` webhook handler, each gated on the same success condition the handler already uses to return its status string (`subscribed`, `allowance_reset`, `subscription_updated` on the cancel transition, `credited`, `past_due`). The existing idempotency guards (Stripe `event.id`, `invoice.id` for dunning, the cancel `prior_status != 'canceled'` transition guard, the create-invoice skip) already ensure at-most-once, so the email inherits at-most-once for free.
- **Cancellation scheduled vs ended are distinct emails:** scheduled fires on `cancel_at_period_end` transitioning false→true while still active (access continues, with the date); ended fires on the transition into `canceled` status (access stopped). An immediate cancel (no period remainder) sends only ended.

### 4. Edge Cases
- **Returning login** → no welcome email (the row already existed).
- **Duplicate / re-delivered webhook** → handler returns `duplicate`/`ignored` before the send; no email.
- **First subscription invoice** (`billing_reason='subscription_create'`) → allowance is only initialized; **no** renewal email (started email already sent). Renewal emails begin at the second period.
- **Dunning retries** → Stripe fires `invoice.payment_failed` several times for the same invoice; the existing `sub_payment_failed:{invoice_id}` idempotency means the failed-payment email is sent **once** per failed invoice.
- **User row missing / email tombstoned** (erased account) → the contact lookup returns no usable address; the send is skipped silently (best-effort).
- **Mail provider down / no RESEND key (dev)** → `send_email` logs and returns; the event still commits and the webhook still 200s.
- **Operator's own account** → operator is a normal user for these emails; he receives his own welcome/payment emails like any client (no special-casing).

### 5. System Logic
- **Welcome path (auth feature).** `auth_repository.get_or_create_user` returns `(user, created: bool)` by capturing the `pg_insert(...).on_conflict_do_nothing` `rowcount` (1 = inserted). `auth_service._login` computes `is_new = existing is None and created`. `_grant_free_taste` returns the credits granted (threaded up from `credits_service.ensure_free_pass`, which now returns the granted int). When `is_new`, `_login` calls a best-effort `account_emails.send_welcome_email(to=user.email, name=user.name, free_credits=granted, diagnostic_url=f"{frontend_origin}/diagnostic")`, wrapped so it never blocks login.
- **Payment path (credits feature).** A new `credits_emails.py` holds the senders (started, renewed, cancellation-scheduled, ended, top-up, payment-failed). `credits_repository.get_user(user_id) -> User | None` selects the shared `User` model (credits already reads shared models; no import of the auth feature, no cycle). Each webhook handler, on its success path after the savepoint, loads the contact and calls the matching sender with the event facts it already has in scope:
  - top-up: `credits_added` (the grant) + `balance_after` (from the `_post` return's `balance_after_credits`).
  - started: `interval` (monthly/annual) + `plan_credits` (allowance granted).
  - renewed: `interval` + `plan_credits` + `period_end` (next renewal date).
  - cancellation-scheduled: `interval` + `period_end` (access-until date).
  - ended: `interval`.
  - payment-failed: `interval` + `account_url = f"{frontend_origin}/account"`.
- **Formatting.** Amounts are **credits** (integers) and **dates** (the period end), never euros. Dates render as words in English (e.g. "16 June 2026") via a small month-name map in the email module, so no hyphenated ISO date appears in client copy. The branded shell, dark variant, and footer are reused unchanged from `email_layout.py`.
- **Receipts / invoices (no code).** Proof-of-payment is delegated to Stripe and enabled by the operator in the Stripe Dashboard (customer emails: successful payments, refunds; subscription settings: finalized invoices + receipts). Subscribers self-serve all invoices from the existing billing portal (`create_billing_portal_session`). Fiscal invoices come from Stripe Invoicing or an e-invoicing tool, a separate BRD/SPEC step.

### 6. API Design
```
# No new endpoints. These emails are side effects of existing flows:
#   auth verify  (POST /api/auth/verify, POST /api/diagnostic/.../verify)  → welcome email on first account creation
#   Stripe webhook (POST /api/credits/webhook)                            → the 6 payment/lifecycle emails
# No client or operator API surface is added or changed.
```

### 7. Data Model
```
# No new tables and no new columns. Reads only:
#   users(email, name)                 -- recipient, already present
#   the in-flight Stripe webhook event -- amounts, interval, period_end, already parsed by credits_service
# One signature change (internal, not API): auth_repository.get_or_create_user -> (User, created:bool)
#   and credits_service.ensure_free_pass -> int (credits granted), so the welcome email can state the figure.
```

### 8. Constraints
- **Credits and dates, never euro prices.** Agorem's own emails speak in the product unit (credits) and dates; the euro amount lives on Stripe's receipt/invoice. This keeps the no-price voice rule intact and cleanly divides Agorem's product confirmation from Stripe's payment proof.
- **Not fiscal documents.** None of these emails is an invoice or receipt and none may imply it is; fiscal proof is Stripe's.
- **Best-effort + idempotent.** At most one email per event, only on first processing, never blocking the underlying commit; inherits the webhook's existing at-most-once guards.
- **English, on-voice.** Every subject and body is answer-first (Pyramid), calm, dash-free, hype-free; written via `/copy`. The copy lives in the Python email modules, like the existing `auth_emails` / `diagnostic_emails`.
- **No new state, no new operator mail, no marketing coupling.** Transactional emails always send regardless of the marketing opt-in; marketing email is a separate, later feature.
- **Reuses existing plumbing:** `email_layout.py` shell, `core/email.py` Resend sender, the user record, the Stripe webhook handlers, and `settings.frontend_origin` for links. New code is two email modules + one repo read + small best-effort hooks.

---

## Feature: List Pagination (Load More)

### 1. User Flow
1. A visitor opens a surface with a growing list or grid: the account activity (the credit ledger on `/account`), the "Products you have used" grid on `/account`, the public products catalogue on `/products`, or, on `/ai-agreements`, the "Your readings" and "Your signed documents" lists.
2. Each row list shows the first `PAGE_SIZE` (5) items, most recent first; each card grid (the catalogue, the products-you-have-used section) shows the first `GRID_PAGE_SIZE` (12) cards, so a grid still feels full.
3. If more exist, a quiet "Load more" control sits under the surface. Using it appends the next batch of the same size and stays in place; a spinner shows while the page loads.
4. When the last batch has loaded, the control disappears. Re-opening or refreshing the page starts again at the first batch.

### 2. Functional Behavior
- Five read endpoints are paged with `limit` + `offset` query params and gain a `has_more` flag in the response: `GET /api/understand-and-sign/evaluations`, `GET /api/understand-and-sign/documents`, `GET /api/credits/transactions` (row lists, `PAGE_SIZE`), plus `GET /api/products` and `GET /api/account/products` (card grids, `GRID_PAGE_SIZE`).
- The server returns at most `limit` items for the requested `offset`, in the unchanged order (newest first for the lists and the used-products grid; the curated `sort_order, slug` for the catalogue), plus `has_more` = whether at least one more row exists past this page.
- `has_more` is computed without a second `COUNT(*)`: the repository is asked for `limit + 1` rows; the service returns the first `limit` and sets `has_more = (fetched > limit)`.
- The frontend loads each list with `useInfiniteQuery` (page param = the running offset), flattens the pages, renders the shared `LoadMore` control when `hasNextPage`, and calls `fetchNextPage()` on click.
- Cross-invalidation is unchanged: a scan invalidates the evaluations key; a sign invalidates the evaluations + documents keys; both reset the infinite query to its first page. The wallet/ledger invalidation on a spend resets the ledger to its first page.

### 3. Validation Rules
- `limit`: integer, default 5, bounded `1..50` (server-clamped via `Query(ge=1, le=50)`); a value outside the range is a 422 (FastAPI), so the client never drives an unbounded page.
- `offset`: integer, default 0, `>= 0` (`Query(ge=0)`).
- Auth + ownership are unchanged: every paged read is still scoped to the caller (`get_current_user` / the wallet of the caller); there is no client-supplied owner id, so paging adds no enumeration surface.
- Read only: paging never writes, charges, or deletes.

### 4. Edge Cases
- **Fewer than one page:** `has_more = false`, no "Load more" shown.
- **Exactly `PAGE_SIZE` items:** the `limit + 1` probe returns no extra row, so `has_more = false` (no empty next page).
- **A new item arrives mid-session** (the owner scans another contract while a list is paged): the success handler invalidates the key, so the infinite query refetches from offset 0 with the new item on top; the running offset is reset, never skewed.
- **Empty list:** the endpoint returns `[]` with `has_more = false`; the existing empty state shows (the ledger's empty line; the documents block hides entirely when both lists are empty, unchanged).
- **`offset` past the end:** returns `[]` with `has_more = false` (a benign no-op; the UI would not request it because the prior page reported `has_more = false`).
- A failed "Load more" fetch surfaces through React Query's error state; the already-loaded items stay, and the control can be retried.

### 5. System Logic
- **Evaluations (readings):** `AiAgreementsRepository.list_succeeded_for_user(user_id, *, limit, offset)` adds `.offset(offset)`. `AiAgreementsService.list_evaluations(user_id, *, limit, offset)` requests `limit + 1`, slices to `limit`, sets `has_more`. The `signed` membership set (`signed_evaluation_ids`) is computed once for the page (a set lookup, page-independent).
- **Signed documents:** the old path fetched 100 agreements and filtered `status == 'signed'` in Python, which cannot page cleanly. Replaced by `AgreementsRepository.list_signed_for_user(user_id, *, limit, offset)` (a DB-level `WHERE user_id = :uid AND status = 'signed' ORDER BY signed_at DESC` with `limit`/`offset`) and `AgreementsService.list_signed_for_user(...)`. `AiAgreementsService.list_documents(user_id, *, limit, offset)` requests `limit + 1`, slices, sets `has_more`.
- **Ledger:** `CreditsRepository.list_transactions(wallet_id, *, limit, offset)` adds `.offset(offset)`. `CreditsService.list_transactions(user_id, *, limit, offset)` requests `limit + 1`, slices, sets `has_more`; a user with no wallet returns `([], has_more=false)`.
- Each list is an index range scan over an already-indexed `(owner, created_at)` ordering, with `LIMIT`/`OFFSET`; offsets are tiny (the owner pages a handful at a time), so deep-offset cost is not a concern at this scale. (A cursor scheme is the later optimization if any list ever grows into the thousands; noted, not built.)
- **Catalogue:** `ProductsRepository.list_active_products(*, limit, offset)` adds `.limit(limit + 1).offset(offset)` over the existing `sort_order, slug` order; `ProductsService.list_products(*, limit, offset)` slices to `limit`, sets `has_more`, returns `(items, has_more)`; the controller still enriches each item with the owner's `match`. `useProducts` becomes a `useInfiniteQuery` keyed by `(authed)`.
- **Products you have used:** paged in the service by Python slice (see Feature: My Products §5), `useUsedProducts` becomes a `useInfiniteQuery`.
- Frontend: a shared `LoadMore` primitive (`shared/components/ui/`) renders a calm centered ghost button (a spinner while loading), labelled by `common.loadMore`. Each surface moves from `useQuery` to `useInfiniteQuery`; `getNextPageParam` returns the accumulated item count when `has_more`, else `undefined`. Two shared constants live together: `PAGE_SIZE = 5` (row lists) and `GRID_PAGE_SIZE = 12` (card grids).

### 6. API Design
```
GET /api/understand-and-sign/evaluations?limit=5&offset=0   (auth, own-only)  → { evaluations: [EvaluationSummary], has_more: bool }
GET /api/understand-and-sign/documents?limit=5&offset=0      (auth, own-only)  → { documents:   [DocumentItem],     has_more: bool }
GET /api/credits/transactions?limit=5&offset=0         (auth, own-only)  → { transactions:[TransactionOut],   has_more: bool }
GET /api/products?limit=12&offset=0                    (public)          → { products:    [ProductSummary],   has_more: bool }
GET /api/account/products?limit=12&offset=0            (auth, own-only)  → { products:    [UsedProduct],      has_more: bool }
```
Row lists: `limit` default 5; grids: `limit` default 12; both bounded 1..50, `offset` default 0 (>= 0). The item shapes are unchanged; each response gains `has_more` (default `false`, so an older client degrades to one page).

### 7. Data Model
No schema change. Reads existing tables with `LIMIT`/`OFFSET` over the existing orderings:
- `contract_evaluations(user_id, status, created_at)` — readings (status `succeeded`).
- `agreements(user_id, status, signed_at)` — signed documents (status `signed`).
- `credit_transactions(wallet_id, created_at)` — the ledger.

### 8. Constraints
- Server-side paging: the browser never receives the whole list; each request returns at most `limit` rows.
- Two shared constants: `PAGE_SIZE` (5, the row lists) and `GRID_PAGE_SIZE` (12, the card grids), consistent across all five surfaces.
- Owner-scoped where it was before; the catalogue stays public (browsing is open). Ownership/BOLA behavior is unchanged.
- Reuses the existing list styling; the only new UI element is the shared `LoadMore` control, on the cream surface, passing the DESIGN.md Rubric at 1440 and 390, English, dash-free.
- New English string: `common.loadMore` ("Load more"), reused by all five surfaces.

---

## Cross-Cutting Technical Notes

- **AI orchestration:** graphs in `app/agents/{graph}/` with `state.py` (TypedDict), `nodes.py` (pure async), `graph.py` (compiled singleton), `prompts.py`. Services pre-load data, invoke the graph, persist results. `hard_rules.py` shared. Nodes call `claude_client.guarded_call`/`guarded_stream` directly (not a LangChain LLM object) — so the single entry point + token cap + budget kill-switch + `llm_usage` hold regardless of `CLAUDE_AUTH_MODE` (api vs subscription).
- **Diagnostic ↔ product-config data-reuse (forward principle, not built at MVP).** Product config reads mappable fields directly from the stored `diagnostic_sessions.shared_memory` (the business picture the diagnostic kept). Reuse is a plain DB read: zero tokens, flat cost no matter how many products the catalogue holds. A field that maps to a stored profile field is read from it; a field the profile cannot supply is collected in the product's own guided config. **Never insert a per-product `guarded_call` to interpret or translate diagnostic answers into a product's fields** (that would scale LLM cost with the catalogue). The business picture is captured once during the diagnostic and re-read for free on a diagnostic retake. The diagnostic is always optional: every product config works standalone, recommends the diagnostic as a faster setup, and offers a plain skip-and-configure-manually path. Data-reuse reads stored fields and spends nothing (zero tokens), no matter how many products the catalogue holds (matching's own recompute is a separate, budget-capped cost, see Feature: Matching §Cost note). Recorded now so product config is designed read-from-stored-fields from the start; the pre-fill bridge itself is built later, once a real product config and the diagnostic both exist and the shared fields are visible.
- **Email (Resend):** templated, English: login code, diagnostic code, diagnostic report, operator summary, executed agreement copy. Failures surface as retryable domain errors; sensitive flows never leak address validity. All emails render through one branded shell (`core/email_layout`): a cream card with the agorem wordmark header + a warm-black footer strip (mirroring the site's dark footer), serif headings, the 6-digit code in an ink panel, ink buttons, the cream/black rhythm.
- **Stripe:** Checkout Sessions (`mode=payment`) for credit-pack top-ups; webhook signature-verified over the raw body; events deduped; doubly idempotent (event-id + payment-intent). No card storage at MVP.
- **Security:** owned by **Feature: Security & Abuse Protection** — see it for the input-validation, rate-limit, cost-control, Turnstile, and OWASP-hardening specifics. (JWT bearer-token sessions; ownership authz; eIDAS evidence immutable; no secrets in client.)
- **Migrations:** Alembic; new columns nullable; seed migrations for `app_settings` (`founding_phase`, `credit_eur_rate`, `credit_packs`, `llm_daily_budget_cents`, `llm_kill_switch`), the `info` corpus (or via ingest script), and the launch product registry.
- **Testing:** owned by **Cross-Cutting: Testing & CI** below — pre-MVP backend scripts; post-MVP pytest + vitest + Playwright + GitHub Actions. AI output: test that the agent is invoked and `hard_rules` pass — never the non-deterministic text.

---

## Cross-Cutting: Testing & CI

> How Agorem is validated, and when. Testing is **phased**: pre-MVP it is a set of runnable **smoke scripts** in `scripts/` that gate work by hand; post-MVP it becomes a formal suite (pytest + vitest + Playwright) behind a **GitHub Actions** pipeline.

### 1. Phasing (the rule)
- **Pre-MVP (now):** the backend is validated by **test scripts**, not a formal suite. Each lives in `scripts/`, imports the real service/repository wiring (and, where useful, drives the app over `httpx`), prints an explicit **PASS/FAIL**, and `sys.exit(1)` on failure so it works as a manual gate before a feature is called done. No CI yet; the operator runs them.
- **Post-MVP (at launch):** the scripts stay (as smoke/seed tooling) but the **authoritative gate** becomes pytest + vitest, integration, Playwright E2E, and a **GitHub Actions CI/CD** workflow that must pass before merge.
- The boundary is deliberate: pre-MVP we optimise for moving fast with confidence on a single machine; post-MVP we never regress a paying, signing, credit-spending surface. Crossing it is a `/devops` + `/qa` task, not a silent drift.

### 2. Pre-MVP — backend test scripts (`scripts/`)
Conventions: a `__main__` guard runs `asyncio.run(main())`. In-process checks build the service via real `{feature}_dependencies` wiring against a throwaway DB or a wrapped-and-rolled-back transaction; endpoint checks drive the app via `httpx.AsyncClient` + `ASGITransport` against a **disposable** DB. **Claude is never called for real** — a `FakeClaudeClient` (canned, well-formed responses) is injected via dependency override (offline + free). Stripe runs in **test mode**; Resend is stubbed. Each ends with `PASS: <feature> smoke` / `FAIL: <reason>` + non-zero exit.

```
scripts/
  smoke_pages.py       # GET /api/site/config; founding_phase toggle; fail-safe → standard hero
  smoke_auth.py        # code login + diagnostic-otp: request → verify → JWT cookie; needs-name on a new email; single-use, expiry, attempt cap; no enumeration
  smoke_diagnostic.py  # start → answer loop → awaiting_verification → (otp) verified → matcher → assembled report; hard_rules on interviewer questions
  eval_diagnostic_match.py  # NON-BLOCKING real-LLM eval (manual, subscription mode, NOT offline): drives the live interview + matcher with a persona-agent answering and a judge-agent checking each run reaches the right matched products (or none) and that the report carries no generated prose; writes a markdown report under scripts/eval_out/ (gitignored). Use a SMALL run count; it spends real Claude tokens. (The older eval_diagnostic_quality.py graded the removed four-verdict read and is retired.)
  check_info_rag.py    # ingest a tiny corpus → embed → pgvector retrieval → grounded answer; low-similarity → graceful decline
  smoke_credits.py     # wallet read (own only); topup create returns checkout_url; spend locks row, never negative
  test_credit_flow.py  # full credit reconciliation (see Credits §9) — the money path's canonical script
  seed_credits.py      # grant N test credits (adjustment entry) — fixture, not an assertion
  smoke_products.py    # run a product: validate input → spend credits atomically → handler → output; insufficient → 402 no charge; handler failure → run `failed`, charge kept (no auto-refund, 0.97.0); cross-user run fetch → 404
  smoke_agreements.py  # issue (sanitised HTML snapshot + sha256) → sign (verified email == recipient) → freeze + signature row → PDF; re-sign rejected; non-owner PDF → 404
  smoke_admin.py       # operator guard (ADMIN_EMAILS / is_operator) blocks non-operators (403); leads list/detail; status moves; agreement lifecycle view; analytics joins
  smoke_security.py    # input caps + control-char strip + NFC per field; HTML stripped/escaped; rate-limit trips 429; Turnstile missing/invalid → blocked BEFORE any LLM call (no token spent); LLM kill-switch denies gracefully; cross-user ownership → 404
  ingest_info.py       # build-time corpus ingest for the info chatbot (fixture)
  smoke_knowledge_assistant.py                 # KA: add source (PDF/DOCX/text) → embed → chunks; ask retrieves top-k of the right assistant, charges owner once, grounded answer or honest decline; no-auto-refund; password gate; streaming
  make_knowledge_assistant_test_docs.py        # generate the cross-language KA test corpus (9 businesses x PDF/DOCX/TXT x EN/IT/BG + a ~45k big resort PDF) under assets/Documents/Products-Testing/knowledge-assistant-testing/
  eval_knowledge_assistant_languages.py        # NON-BLOCKING real-LLM cross-language eval (manual, subscription mode): one source per language x EN/IT/BG + a decline + a big-source check; surfaced the 0.90 retrieval-ceiling raise (migrations 0054/0055). SMALL run; real OpenAI embeds + Haiku
  seed_knowledge_assistant_test_assistants.py  # seed 10 PERSISTENT KA test assistants in the DB (one per test doc, embedded once, charge skipped); manifest PERSISTENT_ASSISTANTS.md (fixture)
  query_knowledge_assistant.py                 # query a seeded persistent KA assistant by owner/key (reuses persisted chunks, no re-embed) (tool)
```
`seed_credits.py`, `seed_knowledge_assistant_test_assistants.py`, `query_knowledge_assistant.py`, the `make_*` doc generators, and `ingest_info.py` are **fixtures/tools**, not assertions.

### 3. Post-MVP — formal suite
**Backend (pytest).**
- `pytest-asyncio` in **auto mode** (no per-test decorators); do not also enable AnyIO auto mode (asyncio-only stack via `asyncpg`).
```ini
# pytest.ini
[pytest]
asyncio_mode = auto
asyncio_default_fixture_loop_scope = function
addopts = --strict-markers
```
- **Endpoint tests** via `httpx.AsyncClient` + `ASGITransport(app=app)` (never the sync `TestClient`); `asgi-lifespan` only where lifespan is needed.
- **Test DB is real Postgres + pgvector** (`pgvector/pgvector:pg17`) — SQLite can't emulate `Vector` columns/operators the `info` chatbot uses. First migration runs `CREATE EXTENSION IF NOT EXISTS vector`; `alembic/env.py` registers `ischema_names['vector'] = Vector`; schema built via **`alembic upgrade head`** (exercises real migrations).
- **Dedicated test database (never the dev DB).** The suite runs against a separate `agorem_test` database, overridden via `DATABASE_URL` (or `TEST_DATABASE_URL`) at `conftest` import **before the app's engine binds**; `conftest` refuses to run unless the target name contains `test`, so the dev DB is never touched (the 0.129.1 lesson). `conftest` creates the database if missing and builds the schema with **`alembic upgrade head`** (real migrations, real `CREATE EXTENSION vector`). No `REDIS_URL` is set, so the **in-memory counters/budget path runs** (the active single-process production path); CI needs **only a Postgres service, no Redis** (Redis is dormant until multi-worker; a Redis-parity layer is added then, not before).
- **Isolation:** the credits/money/webhook/lock suite uses **truncate-between-tests** (a function-scoped autouse fixture `TRUNCATE`s the mutable tables CASCADE, preserving the seeded reference tables `app_settings` + `products` + the question seeds). This is faithful to the engine, which **commits** at the request boundary, locks with `FOR UPDATE`, and dedupes webhooks across **separate requests/transactions** — behaviour a single shared rolled-back transaction cannot exercise. The app's real `get_async_session` is used unmodified (bound to the test DB), so an `httpx` + `ASGITransport` webhook POST runs exactly as in production. (A faster per-test rollback fixture may be added later for read-only-heavy tiers; the money tier needs real commits.)
- **Money/credits asserted exactly** (`tests/test_credits_*.py`, porting + extending `scripts/test_credit_flow.py`): a signed top-up webhook credits **once** (a resent `event.id`, and a new event with the **same** payment-intent, are both no-ops; a genuinely new payment credits again); a bad signature → 400 no credit; unpaid / no-metadata / amount-mismatch → 200 no credit; `spend` draws **allowance-first**, is idempotent on its key, and refuses below the floor (`insufficient_credits`) without going negative; **Model C**: a frozen (canceled) wallet refuses spend (`subscription_inactive`) yet preserves the credits, and re-subscribing unfreezes them; the subscription lifecycle (subscribe → allowance set; `invoice.paid` **resets** the allowance set-not-add and is idempotent; dunning → `past_due` with one informational row per invoice; cancel → one zero-credit row, purchased credits survive); `refund` / `adjust` are **operator-only** and there is **no auto-refund of a spend** (`refund` of a spend row raises `NotFoundException`, codifying the 0.97.0 drain-protection principle at the credits layer); and the load-bearing invariant **`SUM(credit_transactions.credits_delta) == wallets.allowance_credits + wallets.credits_balance`** holds after every operation, including a **seeded-random fuzz** of mixed operations.
- **Cost + security floor asserted exactly** (`tests/test_{sanitize,hard_rules,uploads,llm_budget,claude_guarded}.py`, the second tier, 0.140.0): the deterministic abuse/cost machinery, **no LLM call and no asserted AI text**. The LLM boundary is controlled by a **`FakeClaudeBackend`** injected below `guarded_call` (the `set_claude_backend` seam) plus a `BudgetEnv` that installs the budget seams (`set_counters_backend` + `set_guard_provider` + `set_usage_sink`), so the whole tier runs with no DB row, no Redis, no Anthropic. Covered: **`sanitize`** (HTML stripped, control chars dropped, NFC, the agreement-HTML allowlist + full `noopener noreferrer`); **`hard_rules`** (the price/guarantee/hype/exclamation/legal-overclaim/pyramid detectors across their branches and boundaries, and the **no-em-dash guarantee** under a seeded fuzz, where `sanitize_voice` never lets a banned dash or `!` reach the client while keeping a human hyphen); **`uploads`** (true type by content so SVG/HTML/executables/spoofed-MIME never pass, the size cap, filename hardening, image magic, and real authored PDF/`.docx` for the success + reject paths: encrypted/over-page/empty/over-char-cap/bad-page/bad-image/vision-block); the **`llm_budget`** guard (reserve/settle/reconcile, the **kill-switch + daily ceiling** mode-blind with atomic reserve-then-rollback, a concurrency race, exact ledger rows, `hash_ip`); and **`guarded_call`/`guarded_stream`** (the guard **denies before the backend is reached**, a failure/timeout releases the reservation, a non-billed transport accrues **€0**, the token cap reaches the backend, the stream settles once in its `finally`, and the per-model rate-card + block-reservation math). The multi-worker boot guard remains for a later tier.
- **Product-run engine asserted exactly** (`tests/test_product_run.py`, the third tier, 0.141.0): the credit-spending path, charge to execute to settle, and the no-auto-refund principle. A FAKE handler is injected into the HANDLERS registry (the `register_handler` fixture), so a run executes deterministically with no LLM call against the REAL CreditsService + DB. Covered: every **pre-charge refusal stays uncharged** with no persisted run (unknown / coming_soon / maintenance / beta-non-tester / inactive / no-handler / bad-input / insufficient-credits / Model C frozen wallet); a successful run **charges exactly the server-computed cost** with the full audit linkage (run to spend transaction both directions, keyed on the run id, idempotent) and a free product runs with no wallet or subscription; **no-auto-refund** (a handler failure or a timeout stays charged, the ledger reconciles, exactly one spend, no credit-back); the **boot sweep** recovers a stranded 'running' run to failed across users in isolation without crediting back (recent and terminal runs untouched); and **ownership** scoping (a non-owner gets a 404, `list_runs` is newest-first and owner-scoped). Test products use a unique `test-*` slug swept by the harness (the `products` seed table is preserved).
- **Auth + agreements (eIDAS) asserted exactly** (`tests/test_{security,auth,agreements}.py`, the fourth tier, 0.142.0): the identity + signing trust contract, endpoint-level over the real app (httpx + ASGITransport), no LLM. The login code and the emails are captured (the `capture_login_code` + `agreements_env` fixtures), the PDF is a fake backend. **`security`**: the JWT session token + purpose-bound room pass (a forged / expired / wrong-purpose token decodes to None) and bcrypt (a malformed hash compares False, distinct salts). **`auth`**: the email step reveals nothing (a 204 for any email, a code generated either way, no user row, a disposable domain refused); a new email needs consent (the name optional); the code is single-use, attempt-capped (the burn rejects even the correct code), time-limited, and latest-valid-wins; the session gates `/account/me` (the tests move from the cookie to the `Authorization` header when this ships), the operator allowlist gates `/admin`, the free taste is granted once, and account deletion frees the email. **`agreements`**: a frozen document is sanitised (script stripped, de-dashed, href URLs intact) and viewable by token; signing requires a verified session whose email MATCHES the recipient (401 / 403, no evidence row on a refusal); a successful sign flips status, links the signer, writes an immutable signature row, and freezes the exact document hash; a re-sign / tampered / expired / void / unknown-token / cross-user-PDF is refused; and a PDF-render failure after the legal act never un-signs. `auth_tokens` is added to the truncate (no user FK).

**Frontend (vitest).** TanStack Query hooks with a fresh `QueryClient` per test (`retry:false`), network stubbed with **MSW**; CVA primitives + feature components with React Testing Library — assert the English strings render, Zod + RHF validation fires, roles are accessible; types inferred from Zod, never hand-written.

**E2E (Playwright).** A small set of revenue/trust-critical journeys against a built frontend + running backend + seeded DB, **Stripe test mode** + Turnstile **test keys** + **stubbed Resend** (no real charge/email):
1. Diagnostic: start → answer → OTP unlock → report renders conclusion-first.
2. Credits: test-mode top-up → balance increases after the webhook → spend on a product run.
3. Agreement: open link → sign → document version frozen → executed copy available.
4. Operator: non-operator blocked from `/admin` (403); operator sees the leads pipeline.

### 4. Testing AI / LLM code
Non-negotiable at both phases: **never assert the non-deterministic text.** Tests inject a **`FakeClaudeClient`** returning canned responses and recording calls, then assert deterministic facts: the agent/graph **was invoked** and **`hard_rules` passed** (one re-prompt on violation, then safe fallback); the correct **branch** ran (the matcher → a validated slug set; Interviewer → `interview_complete`; chatbot **declines** on low-similarity retrieval); **input was sanitised before the prompt** and **token limits were set**; **Turnstile was verified before any LLM call**; errors map to the right `AppException`. LangGraph nodes test as plain async functions (state in → partial state out) with the model mocked (no DB in nodes); the compiled graph tests flow paths. Real-output quality evals stay **out of the blocking path** (nightly/manual, soft thresholds).

### 5. CI/CD — GitHub Actions (**shipped 0.143.0**)
`.github/workflows/ci.yml`, on `push` (all branches) + `pull_request` (into `main`). Backend + frontend jobs run in parallel; **both** must pass to merge. `concurrency` cancels superseded runs on the same ref, `permissions: contents: read` (least privilege), and each job carries a `timeout-minutes` (backend 20, frontend 15) so a hung job cannot burn CI minutes.

**What is wired now (the merge gate):**
```yaml
jobs:
  backend:    # ubuntu-latest, timeout 20m, working-directory: backend
    services: { postgres: pgvector/pgvector:pg17 (health-cmd pg_isready; localhost:5432; POSTGRES_DB=agorem_test) }
    env:      { DATABASE_URL + TEST_DATABASE_URL → postgres:postgres@localhost:5432/agorem_test }
    steps: [checkout, setup-python 3.13 (+pip cache),
            pip install requirements.txt + requirements-dev.txt,
            alembic upgrade head (its own gate: a broken migration fails here, not in collection),
            python -m pytest (the full 192),
            pip-audit (advisory: continue-on-error)]
  frontend:   # ubuntu-latest, timeout 15m, working-directory: frontend
    steps: [checkout, setup-node 22 (+npm cache), npm ci,
            npm run build (= tsc --noEmit && vite build: gates type errors + a broken bundle),
            npm audit --omit=dev (advisory: continue-on-error)]
```
- The suite is **offline + free**: no `REDIS_URL` (the in-memory counters path, the active single-process production path; the conftest pops `REDIS_URL` to force it), and Claude / Stripe / Resend / the PDF renderer / libmagic are all faked or lazy-imported, so the backend job needs **only the Postgres service and no secrets**. The conftest self-creates `agorem_test` and runs `alembic upgrade head`; the explicit migration step above is a duplicate kept deliberately for clear failure attribution.
- `pip-audit` + `npm audit` run **advisory** (`continue-on-error`) for now: they surface a vulnerable dependency without blocking the first runs on a pre-existing transitive advisory. They flip to **blocking** once a clean baseline is triaged (ties to Security hardening).

**Deferred (not yet wired, because the toolchain is not configured in the repo, so adding them as gates now would fail on un-linted/un-tested code):**
- **`ruff check` + `ruff format --check`** and **`mypy`/`pyright`** in the backend job, pending a `ruff`/type-checker config + a first clean pass.
- **`eslint`** and **`vitest run`** in the frontend job, pending an eslint config and a vitest setup (MSW); the frontend gate is currently `tsc --noEmit` + `vite build` only.
- **`e2e`** (a separate/nightly Playwright job: build FE + run BE + seeded DB, cache browsers keyed on version, `playwright install --with-deps`, `playwright test`), pending the E2E suite.
- Secrets (`ANTHROPIC_API_KEY`, `STRIPE_*`, `RESEND_API_KEY`, `JWT_SECRET`, `TURNSTILE_SECRET_KEY`) will go via GitHub Secrets **only** where E2E needs them; the unit/integration gate above stays offline + free with fakes/test keys.

### 6. Constraints
- Pre-MVP has **no CI and no formal suite** — `scripts/` smoke gates only. Explicit, not a gap.
- Post-MVP a merge requires green **backend** + **frontend**; E2E may run separately.
- The **test DB is always real Postgres + pgvector** — never SQLite.
- **AI output is never asserted as text** — only invocation, `hard_rules`, routing, sanitisation, token caps, Turnstile-before-LLM. Real-LLM quality evals are non-blocking.
- This section adds **tooling + process only** — no new tables; the credit/security/operator data models are owned by their features.
