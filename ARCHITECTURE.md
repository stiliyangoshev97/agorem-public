# ARCHITECTURE.md — Agorem Build Approach

> The reference for **how** Agorem is built: the backend layers, the async and concurrency rules, the agents, and the frontend structure. Code samples are simplified, so names and details can differ from the files they point at.

## Golden Rules

1. **Feature-based modular monolith.** Backend and frontend are both organised by *feature*, and the features match 1:1. What exists in `backend/app/features/{feature}/` exists in `frontend/src/features/{feature}/`.
2. **Layered backend, always:** `routes → controller → service → repository`. Repository writes **flush, never commit**. The request boundary commits, except where a service commits earlier on purpose: a charge is saved before the slow AI call starts, and a signature before its emails go out.
3. **Schemas are the contract.** Backend: Pydantic v2 request/response models. Frontend: Zod schemas with `z.infer` types — **never hand-write a type that has a schema**, and parse API responses at the boundary.
4. **Async everywhere, built for concurrency.** Every I/O path is `async`; nothing blocks the event loop. Connection pooling, row locks where money moves, wall-clock caps on every LLM/external call, background tasks for long work, zombie sweeps on boot. The app must hold up with many simultaneous users.
5. **Passwordless bearer-token auth.** After the code is verified the backend returns a JWT the SPA holds in `localStorage` and sends in the `Authorization: Bearer` header; `get_current_user` / `get_current_operator` dependencies read and validate it to guard routes. Moved off an httpOnly cookie in 0.149.0 so cross-domain login works on Safari and iOS (which block third-party cookies); the XSS surface of a JS-readable token is offset by the strict CSP, `nh3` sanitisation, and `react-markdown` without `rehype-raw`.
6. **CVA + `cn()` for every UI primitive.** Variant-driven Tailwind, themed with Agorem's cream/warm-black tokens. React Query owns server state; Zustand owns only transient client state; React Hook Form + `zodResolver` owns forms.
7. **Calm, on-brand motion.** Framer Motion for tasteful page/section/modal transitions (slow, no bounce, `prefers-reduced-motion`-aware). GSAP/Lenis are *not* used.
8. **Stack discipline.** Anthropic Claude for everything generated or reasoned (every call via `claude_client.guarded_call` or `guarded_stream`), plus OpenAI for the Knowledge Assistant's search embeddings only (`core/embeddings.py`). One payment rail (Stripe). No new dependency without a reason.

---

# Backend

## Folder layout

```
backend/app/
├── main.py            # app factory: lifespan (zombie sweep, setup_logging), CORS, middleware, router registration, /health + /ready
├── config.py          # Settings (pydantic-settings); @lru_cache singleton; field_validator on secrets (JWT_SECRET ≥ 32 chars)
├── core/
│   ├── exceptions.py      # AppException hierarchy → mapped to HTTP by a global handler
│   ├── security.py        # bcrypt + JWT encode/decode + bearer-token read (Authorization header)
│   ├── dependencies.py    # get_async_session, get_current_user, get_current_operator
│   ├── rate_limit.py      # slowapi limiter (per-route tiers), Redis-backed when REDIS_URL is set
│   ├── turnstile.py       # Cloudflare siteverify (security feature)
│   ├── sanitize.py        # nh3 sanitize_text (security feature)
│   ├── security_headers.py# CSP/HSTS/nosniff/frame middleware
│   ├── claude_client.py   # guarded_call: token cap + daily budget kill-switch + llm_usage
│   ├── email.py           # Resend client (async via asyncio.to_thread + wait_for)
│   ├── stripe_client.py   # Checkout Session create + raw-body webhook verify
│   └── logging.py
├── db/
│   ├── base.py        # DeclarativeBase + TimestampMixin (created_at/updated_at)
│   ├── session.py     # async engine + async_sessionmaker + get_async_session
│   └── models/        # ORM classes (UUID PK, Mapped[], JSONB, relationships)
├── agents/            # LangGraph graphs — one dir per graph (NOT inside features)
│   ├── diagnostic/    # state.py, nodes.py (interviewer only; evaluator/writer retired 0.91.0), graph.py, prompts.py
│   ├── matching/ contract_review/ invoice_extract/ knowledge_answer/   # one dir per agent
│   └── hard_rules.py  # shared output gate (no price/guarantee/hype/dashes; Pyramid soft-check)
├── features/          # pages, auth, diagnostic, matching, info, credits, products, agreements, ai_agreements,
│   │                  # knowledge_assistant, invoices_to_spreadsheet, feedback, admin
│   └── {feature}/
│       ├── {feature}_routes.py        # thin: declare endpoints, rate-limit, Depends(get_controller)
│       ├── {feature}_controller.py    # HTTP mapping only; catch domain errors → AppException
│       ├── {feature}_service.py       # business logic; no HTTP
│       ├── {feature}_repository.py    # SQLAlchemy 2.0 async; flush not commit
│       ├── {feature}_schemas.py       # Pydantic v2 request/response models
│       └── {feature}_dependencies.py  # DI chain: session → repo → service → controller
├── ../scripts/        # small tools and older offline checks
└── ../alembic/        # migrations + seeds
```

## The four layers (the discipline)

**Route — thin, declarative.** Extract params, apply the rate-limit decorator, inject the controller, return the Pydantic response. No logic.
```python
@router.post("", response_model=ItemResponse, status_code=201)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def create_item(request: Request, data: CreateItemRequest,
                      controller: ItemController = Depends(get_controller)):
    return await controller.create_item(data)
```
**Controller — HTTP semantics only.** Call the service, catch domain errors, map to `AppException`, serialise ORM → Pydantic. Never touches the DB.
```python
try:
    item = await self._service.create_item(request)
except ValueError as e:
    raise BadRequestException(str(e))
return ItemResponse.model_validate(item)
```
**Service — all business logic.** Typed Python in/out; raises domain errors; calls the repository; calls other services/clients. No HTTP concepts.

**Repository — DB only, `flush()` not `commit()`.** SQLAlchemy 2.0 `select(...)`; returns ORM instances; stateless.
```python
async def create(self, item: Item) -> Item:
    self._session.add(item)
    await self._session.flush()      # NOT commit — the request boundary owns the tx
    await self._session.refresh(item)
    return item
```

## Dependency injection

One `get_controller()` per feature wires the chain per-request:
```python
def get_controller(session: AsyncSession = Depends(get_async_session)) -> ItemController:
    repository = ItemRepository(session)
    service = ItemService(repository, session)
    return ItemController(service)
```

## Pydantic v2 schema conventions

- **Separate Request vs Response.** `CreateXRequest` (required `Field(...)`), `UpdateXRequest` (all optional), `XResponse` with `ConfigDict(from_attributes=True)` so `.model_validate(orm_obj)` works.
- **Constrained types** for validated fields: `Annotated[str, StringConstraints(min_length=6, max_length=6, pattern=r"^\d{6}$")]` (e.g. an OTP code); `EmailStr` for emails; explicit `max_length` on every user string (ties to the Security feature caps).
- **One-line module docstring** at the top of every schema file (and every Python file).

## Errors

Services raise domain errors (`ValueError` or a typed `AppException`); controllers map them; a global handler renders the JSON. Taxonomy (see SPEC Shared Conventions): `NotFound 404`, `Validation 422`, `Forbidden 403`, `Unauthorized 401`, `Conflict 409`, `RateLimit 429`, `Payment 402`. **No raw `HTTPException` in routes; no stack traces on the wire.**

## Async & concurrency (built for many simultaneous users)

**Engine + session** (`db/session.py`):
```python
engine = create_async_engine(
    settings.database_url,
    echo=False,
    pool_pre_ping=True,     # recycle stale conns (essential on managed PG / Neon)
    pool_size=10,           # steady-state (light=5, prod multi-user=10+)
    max_overflow=10,        # burst headroom (→ 20 total)
    pool_recycle=3600,      # hourly refresh under uneven load
)
async_session_factory = async_sessionmaker(
    bind=engine, class_=AsyncSession,
    expire_on_commit=False, # no lazy-load surprise after commit
    autoflush=False,        # explicit flush only
)
async def get_async_session() -> AsyncIterator[AsyncSession]:
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()      # commit ONCE, at the request boundary
        except Exception:
            await session.rollback()
            raise
```

**Rules that keep it scalable:**
- **Never block the event loop.** All DB via `await session.execute(select(...))`; all HTTP via `httpx.AsyncClient`; unavoidable sync libs (Resend) go through `asyncio.to_thread(...)` wrapped in `asyncio.wait_for(...)`. **No lazy-loaded relationships in async code** — they freeze the loop.
- **Eager-load to kill N+1:** `selectinload(Parent.children)`, chained for nested trees (`selectinload(Parent.children).selectinload(Child.items)`).
- **Row locks where money moves.** The credits wallet `spend`/`credit` use `SELECT ... FOR UPDATE` (`with_for_update()`) + a `CHECK (balance >= 0)` + a guarded `UPDATE ... WHERE balance >= :n` — so concurrent spends can never overdraw or double-spend (SPEC Credits). Advisory locks (`pg_try_advisory_lock`) are available for "one-at-a-time" singletons but Agorem doesn't need them at MVP — row locks cover the credit path. **Hybrid model (the wallet has two buckets):** `allowance_credits` (the subscription's monthly grant, RESETS each period, no rollover) beside `credits_balance` (purchased + the one-time free taste, persists); spendable = the sum. The guarded UPDATE moves both buckets at once with a `>= 0` floor on each, and **spend draws allowance-first**, so a single statement enforces both floors atomically. A `subscriptions` table (one per user) is kept in sync by the Stripe webhook (`mode=subscription` Checkout activates it and sets the allowance; `invoice.paid` RESETS the allowance to the plan amount each period, set-not-add, deduped by `event.id`; `customer.subscription.updated/deleted` sync status + cancel-at-period-end). One pitfall codified here: the guarded `update()` is ORM-enabled and **expires the locked row's attributes**, so capture the pre-update bucket values as plain ints *before* the UPDATE when computing a ledger `balance_after`, never read them back after.
- **Wall-clock caps on every model, email, PDF, and upload call:** `await asyncio.wait_for(coro, timeout=X)`; on timeout the run is marked `failed`. Caps in the code (api mode): email 5s, upload parsing 15s, one model call 30 to 120s, a whole contract scan 300s (it runs inside the request).
- **Background tasks for long work** (e.g. a heavy product run, report generation if async): spawn `asyncio.create_task(work())`, register in a process-wide dict by UUID, wrap with a lifecycle helper that transitions `pending→running→succeeded/failed` in **short-lived sessions** (so a polling/SSE endpoint sees status while work holds its own session).
- **Zombie sweep on boot:** in the `lifespan` startup, before serving traffic, mark any `pending`/`running` rows from a crashed process as `failed`.
- **Retry:** no blanket exponential backoff at the request layer; catch → record `failed` → let the user/auto-trigger retry (which resets status + re-spawns). If a reply is not valid JSON, the diagnostic and contract nodes ask once more straight away with a stricter instruction.
- **`uvicorn[standard]`**, one worker in production (the app refuses to start with more unless `REDIS_URL` is set, and the live report stream stays in-process either way); `pool_size` sized per worker × workers ≤ Postgres `max_connections`.

## LangGraph agents

Graphs live in `app/agents/{graph}/`, **never inside a feature**, and are **compiled once as a module-level singleton**.
```
agents/diagnostic/
  state.py    # TypedDict(total=False): inputs + outputs + internal (error)
  nodes.py    # pure async fns: async def node(state) -> dict  (NO DB inside)
  graph.py    # StateGraph(...) + edges + compile() → singleton at import
  prompts.py  # system/user prompt builders + structured-output schemas
```
- **State** is a `TypedDict(total=False)`; nodes return partial dicts that LangGraph merges.
- **Nodes are pure** functions of state → dict; **no DB access** (the service pre-loads all data into the initial state). On LLM failure the diagnostic, matching, and invoice nodes return a fallback or a `failed` flag; the contract nodes raise, and the service marks the scan `failed`.
- **Invocation:** `await graph.ainvoke(initial_state)`. The service emits the SSE events, not the graph.
- **Quality gates inside nodes** + the shared `hard_rules.py` on client-facing output (no price/guarantee/hype/dashes; Pyramid-first soft-check with one re-prompt, then safe fallback).
- **Every model call** goes through `claude_client.guarded_call` or `guarded_stream` (token cap + global daily-budget kill-switch + `llm_usage` row).

**Agorem graphs:** `diagnostic/` (interviewer only, over one shared-memory state; the evaluator and writer were retired in 0.91.0, and the report is now assembled deterministically from the matched products' approved copy by `assemble_report_md`), `matching/` (a closed-set match of the business picture against each product's `match_tags`), `contract_review/` (the Understand and Sign evaluation), and `invoice_extract/` (reads one invoice with Claude vision). `knowledge_answer/` is plain async code, not a graph. The diagnostic streams progress and the report to the client via SSE. The diagnostic is **identity-first** (0.70.0): the interview requires a signed-in account, so no model call runs for an anonymous visitor; before the report, a cheap **moderation** `guarded_call` (Haiku, closed-set `ok|garbage|illegal`, deterministic `ok` fallback) screens the final picture, declining illegal input and giving an honest no-business read on garbage, and a deterministic per-answer screen rejects blatant spam with no model call.

## Auth (passwordless, bearer token)

An emailed one-time code, then a bearer token (the session moved from a cookie to a bearer token in 0.149.0).
- **Request code (code-only, no magic link):** generate a 6-digit OTP `f"{secrets.randbelow(1_000_000):06d}"`; store **only** a bcrypt hash (`bcrypt.gensalt(rounds=10)`); **timing-equalise** the endpoint (a ~200ms floor, `await asyncio.sleep(...)`) so it can't be used to enumerate emails; send via Resend. The visitor types the code where they already are, so it works across browsers and on mobile.
- **Verify:** check the hash, single-use + TTL + attempt cap, then issue a JWT and return it in the response body (`{token, ...}`). The SPA stores it in `localStorage`.
- **JWT bearer token:** HS256, `{sub, email, iat, exp}`, 30-day TTL, sent by the client in the `Authorization: Bearer` header (no cookie). Moved off an httpOnly cookie in 0.149.0 so split-domain login works on Safari/iOS, which block third-party cookies; there is no `POST /logout` (a stateless token is discarded client-side).
- **Guards:** `get_current_user(request, session)` reads the bearer token from the `Authorization` header, decodes, loads the user (`NotAuthenticatedException` on any miss; deactivation re-checked per request). `get_current_operator` runs that then asserts the email is on the `ADMIN_EMAILS` allowlist, checked on every request (the stored `is_operator` flag is never trusted).

## SSE streaming

For the diagnostic report (and any future streaming), one event bus:
- An in-process **`EventBus` singleton**: a per-resource **ring buffer** (`deque(maxlen=100)`) + per-resource **subscriber queues**.
- The route returns a `StreamingResponse(generator(), media_type="text/event-stream")` with `Cache-Control: no-cache` + `X-Accel-Buffering: no`.
- The generator: replay buffered events on subscribe → `await asyncio.wait_for(queue.get(), timeout=15)`; on timeout emit `event: ping` (heartbeat); close on a terminal event; **always `unsubscribe` in `finally`**.
- Services emit with `await event_bus.emit(id, "type", payload)`.

## Rate limiting & config

- **slowapi**, tiered decorators: `RATE_LIMIT_DEFAULT` (most routes), `RATE_LIMIT_LLM` (diagnostic/product-run), `RATE_LIMIT_AUTH` (code/link request, IP-keyed to avoid lockout), `RATE_LIMIT_AGREEMENT_ACTION` (AI Agreements paid scan + send) + `RATE_LIMIT_SIGN` (placing a signature) + `RATE_LIMIT_AGREEMENT_SEND_DAILY` (per-user daily cap on emailing executed copies). Keyed by user-id from the bearer token, IP fallback. The numbers live in `core/rate_limit.py`.
- **Redis is optional.** When `REDIS_URL` is set, the limiter + the LLM-budget counters are Redis-backed; when it is unset they fall back to **in-process** counters (correct for a single worker, the current deploy shape; documented at startup). Cost/abuse controls that must be durable do NOT rely on a counter store: the **identity-first diagnostic** gates AI spend on a verified account, and its 14-day cooldown is a plain **Postgres query on the account**. The per-email daily report cap is the exception: it is an in-process counter (`core/report_cap.py`) that resets on restart. The global daily AI-spend kill-switch is the final backstop.
- **config.py:** `pydantic-settings` `Settings`, `@lru_cache` singleton, `field_validator` asserting secret strength.
- **Health:** `GET /api/health` (liveness, no DB) + `GET /api/ready` (`SELECT 1`, 500 if the database is down).

---

# Frontend

## Folder layout (mirrors the backend feature-for-feature)

```
frontend/src/
├── main.tsx, App.tsx
├── providers/         # QueryProvider (TanStack Query)
├── router/            # createBrowserRouter, AppLayout, lazy pages (guards live in features/auth and features/admin)
├── shared/
│   ├── api/client.ts        # Axios instance (Authorization bearer-token interceptor) + error normalisation
│   ├── lib/cn.ts            # cn() = twMerge(clsx(...))
│   ├── components/ui/        # CVA primitives (full inventory below)
│   ├── components/brand/     # Wordmark, AlphaIcon (the only two marks)
│   ├── components/motion/    # Framer Motion wrappers (PageTransition, FadeIn, ...)
│   └── i18n/                # English copy strings
└── features/{feature}/
    ├── api/{feature}Api.ts   # query-key factory + API fns (parse Zod at the boundary)
    ├── hooks/use{Feature}.ts # React Query hooks (queries + mutations)
    ├── schemas/{feature}.ts  # Zod schemas + z.infer types
    ├── pages/{Feature}Page.tsx
    ├── components/           # feature-specific UI
    └── store/{feature}Store.ts  # optional Zustand (rare — auth/ui only)
```

## Zod schemas → types (single source of truth)

Define the schema; infer the type; **parse at the API boundary**.
```typescript
// features/auth/schemas/auth.ts
export const UserSchema = z.object({ id: z.string().uuid(), email: z.string(), created_at: z.string() });
export type User = z.infer<typeof UserSchema>;
export const EmailFormSchema = z.object({ email: z.string().email().max(254) });
export type EmailFormValues = z.infer<typeof EmailFormSchema>;
```
```typescript
// features/auth/api/authApi.ts — parse on the way in
const { data } = await apiClient.get('/api/account/me');
return MeResponseSchema.parse(data).user;
```

## Axios client (bearer-token auth)

```typescript
// shared/api/client.ts
export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? '',   // empty in dev → Vite proxies /api
  headers: { 'Content-Type': 'application/json' },
});
// request interceptor: attach the stored JWT → `Authorization: Bearer ${token}` (shared/api/token.ts)
// response interceptor: normalise FastAPI errors (detail[] | detail | message) → Error(message, cap ~120 chars)
```
The session is a JWT in `localStorage` sent in the `Authorization` header, not a cookie (0.149.0), so login works on split-domain deploys and on Safari/iOS.

## TanStack React Query

- **Query-key factory per feature** (non-negotiable — it's how invalidation stays correct across 10 features):
```typescript
export const creditKeys = {
  all: ['credits'] as const,
  wallet: () => [...creditKeys.all, 'wallet'] as const,
  transactions: () => [...creditKeys.all, 'transactions'] as const,
};
```
- **Queries** use `enabled` guards (`enabled: Boolean(id)`); **mutations** invalidate the right keys + `toast`:
```typescript
export const useTopUp = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (packId: string) => creditsApi.createTopup(packId),
    onSuccess: () => { qc.invalidateQueries({ queryKey: creditKeys.wallet() }); toast.success('Redirecting to checkout'); },
    onError: (e: Error) => toast.error(e.message),
  });
};
```
- **On logout:** clear the stored token, set the `me` query to `null` in place, and remove every other cached query (not `queryClient.clear()`, which left the header stale). **QueryClient defaults:** `staleTime: 30_000, refetchOnWindowFocus: false, retry: 1`.
- **Long/async work** (if a product run is backgrounded): a query with `refetchInterval` until the run finishes, or subscribe to the SSE stream — never a hung request.

## CVA primitives + `cn()`

```typescript
// shared/lib/cn.ts
export const cn = (...inputs: ClassValue[]) => twMerge(clsx(inputs));
```
```typescript
// shared/components/ui/Button.tsx — Agorem cream/warm-black tokens
const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 font-sans rounded-md transition-colors disabled:opacity-50',
  { variants: {
      variant: { primary: 'bg-ink text-cream hover:bg-ink/90',
                 secondary: 'bg-cream text-ink border border-ink/20 hover:border-ink/40',
                 ghost: 'bg-transparent text-ink hover:bg-ink/5' },
      size: { sm: 'h-8 px-3 text-sm', md: 'h-10 px-5', lg: 'h-12 px-7 text-lg' } },
    defaultVariants: { variant: 'primary', size: 'md' } });
```
**Primitives** (`shared/components/ui/`): `Button, Card, Checkbox, ChoiceToggle, ConfirmModal, Container, Disclosure, DocumentSheet, ErrorBoundary, FileField, FormSection, Heading, Input, LoadMore, Markdown, PageHeader, PageLoader, Section, Select, Spinner, Text, Textarea`. Most take `{ className }` and merge it with `cn(...)`. Toasts come from `sonner`.

## React Hook Form + Zod

```typescript
const { register, handleSubmit, formState: { errors } } =
  useForm<EmailFormValues>({ resolver: zodResolver(EmailFormSchema) });
const onSubmit = (data: EmailFormValues) => requestCode.mutate(data);
```
Form fields (`Input`/`Textarea`/`Select`) accept `{ label, error, helperText }` and surface `errors.{field}?.message`. Stack with `space-y-5`.

## Zustand (client state only)

Minimal — auth user for UI, rare UI flags. **Server state never lives here.**
```typescript
export const useAuthStore = create<AuthState>((set) => ({
  user: null, isAuthenticated: false,
  setUser: (user) => set({ user, isAuthenticated: user !== null }),
  reset: () => set({ user: null, isAuthenticated: false }),
}));
```

## Routing & guards

`createBrowserRouter` (React Router 7), lazy pages, an `AppLayout` (cream shell + quiet nav). `ProtectedRoute` checks the session via a `useMe()` query and redirects to /login on a 401; `AdminLayout` guards `/admin` by asking the server whether the caller is an operator. Public routes (Home/How it works/Products/About/Diagnostic/Sign) need neither.
```typescript
export function ProtectedRoute() {
  const me = useMe();                          // GET /api/account/me (bearer token)
  if (me.isPending) return <PageLoader />;
  if (me.isError)   return <Navigate to="/login?session=expired" replace />;
  return <Outlet />;
}
```

---

# Design System & Motion

## Tokens (Tailwind config — the brand, in code)

The palette and type, as tokens:
- **Colors:** `cream #F4EEE0` and `ink #1C1813` (warm black) are the two surfaces of the **cream/warm-black band rhythm** (cream type on the black bands; see DESIGN.md §5a), composed band by band, NOT a user-toggled dark mode. Muted, warm semantic shades derived from ink (no raw red/green/yellow); the warm `error` token (`#7A3B30`) is used only for a genuine destructive or validation state (for example the `ConfirmModal` Delete button). No third surface, no inverted lockups.
- **Fonts:** `font-serif` = **Cormorant Garamond** (display/headings/wordmark), `font-sans` = **Inter** (body/UI). Set as `@layer base` defaults — headings serif, body sans — so they're not opt-in.
- **Spacing:** 4-pt grid; generous whitespace (`max-w-6xl mx-auto px-6 py-12` mains, `space-y-8` sections, card padding `p-6`/`p-8`). Crowding is the enemy.
- **Radius:** soft — `rounded-md` default, `rounded-2xl` for cards. Never sharp/brutalist.

## Motion — Framer Motion, calm

**Framer Motion** for tasteful, slow motion:
- **Presets** in `shared/components/motion/`: `PageTransition` (`opacity 0→1, y 12→0, 0.4s`), `FadeIn` (direction + delay), and `WorkingState` (the progress panel for long AI runs).
- **One easing everywhere:** `[0.25, 0.46, 0.45, 0.94]`, `0.25–0.4s`. No springs, no bounce, no fast rotation.
- **`prefers-reduced-motion`:** global CSS gate (`@media (prefers-reduced-motion: reduce) { animation/transition-duration: 0.001ms !important }`) **and** a runtime `window.matchMedia(...).matches` check to zero Framer durations.
- **Hover/focus** = Tailwind `transition-colors`, not Framer. `whileHover` only on single high-value targets (never list items).
- **GSAP + Lenis:** *not* at MVP. Only consider for a future marketing landing page's scroll-reveal, with a written motion spec — and never mixed with Framer in the same file.

---

# Feature → code map (Agorem's features)

| Feature | Backend `features/` | Frontend `features/` | Agent graph |
|---|---|---|---|
| pages | `pages` (site config) | `pages` (Home/How/About/Products shell) | — |
| auth | `auth` (code-only OTP, bearer token) | `auth` (login, account, ProtectedRoute) | — |
| diagnostic | `diagnostic` (sessions, SSE) | `diagnostic` (conversation, report) | `agents/diagnostic` |
| info | `info` (clickable Q&A) | `info` (panel) | — |
| credits | `credits` (wallet, Stripe webhook) | `credits` (wallet, top-up) | — |
| products | `products` (registry, run) | `products` (grid, detail, run) | per-product handler |
| agreements | `agreements` (issue/sign engine, eIDAS; canonical-PDF + role signatures; placed-signature stamping via `core/pdf`, evidence page appended) | `agreements` (SignPage, account list) | — |
| matching | `matching` (runs the matcher, caches the matches) | `matching` (account and report block) | `agents/matching` |
| ai_agreements | `ai_agreements` (one charged scan + sign-on-page; `core/uploads` hardened PDF, `core/pdf` signature stamper) | `ai-agreements` (scan panel + react-pdf sign view, draw/type signature, download/send) | `agents/contract_review` |
| knowledge_assistant | `knowledge_assistant` (sources, pgvector retrieval, public ask link) | `knowledge-assistant` (owner page, ask page) | `agents/knowledge_answer` |
| invoices_to_spreadsheet | `invoices_to_spreadsheet` (upload, read, review, XLSX export) | `invoices-to-spreadsheet` (stacks, review table, sheet) | `agents/invoice_extract` |
| feedback | `feedback` (feedback and problem reports) | `feedback` (modals) | — |
| admin | `admin` (leads, analytics, free-credit grant) | `admin` (operator dashboard) | — |
| security | `core/` (cross-cutting) + middleware | `shared` (Turnstile, sanitised render) | — |
