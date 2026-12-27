# todo — Agorem (agorem.app)

> Execution plan. Tasks derived from SPEC.md, grouped by feature then layer. `- [ ]` open · `- [x]` done.
> Do not add tasks that aren't in SPEC. When SPEC changes, update tasks here (add new, remove removed; don't touch completed unless a feature was removed).
> **Shipped so far:** Features 0 to 4 plus Feature 4.1 Slice A (see project_context.md, version 0.9.0). Remaining: Info, Credits, Products, Agreements, Operator Dashboard (which carries Feature 4.1 Slice B), and Security throughout.
> **Live state (project_context.md is canonical):** the full MVP + the product-company pivot are shipped through **0.49.0** — the hybrid payment model (subscription + credits + free taste), the Matching feature, the My Products account section, and account/catalogue pagination, plus a run of design refinements: the diagnostic reads as a calm conversation on one cream surface with a loading screen between questions (0.47.0 / 0.49.0), and the account is a calm stack of cream cards with **Activity at the bottom** (the 0.48.0 alternating-band experiment was reverted in 0.49.0 at the founder's request, keeping only the Activity-at-the-bottom order). **Next:** launch-prep (DevOps + deploy + CI), production Stripe (live keys + the recurring subscription Price), and confirming the AI Agreements worst-case cost in `CLAUDE_AUTH_MODE=api` before launch.

---

## Sentry: backend (FastAPI) — DONE (0.152.0)

- [x] `sentry-sdk==2.64.0` pinned into the exact-pinned `requirements.txt` (no extras; fastapi/starlette already present so the integrations auto-enable). Suite re-run: 272 passing.
- [x] `app/core/observability.py`: `init_sentry()` (first line of `create_app()`, before the app is built) + `build_init_kwargs()` (single source of the config, reused by the verifier so it can't drift). Empty `SENTRY_DSN` disables the SDK (dev/CI/test path).
- [x] **Measured the leak, then closed it.** Sentry's defaults sent the room token, query string, bearer header, cookie, and contract-text body on a crash. Off now: `include_local_variables=False` (the biggest, frame locals carry the raw request/body/token; the server equivalent of the frontend's `stackFrameVariables`), `max_request_body_size="never"`, `send_default_pii=False`.
- [x] **Anthropic/OpenAI/LangChain/LangGraph integrations disabled** so a prompt/completion can never become span data, structurally not by a flag. Infra integrations (asyncpg, SQLAlchemy, httpx, Redis, logging) stay on; agent errors still report.
- [x] `before_send`/`before_send_transaction` scrub `/ask/<token>` + `/sign/<token>` from `request.url`/breadcrumbs/spans and drop the query string.
- [x] `SENTRY_ENVIRONMENT` override (both deployed envs run `ENVIRONMENT=production`), `SENTRY_RELEASE`, `SENTRY_TRACES_SAMPLE_RATE` (default 0.2). All in `Settings` + `backend/.env.example`.
- [x] `scripts/verify_sentry_backend.py` (real crash through a stub transport, asserts every secret absent + no AI integration active; `--falsify` runs the defaults and asserts the leak) + `tests/test_observability.py` (16, falsified: no-op scrubber fails 5, frame-locals-on fails 1).
- [x] **No legal change needed:** Sentry is already a named sub-processor and error reports an already-described data category (0.151.0); the backend was built to honour the same promises (no PII/IP/cookies/bodies, URL credentials stripped, no replay). Confirmed, not skipped.
- [ ] **Operator action:** set `SENTRY_DSN` on the Render backend(s) to the BACKEND project's DSN (different project from the frontend, same EU org). On the staging service also set `SENTRY_ENVIRONMENT=staging`. Unset = disabled, which is safe.
- [ ] **Optional follow-up:** in the Sentry backend project, tick **Prevent Storing of IP Addresses** (Settings → Security & Privacy) as a backstop; the SDK already sends no IP (`send_default_pii=False`).

## Sentry: frontend (branch `chore/sentry-frontend`) — DONE (0.151.0)

- [x] `@sentry/react` 10.65.0 (no vite plugin; source maps declined, see below). `src/instrument.ts` first import in `main.tsx`; React 19 `reactErrorHandler()` on all three `createRoot` options; `wrapCreateBrowserRouterV7` on `createBrowserRouter`. No Redux enhancer (Zustand), no Profiling.
- [x] **CSP in `vercel.json`:** `connect-src` gains the exact ingest host `https://<org-id>.ingest.de.sentry.io` (EU region). Without it the SDK initialises, looks healthy, and every event is dropped by the browser. A new project or a US-region org changes the host. `worker-src` stays `'self'` (the `blob:` added mid-change was Replay's, and went with it).
- [x] `dataCollection` passed in full, **all eight categories named** (`httpBodies: []`, `userInfo: false`, `queryParams: false`, `httpHeaders` off, `genAI` off, `stackFrameVariables: false`, `frameContextLines: 5`). `resolveDataCollectionOptions` swaps its base to an all-true DEFAULTS the moment the object is present, so an unnamed category silently opts IN. The defaults would have sent contract text, signature PNGs, signer names, and diagnostic answers to Sentry.
- [x] **Room-token leak fixed.** The browser SDK writes the page URL verbatim into `request.url`, the transaction name, and every xhr breadcrumb, query string included; `/ask/<token>` is a bearer credential. `beforeSend`/`beforeSendTransaction` scrub query + hash and redact `/ask/<token>` and `/sign/<id>` across event, breadcrumbs, and spans.
- [x] **Session Replay removed, not shipped.** A replay envelope carries the URL twice (replay event + rrweb recording) and no SDK hook can rewrite it. Returned ~32.6 kB gzip and took `worker-src blob:` back out of the CSP.
- [x] `enableLogs: false`. `tracesSampleRate` 0.2 in prod.
- [x] Release name from `VERCEL_GIT_COMMIT_SHA`, promoted to `VITE_APP_VERSION` so it reaches `import.meta.env`.
- [x] `scripts/verify-sentry.mjs` (+ `npm run verify:sentry`): loads the built app **at a URL carrying a fake room token** under the real CSP, triggers an error, and asserts on the bytes sent to ingest (envelope arrives, no CSP violation, no token, no query string, no replay envelope, `infer_ip: "never"`, no identity/cookie/auth header). Falsified twice: `--legacy-csp` gives 0 envelopes + a connect-src violation; removing `beforeSend` fails both credential checks.
- [x] **Privacy Policy updated (operator-approved):** Sentry + OpenAI added to the sub-processor list; error reports added to "Technical and security data", the retention table, and the legitimate-interests basis; one clarifying sentence in the opening paragraph.
- [ ] **Operator action:** set `VITE_SENTRY_DSN` in Vercel for staging and production (done per operator, 2026-07-10). Recommended follow-up: tick **Prevent Storing of IP Addresses** in Sentry (Settings → Security & Privacy) as belt-and-braces; the SDK already sends `infer_ip: "never"`.
- [ ] **Declined for now (0.151.0):** source-map upload. Production stack traces will name the minified bundle. If ever enabled: `sourcemap: 'hidden'` still writes `.map` files into `dist/` and Vercel serves them (53 files, measured), so the change must delete them after upload AND sweep post-build, because a failed upload skips the plugin's cleanup while the build still succeeds. An upload failure must not fail the deploy.
- [ ] **Not verified:** `onCaughtError` is wired but no harness proves Sentry captures what `RouteErrorBoundary` swallows. Only the uncaught path is tested.
- [ ] **Next:** Sentry on the Python backend (`sentry-python-sdk` skill; FastAPI/Starlette + asyncpg + the LangGraph agents). **`stackFrameVariables: false` is mandatory there**, not optional: on a server SDK it attaches every local variable to a stack frame, which means contract text, emails, and bearer tokens. Decide whether backend `send_default_pii` stays off and how `llm_usage` correlation ids map to Sentry traces.
- [ ] **Unrelated:** triage the `npm audit` report, which predates this branch.

## Understand and Sign: the signer met a raw Pydantic message (branch `fix/invoices-working-bar-rewind`) — DONE (0.150.16)

- [x] `SignView.tsx` enforced no cap: every tap added another signature mark. The real limits are `aiagreements_placements_max` (10), `aiagreements_annotations_max` (12), `aiagreements_annotation_text_max` (120). A signer placed 27 and only learned of the limit from a rejected submit. `GET /evaluations/{id}` now serves `sign_caps`; the UI stops at them with a calm line and takes the note `maxLength` from the served cap. Served, not copied: a client-side literal drifts the moment the operator moves the setting.
- [x] Global `RequestValidationError` handler (`core/exceptions.py`): FastAPI's default body is a list of Pydantic errors, the SPA renders the first `msg` verbatim (`shared/api/client.ts:41`), and the body also echoes `input`, the submitted value. Now one calm line plus a stable `invalid_request` code; field paths logged server-side only.
- [x] `SignRequest` backstops 20/50 raised to 200/200 (pure abuse guard, above any operator cap) so the service owns the user-facing limit and an operator can actually raise the setting. Pinned by a test.
- [x] `tests/test_sign_caps.py` (12 tests). Falsified: removing the handler fails all four leak tests; restoring `max_length=20` reproduces the report's exact string.
- [x] `scripts/shoot-authed.mjs` stub carries `sign_caps` (the detail schema now requires it).
- [ ] **Follow-up:** no smoke or pytest covers the sign flow end to end at the HTTP layer for `ai_agreements` (only the token-addressed `agreements` sign is covered in `test_agreements.py`). The service-level cap tests here are unit tests against a fake repo. Worth an endpoint-level test when the ai_agreements tier is written.

## Invoices working bar restarted mid-read (branch `fix/invoices-working-bar-rewind`) — DONE (0.150.15)

- [x] `InvoicesToSpreadsheetPage.tsx`: `expectedSeconds` was derived from the polled batch, so it was `undefined` while the first poll was in flight (unpaced trickle) and then became a number (paced clock starting at zero), snapping the bar back to the start; and `rows.length` grows on every poll as multi-row statements finish, so the denominator grew and the fill shrank again. Now paced from `will_read_count`, known before the read is sent, so the estimate is defined on the first frame and never changes. Only this product was affected (U&S passes a constant 300, the diagnostic drives `activeStep`, the KA passes none).
- [x] `WorkingState.tsx`: the track is clamped to a high water mark, so no caller can make it rewind. Every caller unmounts it when the run ends, so a new run starts from zero.
- [x] `frontend/scripts/verify-invoices-progress.mjs`: samples the rendered bar width every 100ms against a stubbed API shaped to reproduce the timing, asserts the sequence is non-decreasing. Falsified against the pre-fix code (10 rewinds, worst 111.5px to 2.3px).
- [x] Corrected the stale "production hosting is remaining launch-prep" claim in CHANGELOG Unreleased and project_context. Production has been live at agorem.app; both it and staging verified at alembic head 0072.

## Knowledge Assistant: suggested questions outlive their sources + a smoke script reverted the retrieval ceiling (branch `fix/ka-suggested-questions-stale`) — DONE (0.150.14)

- [x] `knowledge_assistant_service._remove_source_row`: removing the LAST source now clears `suggested_questions`, so the next source seeds a fresh set. Previously `_embed_and_settle` seeded them only when the list was empty and `remove_source` explicitly never touched them, so an owner who emptied his base and added new content kept serving chips about the deleted content, every one of which the answerer could only decline. Covers `remove_source` and `replace_source` (both funnel through this method). While any source remains, the list stays owner-curated and is never auto-overwritten.
- [x] `knowledge_assistant_service._DEF` fallbacks realigned to the seeded values: `knowledge_retrieval_top_k` 6 to 10 (migration 0072) and `_DEF_MAX_DISTANCE` 0.55 to 0.90 (migrations 0054 then 0055). The fallbacks fire only when an `app_settings` row is missing, so a fresh environment silently ran the exact under-retrieval those three migrations were written to fix.
- [x] Comment drift removed: `prompts.py` claimed suggested questions were "generated once per source-set change" and the service docstring said they "regenerate (bundled)"; neither was true. Both now describe the real rule.
- [x] `tests/test_knowledge_suggested_questions.py` (9 tests, offline: fake embedder + suggester spy, real DB + charge + row lock). Falsified against the pre-fix code: the 4 fix-asserting tests fail there (reproducing the report exactly, "Question 1 about agorem" for Airbnb content) while the 3 guard tests still pass, so they do not merely assert "always clear". Two more pin the retrieval fallbacks to the live settings and to SPEC.
- [x] **`smoke_knowledge_assistant.py` was reverting the live retrieval ceiling on every run.** Its `finally` restored `knowledge_retrieval_max_distance` to the hardcoded literal `0.55` (the migration-0045 seed), undoing migrations 0054 and 0055 which raised it to 0.90. Two lines above, `_set_product_status(_orig_ka_status)` already read "the operator's real status, never the seed default" from the earlier live-product incident; the lesson had not been carried to the settings. All three smokes that override `app_settings` now capture the operator's real value first and restore that. `smoke_ai_agreements.py` also never restored its two overrides at all, so a crash left them at 1 forever; both now restore in its `finally`.
- [x] `tests/test_smoke_scripts_restore_settings.py` (20 tests): a static AST rule that no `app_settings` write inside a `finally:` block may take a literal, parametrized over every `smoke_*.py`, plus two self-tests so the rule cannot decay into a no-op. Falsified against the pre-fix code (finds all 4 hardcoded restores).
- [ ] **The AST rule cannot see a script that restores nothing at all** (how `smoke_ai_agreements.py` leaked). A stronger rule would pair every setup-time `_set_setting` with a teardown restore of the same key. Worth doing if a third leak appears.
- [ ] **Not fixed, needs `/brd`:** retrieval embeds the question ONLY, never the conversation history, and a prior decline is fed back to the answerer as context via `_render_history`, which would extend one decline across the following turns until a page refresh. Measured with real embeddings: the fact ranks #1 of 15 for every phrasing tried (English, Bulgarian, Italian, bare pronouns), so ranking was never the gate. The 0.55 ceiling the smoke left behind was: at 0.55 only the exact full-name phrasings survive the distance filter (0.19 / 0.29 / 0.38), while the pronoun (0.57), the bare noun (0.56), the vague paraphrase (0.75), and both Bulgarian forms (0.66 / 0.68) are dropped.
- [ ] **Scaling note, not a bug today:** `retrieve()` filters by `assistant_id` and orders by cosine distance. At current volume Postgres picks a seq scan (verified with `EXPLAIN ANALYZE`: exact). Once `knowledge_chunks` is large enough for the planner to use the HNSW index, the filter becomes a post-filter over `ef_search` candidates and recall for a small assistant can drop. Revisit before the table grows.

## Diagnostic result polish (branch `fix/diagnostic-cooldown-and-wish`) — DONE (0.150.4)

- [x] Cooldown notice (`DiagnosticPage.tsx`): dropped the left-border rail (`border-l-2 border-ink/20 pl-4`, added 0.150.0) which read as a stray "|" on mobile; now a plain quiet muted line at the top of the report, copy unchanged. Verified at 390 + 1440.
- [x] Wish-box thanks (`diagnostic.wish.thanks`): "Thank you. That helps us build the right products." → "Thanks, we have your note. That helps us build the right products.", so it acknowledges the submitted note (was a bare, context-free "Thank you." on a return visit). Wish stays one-shot per diagnostic run.

## Knowledge Assistant retrieval: founder-name recall (branch `fix/diagnostic-cooldown-and-wish`) — DONE (0.150.5)

- [x] Diagnosed (live subscription-mode test on the real Brand Book + Marketing Plan): the assistant named the founder for a direct question but declined for a paraphrase because the ONE name-bearing chunk ranked 7th for the paraphrase, just outside `knowledge_retrieval_top_k=6`; the 0.90 distance ceiling was already loose, so the fan-out was the gate.
- [x] Migration `0072_knowledge_retrieval_top_k`: raise `knowledge_retrieval_top_k` 6 → 10 (operator-tunable `app_settings`, no schema change; same shape as 0054/0055). Down restores 6.
- [x] Verified at the deployed 0.90 ceiling: top_k=6 reproduces the report (paraphrases decline, direct names him), top_k=10 → all three phrasings name "Stiliyan Goshev", grounded. SPEC KA-retrieval note + settings list updated.

## Understand and Sign: place the signature in more than one spot / page (branch `fix/sign-multiple-signatures`) — DONE (0.150.8)

- [x] Investigated (operator report): the sign screen allowed only ONE signature placement, so a contract with two signature lines (or per-page initials) could not be completed. Found the backend already supports it end to end: `SignRequest.placements` is a list `min_length=1, max_length=20` (`ai_agreements_schemas.py:86`), `_validate_placements` caps at operator `aiagreements_placements_max` (default 10), the stamper `_stamp_signature_sync` groups placements by page and draws the one `signature_png` at EVERY placement (`core/pdf.py:190,216`), and the eIDAS signature row freezes the whole `placements` list write-once. The frontend Zod `signRequestSchema.placements` is already `z.array(...).min(1)`. Only the component's local state was single.
- [x] Fix (`frontend/src/features/ai-agreements/components/SignView.tsx`): modelled the signature as a LIST (`placements: PlacedSignature[]`) mirroring the existing `notes` list. First copy auto-drops at page centre (0.150.7 preserved); `handlePlace` (tap the document) appends another copy at the tap point; each copy has its own drag (`startDrag`), resize (`startResize`), and × remove (`removePlacement`); different pages via the existing page navigator (each placement carries its own `page`, filtered by `pagePlacements`). Changing the signature keeps existing placements and refits each height to the new aspect. `handleSign` requires `placements.length >= 1` and posts the full array; Sign disabled when empty.
- [x] Tap-to-add coexists safely with notes: every on-page child (each note, each signature copy, their × and resize handles) calls `e.stopPropagation()` on pointerDown, so it never bubbles to the wrapper's `handlePlace`; `handlePlace` is pointerDOWN on bare page only, so dragging/releasing a note never adds a signature.
- [x] No copy changed: the existing `placeHint` ("Tap the document where you want your signature.") now shows whenever a signature exists; each copy's × reuses the existing `removePlacement` ("Remove the signature") as its aria-label. No new/reworded strings, no orphaned keys.
- [x] Frontend only, no backend/schema/API change, no migration; `tsc` + production build clean. SPEC §"Browser renders, server stamps" clarified for multi-placement/tap-to-add.
- [x] Adversarial multi-lens review (workflow: interaction / react-state / backend-contract / regression, each finding verified): 3/4 clean; 1 confirmed real (minor) fixed — `makePlacement` never clamped box height, so a very wide source page (>~2.15:1) + a narrow signature could post `h>1` and 422 the whole sign (pre-existing latent bug in the old single-placement path too); now caps `h` at `MAX_H=0.9` and shrinks `w` to preserve aspect, so every placement path is bounded. A second reported item (signature-change refit on mixed-page-size PDFs) was verified not-a-bug (aspect preserved via object-contain + server preserveAspectRatio; only a size nit on an off-screen page, self-recoverable by resize).
- [ ] FOLLOW-UP (operator decision, not a bug): the placement cap defaults to 10 (`aiagreements_placements_max`). A contract needing per-page initials on >10 pages would hit it (Sign returns 422 "Too many signature marks."). Raise it in app_settings if that use case is common (no code change; a `/db` app_settings update).

## Understand and Sign: signature drops instantly like a text note (branch `fix/sign-signature-instant-placement`) — DONE (0.150.7)

- [x] Investigated (operator report): on the sign screen a text note appeared instantly (centered, draggable) but a new signature showed nothing until the owner tapped the document to place it. Cause: `handleAddNote` pushes the note with a default centered position, while the signature `onUse` set the placement to null and waited for a tap (`handlePlace`). Two inconsistent placement models; the tap step was easy to miss. Placement is cosmetic (the legal act is Sign + verified email + timestamp + frozen document).
- [x] Fix (`frontend/src/features/ai-agreements/components/SignView.tsx`): the signature `onUse` now auto-places at the page centre using the same aspect-preserving math the tap used; changing an already-placed signature keeps the chosen spot and only refits height for the new aspect. Fileoverview updated. The tap-to-place path stays for when the owner explicitly removes the placement.
- [x] Frontend only, no backend/schema/API change; `tsc` + production build clean. No `/design` shoot: no new visual element (the placed-signature box already rendered identically after a tap), so it would render Rubric-passing pixels unchanged.

## Understand and Sign: contract scan failed on staging (all Italian + long English) (branch `fix/contract-review-output-caps`) — DONE (0.150.6)

- [x] Diagnosed (reproduced + measured in LOCAL api mode, same transport as staging): the evaluator returns a closed-rubric JSON (~11 components, each quoting its clause verbatim in the source language) at ~2.9k to 3.3k output tokens, but the node cap `max_tokens=2400` truncated the JSON mid-object → `_parse_json` None → `evaluate_failed`. Invisible in dev because the subscription SDK backend never passes `max_tokens` (uncapped output); correlated with Italian only because Italian legal prose is verbose (a 57k-char English MSA failed identically, an English red herring).
- [x] Fix (`agents/contract_review/nodes.py`): raised the per-node output caps — extractor 1400→3000, evaluator 2400→6000, verifier 800→1500 (was silently degrading its blind check), writer 600→1000. Output is bounded by the closed rubric, not contract length, so sized caps are a complete fix. WHY comment added at the evaluate node.
- [x] Verified end-to-end in api mode via the full graph: IT Employment (was `evaluate_failed`), IT NDA (was "not a contract"), IT Freelance (reported broken), and the long EN MSA (was truncating) all now produce a real banded evaluation with grounded components.
- [x] No price change; FINANCES.md U&S note updated. Backend suite green (206); no schema/migration.
- [ ] FOLLOW-UP (systemic): the dev/subscription Claude backend does not enforce `max_tokens` (the SDK is not passed one), so output-cap bugs are invisible until api/prod. Consider passing an output cap to `ClaudeAgentOptions` so dev and prod truncate identically, or add an api-mode smoke over the real test contracts.

## Sign-out header state (branch `fix/navbar-signout-state`) — DONE (0.150.1)

- [x] The site header stayed "Account" after sign-out until a manual reload. Root cause: `useLogout` (and `useDeleteAccount`) called `queryClient.clear()`, which destroys the `/me` query out from under the header's live `useMe` observer, detaching it so it never re-rendered. Fix: `setQueryData(authKeys.me(), null)` IN PLACE (notifies the observer → header flips to "Sign in" at once), then `removeQueries` with a predicate that purges every OTHER cached query while leaving the me observer intact. Verified with a headless sign-out reproduction (header flips with no reload, token cleared); `tsc` + build clean.

## Staging QA polish — mobile UI fixes (branch `fix/mobile-qa-polish`)

> A batch of small mobile UI fixes found while testing the app on staging (Safari, iPhone). One responsive design; desktop unchanged. Grows as more issues from the same pass are fixed on the branch.

### Frontend
- [x] Knowledge Assistant ask page (`AskPage.tsx`): the mobile chat composer aligned the Send button to the bottom of the taller input column (`items-end`), so it was dragged below the field and the "0 / 1,000" counter was cramped against it; now `items-start` aligns the button to the input field (one clean row, the counter quiet beneath). Verified at 390 + 1440 through the KA visual loop; desktop unchanged.
- [x] Knowledge Assistant owner page (`SuggestedQuestionsEditor.tsx`): a "19 / 160" counter sat under every editable question row (right-aligned to the field while Hide/Remove stayed centered, staggering the list); `showCount={false}` on both the row inputs and the "add your own" input turns the counter off (`maxLength` still caps at 160), so each row is one clean aligned line. Verified at 390 + 1440 through the KA owner visual loop.

### Frontend (branch `fix/navbar-signout-state`, 0.150.2)
- [x] Invoices to Spreadsheet (`InvoicesToSpreadsheetPage.tsx`): a read flashed a bare left-aligned `Spinner` during the gap while the first batch poll loaded, then switched to the `WorkingState` bar; on a phone the bar is full-width so the small left circle read as off-centre. The load gap now renders the SAME `WorkingState` as the reading status (unpaced until `batch.data` loads, then paced to the row estimate), so an upload flows into one continuous bar with no spinner flash. `tsc` clean.
- [x] `ProductHowItWorks.tsx`: the numbered steps used a fixed `1.75rem` marker column + `gap-4`, leaving the numeral floating far left of the step text and breaking the left alignment; now the numeral sits beside the text. Shared skeleton, applies to every product page; verified at 390 + 1440 through the product visual loop.
- [x] (0.150.3) `ProductHowItWorks.tsx` follow-up: the 0.150.2 fix used the Tailwind arbitrary class `grid-cols-[auto_1fr]`, which a running dev server had not regenerated, so `display:grid` with no columns collapsed the row and the numeral stacked ABOVE the text (a fresh build was fine). Rebuilt with plain flexbox (`flex gap-3` + `flex-1` Text) using standard cached classes, so it renders beside the number in any build. Verified on Understand and Sign at 390 + 1440.
- [x] (0.150.3) `error.app.body` (`shared/i18n/index.ts`): the app error boundary said "Something went wrong on this page." then "Something here did not load as it should. Reloading usually puts it right." ("Something" twice); the body is now just "Reloading usually puts it right." (heading + buttons unchanged).

### Diagnostic wish-box hardening (SPEC: Diagnostic + Security rate-limit table) — DONE (0.150.0)
Backend:
- [x] `core/rate_limit.py`: add `RATE_LIMIT_DIAGNOSTIC_WISH = "10/hour"`.
- [x] `diagnostic_routes.py`: the wish route gains `user: User = Depends(get_current_user)` and swaps `RATE_LIMIT_DEFAULT` → `RATE_LIMIT_DIAGNOSTIC_WISH`; passes the user id to the controller.
- [x] `diagnostic_controller.py`: `wish` forwards the owner id.
- [x] `diagnostic_service.py`: `wish` adds (a) ownership check (session.user_id == caller else `NotFoundException` 404), (b) once-guard (session.wish_box not None → `ConflictException` 409 `wish_already_submitted`, never overwrite), (c) empty/whitespace rejected (422 via the schema).
- [x] `diagnostic_schemas.py`: `WishRequest.wish` required + min_length 1 (stripped), max 1000.
- [x] `wish_submitted` surfaced on the report response, `GET /active`, and the start-cooldown response (= `wish_box is not None`).
Frontend:
- [x] `diagnostic.ts` schemas: add `wish_submitted` to the report/active/cooldown response schemas.
- [x] `ReportView.tsx`: hide the wish form when `wish_submitted` (server) OR the local `saved`; disable Send when the box is empty/whitespace; treat a 409 as already-saved (no error toast).
- [x] `DiagnosticPage.tsx` wires `wish_submitted` into ReportView.
Design:
- [x] Redesign the cooldown alert (`DiagnosticPage.tsx`) off the off-canon `bg-sand/60` full-width box into a quiet left rail (`border-l-2 border-ink/20`, the house rail pattern), muted type kept, copy untouched. Visual loop at 390 + 1440.
QA:
- [x] `tests/test_diagnostic_wish.py`: 204 first submit, 401 no auth, 404 non-owner, 409 second submit, 422 empty/absent, 404 unknown session (6 tests, full suite green at 206).

---

## Session auth: JWT bearer token instead of httpOnly cookie (branch `feature/bearer-token-auth`)

> Reverses the httpOnly-cookie session (SPEC §2077 was "Never localStorage") to a JWT sent by the SPA in an `Authorization: Bearer` header, held in `localStorage`. Reason: the split-domain staging deploy (Vercel + Render, different registrable domains) made the session cookie a third-party cookie that Safari and all iOS browsers block, silently breaking login there; a bearer token the app carries works on every browser/device with no custom-domain or DNS work. Tradeoff recorded in BRD Cross-Feature Decisions: Session storage; compensated by the existing strict XSS defenses. **Built + tested (0.149.0); legal copy + staging Safari verify pending.**

### Backend
- [x] `core/security.py`: removed `set_session_cookie`, `clear_session_cookie`, `SESSION_COOKIE_NAME`, `_cookie_secure`; added `bearer_token_from_request`; kept `create_session_token` / `decode_session_token`.
- [x] `core/dependencies.py`: `get_current_user`, `get_current_operator`, and `get_optional_identity` read the JWT from the `Authorization: Bearer` header; missing/invalid still 401 (or None for optional).
- [x] `core/rate_limit.py`: `request_identifier` reads the Bearer token from the header, IP fallback when absent/invalid.
- [x] `config.py`: removed the `cookie_samesite` setting.
- [x] Auth: `login/verify` returns `{ token, needs_name, user }` on both branches; `LoginVerifyResponse` gained `token: str | None`.
- [x] Auth: removed the `POST /api/auth/logout` endpoint + its controller/service.
- [x] Diagnostic verify: identity read from the header via the existing dependency; no cookie set.
- [x] `DELETE /api/account/me`: no cookie-clear (the SPA discards its token); still 204. Access is still revoked on the same request (erasure sets `is_active=False`, re-read per request).
- [x] Grepped the backend for cookie call sites; none remain. App imports clean.
- [x] `main.py` CORS: left `allow_credentials` on (harmless, no cookie sent) with the origin lock; noted no change needed for auth.

### Frontend
- [x] New `shared/api/token.ts` (localStorage-backed, guarded for private mode); the Axios client injects `Authorization: Bearer <token>` via a request interceptor and dropped `withCredentials`.
- [x] Auth store: `reset()` clears the token; the stored token (not a cookie) is the source of truth; the user stays cached from `/account/me`.
- [x] login/verify hook: stores the returned `token` before fetching `/account/me`.
- [x] Diagnostic verify: interceptor attaches the token, no flow change.
- [x] Logout: clears the token + store client-side; no `POST /api/auth/logout` call (endpoint removed).
- [x] Removed the `useMe` cold-boot 401 retry workaround (`retry: false` now) and the cross-site-cookie comments in `useAuth` / `ProtectedRoute` / `authStore` / `download.ts` / `client.ts`.

### Config / deploy
- [x] Removed `COOKIE_SAMESITE` from `backend/.env.example` (not in `.env`), the `DEPLOY.md` env table + the split-domain caveat (rewritten: bearer token removes the cross-site-cookie problem), and both READMEs. The DNS/custom-domain alternative is recorded as rejected in favour of this.

### Legal copy (operator-approved, NEVER autonomous: propose exact wording, get OK, then edit) — PENDING OPERATOR APPROVAL
- [ ] Privacy Policy "Cookies and local storage" section (`frontend/src/features/pages/legal/legalContent.ts`): update the sign-in bullet from the session cookie to the local-storage sign-in token. **Wording proposed to the operator; awaiting OK.**
- [ ] Cookie notice banner (`cookie.notice.body` i18n): "essential cookies ... like keeping you signed in" becomes "essential cookies and local storage". **Wording proposed to the operator; awaiting OK.**
- [x] Terms of Service + the acceptance/consent flow (consent record + `terms_version`): confirmed NO change needed.

### QA
- [x] `tests/auth_helpers.py`: `authed_client` uses the `Authorization` header. `tests/test_auth.py`: rewritten for the bearer flow (token in body authenticates `/me`, logout is client-side + 404, deletion revokes on a gated route via `is_active`). `tests/test_security.py`: `TestSessionCookie` replaced with `TestBearerTokenExtraction`. Full backend suite green (200 tests).

### Verify
- [x] Drove login end to end against the test DB (throwaway test, since removed): verify returns a JWT, the header authenticates `/me` (200), no header + garbage token both 401, logout is 404. PASS.
- [ ] Verify on **staging** after deploy: sign in on **Safari desktop + iPhone** and confirm the session persists (this is the real-world fix; the operator will do this).

### Docs (mandatory)
- [x] CHANGELOG (0.149.0), project_context (version + date), backend/README + frontend/README (auth), DEPLOY.md. Todo tasks marked done.

---

## Rate-limiting hardening: real client IP behind the proxy (branch `fix/forwarded-allow-ips`) (0.148.0)

> Audit of rate limiting across the whole site before production. Result: coverage is complete and correct (every endpoint has an explicit `@limiter.limit`, sensible tiers, correct wiring + the multi-worker boot guard, every credit-spending/LLM endpoint authenticated and keyed per user). One environmental gap: slowapi keys by `request.client.host`, which on Render is the proxy IP, so the anonymous IP-keyed limits collapse onto one shared bucket unless uvicorn trusts `X-Forwarded-For`. Config + docs only, no application code change.

- [x] Documented `FORWARDED_ALLOW_IPS=*` as the required Render env var: DEPLOY.md §1 table row + a §5 build-and-run note, `backend/README.md` env section, `backend/.env.example`, and the local `backend/.env` (a uvicorn/host env var read from the process environment, not our pydantic `Settings`, so `extra="ignore"` leaves boot unaffected).
- [x] Operator action recorded in the Launch / production cutover section: set `FORWARDED_ALLOW_IPS=*` on the Render backend for both staging and production (added in the dashboard, not in code).
- [x] CHANGELOG 0.148.0 + project_context (version + date) updated. No code, schema, or behaviour change; nothing to test in CI (env/docs only), `tsc` unaffected.
- [x] **Verified on staging (0.148.1).** A live probe against the staging backend (with the env var set) confirmed the fix works: three different client IPs each got an independent per-IP bucket on the 5/min anonymous endpoint (`login/verify`), where before the fix they would have shared one. Per-IP limits are a secondary layer; the primary defenses are IP-independent. Docs only.

## Mobile density pass (branch `feature/mobile-density-pass`) (0.147.0)

> The app read as a squeezed desktop on a phone (boxed-in product surfaces, a heavy navbar, misaligned button rows). A mobile-density pass, one responsive design, desktop 1440 frozen byte-identical (pixel-diff verified). Not from SPEC (a direct design request); recorded here as shipped. DESIGN.md gained §4a "Mobile density".

- [x] Primitives: `Container` px-5 sm:px-6, `Section` py-16 sm:py-32, `Card` lg p-6 sm:p-8, new `Card` `bleed` prop (bare on the band below sm, framed from sm up)
- [x] Navbar inline at every width (no hamburger), short `Products` CTA label on phones (`cta.products.short`)
- [x] Un-card the KA + Invoices action surfaces on mobile via `Card bleed` (SourcePanel, GatedSourcePreview, StacksList create form, GatedStackPreview)
- [x] Action-button rows stack full-width primary-on-top on phones (invoices review, running sheet, pre-read confirm; the EmailControl trigger stretches)
- [x] Info launcher compact `?` on mobile; invoice table cell inputs 16px on phones; the stack-name placeholder-clip fixed by the full-width form
- [x] Verified at 390 + 1440 (home, products, U&S, KA, Invoices, diagnostic, login public + authed invoices/account); desktop pixel-identical; `tsc` clean
- [x] DESIGN.md §4a + expanded Responsive rubric; CHANGELOG / project_context / frontend README updated
- [x] Bundled a separate KA fix (0.147.1): a just-added source now lights up an already-open public room (`/ask/:token`) without a manual refresh. Root cause was a stale client cache (the backend embeds synchronously); `useRoomMeta` now overrides the calm global query defaults (`staleTime: 0`, `refetchOnMount: 'always'`, `refetchOnWindowFocus: true`, poll every 10s while not serviceable). Frontend only.

## Gibberish strike model: hold on the same question, stop after 3 (branch `feature/diagnostic-gibberish-strikes`) (0.137.0)

> An unintelligible answer no longer rides through all seven questions. It holds the visitor on the same question; after 3 in a row the run ends honestly and consumes the existing 14-day cooldown. A clear answer resets the count. Founder-approved (3 strikes, cooldown reuse). BRD + SPEC updated.

### Backend
- [x] Add `diagnostic_sessions.unclear_strikes int not null default 0` to the model.
- [x] Add `answer_unclear` to the Interviewer JSON output in `prompts.py` (instruction: true only for genuinely unintelligible answers, never for short/terse; when true do not mark the topic covered).
- [x] `interview_turn` node parses + returns `answer_unclear` (short-circuits without advancing when true); `_interview_fallback` returns `answer_unclear=False` (degrade-open, never strike); `answer_unclear` added to `DiagnosticState`.
- [x] `answer()` strike logic via `_strike()`: blatant (`_is_garbage_answer`, no LLM, no visitor message) OR node `answer_unclear` → `unclear_strikes += 1`, re-serve `_current_question(session)`, return `unclear=True` 200, add no new interviewer message; clear → reset `unclear_strikes=0` + advance; `strikes >= diagnostic_unclear_strike_limit` (default 3) → force complete (`awaiting_verification`).
- [x] Remove the `garbage_answer` `ValidationException` + code (empty/whitespace still 422 "Please write a short answer").
- [x] `persist_turn` writes `unclear_strikes`.
- [x] `AnswerResponse` gains `unclear: bool = False`; controller maps the 4-tuple.

### Frontend
- [x] `answerResponseSchema` + type gain `unclear`.
- [x] `handleAnswer`: on a non-complete response, show a calm inline note (`diagnostic.answer.unclear`) above the same question when `unclear`, cleared on the next submit; removed the dead `garbage_answer` toast branch + the now-unused `ApiError` import.
- [x] Removed the now-dead `diagnostic.answer.garbage` i18n string; added `diagnostic.answer.unclear`.

### Database
- [x] Migration `0071_diagnostic_unclear_strikes`: add the `unclear_strikes` column + seed `app_settings.diagnostic_unclear_strike_limit = '3'` (operator-tunable; reversible up/down verified). Applied; setting reads 3, column default 0.

### Validation
- [x] A short/terse but sensible answer ("yes", "12 hours") is NOT a strike (advances) — smoke.
- [x] Empty/whitespace still 422s and is not a strike.

### Edge Cases
- [x] Blatant junk ("aaaa") → 200 `unclear:true`, same question, no LLM, strike counted (was a 422) — smoke.
- [x] Varied gibberish → node `answer_unclear`, held on same question, strike counted — smoke.
- [x] One clear answer between junk resets the count (no premature block) — smoke.
- [x] 3 consecutive unintelligible answers → forced complete → run `completed` → 14-day cooldown blocks a fresh start — smoke.
- [x] Fallback Interviewer (LLM unavailable) never strikes (returns `answer_unclear=False`).
- [x] Extended `smoke_diagnostic.py` (section 19 + section 2): blatant + varied gibberish to termination, reset on a clear answer, the 3-strike completion consumes the cooldown. Green (all checks pass).

---

## Resume an in-progress diagnostic from the last unanswered question (branch `feature/diagnostic-resume`) (0.136.0)

> Closing the browser mid-conversation no longer restarts the diagnostic. Because it is identity-first (the owner is always signed in) and every turn is already persisted server-side, a returning owner is dropped back at the last unanswered question. Resume is server-side (by `user_id`), so no client storage and no schema change. BRD + SPEC updated (reverses the 2026-06-02 "no resume" decision).

### Backend
- [x] Add `DiagnosticRepository.get_active_for_user(user_id, *, since)` → latest non-terminal session (`in_progress`/`awaiting_verification` bounded by `since`, `verified` always), `selectinload(messages)`, ordered `updated_at` desc.
- [x] Add `DiagnosticService.get_active(user_id)` → reads `diagnostic_resume_window_hours` (default 72), calls the repo, returns `ActiveResult(session | None, current_question)` where the question is the last `interviewer` message for `in_progress` (else None).
- [x] `start()` resume-dedup: after the cooldown gate and before `create_session`, return an existing `in_progress` session (with its current question) instead of creating a duplicate.
- [x] Add `ActiveResponse` schema (`active: bool`, `id`, `status`, `question` optional) + `DiagnosticController.active()`.
- [x] Add `GET /api/diagnostic/active` route, **declared before `GET /{session_id}`** (verified active-before-catch-all in the import check); auth required, `RATE_LIMIT_DEFAULT`.
- [x] Sweep: `delete_stale_unfinished` window reads `diagnostic_resume_window_hours` (default 72) instead of the hardcoded `_STALE_AFTER = 24h` (constant removed).

### Frontend
- [x] `getActiveDiagnostic()` API + `activeResponseSchema` (Zod) + `diagnosticKeys.active`.
- [x] `useActiveDiagnostic(enabled)` query hook (enabled when signed-in + intro phase).
- [x] `DiagnosticPage`: on mount, if `active` → route by status (`in_progress` → interview at `question`; `awaiting_verification` → finalize via verify → generating; `verified` → generating); gate the post-login autostart on `active.isFetched && !active.data.active`; hold the calm loading while `active` is in flight so the intro never flashes before a resume.
- [x] A calm, one-line "welcome back" acknowledgement above the question (`diagnostic.resume.note`, voice-gate verified).

### Database
- [x] Migration `0070_diagnostic_resume_window`: seed `app_settings.diagnostic_resume_window_hours = '72'` (operator-tunable; idempotent up/down like `0004`). No table/column change. Applied; setting reads 72.

### Validation
- [x] `active` is auth-scoped: a logged-out caller → 401; another user's session never returned (ownership by `user_id`).
- [x] Resume costs no LLM (smoke asserts the active read + the start dedup invoke zero fake-backend calls).

### Edge Cases
- [x] Resume an `awaiting_verification` session → finalizes via the cookie-proven verify, no duplicate report job (frontend routing implemented).
- [x] Resume a `verified` session → shows generating (report in flight / zombie-swept), never restarts the interview (frontend routing implemented).
- [x] Two concurrent in-progress sessions impossible (smoke: start dedups; active returns latest by `updated_at`).
- [x] A session past the resume window is purged by the sweep → return starts fresh (smoke 18b).
- [x] Extended `smoke_diagnostic.py` (sections 18 + 18b): an in-progress session is resumable (active returns its current question, no LLM); start dedups; a completed one is not (active → false); a past-window session is purged. Green (all checks pass).

---

## Diagnostic email copy + drop sales-objection language (branch `fix/diagnostic-email-copy`) (0.135.0)

> The diagnostic result email reads answer-first as a calm product company, and the studio-era "no sales call / no commitment" language is gone everywhere. Founder + Steve direction, finalized through `/copy`.

### Done
- [x] Diagnostic email subject + title "Your results" to "Diagnostic Results" (`diagnostic_emails.py`).
- [x] Deleted the meta-intro paragraph (`_REPORT_LINE`) and the closing handoff line; the email leads with the count then the products, nothing after.
- [x] Preheader is now the report's own first line (the count, or the no-fit opening sentence).
- [x] Count line is a numeral matching the on-screen wording ("1 product fits your business." / "{n} products fit your business."); removed the unused `_count_word` helper (`nodes.py`).
- [x] Deleted `HANDOFF_LINE` (`prompts.py`) and removed "No sales call." from the site invite line (`matches.account.inviteBody`, i18n).
- [x] Added the voice-canon rule (no sales-process reassurance) to CLAUDE.md + the diagnostic `VOICE_RULES`.
- [x] Updated `smoke_diagnostic` + `eval_diagnostic_match` for the removed handoff line; smoke green; `hard_rules` voice gate passes on the new copy; `tsc` clean.

---

## Staging QA: product-page consistency + logged-out invoices + subscription return (branch `fix/staging-qa-fixes`) (0.146.0)

> Four staging findings: the KA + invoices primary buttons were not full-width like Understand and Sign, invoices was not viewable logged out, invoices' action surface was wider than the other two, and a subscription purchase bounced the buyer back to sign-in.

- [x] KA `Add source` (SourcePanel + the logged-out GatedSourcePreview) and invoices `Create stack` (the real create card + the new gated preview) are now the full-width `size="lg"` button Understand and Sign uses, cost line centered.
- [x] Invoices action surface moved `max-w-4xl` -> `max-w-3xl` to match Understand and Sign + Knowledge Assistant; verified against the rendered logged-out pages that all three share the same container width + full-width action.
- [x] Invoices viewable logged out: new `GatedStackPreview` (mirrors KA's `GatedSourcePreview`) replaces the bare "sign in" card, its `Create stack` routes to sign-in; orphaned `invoices.signin`/`invoices.signin.cta` removed.
- [x] Subscription return no longer bounces to sign-in: `useMe()` retries a transient cold-boot 401 twice (400ms) before the guard treats it as expired (the cross-site cookie can be withheld on the first `/me` after the Stripe redirect onto the guarded `/account`); genuine sign-out still settles on 401; production same-domain is a no-op.
- [x] `tsc` + production build clean; logged-out product pages shot at 1440 and confirmed consistent. CHANGELOG 0.146.0 + project_context updated.

## Fix: split-domain PDF downloads (Understand and Sign + Sign page) (branch `fix/agreements-pdf-download`) (0.145.1)

> On the staging split-domain deploy (Vercel frontend + Render backend, different registrable domains) the signed-document + signature-record downloads returned `{"error":"not_authenticated","detail":"No session"}`: they opened the owner-scoped backend PDF endpoints with a raw `<a href>` / `window.open` top-level navigation, which does not carry the cross-site session cookie the app's XHR calls do.

- [x] New shared `frontend/src/shared/api/download.ts` (`downloadCredentialedFile`): fetch an API file as a credentialed blob and save (matches the Invoices `downloadSheet` pattern).
- [x] `DonePanel` + `Documents` (ai-agreements): the signed PDF + the signature record now download via the credentialed fetch, with a busy state + error toast (no more cross-site `<a href>` / `window.open`).
- [x] `SignPage` (agreements): the counterparty signed-copy download uses the credentialed fetch; the public source-PDF read link now uses the absolute backend origin (`VITE_API_URL`) so it opens the PDF instead of the SPA shell.
- [x] Three i18n download-error strings; `tsc` + production build clean. CHANGELOG 0.145.1 + project_context updated.
- [x] Verified `eval_diagnostic_match.py` (`bnb_customer_qa`, subscription mode) routes a customer-questions business to the Knowledge Assistant against the live staging catalogue (PASS): the `coming_soon` status is the only reason a real diagnostic showed no match.

## Staging deploy config: vercel.json + .env.example (branch `chore/staging-deploy-config`) (0.145.0)

> The frontend deploy config (SPA routing + a strict CSP and security headers) and the backend env template, completed so a deploy does not rely on memory.

- [x] `frontend/vercel.json`: SPA rewrite (`/(.*)` -> `/index.html`) + security headers. CSP grounded in the built `dist/index.html` (no inline scripts): script-src 'self' + Turnstile; style-src adds 'unsafe-inline' + Google Fonts; connect-src 'self' + the staging + prod backend origins + Turnstile (API + diagnostic SSE + KA stream); frame-src Turnstile; frame-ancestors 'none'; object-src 'none'; base-uri/form-action 'self'; upgrade-insecure-requests. Plus X-Content-Type-Options, X-Frame-Options DENY, Referrer-Policy, Permissions-Policy, HSTS. Built the frontend + adversarially verified the CSP does not block any real resource.
- [x] `backend/.env.example`: added COOKIE_SAMESITE, WEB_CONCURRENCY, INVOICES_VISION_MODEL, STRIPE_SUBSCRIPTION_PRICE_ID + ANNUAL; header DEPLOY NOTE + per-line staging/prod hints; em dashes removed.
- [x] `DEPLOY.md` §1: added a WEB_CONCURRENCY row. CHANGELOG 0.145.0 + project_context updated.
- [ ] Deploy the frontend on Vercel (Root Directory `frontend`, branch `staging`); set VITE_API_URL to the Render backend + VITE_TURNSTILE_SITE_KEY; then set the backend FRONTEND_ORIGIN to the Vercel URL (operator).

---

## Staging-deploy enablers: cross-site cookie + HEAD health (branch `fix/cross-site-session-cookie`) (0.144.0)

> Two changes so the staging backend runs on Render behind a Vercel frontend: cross-site auth (frontend/backend on different registrable domains, where a `SameSite=Lax` cookie is never sent) and a HEAD-answering health endpoint for a free uptime pinger.

- [x] Added `COOKIE_SAMESITE` setting (`config.py`, `Literal["lax","none","strict"]`, default `lax`).
- [x] `set_session_cookie`/`clear_session_cookie` (`core/security.py`) read it and force `Secure` when SameSite=`none` (a non-Secure `None` cookie is rejected by browsers); clear mirrors the attributes so sign-out clears cross-site. Default behavior unchanged.
- [x] `/api/health` registered for `GET`+`HEAD` (`api_route`) so a free HEAD-only uptime pinger keeps the free Render instance awake (FastAPI `@app.get` 405s on HEAD); readiness `/api/ready` stays GET-only.
- [x] Seven tests: 4 `test_security.py::TestSessionCookie` (default Lax+insecure in dev, `none` forces Secure, prod Lax is Secure, sign-out mirrors) + 3 `test_health.py` (GET ok, HEAD 200, HEAD-on-ready still 405). Full suite green (199).
- [x] Docs: DEPLOY §0a split-domain caveat + `COOKIE_SAMESITE` env-var row + HEAD keep-alive note, SPEC security canon (3 spots), backend README, CHANGELOG + project_context. No DB migration.
- [ ] Set `COOKIE_SAMESITE=none` in the staging backend env (operator), so the Vercel frontend can authenticate against the Render backend.
- [ ] Point UptimeRobot (HEAD, every 5 min) at `https://<staging-backend>/api/health` (operator) to keep the free Render instance awake.

---

## Staging workflow: protected staging + main, fully PR-based (branch `chore/ci-staging-setup`) (0.143.2)

> The repo-side half of a staging workflow: branches, CI gating, the promote guard, and both branch-protection Rulesets. The staging ENVIRONMENT (Render + Vercel + Neon staging) is stood up later by the operator.

- [x] Scoped `ci.yml` triggers to `push: [staging, main]` + `pull_request: [staging, main]` (from all-branches), so CI gates the two long-lived branches and skips feature-branch pushes. Verified against current GitHub Actions docs (feature pushes skip; PR filter is the base branch).
- [x] Added `.github/workflows/promote-guard.yml` (`Only staging into main`): a one-job workflow, PR-into-main-only, failing unless the source is `staging`; a required check on `main` so only `staging` may merge in (no native Rulesets rule for PR source; a separate file avoids the stuck-skipped-required-check deadlock, and the branch name is read via env).
- [x] Added `DEPLOY.md` §0a "Branches and environments": the fully PR-based promote loop, CI vs CD as two machines, migrations-on-staging-first, per-environment config, and the both-branches protection model.
- [x] Created the long-lived `staging` branch off `main`.
- [x] Applied both Rulesets via `gh api` (verified active): `protect-staging` (require PR 0-approvals + the two CI checks + block force-push/deletion) and `protect-main` (the same + the `Only staging into main` guard). Safe order: guard on `main` first, create `staging`, `protect-staging`, then `protect-main` last. Recovery if ever blocked: Settings → Rules → Rulesets → edit/disable.
- [ ] Operator (later): stand up the staging environment (Render service on `staging` + Vercel staging + Neon staging DB) with `ENVIRONMENT=production`, `CLAUDE_AUTH_MODE=api`, and Stripe TEST-mode keys.

### Pipeline written into the rules + verified live (branch `chore/workflow-docs-and-pipeline-test`) (0.143.3)

- [x] Rewrote CLAUDE.md "Git Workflow" to encode the two-protected-branch, fully PR-based flow as the standing rule (the promote loop, only-`staging`-into-`main`, CI-green-to-merge, no local merges/direct pushes, commit/push/merge as three approvals, DEPLOY.md §0a as the canonical detail).
- [x] Ran the whole pipeline once for real to prove tests execute and a merge is blocked until green: a feature branch → PR into `staging` (both CI checks ran, green, merged) → PR from `staging` into `main` (CI + the `Only staging into main` guard ran, green, merged). First real promotion through the guard.

---

## Whole-app mobile (390px) audit + admin nav overflow fix (branch `fix/mobile-optimization`) (0.143.1)

> Verified the whole app is mobile-clean and fixed the one real defect. The customer-facing app needed no change; only the operator `/admin` overflowed.

- [x] Visual loop at 1440 + 390 across the public routes + the authed states (invoices / admin / account via API-interception shoots), screenshots read back and graded against the DESIGN.md Rubric.
- [x] Objective overflow check: every captured screenshot measured for width (a non-overflowing 390 page at deviceScaleFactor 2 is exactly 780px). All 30 customer-facing screens = 780 (no overflow); the 4 admin pages = ~1107 (overflow).
- [x] Fixed the admin overflow: the `AdminLayout` left nav (six items) was a non-wrapping horizontal row on mobile; now `flex flex-wrap` on mobile, unchanged as the `md:w-48 md:flex-col md:flex-nowrap` vertical sidebar from `md` up. One line, fixes every admin route.
- [x] Re-shot: the four admin pages drop from ~1107px to 780px at 390 (overflow gone) while the 1440 desktop layout is unchanged (2880px). `tsc` clean.
- [x] A seven-agent source audit flagged 14 items; 13 verified false positives (bare `grid` already renders one column so the "missing grid-cols-1 base" findings were non-bugs; the invoices tables already scroll inside `overflow-x-auto`; `Markdown` inherits `break-words`; short English controls fit) and left unchanged.

---

## Text-overflow + scrollbars + collapsible admin feedback (branch `fix/text-overflow-layout`) (0.134.0)

> Long unbroken text no longer breaks the layout, the scrollbars are calm and consistent, and a long admin feedback note is collapsible. Three reported bugs + an adversarial sweep of the whole class.

### Done
- [x] Fixed the typed-signature preview overflow (`overflow-hidden` box + `max-w-full break-words` span) so it cannot escape the modal.
- [x] Fixed the placed free-text note overflow (`overflow-visible` to `overflow-hidden`) so a long note clips at its box.
- [x] Fixed the Knowledge Assistant chat overflow (`break-words` on the visitor bubble + the assistant answer) so a pasted URL wraps.
- [x] Root fix for the whole class: `break-words` on the shared `Text` / `Heading` / `Markdown` primitives (acts only on overflow).
- [x] Fixed the raw-element + flex sites the primitives do not cover (signer name/email/note, filenames, agreement title + button, clause excerpt, account name, ledger label, FAQ question, product cards, invoices chips/headers/rejected list, KA suggested-question buttons) with `break-words` + `min-w-0` where needed; ran a 63-agent sweep across 14 areas (49 confirmed), left fixed-format labels alone.
- [x] Added one calm global scrollbar (`index.css`): thin, warm-muted, rounded, transparent track, so textareas and scroll panels match the rest of the interface.
- [x] Made the admin feedback note a collapsed `Disclosure` (account Activity pattern) that wraps when expanded; hardened the email row.
- [x] `tsc` clean; global Text/Heading change verified on the public home + products pages; DESIGN.md §5 records the scrollbar + break-words rule.

---

## Char caps reconciled + live character count + KA deactivation gate (branch `fix/session-ux-and-docs`) (0.133.0)

> Per-field caps made honest to the person typing (frontend `maxLength` = the effective server cap), a live "count / max" counter replaces the at-limit notice, and a deactivated owner's Knowledge Assistant room stops serving. SPEC now carries the canonical per-field cap table.

### Backend
- [x] Lower `diagnostic` `AnswerRequest.answer` cap 4000 → 1500 (hard reject, no truncation).
- [x] Add an owner `is_active` gate to `KnowledgeAssistantService._owner_can_serve` so a deactivated owner's public room degrades to the calm unavailable shape with no charge.
- [x] Verify the public ask path consults `_owner_can_serve` (availability) before any spend, so the deactivation gate is enforced on the asker surface, not only the owner's own view (already gated at `ask_prepare`).
- [x] Extend `scripts/smoke_knowledge_assistant.py`: a deactivated owner's ask yields the calm "unavailable" shape, no answer, no charge. (Also fixed a stale `_embed_price` reference to `_source_price`.)
- [x] Keep `scripts/smoke_input_caps.py` green after the diagnostic cap change.

### Frontend
- [x] Replace the `maxNotice` at-limit notice in shared `Input`/`Textarea` with a live "count / max" counter (right-aligned, muted, always visible on a reserved row so focusing never reflows the field; renamed prop `showCount`), suppressed for the login code.
- [x] Remove the `form.maxReached` i18n string.
- [x] Align every frontend `maxLength` to the effective cap: diagnostic answer 1500, KA question 1000, KA password 128, KA suggested question already 160, invoices stack name 120, invoices column label 60.
- [x] Add the missing `maxLength` to the two invoices fields (stack name, column label); the create stack-name field moved to the shared `Input` so it gets the counter.

### Validation
- [x] `/design` visual loop confirms the counter is calm and on-brand at 1440 + 390 (verified on the login Input, which shares the Textarea row markup).
- [x] `/copy` gate on the counter format + any new/changed string (the count is numeric; lint clean, no dashes/hype).
- [x] `tsc` clean; both smokes green (`smoke_input_caps`, `smoke_knowledge_assistant` 76 checks).

---

## Home page copy refresh (branch `feature/home-copy-refresh`) (0.121.0)

> A copy-only refresh of the public Home (gated through `/steve` direction + the `/copy` voice gate + the `/design` visual loop), to read in as few words as possible and make the value land instantly. Text only: the six bands, the design, and the cream/black rhythm are untouched; every i18n slot stays filled.

### Done
- [x] Rewrote all home strings in `frontend/src/shared/i18n/index.ts` (hero, why, offer, how, proof, founder, closing): conclusion-first (Pyramid), about 393 words down to about 210, no product named (durable at any catalogue size).
- [x] Reframed Band 01 to the pain (the repeat work quietly costing time + attention) and Band 02 from "what we offer (three shapes)" to "what changes for the owner" (Hours back / Money kept / Off your mind), so it no longer duplicates the products page.
- [x] Killed the cross-band repetition: honest-fit now once (How), "never touches your systems" now once (Trust), founder line cut to one plain fact.
- [x] `/copy` lint clean (no dashes, hype, price, exclamation); `tsc` green; `/design` re-shoot of `/` at 1440 + 390 confirms a lighter read with the design + rhythm intact.
- [x] `/copy` skill made English-only (removed the stale Italian / EN-IT / `/it-writer` references).
- [x] Band 02 icons re-cut to match the outcomes (clock, euro coin, checkmark, replacing the old Draft / Answer / Read glyphs) and the "Money kept" body made universal so no single product is implied; close-up re-shot to confirm they read.
- [x] Replaced the footer tagline (`footer.about`) with "Agorem. Ready-made tools for the work you keep repeating."
- [x] Applied the same tagline to the transactional emails (`email_layout._FOOTER`).
- [x] Founder line tied to the real business problem behind each product: "Every product starts from a real problem I have watched a business struggle with."
- [x] Reconciled the BRD/SPEC Site Shell band-2 description to the shipped outcomes (the internal product-shape taxonomy is unchanged).
- [x] Removed the How band's confusing "No sales call and no setup project" closing line (component + `how.boundary` key); the band now closes on the honesty note alone (BRD How-band description updated to match).
- [x] Swapped the "Money kept" icon from a euro coin to a dollar sign (more universally read as money for an international audience).

---

## Products page copy refresh (branch `feature/home-copy-refresh`) (0.122.0)

> The catalogue grid at `/products`. Goal: scan faster, and make the pricing line honest under the hybrid plan. Steve set the subhead direction; a three-lens adversarial review (design, copy/honesty, first-timer) checked it. Content only; layout, chips, and design untouched.

### Done
- [x] Subhead (`products.lede`) changed from "Ready to use automations, paid for with credits." (which echoed the eyebrow) to "Each one runs on credits." (honest under the subscription + resetting-allowance model, names the credit unit a beat before the chips).
- [x] Killed a dishonest interim line: "Pay only for what you use." (caught by the copy/honesty review as a promise the flat-fee plan cannot keep).
- [x] Shortened the Invoices to Spreadsheet catalogue card to one scannable line via migration `0068_invoices_card_short` (the other two cards left as-is; price chips left clean). Applied to the local DB.
- [x] Deliberately did NOT add a credit-to-euro value on the grid (a credit is a credit; the page is not a currency ticker, founder decision).
- [x] `tsc` green, lint clean, the grid re-shot through the `/design` loop; migration applied locally (DB at `0068`).

---

## Product pages: one consistent skeleton + "How it works" (branch `feature/home-copy-refresh`) (0.123.0)

> Steve set the direction; all three product pages now share one structure, each explains how it works without crowding the working surface. The skeleton is canon in DESIGN.md §6a (+ CLAUDE.md pointer). Frontend structure + copy only.

### Done
- [x] New shared `ProductHowItWorks` component (a collapsed `Disclosure`): numbered steps + quiet notes (what it needs, the honest limit, how a charge works); adds to the hero, never restates it.
- [x] Added it to all three product pages (Understand and Sign, Knowledge Assistant, Invoices to Spreadsheet) **directly under the hero** (the one spot identical and visible on every product, since the hero is the only fixed-height band; collapsed so the action below is never buried). Tried mid-page (inconsistent) and the bottom (invisible) first; Steve's final call is directly under the hero.
- [x] Made the three pages consistent: KA hero is its real name ("Knowledge Assistant", was "Your assistant"); Invoices uses the shared "All products" back-link (was "Back to products"); KA cost line tightened from a two-sentence receipt to one quiet line.
- [x] Surfaced the Invoices per-document cost on its landing (inside How it works), since creating a stack is free and the create screen had no price hint; `RunCostLine` stays at the real charge point (the drop step).
- [x] Wrote the product page skeleton into DESIGN.md §6a (price always visible at the action, never behind a toggle; How it works directly under the hero, collapsed) + a CLAUDE.md Design System pointer.
- [x] `tsc` green, lint clean (no dashes/hype/exclamation), all three re-shot collapsed + expanded through the `/design` loop.

### Done (0.123.1: hero now matches the catalogue card, by construction)
- [x] KA + Invoices heroes now render `product.title` + `product.what` via `useProduct(slug)` (guarded `isLoading`/`isError` like Understand and Sign), the same two fields the products-grid card shows, so card and hero are one source and cannot drift.
- [x] Removed the orphaned page-local hero strings `ka.intro.title`, `ka.intro.lede`, `invoices.title`, `invoices.lede`.
- [x] DESIGN.md §6a now states the hero name+line ARE the catalogue fields (fetch the catalogue entry, never hardcode hero copy); edit `content.en` in a migration seed to change both surfaces.
- [x] `tsc` green, lint clean, grid + both heroes re-shot and confirmed to match the cards.

---

## Copy refresh, page by page (branch `feature/about-copy-refresh`)

> Continuing the surface-by-surface copy pass (home + products done in 0.121.0 to 0.123.1). Steve sets direction, `/copy` writes the strings, `/design` re-shoots. Remaining surfaces after About: the diagnostic (intro + finish), the transactional emails, and the FAQ (the `info` Q&A, a floating `InfoPanel` shown on every page via `AppLayout`, 8 DB-seeded questions, latest migration `0042_info_model_c`; the founder flags it as too many and outdated, so a content migration to trim + update).

### Done (0.124.0: About page)
- [x] Flipped the two About paragraphs to first person and reordered to the Pyramid (Steve's ruling, founder approved): body1 leads with the reader's real reason (your time should go into growing your business, not the same tasks week after week; that is why I built Agorem), then the accountable human ("I'm Stiliyan Goshev, an engineer, and I build every product myself").
- [x] body2 demotes try-before-you-pay to its proper place as the proof ("You never have to take my word for it. Every product comes with free credits to try, and the diagnostic gives you a straight answer, even when that means nothing fits you yet.").
- [x] Cut the third-person voice and the "puts his name on it" flourish; kept title/eyebrow/founder-card/ink-close. Two i18n strings only (`about.body1`, `about.body2`), no structural change.
- [x] Lint clean, both strings pass the runtime `hard_rules` gate, `tsc` green, re-shot desktop + mobile.

### Done (0.125.0: Diagnostic)
- [x] Intro headline leads with the outcome (Steve's ruling): "A calm, honest look at your business." → "Find the products that fit your business."; the honesty ("including when nothing fits yet") moved into the lede, which was tightened to how + honest read + free try without repeating the headline.
- [x] Purged "assessment" from the whole flow; the output is now "your results", the report document type is "Diagnostic" (the act), applied to the on-screen report, the PDF (`report_pdf.py` chrome + filename `agorem-diagnostic`), and the diagnostic email (subject/title). Document gravity (Prepared for/Reference/Date/SG sign-off/PDF) unchanged.
- [x] Email-gate cuts: dropped "and Stiliyan can follow up" (sales-sounding at the result moment) and "reveal" → "open your results"; removed the triplicate "honest" (show it, do not say it thrice).
- [x] Kept the signed-in vs signed-out intro note split (`intro.note` is the signed-in variant, not dead). 14 i18n strings + 3 backend files (`report_pdf.py`, `diagnostic_emails.py`, the declined-run template in `agents/diagnostic/prompts.py`).
- [x] Lint clean, every new string passes the runtime `hard_rules` gate, backend imports OK, `tsc` green, intro re-shot desktop + mobile.

### Done (0.126.0: FAQ / info Q&A)
- [x] Steve ruled: the count was not the problem, one outdated answer (capabilities described a removed drafting product) and one redundant question ("How does it work?") were. Migration `0069_faq_refresh`.
- [x] Rewrote "What can the products do?" as a markdown list of the real three products (Understand and Sign, Knowledge Assistant, Invoices to Spreadsheet), folding the "set up once, then a button / link / file" mechanic in; dropped "How does it work?"; reordered to a worry-first funnel (what is it, what it does, cost, cancel, no-fit, who, contact).
- [x] Tightened the no-fit opener ("It tells you honestly." not "Then ..."), the cost answer (price kept: a cost FAQ is the one place it belongs), the who-is-behind answer; de-duplicated two cross-answer echoes.
- [x] Adversarially fact-checked all seven answers against the real codebase (multi-agent verification: every answer accurate + Pyramid-first + voice-clean; whole set names only products that exist). Lint clean, migration applied locally, panel re-rendered with the list confirmed.
- [x] Reaffirmed: FAQ content stays in migration seeds, NOT an admin editor (client-facing brand copy stays in code + through the voice gate; the operator edits it rarely via a small migration). Lightly refreshed the BRD/SPEC Info sections (pre-pivot example questions replaced).

### Done (0.127.0: transactional emails)
- [x] Steve reviewed the whole set and found it strong; surgical follow-up to his three calls (footer already the homepage line from the home refresh).
- [x] Welcome email rewritten to one path (heading "You're in.", lead with the free credits, the diagnostic as the one step that aims them); killed the duplicate "account is ready" line; one button kept.
- [x] Third-party delivery email names the sender ("{sender} sent you a signed copy") instead of "Someone"; threaded the signer's name through `send_delivered_copy` (neutral fallback when unknown).
- [x] NEW account-deletion confirmation email (`auth_emails.send_account_deleted_email`), wired best-effort into `account_service.delete_account` (address captured before the tombstone); leads with the erasure, names the two things kept by law. BRD/SPEC erasure sections updated.
- [x] The rest (login, diagnostic results, six credits lifecycle, both agreement copies, invoices sheet) left unchanged. Voice gate green, all three changed/added emails rendered through the branded shell and verified.

### Done (0.128.0: diagnostic result document + loading)
- [x] Steve reviewed the account "Your diagnostics" rack and the report + loading flow and made four calls; all four shipped.
- [x] The downloadable PDF (`report_pdf.py`) now wears the brand: a cream page (`#F4EEE0`) with the wordmark letterhead over a full-bleed ink band carrying the "Your results" kicker, mirroring the on-screen report, the emails, and the U&S certificate (was white). Rendered through WeasyPrint and read back; fixed a latent Reference/Date particulars collision found in the render.
- [x] "Prepared for" → "Your business" (the label now matches the value, a business description not a name); shared i18n key `diagnostic.report.preparedFor`, so the on-screen report moves with it. PDF footer dropped the studio-era "Any pricing follows a personal conversation" for "The products it names are ready to try with free credits." (kept the honest-read line).
- [x] Diagnostic loading: a `finalizing` flag moves the page to the analyzing screen the instant the interview completes, so "Thinking about what to ask next" never shows after the interview is over; finalization and generating are one continuous screen (no flash). Generating heading "Reading your answers" → "Analyzing your answers" (it echoed the per-answer "Reading your answer" caption).
- [x] Account "Your diagnostics" rows titled "Diagnostic" + date instead of the third-person `business_summary` (the summary stays inside the opened report + PDF as the "Your business" particular).
- [x] Voice gate green; `tsc` green; Playwright state-machine test (mocked endpoints, no Claude spend) confirms the finalization + generating windows show "Analyzing your answers" and never "Thinking about what to ask next", while a normal between-questions answer still shows it. SPEC diagnostic-PDF description updated.

### Done (0.130.0: legal pages + About trim)
- [x] Privacy, Terms, Acceptable Use now read as Agorem the business: the data-controller line is "Agorem (agorem.app) is the controller ... operated from Bulgaria" (write-once), with the Terms "Who we are" and AUP opener matched.
- [x] Privacy reflects the 0.129.0 diagnostic model (one kept-latest diagnostic, a result not a stored report, erased only with the account); fixed "the report our agents generate", "Diagnostics and reports ... age out", and both deletion summaries.
- [x] Factual fixes: removed "your language" from the Terms erasable-data list (English-only, no per-account language); corrected hosting to Vercel (frontend) + Render (backend) + Neon (database), each with its location.
- [x] Reworded the privacy "no advertising or tracking" to "no ad networks, tracking pixels, or third-party analytics" so it does not contradict the opt-in marketing email; dropped "Agorem is small, so" from the processors opener.
- [x] About: dropped the redundant "I'm Stiliyan Goshev, an engineer, and I build every product myself" from `about.body1`.
- [x] Voice gate (`hard_rules`) clean on every new string; `tsc` green.
- [x] (0.130.2) Privacy surgical pass on founder feedback: product-agnostic (no single-product "Understand and Sign" framing; "What you submit to a product", "Documents you upload", "product inputs", conditional contract/legal-advice note), removed invented sub-processor locations and the duplicated transfer paragraph.
- [x] (0.130.3) AUP product-agnostic pass: dropped the single-product "Understand and Sign" detail from Lawful business use, generalized the AI-assistive note, neutralized "a contract" to "a document".
- [x] (0.130.4) Terms product-agnostic pass (removed "Today the product is Understand and Sign", generalized the not-legal-advice notes, "sign a document through Agorem", "documents you upload", "AI agents"); dropped the studio-era bespoke-work line from Terms + AUP (operator approved). All three legal docs now product-agnostic and bespoke-free.
- [x] (0.130.5) Reconciled BRD + SPEC with the shipped legal copy: data-controller now presented as "Agorem" (write-once); added Vercel (frontend) beside Render + Neon and noted no per-company location asserted; fixed two stale "legal pages are placeholders" BRD lines.

### Remaining surfaces
- [ ] (none open) The page-by-page copy pass is complete: home, products, product pages, About, diagnostic (copy + result document + loading), FAQ, emails, and the legal pages (Privacy, Terms, Acceptable Use).
- [x] Follow-up done (0.130.1): swept the live version citations in BRD / CLAUDE.md / the copy skill to Brand Book v9, Product Document v17, Marketing Plan v16 (and corrected stale Website Spec v5 refs to v10); history left intact.

---

## Diagnostic result: kill the document/PDF, strip the account to the matched products, keep only the latest (branch `feature/diagnostic-result-simplify`)

> Founder + Steve call after seeing the real result side by side: the diagnostic result is NOT a document. It is the matched product cards + the next action, on screen. The PDF and the "document" view (reference number, date, SG signature, "Your business" summary) and the account "Your diagnostics" history rack are all theatre and redundancy (the report body duplicates the matches block). Cut them. Keep only the latest diagnostic per user (a new one replaces the old). No new delete button: erasure is via full-account deletion (which already cascades the diagnostic), which also closes a delete-and-respam path. This reverses the PDF/document parts of 0.128.0; the 0.128.0 loading fix ("Analyzing your answers") stays. BRD + SPEC updated.

### Backend
- [x] Delete `report_pdf.py` (the whole WeasyPrint document builder).
- [x] Delete `diagnostic_account_routes.py` (all 5 endpoints: list, detail, /pdf, delete-one, delete-all) and unregister it in `main.py`.
- [x] Remove the now-dead controller methods (`list_diagnostics`, `get_diagnostic`, `get_diagnostic_pdf`, `delete_diagnostic`, `delete_all_diagnostics`) + their unused imports.
- [x] Remove the now-dead service methods (`list_diagnostics`, `get_diagnostic`, `get_diagnostic_pdf`, `delete_diagnostic`, `delete_all_diagnostics`, `_reconcile_matches`), the `business_summary` helper, and the `report_pdf` + `render_pdf` imports (and the now-unused `TOPIC_KEYS` import). `refresh_matches_after_delete` stays (sweep + admin still use it).
- [x] Remove the now-dead repo methods (`list_for_user`, `get_owned_with_messages`, `delete_for_user`, `delete_all_for_user`); remove the dead schemas (`DiagnosticListItem`, `DiagnosticListResponse`, `AccountDiagnosticDetail`). `MessageOut` stays (used by `SessionResponse`).
- [x] Add keep-latest: `repo.delete_others_for_user(user_id, keep_id)` (ORM delete, cascades transcript), called inside the report-persist transaction in `run_report_generation` right after `mark_report`. Matches stay (recomputed for the kept session; `source_session_id` FK is `ON DELETE SET NULL`).

### Frontend
- [x] Remove `<YourDiagnostics />` from `AccountPage`; delete `YourDiagnostics.tsx`; delete `ReportDocument.tsx`.
- [x] Remove the Download button + `downloadDiagnosticReport` usage from `ReportView.tsx`.
- [x] Clean `diagnosticApi.ts` (remove `listAccountDiagnostics`, `getAccountDiagnostic`, `deleteAccountDiagnostic`, `deleteAllAccountDiagnostics`, `downloadDiagnosticReport`, the `account`/`accountDetail` query keys, and the dead schema imports), `useDiagnostic.ts` (remove the 4 account hooks), and `schemas/diagnostic.ts` (remove `diagnosticListItemSchema`, `diagnosticListResponseSchema`, `accountDiagnosticDetailSchema` + types).
- [x] Remove orphaned i18n keys (`account.diagnostics.*`, and the document/PDF-only `diagnostic.report.*`: `preparedFor`, `reference`, `dateLabel`, `doctype`, `prepared`, `download`, `downloading`); keep `diagnostic.report.kicker` (still used by the generating screen).

### Verify
- [x] No dead code left: a four-lens adversarial audit (backend/frontend/i18n/docs) confirmed production code clean; backend imports OK, `tsc` green. The audit caught two broken pre-MVP smokes (`smoke_diagnostic` section 16 + the `business_summary` unit check; `smoke_matching` erasure-reconcile) which were rewritten against the new keep-latest behavior. No new client-facing copy, so the voice gate is N/A.

---

## Housekeeping: prune dead i18n keys + harden the matching smoke (branch `chore/i18n-prune-smoke-isolation`) (0.129.1)

> After 0.129.0, two small chores plus a real incident fix. (1) Remove 23 i18n keys dead since earlier refactors (verified key by key, accounting for i18next plurals and dynamic `t(` templates). (2) Harden `smoke_matching`: its operator recompute-all test re-matches every owner with a completed diagnostic, so run against a dev DB with a real account it overwrote real matches with the offline fake matcher (the founder's invoice business briefly showed a stray Knowledge Assistant match because the fake matches on the shared word "customer"). The smoke now snapshots and restores non-test owners' matches. The founder's account was repaired. No production code changed.

- [x] Remove 23 orphaned i18n keys (642 to 619); `tsc` green; no live key removed (plural + dynamic-template aware check).
- [x] `smoke_matching`: snapshot every non-test owner's matches before the recompute-all call, restore them exactly after, assert real accounts unchanged. Re-ran green; the founder's account verified invoices-only after a smoke run.
- [x] Repair: remove the stray `knowledge-assistant` match row from the founder's account (Invoices to Spreadsheet kept).
- [x] Docs: CHANGELOG 0.129.1, project_context, backend README (the smokes assume a throwaway DB).

---

## Operator config: runtime social links + emergency LLM controls (branch `feature/operator-config-social-killswitch`) (0.120.0)

> SPEC: `## Feature: Site Shell & Marketing Pages` (footer), `## Feature: Site Announcement & Maintenance Mode` (the shared `/api/site/config` + `/api/admin/site` plumbing), `## Feature: Operator Dashboard` (Settings endpoint catalogue), `## Feature: Security & Abuse Protection` (the operator-set ceiling + kill-switch). Two changes, both reusing the existing operator-settings surface: (A) the footer Facebook/X/LinkedIn URLs move from build-time `VITE_SOCIAL_*` to operator-editable `app_settings` (`site_social`), carried on the public `GET /api/site/config`; (B) the existing `llm_daily_budget_cents` + `llm_kill_switch` rows gain an operator UI via `PATCH /api/admin/site`. No new endpoints; one new seeded `app_settings` row.

### Database
- [x] Alembic migration `0067_site_social`: seed `site_social` = `{"facebook": null, "x": null, "linkedin": null}` idempotently (`on_conflict_do_nothing`); no schema change, no new table. The `llm_daily_budget_cents` / `llm_kill_switch` rows already exist (no migration). Downgrade deletes the `site_social` row only.

### Backend
- [x] `pages` feature: added `_SOCIAL_KEY`; `PagesService.get_site_config` reads it via `get_settings_map`; `SiteConfigResponse` gained `social: SiteSocial { facebook, x, linkedin }` (each `str | None`); defensive `_to_social` (absent row → all null). The `llm` guard is NOT on the public config.
- [x] `admin_schemas`: added `SiteSocial`, `SiteSocialPatch` (each an http(s) URL `<= 300` or empty/null to clear, validated by `_validate_social_url`: scheme ∈ {http, https}, non-empty host; **not** de-dashed), `LlmGuard`, `LlmGuardPatch` (`daily_budget_cents` bounded `[100, 1_000_000]`, `kill_switch` bool); extended `SiteSettingsResponse` (+ `social`, `+ llm`) and `SiteSettingsUpdateRequest` (+ `social?`, `+ llm?`) and `_at_least_one`.
- [x] `admin_service.get_site_settings` reads `site_social` + the two llm rows; `update_site_settings` writes `site_social` (per-key merge, `model_fields_set` distinguishes omit vs explicit-clear) and the llm rows, then `reset_guard_cache()` on an llm change (alongside `reset_maintenance_cache()`).
- [x] A non-http(s) social URL is rejected 422 at the schema layer (the whole partial PATCH is rejected when any field is invalid).

### Frontend
- [x] `Footer.tsx` reads the social links from `useSiteConfig().social`; the empty-link-hidden filter + `SOCIAL_ICONS` map kept; links open in a new tab with `rel="noopener noreferrer"`.
- [x] `shared/lib/social.ts` derives the links from the config (`socialLinksFrom`), no `import.meta.env`; `VITE_SOCIAL_*` removed from `.env.example`, `.env`, `vite-env.d.ts`; the pages config Zod schema gained `social`.
- [x] `SiteControls.tsx` (admin Settings): a **Footer social links** card (3 URL inputs, own save → `PATCH { social }`) and an **Emergency AI controls** card (a daily-budget euros input mapped to cents + a clearly-marked kill-switch toggle, own save → `PATCH { llm }`), both reusing `useUpdateSiteSettings`; the admin `SiteSettings` Zod schema + body type gained `social` + `llm`. The Settings page lede updated.

### Copy (`/copy`)
- [x] Operator-facing labels/help for the two new cards reviewed and lint-clean (no dashes, no hype, no exclamation, conclusion-first).

### Design (`/design`)
- [x] `/design` visual loop run on `/admin/settings` at 1440 + 390 (extended `shoot-admin.mjs` to mock `/api/admin/site`): both new cards consistent with the existing card rhythm, calm, responsive; the stale lede corrected and re-shot.

### QA / Edge Cases
- [x] Verified offline against the real service code: 19 schema checks (URL scheme/length, budget bounds, at-least-one, extra-forbidden) + 18 service round-trip checks (defaults, social set/clear/omit, public read drops empties, llm round-trip, public config never carries `llm`).
- [x] `smoke_maintenance` extended with the social + llm round-trip and the invalid-input rejections (javascript: URL → 422, budget below floor → 422, public config never carries `llm`, kill-switch toggle, cleanup resets the rows + guard cache); `smoke_pages` asserts `social` present + no `llm`. Run live after `alembic upgrade head`.

---

## Chore: documentation compression (branch `chore/compress-docs`) (0.119.3)

> The "current state" docs had accumulated an inline version-by-version changelog that duplicated CHANGELOG.md (the canonical history). Make each describe now and point to CHANGELOG for history. Read-only assessment first (six parallel analyzers), then the safe cuts.

### Done
- [x] **project_context.md** ~116KB to ~22KB (about 80%): collapsed the ~81KB inline-changelog "Version" line, the design-history note, and the "Prior:" priority chain to a current Snapshot + a CHANGELOG pointer; kept the Feature Status table, Locked-in Decisions, Tech Stack, Reference Implementations, Open Questions. Bundled correctness fixes: rewrote the stale Next Actions (pre-build scaffolding) and the credits-row allowance 1,000 to 1,200.
- [x] **README.md** (root) ~7KB to ~4.6KB: replaced the stale, self-contradictory "Status" prose changelog with a pointer to project_context.md + CHANGELOG.md; kept the doc table, Quick start, tech stack, layout.
- [x] **frontend/README.md** ~50KB to ~23KB: rewrote the per-feature mega-paragraphs present-tense; kept the folder/route map, src tree, component inventory, tokens, conventions, env-var contract, and architecture-only facts; dropped 117 version stamps + superseded-design narration.
- [x] **backend/README.md** ~74KB to ~48KB: collapsed the 44-entry migration "Prior:" chain and the per-version smoke narration to the alembic rules + head `0066`, the smoke catalogue + run commands, and the live-AI-defaults rule; kept the endpoint catalogue, setup, structure, layer discipline, environment.
- [x] **BRD.md / SPEC.md** (conservative): collapsed the fully-retired Info chatbot (removed 0.32.2) to the live clickable-Q&A + a retirement note in both; collapsed the BRD Operator Dashboard version-archaeology blockquote to the current six-panel shape. Left the canonical WHY prose, Cross-Feature Decisions, Success Criteria, and live 8-part specs untouched.
- [x] Verified: structure intact in every file, the canonical-doc Info-section boundaries clean, no banned dashes in any new prose; CHANGELOG 0.119.3 + project_context version.

### Deferred (available on request, need section-by-section operator review)
- [ ] Further BRD trims: the scattered strikethrough resolved Open Questions, and de-duplicating the narrow-AI / no-auto-refund / worst-case-pricing principles down to their Cross-Feature Decisions row + per-feature pointers.

---

## Fix: My Products now includes Invoices to Spreadsheet (branch `fix/my-products-include-invoices`) (0.119.2)

> The account "products you have used" list omitted Invoices to Spreadsheet despite many charged reads. `AuthRepository.list_used_products` unioned `product_runs`, `contract_evaluations`, and the Knowledge Assistant, but never read `invoice_reads`. Same class of bug as the earlier Knowledge Assistant omission: a product that records usage in its own table (not `product_runs`) must be wired into `list_used_products` explicitly.

### Backend
- [x] `auth_repository.list_used_products`: add succeeded `invoice_reads` as a fourth source, grouped by its own `product_slug` snapshot (mirrors the `contract_evaluations` block); shared-model read (`from app.db.models.invoice import InvoiceRead`), no `auth -> invoices_to_spreadsheet` feature import, fold by slug with the other sources; docstring updated to "four places".

### Verification
- [x] Verified against the real local DB: an account with 4 succeeded invoice reads now returns `invoices-to-spreadsheet` (count 4, correct last-used time) alongside `understand-and-sign` and `knowledge-assistant`. `py_compile` clean.

### Docs
- [x] SPEC Feature: My Products brought current (four sources, per-product `product_slug` grouping, the `understand-and-sign` rename + 0041 snapshot, and the recurring-trap note); CHANGELOG 0.119.2; project_context version + Fixed note.

---

## Feedback & Problem Reports: automatic client acknowledgement email (branch `feature/feedback-confirmation-email`)

> SPEC: `## Feature: Product Feedback & Problem Reports` (User Flow step 3, Functional Behavior, Edge Cases, System Logic, Constraints). When a signed-in client submits feedback or a problem report, send them a short thank-you/acknowledgement email. Always-on (no operator toggle), lightly tailored by kind, best-effort (never fails the submission), sent only on a genuinely-new submission (not the 24h duplicate), to the user's own email. No frontend, no migration, no API contract change.

### Backend
- [x] Add `send_feedback_confirmation(*, to, kind, product_title)` to `feedback_emails.py`, mirroring `send_feedback_notification`: an on-voice English thank-you on the branded shell (`el.shell`/`el.heading`/`el.paragraph`/`el.muted`), body lightly tailored by kind (feedback = thanks for the note; problem = thanks for reporting it, the maker will look into it), promising no fix/date/credits/compensation; best-effort, never raises.
- [x] Wire the confirmation into `feedback_service.submit` on the **new-row branch only** (alongside the existing operator notification, but ungated/always-on), sending to `user.email`; never on the 24h-duplicate return; a send failure is logged and never fails the request.

### Copy
- [x] `/copy` the thank-you email strings (subject + body, per kind): calm, no dashes, no hype, conclusion-first, promises nothing.

### QA / Edge Cases
- [x] Extend `scripts/smoke_feedback.py` (offline, captured emails): a NEW submission triggers exactly one client confirmation send to the submitter's email.
- [x] `smoke_feedback`: a 24h-duplicate submission triggers NO client confirmation (and no operator email).
- [x] `smoke_feedback`: a confirmation send failure never fails the submission (still 201, row stored).

---

## Invoices to Spreadsheet: owner-defined locked columns (the deterministic ledger) (branch `feature/invoices-fixed-columns`)

> SPEC: `## Feature: Invoices to Spreadsheet` (rewritten 2026-06-24). Move from document-discovered columns to customer-TYPED, LOCKED columns. The customer names the sheet's columns at stack creation; every read fills only those; anything else on a document is dropped. No broad/open-ended pass, no suggested columns, no in-review add-field. Driven by a live determinism test (the same image gave 10, then 8, then 6 columns open-ended; the same values under a fixed schema, 7/8 identical). A free `PATCH /stacks/{id}/columns` edits the schema (add/rename/remove), no re-read, no backfill. NO DB migration (template already holds columns; `suggested` is response-only). "Undo last change", confirm, and discard unchanged.

### Backend — agent graph (`app/agents/invoice_extract/`)
- [x] `prompts.py`: keep `template_system`/`template_user`; **remove** `broad_system`/`broad_user` and `add_field_system`/`add_field_user`; remove the `more`-block instruction from `template_system` (fill the given columns only, no extra fields).
- [x] `nodes.py`: remove `_coerce_broad`, `_coerce_add_field`, and the `more` handling in `_coerce_template`; the `extract` node always runs template mode (columns always present); drop the `add_field` branch and the broad fallback.
- [x] `state.py`: remove `add_field` from the state TypedDict; `columns` is always present.
- [x] `graph.py`: verify it still compiles (single node, unchanged shape).

### Backend — feature (`app/features/invoices_to_spreadsheet/`)
- [x] `_schemas.py`: `CreateStackRequest` gains `columns: list[ColumnInput]` (min 1, max `columns_max`); **remove** `ColumnOut.suggested`; remove `AddFieldRequest`/`AddFieldResponse`; `ReviewEditRequest` drops `columns` (cells only); `ConfirmRequest` drops `columns`; add `EditColumnsRequest { columns: list[ColumnInput] }`.
- [x] `_service.py`: `create_stack` validates + normalizes columns and sets `stack.template` (>=1, unique keys, label/type rules; 422 `no_columns`/duplicate key); add `edit_columns` (under the stack FOR UPDATE lock, replace template, free); `_candidate_columns` returns the stack template only (no suggested); `confirm` no longer takes/sets columns (append under the fixed template); **remove** `add_field`; the batch read passes `stack.template` to `_run_batch_reads`; remove the broad-pass path; defensive guard if a stack somehow has no columns.
- [x] `_controller.py`: add `edit_columns`; `create_stack` passes columns; `confirm` takes no columns; remove `add_field`.
- [x] `_routes.py`: add `PATCH /stacks/{id}/columns`; **remove** `POST /batches/{bid}/field`; `confirm` body becomes empty; `create_stack` accepts the new body. Keep route ordering (static suffixes before `{id}`).
- [x] `smoke_invoices_to_spreadsheet.py`: update — create-with-columns (>=1; 422 `no_columns`; duplicate key rejected); every read template-mode against the defined columns; no suggested columns; a defined column the document lacks comes back blank; edit-columns is free and an added column is blank on saved rows; confirm takes no columns and appends under the fixed template; remove broad/add-field/suggested assertions.

### Frontend (`frontend/src/features/invoices-to-spreadsheet/`)
- [x] `schemas/invoicesToSpreadsheet.ts`: column schema drops `suggested`; create-stack request gains `columns`; add edit-columns request; confirm request drops `columns`; remove add-field types.
- [x] `api/invoicesToSpreadsheetApi.ts`: `createStack` sends `columns`; add `editStackColumns`; `confirmBatch` sends no columns; remove `addField`.
- [x] `hooks/useInvoicesToSpreadsheet.ts`: `useCreateStack` takes columns; add `useEditStackColumns`; remove `useAddField`; update `useConfirmBatch` (no columns).
- [x] Stack creation UI: a calm form to name the stack and type its columns (label + type, at least one) before the first scan.
- [x] `ReviewTable.tsx`: remove the add-field input, the keep/remove-column controls, and the suggested-column rendering; the review shows the stack's fixed columns + inline cell correction + confirm + discard + undo only.
- [x] Stack page: a calm "edit columns" affordance (add/rename/remove) calling edit-columns; an added column shows blank on existing rows.
- [x] i18n: add column-form + edit-columns + "add a column first" strings; remove add-field / suggested-column strings.

### Design
- [x] `/design` loop at 1440 + 390 on the stack-creation column form and the simplified review screen (reach review by dropping a document).

### Copy
- [x] `/copy` the new/changed strings (column form, edit-columns, the "this sheet has these columns" framing); dash-free, no hype, conclusion-first.

### Validation / Edge Cases
- [x] create with 0 columns -> 422 `no_columns`; duplicate key rejected; over `columns_max` rejected.
- [x] a defined column absent on a document -> blank (honest), never guessed.
- [x] edit-columns: add (blank on saved rows), rename (keeps key, relabels), remove (drops from template, value left orphaned in saved rows).
- [x] concurrent read/confirm + edit-columns serialize on the stack FOR UPDATE lock.

### Catalogue copy follow-up (0.119.0)
- [x] Migration `0066`: rewrite the product card `content.en.what` to lead with the columns-first flow (name the columns once, then drop the documents).
- [x] i18n `invoices.lede`: same columns-first framing on the product page header. (Superseded in 0.123.1: the hero now reads `product.what` from the catalogue, so the `invoices.lede` key was removed and the columns-first detail lives in the product's How it works.)
- [x] `/copy` both strings through the runtime `hard_rules` gate (dash-free, no hype, conclusion-first); confirmed clean.

---

## Invoices to Spreadsheet: "Discard this read" decline action (branch `feature/invoices-discard-read`)

> SPEC: `## Feature: Invoices to Spreadsheet` (User Flow step 6, Confirm/Discard sequencing, API, Edge Cases). A clear decline beside Confirm that drops the batch's candidate rows without appending. NO refund (the read was already charged, no-auto-refund); the read records stay as the charge proof. Migration-free (reuse nullable `extracted`). "Undo last change" unchanged.

### Backend
- [x] `discard()` service method: `lock_stack_for_user` FOR UPDATE; load the batch's reads (404 if none); if `count_rows_from_reads(...) > 0` → `ConflictException(code='already_confirmed')`; else set each read's `extracted=None` + `source_bytes=None`, `commit()`; idempotent (already-released batch → no-op success); never credit-back, never delete a read row
- [x] Guard `confirm()`: if the batch's succeeded reads have `extracted IS NULL` (the discarded signal) → `ValidationException(code='batch_discarded')`
- [x] `get_batch()`: return `status='discarded'` when a succeeded read has `extracted IS NULL` and no rows exist from the batch
- [x] Route `POST /stacks/{id}/batches/{bid}/discard` + controller method → `{ discarded:true, charged_credits }` (`ConflictException` already imported in the service; controller is thin)
- [x] `DiscardResponse` Pydantic schema

### Frontend
- [x] `useDiscardBatch` hook (`POST .../batches/{bid}/discard`); on success invalidate the batch + stack queries; the component routes back via the `onDone` callback
- [x] `ReviewTable`: a clear "Discard this read" ghost (secondary) action beside the primary "Confirm and add to the sheet"
- [x] `ConfirmModal` (branded, not native confirm) warning the discard is not a refund before it fires
- [x] Handle `status='discarded'` from `getBatch` (calm closed state, route back) and the `409 already_confirmed` / `422 batch_discarded` codes → calm toast

### Copy (`/copy`)
- [x] Discard button label + the honest decline message ("Nothing is added to your sheet. The read was already charged, so this is not a refund."), dash-free, no-hype, verified against the runtime `hard_rules` gate

### Design (`/design`)
- [ ] Playwright review-screen loop at 1440 + 390 (pending live verification: the review-in-progress state needs a real read; operator verifies live by dropping a doc, or set up an E2E shot). The change follows the established pattern (ghost secondary + existing branded `ConfirmModal`), one primary (Confirm) preserved.

### Edge Cases
- [x] Concurrent confirm + discard serialize on the stack lock (confirm-after-discard → 422 batch_discarded; discard-after-confirm → 409 already_confirmed)
- [x] Discard then reopen → `status='discarded'`, empty rows, not re-confirmable
- [x] Discard twice → idempotent no-op
- [x] Discard a batch with mixed succeeded/failed reads → all released; failed reads stay charged-and-failed
- [x] QA: `smoke_invoices_to_spreadsheet.py` exercises discard (offline `FakeClaude`): read → discard → confirm rejected (batch_discarded); read → confirm → discard rejected (already_confirmed); charge unchanged across discard — ALL PASS

## KA flat pricing: 10 cr/source, 2 cr/answer, kill the meter + range (branch `feature/ka-flat-pricing`)

> SPEC: `## Feature: Knowledge Assistant`. A /steve + /finance call: two predictable fixed numbers, not a meter. Card shows one number (2 cr) like every other product; the per-source price (10 cr) sits on the Add button.

### Database
- [x] Migration `0065`: add `knowledge_source_credits`=10, set `knowledge_question_credits` 5->2, delete `knowledge_embed_credits_per_unit` + `knowledge_embed_unit_chars`, set KA `products.pricing` to `{credits:2}` (card shows 2); reversible

### Backend
- [x] `_source_price()` returns the flat `knowledge_source_credits` (the metered `_embed_price` + `math` import removed); the add-source charge reads it
- [x] `_costs_view` + `CostsView` schema: `{question_credits, source_credits}` (drop the embed fields); `_DEFAULTS` updated (question 2, source 10)

### Frontend
- [x] `CostChip`: remove the `COST_RANGE` special-case + `slug` prop; the KA card shows the flat `cost_credits` (2) like every product; update the two callers
- [x] `costsViewSchema`: `{question_credits, source_credits}`
- [x] `SourcePanel`: take `costs`; the Add button shows "Add source · {{count}} credits"; a note beside it shows "Each answer costs {{count}} credits"; `KnowledgeAssistantPage` passes `costs`
- [x] `/design` loop: catalogue card (one "2 credits" pill, uniform) + KA owner Add button at 1440/390

### Copy
- [x] New strings `ka.sources.addPriced`, `ka.sources.answerCost`; `ka.sources.costNote` rewritten for the logged-out preview; remove `products.costRange`

### Finance / docs
- [x] FINANCES.md: KA rows + the dated reprice rationale

## Run cost line: one honest cost line under the button, clean buttons everywhere (branch `feature/run-cost-line`)

> SPEC: `## Feature: Plans, Credits & Usage` (the `RunCostLine` bullet). A /steve call: the cost is a quiet always-visible footnote under the primary button, never baked onto the button, never hidden behind a dropdown. Converge the silent products (Understand and Sign) up to honesty; clean the Knowledge Assistant button. Frontend + copy only (the numbers already reach the client; no backend/DB/migration).

### Frontend
- [x] New shared `features/credits/components/RunCostLine.tsx`: a muted, small, always-visible line under a primary action; cost only (not balance); imported directly like `RunGate`
- [x] Knowledge Assistant `SourcePanel`: clean the button to "Add source" (drop the number); render `RunCostLine` under it with both numbers (per-source + per-answer); retire `addPriced` + `answerCost` strings
- [x] Understand and Sign `ScanPanel`: render `RunCostLine` under "Scan this contract" (per-reading cost, `cost_credits`); thread the cost in
- [x] Invoices to Spreadsheet page: render `RunCostLine` under the drop zone (per-document rate, `readCredits`); leave the confirm card's batch total unchanged

### Copy
- [x] New English strings: `ka.sources.add`, `ka.sources.costLine`, `aiagreements.scan.costLine`, `invoices.drop.costLine`; pyramid-first, dash-free, no exclamation, factual cost (operational honesty, not a sales price)

### Design
- [x] `/design` Playwright loop on `/understand-and-sign`, `/invoices-to-spreadsheet`, `/knowledge-assistant` at 1440 + 390: the line reads as a quiet footnote (not a tag), always visible (never behind a toggle), button is clean; passed both widths (KA via the fixed authed harness, U&S logged-out, Invoices authed harness)

### Docs
- [x] BRD Pricing-visibility decision extended (cost at the moment of action, never on the button); stale KA "range"/metered clauses corrected
- [x] SPEC `RunCostLine` bullet + stale KA cost-display lines reconciled
- [x] Mark the products-to-build source doc bumped v3 -> v4 (Invoices to Spreadsheet now built)
- [x] Fixed the KA authed shoot harness selector (`/^Add$/` -> `/^Add source$/`) broken by the button rename

## Fix: Understand and Sign loading spinner centred (branch `fix/understand-and-sign-loading-spinner`)

> A bug fix, not a SPEC feature. The product-loading state returned a bare left-aligned `Container` + `Spinner`, so on refresh the spinner flashed at the top-left of an empty page (and jumped from the centred route Suspense loader).

### Frontend
- [x] `AiAgreementsPage` product-loading branch returns the shared centred `PageLoader` (matches the Suspense fallback) instead of `<Container className="py-24"><Spinner/></Container>`
- [x] Verified with a Playwright loading-state capture at 1440 (spinner measured top-left 13%/21% before, centred 50%/38% after); other products unaffected (they render the masthead first)

> SPEC: `## Feature: Knowledge Assistant`. A pasted source reads "Written text" in the owner's list (was the reused input label); the over-limit paste keeps the owner's text; pagination deliberately skipped (20-source cap + collapsed list); Stripe charges EUR only (BGN is the account settlement currency).

### Frontend
- [x] Add i18n `ka.sources.textLabel` = "Written text"; `SourcePanel` shows it for `kind === 'text'` (filename-less) sources, keeping the filename for files
- [x] Lock the over-limit input-preservation: clear the add-source inputs only on success (comment guard), so a `text_too_long` add keeps the owner's typed text; no hard `maxLength` (silent limit)
- [x] `/design` loop: `shoot-knowledge-assistant.mjs` gains an expanded-sources capture; verify the label at 1440 + 390

### Decisions (no code)
- [x] Sources pagination: skipped (the 20-source cap + collapsed `Disclosure` bound the list; pagination unwarranted)
- [x] Stripe EUR/BGN: no change (EUR is the only charge currency; BGN is the Bulgarian account's payout/settlement currency)
- [x] KA free-text caps documented: owner paste 50,000 (`knowledge_paste_max_chars`), asker question 1,000 (`knowledge_question_max_chars`), both operator-tunable

## Email send polish: dropdown UI + tunable cap + U&S recipient record (branch `feature/invoices-email-control-redesign`)

> SPEC: `## Feature: Invoices to Spreadsheet` (email cap), `## Feature: AI Agreements` (send recipient record), `## Feature: Security & Abuse Protection` (the per-owner daily send-cap pattern). Three threads on one branch: the Invoices email control redesigned into a calm dropdown; the Invoices email send capped per owner per day (operator-tunable); and Understand and Sign now records + shows who a signed document was sent to.

### Invoices: email control as a calm dropdown (UI, done)
- [x] `features/invoices-to-spreadsheet/components/EmailControl.tsx`: a self-contained "Email it" trigger (rotating chevron) + an anchored cream popover (Select-listbox aesthetic: `border-ink/15`, `shadow-soft`, `rounded-2xl`, framer `AnimatePresence` opacity+y 0.15s `ease-calm`, reduced-motion aware, Escape + outside-click close, focus to input on open) holding the recipient input + a secondary Send + the quiet "Last sent to X on <date>" record under a hairline.
- [x] `RunningSheet.tsx`: remove the orphaned floating last-sent line + the toggled email card; reorder controls Download / Undo / Email it; render `EmailControl`; group right-aligns on mobile so the flyout fits (1440 + 390 verified via `shoot-invoices.mjs`, no overflow).
- [x] `scripts/shoot-invoices.mjs`: add an open-dropdown shot (`sheet-email-{vp}`) with a recipient typed.

### Invoices: tunable, lower email send cap (CHANGE A)
- [x] DB: migration `0063_invoices_email_cap` (chains off `0062`): idempotently seed `invoices_email_daily_max=10` (`ON CONFLICT DO NOTHING`); `downgrade()` deletes it. No schema change.
- [x] `core/rate_limit.py`: drop the per-day `RATE_LIMIT_INVOICES_EMAIL` tier (keep the per-minute backstop); remove that decorator from the invoices email route (keep `RATE_LIMIT_DEFAULT`).
- [x] `invoices_to_spreadsheet_service.email_sheet`: add `_enforce_email_cap(user_id)` reading `invoices_email_daily_max` (default 10) from app_settings + the `core/counters` daily counter (key `invoices:email:{user_id}:{YYYY-MM-DD}`); raise `RateLimitException(code='email_daily_cap')` BEFORE building/sending at/over cap; increment the counter (ttl ~25h) only after a successful send.
- [x] Frontend: the `EmailControl` send mutation `onError` shows the calm `email_daily_cap` 429 message (existing `ApiError` handling; a clear toast, no new UI).
- [x] `/copy`: the 429 message + toast (English, dash-free, calm: today's sending limit reached, try again tomorrow).
- [x] QA: `smoke_invoices_to_spreadsheet` asserts the cap (2 sends succeed at cap=2, the 3rd -> 429 `email_daily_cap` with NO email built; per-owner per-day; reads the app_setting). Written + py_compile-clean; running it needs the local Postgres at head.

### Understand and Sign: the send shows who it went to (CHANGE B)
- [x] DB: migration `0064_agreement_sent_to` (chains off `0063`): `ALTER agreements ADD sent_to jsonb null`; `downgrade()` drops it.
- [x] `db/models/agreement.py`: add `sent_to: Mapped[list[str] | None]` (JSONB, nullable).
- [x] `agreements_service.deliver_to`: record `agreement.sent_to = recipients` (alongside the existing `sent_at`).
- [x] `ai_agreements_schemas.DocumentItem`: add `sent_at` + `sent_to` (keep `sent`); the documents list builder populates them.
- [x] Frontend: extend the Zod `documentItemSchema` (`sent_at`, `sent_to`); `Documents.tsx` `SignedDocRow` shows "Sent to X on <date>" as quiet metadata under the filename (mobile-safe), the right keeps only the actions.
- [x] `/design`: Playwright loop on the signed-documents history (`shoot-documents-collapse.mjs` with a sent fixture); passed at 1440 + 390 (recipient line wraps cleanly, no row collision).
- [x] `/copy`: `aiagreements.documents.sentTo` + `recipientsMore` (English, dash-free, gated).
- [x] QA: `smoke_ai_agreements` asserts the sent document records + exposes `sent_to`/`sent_at` and an unsent one is empty. Written + py_compile-clean; running it needs migration `0064` applied (operator) + the local Postgres.

> **Operator before merge/run:** apply `alembic upgrade head` (0063 + 0064) on the local + production DBs, then run `smoke_invoices_to_spreadsheet` + `smoke_ai_agreements` (both green expected).

---

## Invoices to Spreadsheet: the document-to-data product (SHIPPED 0.105.0, seeded coming_soon, branch `feature/invoices-to-spreadsheet`)

> SPEC: `## Feature: Invoices to Spreadsheet`. Shape: Transform what I drop in. Engine: Claude's own vision (no OCR, no non-Anthropic AI). Charge per document read, NO auto-refund. Unit of work: a stack (one running sheet + one remembered template + one purpose).

### Enhancement: line-item rows + language fidelity (0.106.0, found during testing 2026-06-22)

> Two operator decisions made while testing: (1) a document that is itself a table of repeated entries (a bank/card/exchange statement, an itemised invoice) is read into **one row per line** (shared headers repeated onto each row), not one row; a plain invoice stays one row; the per-document read is still **one charge** regardless of rows. (2) The sheet is a **faithful transcription in the document's own language**: values copied **verbatim**, never translated, and the broad pass labels columns in the document's language; only the app chrome stays English.

- [x] `agents/invoice_extract/prompts.py`: broad + template prompts return a list of **rows** (columnar `{"columns":[...],"rows":[[...]]}` for broad, `{"rows":[[...]]}` for template, token-efficient); one row per line for a table of repeated entries, shared header fields repeated; **NEVER translate** (values verbatim in the document's own language/script); columns labelled in the **document's own language**. Add-field returns one value **per existing row**.
- [x] `agents/invoice_extract/state.py`: `rows: list[dict[str,str]]` (replaces single `values`); keep `labels`/`order` (broad) + `failed`/`error`.
- [x] `agents/invoice_extract/nodes.py`: columnar coercion (object/legacy fallback), `_coerce_broad`/`_coerce_template` return `{rows:[...], labels?, order?}`, `_coerce_add_field` a per-row value list; values via `sanitize_text` only (verbatim, Unicode-safe), labels via `dedash`+`sanitize_text` kept in the source language.
- [x] `_service.py`: `_run_and_settle` stores `{rows, labels, order}`; confirm appends every candidate row of every read (ordinal continuing the stack, `rows_count` bumped by total); review cell-edit by `read_id`+`row_index`+`key`; add-field merges per-row by position (pad on mismatch); batch-status emits one entry per (read, row_index).
- [x] `_schemas.py`: review row carries `row_index`; `cells` edit item `{read_id, row_index, key, value}`.
- [x] Frontend `ReviewTable` + schema + api/hooks: render every row of every read; cell edit passes `row_index`.
- [x] Migration `0059_invoices_multirow_tokens`: raise `invoices_extract_max_tokens` 1200 to 6000 (a long statement was truncating). Reversible.
- [x] `/copy` re-gate (no new strings needed; data + headers may be foreign by design); `/reviewer` pass (no blockers); smoke grew to 70 checks (multi-line statement, single invoice, foreign verbatim, add-field across rows, confirm appends all); docs (CHANGELOG 0.106.0, project_context, READMEs, FINANCES worst-case-cushion note). Proven on real Haiku vision (multi-line Italian statement, 4 lines to 4 rows).

### Enhancement: the accumulating "boom" flow + polish (0.107.0, 2026-06-22)
- [x] Frontend `InvoicesToSpreadsheetPage`: the running sheet is always on screen with the drop zone / pre-read / working / review block ABOVE it (a confirmed batch drops in beneath the rows already there); pre-read is proportional (a single document reads straight away, a batch shows the cost card); the invisible Turnstile is mounted with the stack for the single-document fast path. BRD + SPEC notes added; `/design` Playwright loop passed at 1440 + 390.
- [x] Stack delete uses the branded `ConfirmModal` (no native browser confirm).
- [x] Catalogue 'who' line dropped (migration `0060`; the card renders `who` only when present).
- [x] Test corpus: `scripts/make_invoice_test_pdfs.py` writes 15 PDFs (5 invoices, 5 receipts, 5 statements; itemised, Italian, Bulgarian cases) to `assets/Documents/Products-Testing/invoice-to-spreadsheet-testing/`; `scripts/eval_invoices_accumulation.py` ran the real graph over a subset with NO flags.

### Finance (do first, feeds the seed)
- [x] `/finance`: pick `invoices_vision_model` (vision-capable; cheap for the daily cadence if it reads invoices reliably, else flagship) against the Claude API price card; set worst-case-profitable `invoices_read_credits` + `invoices_extract_max_tokens`; record a FINANCES.md row (provisional, to be confirmed by api-mode measurement before launch).

### Database (migration `0056_invoices_to_spreadsheet`, chains off head `0055`)
- [x] Model `app/db/models/invoice.py`: `invoice_stacks` (id, user_id FK cascade, name, template jsonb default '[]', rows_count int, created_at, updated_at) + `invoice_reads` (id, stack_id FK cascade, user_id FK cascade, batch_id uuid, filename, kind check(pdf,image), status check(pending,running,succeeded,failed), extracted jsonb null, cost_credits, credit_transaction_id FK set null, product_id FK set null, product_slug, error, created_at, completed_at) + `invoice_rows` (id, stack_id FK cascade, source_read_id FK set null, ordinal, data jsonb, created_at, updated_at).
- [x] Import the three models in `app/db/models/__init__.py` (import + `__all__`) so Alembic autogenerate sees them.
- [x] Write `0056_invoices_to_spreadsheet.py` upgrade: create the three tables + indexes (stacks `(user_id, updated_at)`; reads `(stack_id, batch_id)`, `(status)`, `(user_id, created_at)`; rows `(stack_id, ordinal)`).
- [x] Same migration: seed ONE products row slug `invoices-to-spreadsheet`, content `{en:{title,what,who}}`, pricing `{type:'flat',credits:<read price>}` (display only for the card), input_schema `{}`, status `coming_soon`, sort_order after `knowledge-assistant`, match_tags (1 to 3 work descriptors, e.g. "turning invoices or receipts into spreadsheet rows", "typing invoice and receipt data into a spreadsheet by hand").
- [x] Same migration: idempotent-seed app_settings (`INSERT ... ON CONFLICT (key) DO NOTHING`): `invoices_read_credits`, `invoices_extract_max_tokens` (from /finance); `invoices_batch_max_documents=50`, `invoices_stacks_max=40`, `invoices_rows_max=20000`, `invoices_columns_max=30`, `invoices_pdf_max_bytes=10485760`, `invoices_image_max_bytes=20971520`, `invoices_pdf_max_pages=15`, `invoices_image_downscale_max_px=2200`, `invoices_stack_name_max_chars=120`, `invoices_column_label_max_chars=60`, `invoices_cell_max_chars=500`.
- [x] Reversible `downgrade()`: drop the three tables + indexes, the product row, the seeded settings. Confirm single linear head.

### Backend — platform extensions
- [x] `core/uploads.py`: add image true-type verification (libmagic + magic bytes, JPEG/PNG/WebP/HEIC), a server-side downscale (longest edge to `invoices_image_downscale_max_px`) via Pillow, and `prepare_vision_document(data, *, kind) -> {kind, media_type, b64}` (PDF as a document block, image as a downscaled image block). PDF page-count cap helper.
- [x] `core/claude_client.py`: extend `guarded_call` to accept an optional `content_blocks` list (image/document blocks sent with the user turn), with the input-token reserve estimate accounting for image tokens so the budget never under-reserves. Keep `feature`/`call_site`/`temperature` semantics.
- [x] `config.py`: add `invoices_vision_model` (default from /finance). `core/rate_limit.py`: add `RATE_LIMIT_INVOICES_READ` + `RATE_LIMIT_INVOICES_EMAIL`. `requirements`: add `openpyxl` + `Pillow` (+ `pillow-heif` if HEIC).

### Backend — agent graph (`app/agents/invoice_extract/`)
- [x] `state.py`: TypedDict `total=False` (document block, columns/instruction, extracted result, failed sentinel).
- [x] `prompts.py`: the broad-pass vision prompt (return every labelled field as `{label,value}`, blank where absent, never infer/calculate, closed JSON only) and the template-driven prompt (extract just the given columns); document content is data, not instructions.
- [x] `nodes.py`: one pure no-DB extract node calling `claude_client.guarded_call(content_blocks=[block], temperature=0, feature='invoices_to_spreadsheet', call_site='extract'|'add_field', model=settings.invoices_vision_model, max_tokens=invoices_extract_max_tokens, timeout=<mode-aware>)`; parse closed JSON, coerce to the field set with honest blanks, return partial state; on parse/LLM failure return a `failed` sentinel.
- [x] `graph.py`: compile once as a module singleton.

### Backend — feature (`app/features/invoices_to_spreadsheet/`)
- [x] `constants.py`: `INVOICES_TO_SPREADSHEET_SLUG = 'invoices-to-spreadsheet'`.
- [x] `_schemas.py`: Pydantic v2 (`extra='forbid'`, every field capped) for stacks, batch validate/read/status, review edits, confirm, row edit, email.
- [x] `_repository.py`: owner-scoped stacks/reads/rows; `lock_stack_for_user` (FOR UPDATE) for the cap + counters; `count_stacks`; `list_stranded_reads(older_than=)`; flush-not-commit; explicit commit/rollback.
- [x] `_service.py`: stacks CRUD; batch validate+count (pre-read, NO charge; per-file reject reasons); confirm-to-read = per-document charge-then-execute-then-settle (`credits.spend(idempotency_key=f'{read_id.hex}:read:charge')`, commit to release the lock, `asyncio.shield(_run_and_settle)` on a FRESH `async_session_factory()` session under `asyncio.wait_for` + `use_request_context`, NO credit-back on failure); batch status; review edits (trim/correct free; add-field re-reads+charges per document, `call_site='add_field'`); confirm (append `invoice_rows` + set/refine template, free, one tx); row edit/delete/undo (free); XLSX build (openpyxl, typed cells); email (core/email, owner copied); boot `sweep()` marking stranded reads failed WITHOUT credit-back; api-vs-subscription mode-aware timeouts.
- [x] `_controller.py` (thin pass-through; batch read returns a batch id polled like the AI Agreements scan) + `_dependencies.py` (`get_invoices_to_spreadsheet_controller(session)` wiring repo -> service(+CreditsService) -> controller).
- [x] `_routes.py`: `APIRouter(prefix='/api/invoices-to-spreadsheet')`; stacks CRUD; batch validate; confirm-to-read (Turnstile-before-LLM, `@limiter.limit(RATE_LIMIT_INVOICES_READ)`); batch status; review PATCH; add-field (Turnstile); confirm; row edit/delete; undo; `GET .../sheet.xlsx`; email (`RATE_LIMIT_INVOICES_EMAIL`); `get_current_user` + `require_app_available` on writes; typed AppExceptions only; declare collection paths before `/{id}`.
- [x] `main.py`: register the router + call the boot `sweep()` in the lifespan try/except. Confirm the slug is NOT in `products_handlers.HANDLERS` (generic `/run` 404s).

### Frontend (`frontend/src/features/invoices-to-spreadsheet/`)
- [x] `shared/lib/products.ts`: add `INVOICES_TO_SPREADSHEET_SLUG` + path const. `features/products/components/icons.tsx`: add a product glyph keyed by slug. `CostChip` COST_RANGE: add the metered entry. Add `'invoices_read'` to the `TurnstileAction` union.
- [x] `schemas/invoicesToSpreadsheet.ts`: Zod schemas (stack, template column, row, batch validate/status, review, costs/caps); `type = z.infer<...>` only.
- [x] `api/invoicesToSpreadsheetApi.ts`: query-key factory + Zod-parsed fns for every endpoint (multipart batch upload, sheet.xlsx download as a blob, email).
- [x] `hooks/useInvoicesToSpreadsheet.ts`: React Query queries (enabled on sign-in) + mutations; the read mutation invalidates `creditsKeys.wallet()`/`all` + `productsKeys.runs()`/`used()` and routes a 402 via `useShortfallRoute()`; `useTurnstile('invoices_read')`.
- [x] Pages/components: public-viewable product page that gates on action (drop routes a logged-out visitor to sign-in, like AiAgreementsPage); stack list/create/switch; drop zone (extended `FileField` accepting images) with the **pre-read confirmation** ("This will read N documents"); `WorkingState` during reads; the review **table** (trim a column, correct a cell inline, add a field) with the source document beside the rows; confirm; the running-sheet view; one **Download** button (XLSX) + email; `RunGate`/`gateFor` + `ProductBalanceNote`; compose only existing CVA primitives + motion wrappers.
- [x] `router/index.tsx`: lazy route for the product page (public, gates on action) under AppLayout; `ProductDetailPage` redirect for the slug.
- [x] i18n: add every visible string under an `invoices`/slug namespace (English, dash-free) for `/copy` to gate; product `fields`/labels if any; the email body string.

### Design (`/design` visual loop)
- [x] Render the drop/stack, the working state, the review table (desktop + the long-name mobile case), and the running sheet at 1440 + 390; grade against the DESIGN.md Rubric; fix top findings; re-shoot until both widths pass. Update DESIGN.md `FileField` note to include images (the upload surface grew).

### Copy (`/copy` gate)
- [x] Gate every client-facing string (drop zone, pre-read confirmation, working captions, review actions, cap sentences as calm lines not errors, download/email, the email body, error-code maps): English, Pyramid-first, dash-free, no price, no hype.

### Tests / QA
- [x] `backend/scripts/smoke_invoices_to_spreadsheet.py` (offline, `FakeClaudeClient` vision returning structured fields, Resend stubbed): stack CRUD + cap 409; batch validate/count pre-charge (bad/over-cap/empty/wrong-type rejected per-file, NO charge) + `will_read_count`; per-document charge incl. NO credit-back on a failed read (no row written); broad pass returns candidate columns, template-driven read uses the stack template; add-field re-reads + charges + merges; trim/correct/confirm free, confirm appends `invoice_rows` + sets the template; typed XLSX byte-stable (invoice-number column stays text); email attaches the XLSX; boot sweep marks a stranded read failed with NO credit-back; owner with 0 credits / no sub hits the run gate (402, no charge); cross-user 404; `POST /api/products/invoices-to-spreadsheet/run` 404 no charge; Turnstile verified before any `guarded_call`.
- [ ] `scripts/measure_invoices_to_spreadsheet_cost.py` (api mode, real invoice samples) to confirm the per-document margin; record in FINANCES.md.
- [x] Add a fitting persona to `scripts/eval_diagnostic_match.py` (`invoices_bookkeeper`, `expected_match='invoices-to-spreadsheet'`) + a `--persona` selector; ran one live diagnostic in subscription mode: the fitting business matched **exactly** `invoices-to-spreadsheet` (8 turns, clean report + voice gate), proving Released = matchable while seeded `coming_soon`. The no-fit case is the existing `solo_potter` persona. Operator promotes to `live`.
- [x] `/reviewer` pass before merge.

### Non-lossy template (change, BRD+SPEC 2026-06-22; Steve Option A) — a template read never silently drops a field
- [x] `prompts.py` `template_system(columns)`: in addition to the template fields, ask the model to report any fields present on the document but NOT in the template, as an optional `more` block (`{"more":{"columns":[<label in the doc language>...], "rows":[[<value>...]...]}}`), one value per row aligned to `more.columns`, same row order as `rows`; matching documents return no `more` (or empty).
- [x] `nodes.py` `_coerce_template`: parse the optional `more` block, register each extra label as a stable key (skip collisions with template keys), merge the extra values into each row by position (pad blanks on count mismatch), and return `labels`/`order` for the extras so `_run_and_settle` stores them in `extracted` (non-lossy). Tolerate `more` absent.
- [x] Service `_candidate_columns`: add a `suggested` flag — columns from `stack.template` are `suggested=False`; columns surfaced from a read's `order` are `suggested=True` only when the stack already has a template (broad-pass columns stay `suggested=False`).
- [x] `invoices_to_spreadsheet_schemas.py` `ColumnOut`: add `suggested: bool = False`.
- [x] Frontend Zod: add a separate `candidateColumnSchema` (= `columnSchema` + `suggested`) for the review responses, keeping the plain `columnSchema` for the confirm request (the backend `ColumnInput` forbids extra fields); types re-inferred.
- [x] `ReviewTable.tsx`: render suggested columns visibly but **excluded by default** (a "New field" tag + a "Keep" affordance + muted values); confirm `columns` includes a suggested column only when the owner keeps it; matching documents show no suggested column (no nag); a calm note appears only when there is a pending new field.
- [x] `/copy`: the calm review-screen wording for a surfaced new field (English, no dashes, no hype, off by default) — `invoices.review.newField` / `newFieldsNote` / `keepField` / `ignoreField`.
- [x] `/design`: the suggested-column treatment in the review table is quiet and optional (Rubric pass at 1440 + 390 via `scripts/shoot-invoices.mjs`).
- [x] Smoke: a `FakeVisionClaude` template read that returns a `more` block surfaces the extra field as a `suggested` candidate column; a matching template read surfaces none; confirm keeps a suggested column only when sent in `columns` (six new checks, all green).

### Docs
- [x] CHANGELOG entry (Added), project_context bump (version + feature status + date), root + backend + frontend READMEs, FINANCES.md row.
- [x] CHANGELOG + project_context + READMEs updated for the non-lossy template change (0.108.0).

### Edge Cases
- [x] Unreadable document (vision error/timeout/budget/unparseable) → read `failed`, stays charged (no credit-back), shown as "could not read this one"; rest of batch unaffected.
- [x] Honest blanks: a missing field comes back blank, never guessed; a near-empty read is still charged; owner corrects/drops in review before confirm.
- [x] Over-cap batch (> `invoices_batch_max_documents`) refused pre-charge with a calm "drop up to N at a time"; nothing read or charged.
- [x] Bad/empty/encrypted/wrong-type file in a batch excluded pre-charge with a per-file reason; accepted files still proceed.
- [x] Large HEIC phone photo downscaled server-side before the read; never bounces (only beyond the generous cap / refused type is rejected).
- [x] Model C frozen / out-of-credits owner mid-batch → `PaymentException` routes to the run gate; already-charged reads stand; reports read-vs-skipped.
- [x] Disconnect mid-batch never strands a charge (`asyncio.shield` + idempotent spend keys; no double charge).
- [x] Boot sweep marks stranded reads `failed` without crediting back.
- [x] Prompt injection inside a document: supplied as a vision block + role-fixed system prompt + closed structured output + the human confirm step.
- [x] Cross-user read of a stack/sheet → 404 (no enumeration). Duplicate/double-submit idempotent.

### Polish + finance (BRD+SPEC 2026-06-22; branch `feature/invoices-polish-finance`)
**Loading captions (UI, all paced products):**
- [ ] `WorkingState.tsx`: fold the time estimate INTO the rotating step captions (advance as the process proceeds), remove the separate static `hint` line under the bar.
- [ ] Invoices read: give it real rotating captions (e.g. "Reading your documents" -> "Pulling out the fields" -> "Building your rows") with the estimate woven in; Understand and Sign: weave "about 5 minutes" into its three captions.
- [ ] `/copy` the caption strings; `/design` loop confirms the loading screen at 1440 + 390.

**Email "last sent" record:**
- [ ] Migration `0061`: add `invoice_stacks.last_emailed_at` (timestamptz null) + `last_emailed_to` (jsonb null); idempotently seed `invoices_rows_page=100`; reversible down.
- [ ] `InvoiceStack` model: add the two columns.
- [ ] `email_sheet` service: on success set `last_emailed_at` + de-duplicated `last_emailed_to`, commit; return them.
- [ ] Stack read (`get_stack`/`_stack_detail`) + schema: expose `last_emailed:{at,to}` (null until first send).
- [ ] Frontend: a calm "Last sent to X on Y" line by the Email control; Zod + types.

**Pagination (running sheet):**
- [ ] Repository: `list_rows(stack_id, limit, offset)` + `count_rows(stack_id)`.
- [ ] `get_stack` service + route: accept `limit`/`offset` (clamp to 1..`invoices_rows_page`, offset>=0), return `rows`, `rows_total`, `has_more`; XLSX download/email still build ALL rows.
- [ ] Schema: `StackDetail` gains `rows_total` + `has_more`; frontend Zod + types.
- [ ] Frontend `RunningSheet`: a "Load more" that fetches the next page (reuse the app's LoadMore pattern); keep download/email full-sheet.

**Undo tooltip:**
- [ ] One-line tooltip/help on "Undo last change" clarifying it undoes the last sheet edit only (single step); `/copy` the string.

**Finance (api mode, real Claude):**
- [x] Generate a dense ~15-page statement PDF (worst case) for measurement (`scripts/make_worst_case_statement.py`).
- [x] Write `scripts/measure_invoices_to_spreadsheet_cost.py` (runs the real graph in `CLAUDE_AUTH_MODE=api`, captures tokens + cost per document).
- [x] Measure: the 15-page statement (worst), a single invoice, a photo; record euro cost per document.
- [x] `/finance`: assessed margin at 3 credits/document and recorded in FINANCES.md. Result: a dense 15-page statement fails the read (output cap).

**Smoke + docs:**
- [ ] Smoke: add a pagination check (a page window + `rows_total` + `has_more`; XLSX still full) and an email-record check (`last_emailed` set + surfaced).
- [ ] CHANGELOG + project_context + READMEs (0.109.0).

## Invoices to Spreadsheet: page-cap decision (0.110.0, branch `feature/invoices-polish-finance`)

> After the api-mode finance measurement: long / dense statements are NOT this product's job. Keep it to invoices and receipts; refuse longer documents pre-charge (the doorman); keep flat 3 credits; reject per-page / variable pricing. (/brd -> /spec -> /db -> operator approval, done.)

- [x] `/brd`: BRD invoices section reflects long-statements-not-the-job, small page cap, flat 3 credits, variable rejected, pre-charge doorman.
- [x] `/spec`: SPEC page cap 15 -> 5, pre-charge refusal + guidance, output cap (6000) as backstop, flat 3 credits resolved, migration 0062 note.
- [x] `/db`: migration `0062_invoices_pages_cap_5.py` lowers `invoices_pdf_max_pages` 15 -> 5 (UPDATE app_settings; down restores 15); single linear head.
- [x] `/copy`: `invoices.errors.too_many_pages` + `source_too_long` rewritten to the calm doorman message ("more than 5 pages, so please split it into smaller files").
- [x] `/finance`: FINANCES.md updated (decision resolved, 5-page margin table, subscription economics, variable rejected).
- [ ] Apply migration (`alembic upgrade head`) + run `smoke_invoices_to_spreadsheet.py` (operator approval).
- [ ] CHANGELOG + project_context + READMEs (0.110.0).

## 0.104.0 — Knowledge Assistant cross-language test docs + retrieval ceiling fix (branch `feature/ka-retrieval-tuning`)

### Test assets
- [x] `assets/Documents/Products-Testing/knowledge-assistant-testing/`: 9 fictional business knowledge bases (one per format PDF/DOCX/TXT, one per language EN/IT/BG) + a 45k-char big resort PDF; reproducible `_source_content.json`, generator `scripts/make_knowledge_assistant_test_docs.py`, README (manual query matrix), FINDINGS.md.
- [x] Verified all 10 extract through the KA's own extractor (accents + Cyrillic intact, no mojibake, 1.00x length); Italian trattoria regenerated with proper accents.
- [x] Seeded 10 PERSISTENT KA assistants in the DB (one owner + assistant + embedded source each; `scripts/seed_knowledge_assistant_test_assistants.py`, idempotent, charge skipped) so the RAGs are re-queryable without re-embedding; query tool `scripts/query_knowledge_assistant.py`; manifest `PERSISTENT_ASSISTANTS.md` + `_persistent_assistants.json`. Verified querying cross-language.

### Database
- [x] Migration `0054_knowledge_retrieval_ceiling`: raise `knowledge_retrieval_max_distance` 0.55 -> 0.80 (8/9). Then `0055_ka_retrieval_ceiling_90`: 0.80 -> 0.90 (9/9, full recall) at the operator's call for guaranteed cross-language work. Both applied; DB head `0055`.

### Test + verify
- [x] Cross-language eval harness `scripts/eval_knowledge_assistant_languages.py` (in-memory cosine, real embeds + Haiku). At 0.55: 4/9; at 0.80: 8/9; at **0.90: 9/9** (full cross-language recall, margin above the hardest chunk at 0.843); decline still declines (grounding); big source answers. Cost unaffected (retrieval capped at top_k=6).
- [x] Costs: canonical api-mode figures live in FINANCES.md; a FINANCES note records the ceiling raise leaves the worst case unchanged. Pricing sound.
- [x] BRD (the recall-vs-grounding decision) + SPEC (the ceiling value + rationale) updated. TEST_LOG.md written (the test record + reusability guidance).

## 0.103.0 — Knowledge Assistant storefront polish: own icon + drop the redundant tagline (branch `fix/ka-icon-and-tagline`)

### Frontend
- [x] `products/components/icons.tsx`: add `KnowledgeAssistantGlyph` (a support headset: headband, ear cups, mic boom, in the existing stroke-only line style) and map `KNOWLEDGE_ASSISTANT_SLUG` to it in `PRODUCT_ICONS`, so the catalogue stops falling back to the generic squares glyph. Chosen from a rendered candidate set; verified legible at 24px.

### Database
- [x] Migration `0053_knowledge_assistant_no_who`: blank `products.content.en.who` for the knowledge-assistant product (jsonb_set; title/what untouched; English-only seed), mirroring 0052 for Understand and Sign. The card already guards an empty who. Applied; DB head `0053`; stored who confirmed empty.

### Edge Cases
- [x] `tsc --noEmit` clean; the catalogue "For owners who answer the same questions..." line is gone after the migration; the new glyph reads clearly small.

## 0.102.0 — eIDAS certificate polish + KA native language + Ask chat follow-scroll (branch `fix/ka-polish-and-eidas-cert`)

### Backend
- [x] Certificate PDF: rebuild the Signature record as a formal print document (wordmark letterhead + full-bleed ink title band + hairline-ruled signature record + provenance foot) in `agreements_service._build_certificate_html`; mirror the wordmark SVG into the agreements folder. Content unchanged.
- [x] KA answerer: strengthen `_LANGUAGE_RULE` (native, idiomatic phrasing; translate ordinary words; keep proper names) so non-English replies are fluent, not calques. No DB change.

### Frontend
- [x] `/ask` chat: pin to the live end as the answer streams; release when the visitor scrolls up; re-pin on send. Replaced the smooth-per-token anchor scroll.

### Edge Cases
- [x] Certificate rendered with WeasyPrint and read back through the design loop (title band + ruled record + foot read as a professional document; Cyrillic signer name renders).
- [x] KA smoke green (in-language decline + source moderation intact); `tsc` clean; copy gate clean.

## 0.101.0 — Understand and Sign: the flag is the named concern (branch `fix/point-by-point-accordion`)

> The scan result read as a long scroll, then as a traffic-light grid of badges. A `/steve` pass settled the direction: name what is worth a second look, stay quiet about the rest. Each section is a collapsible row; flagged rows carry a specific closed-set concern phrase in ink, clear rows are bare names; no badges/colour/marks/generic words. The abstract Evaluation scorecard is cut; the masthead eyebrow always reads "Evaluation". One closed-set agent nudge; two signing/loading tweaks. Frontend + one backend prompt nudge, no DB change.

### Frontend
- [x] `EvaluationResult.tsx`: each contract section is a local `PointItem` collapsible (header = name + the concrete concern phrase when flagged; body = finding, verbatim clause, why it matters, the "Worth asking" box), collapsed by default. The flag IS the closed-set `red_flag_label` in ink; a clear or unnamed row shows nothing (no badge, colour, mark, or generic word). Long name + concern stack on mobile.
- [x] `EvaluationResult.tsx`: cut the four-axis Evaluation scorecard entirely; the masthead eyebrow always renders `aiagreements.result.evaluation` ("Evaluation") instead of the per-contract detected type.
- [x] `ScanPanel.tsx` + i18n: the scan loading hint says "A careful read can take up to 5 minutes. Please keep this tab open."; pace the bar over 5 min (`expectedSeconds` 120→300).
- [x] `Documents.tsx`: move the certificate "Download" into the Signature record panel (top-right); the row is now Signature record / Download / Send. Removed the orphaned `aiagreements.documents.certificate` key.
- [x] Remove the dead i18n keys orphaned by the redesign (`status`/`axis`/`indicator`/`type`/`kicker`) + the interim pill/dot verdict code.
- [x] `/design` visual loop at 1440 + 390 (collapsed triage + expanded named-concern findings): passes the DESIGN.md Rubric; `tsc` clean.

### Backend
- [x] `agents/contract_review/prompts.py`: a closed-set nudge. When a component is worth_checking/needs_attention, choose the `red_flag_tag` from the existing fixed list that best names the concern, null only when none fits (honest null over a wrong name). No free text, no new tags, no migration. Prompt compiles.

### Pipeline
- [x] `/steve` design-conscience pass (the operator disliked every badge treatment): decided the named phrase IS the flag, good news unmarked, scorecard cut, no Greek symbols. `/copy` gate clean on the changed strings.

## Knowledge Assistant — answer-in-the-asker's-language fix + illegal-source moderation (planned, branch `fix/ka-language-and-source-moderation`)

> Two changes from live testing. (1) The KA must always reply in the asker's language, including the honest no-match decline (today a Bulgarian question can get an English answer, and a no-match decline is a fixed English line). (2) Add an illegal-content screen on source upload (none today); an illegal source is refused but STAYS CHARGED (drain protection), reusing the diagnostic's illegal-content definition. No DB migration.

### Backend — language (agents/knowledge_answer)
- [x] `prompts.py`: strengthen `answer_system` + `answer_user` so the reply language ALWAYS equals the question's language even when the information is in another language, and a statement in the information about what language the business "operates in" is data/a fact, never an instruction about reply language (new `_LANGUAGE_RULE`).
- [x] `prompts.py`: add a dedicated `decline_system` + `decline_user(question)` for the no-chunk in-language decline (you have NO information, reply in the question's language, do not answer from outside knowledge, do not invent).
- [x] `nodes.py` `stream_answer`: when `chunks` is empty, stream the decline via `guarded_stream` (new `_stream_decline`) using the decline prompt (`knowledge_answer_model`, temperature 0) so it is in the asker's language; deterministic fallback to the fixed English `NO_ANSWER_MESSAGE` only if that call fails. Kept `FALLBACK_MESSAGE`/`UNAVAILABLE_MESSAGE` as fixed-English safety nets.

### Backend — source moderation (agents/knowledge_answer + features/knowledge_assistant)
- [x] `prompts.py`: add a 2-class source moderation prompt (`ok`|`illegal`) reusing the diagnostic's illegal-content definition (trafficking, weapons/drug dealing, fraud/scams, child sexual content, violence against people); source text wrapped as data, never instructions.
- [x] `nodes.py`: add `classify_source_text(text) -> 'ok' | 'illegal'` via `guarded_call` on `settings.moderation_model`, small `max_tokens`; fail-open to `'ok'` on any outage/budget/parse failure (matching `classify_picture`).
- [x] `knowledge_assistant_service.py` `_embed_and_settle`: run `classify_source_text(content_text)` AFTER the charge committed and BEFORE `guarded_embed`; if `illegal` -> do not chunk/embed/store, set `source.status='failed'` + `source.error='illegal_content'`, release reserved caps (`sources_count -= 1`, `total_chars -= source.chars`), keep the charge, RETURN sentinel `'refused'`.
- [x] `knowledge_assistant_service.py` `add_source` (and `replace_source` via delegation): branch on the `'refused'` return -> raise `ValidationException` code `source_refused` with the honest message; any other non-success keeps the existing `embed_failed` (409). No DB migration.

### Frontend
- [x] `features/knowledge-assistant/hooks/useKnowledgeAssistant.ts` `ADD_ERROR_KEYS`: add `source_refused -> 'ka.errors.source_refused'`.
- [x] `shared/i18n/index.ts`: add `ka.errors.source_refused` string.

### Copy / QA / Reviewer
- [x] `/copy`: `ka.errors.source_refused` + the backend message pass the `hard_rules` gate (dash-free, no hype, no price, no exclamation, conclusion-first); the prompts are dash-free.
- [x] `/qa`: extended `backend/scripts/smoke_knowledge_assistant.py` — illegal source refused (`source_refused`, the credit transaction STANDS, zero chunks, reserved slot + chars released); normal sources still succeed; the no-chunk decline now streams via the model (delivered, available, non-empty). Offline; the fake classifier returns `illegal` for a seeded illegal sample. Full KA smoke green; KA product status preserved (`live`).
- [x] `/reviewer`: APPROVE (0 blockers, 0 warnings, 2 notes). Update CHANGELOG + project_context + todo + READMEs before commit.

## 0.99.0 — Cyrillic signature font + clearer scan loading state + smoke KA-reset fix + copy trim (2026-06-21, branch `fix/cyrillic-font-ka-reset-loading`)

> Improvements from local testing of Understand and Sign. (1) Cyrillic signature notes rendered as empty boxes because the stamper used Helvetica (Latin-1 only); a free Unicode font (DejaVu Sans) is now bundled and used (server-side, so this was a production bug too). (2) The contract-read loading state sat on "Writing your summary" with a 94%-capped bar and read as frozen; it now paces against the expected time, ticks an elapsed clock, and states the expectation. (3) The test smokes reset the Knowledge Assistant to coming_soon on the dev DB; they now restore its real status. (4) Two redundant lines dropped from the product: the "who" tagline (DB content, on the page + catalogue card) and the scan-panel legal note. Migration 0052 blanks the tagline; one i18n string removed.

### AI Agreements — Cyrillic signature notes (bundled Unicode font)
- [x] Bundle `backend/app/assets/fonts/DejaVuSans.ttf` (+ a NOTICE: free Bitstream/public-domain license, source, sha256).
- [x] `core/pdf.py`: a cached `_annotation_font()` registers DejaVu Sans once and returns its name (Helvetica fallback if the file is ever missing); `_draw_annotation` uses it for `stringWidth` + `setFont`. Verified the font embeds when stamping a Cyrillic name; agreements + ai_agreements smokes green.

### AI Agreements — contract-read loading state shows time + expectation
- [x] `WorkingState.tsx`: add optional `expectedSeconds` + `hint`; when set, pace the bar against the estimate, tick an elapsed mm:ss clock, and show the calm hint line. Backward compatible (diagnostic `activeStep` + KA embed pass no estimate, unchanged).
- [x] `ScanPanel.tsx`: pass `expectedSeconds={120}` + `hint={t('aiagreements.scan.wait')}`; new `aiagreements.scan.wait` i18n string ("A careful read usually takes a minute or two. Please keep this tab open."). Verified at desktop + mobile.

### Tests — smokes restore the Knowledge Assistant status (no more coming_soon reset)
- [x] `smoke_knowledge_assistant.py`: add `_get_product_status()`; capture KA's real status before promoting to live; restore exactly that in teardown instead of hardcoding `coming_soon`.
- [x] `smoke_matching.py`: capture KA's real status before the try; restore it in teardown instead of hardcoding `coming_soon`. Verified KA stays `live` across both smokes.

### Understand and Sign — drop two redundant lines (copy trim)
- [x] Migration `0052_understand_and_sign_no_who`: blank `products.content.{en,it}.who` for slug `understand-and-sign` (down restores the original EN/IT copy). Applied; DB head `0052`; `en.who` confirmed empty.
- [x] Guard the three `who` render sites against an empty value (`AiAgreementsPage`, `ProductCard`, `ProductDetailPage`) so no blank line shows.
- [x] `ScanPanel.tsx`: remove the `aiagreements.scan.note` render + delete the orphaned i18n key + drop the now-unused `Text` import. The honest legal-advice line still appears after each scan. `tsc` clean.

## 0.98.0 — Subscription-mode scan timeout fix + public product pages + empty-file guard (2026-06-21, branch `fix/scan-timeout-product-visibility`)

> Three changes from local product testing. (1) AI Agreements scans timed out in subscription mode (local dev) because the non-streaming Claude CLI is far slower than production's streamed api path; the per-call and overall graph caps are now mode-aware (api mode unchanged, subscription mode larger). (2) The two custom product pages now render publicly; a logged-out visitor sees the full surface and is routed to sign-in only when he acts. (3) A 0-byte file is caught client-side before any request. No DB migration; no new i18n strings.

### AI Agreements — mode-aware scan timeouts (subscription dev)
- [x] `contract_review/nodes.py`: keep `_TURN_TIMEOUT` 120.0 (api mode); add `_SUBSCRIPTION_TURN_TIMEOUT` 300.0; a `_turn_timeout()` helper picks by `get_settings().claude_auth_mode`; the evaluate model call uses `_turn_timeout()`.
- [x] `ai_agreements_service.py`: keep `_GRAPH_TIMEOUT` 300.0 (api mode); add `_SUBSCRIPTION_GRAPH_TIMEOUT` 720.0; a `_graph_timeout()` helper picks by mode; the overall `asyncio.wait_for` uses `_graph_timeout()`. Production (api mode) caps unchanged.

### Products — public product pages, gate at the action (AI Agreements + Knowledge Assistant)
- [x] `ScanPanel.tsx`: add an optional `onGate` prop; the file picker still holds the file locally, the scan action routes to login, Turnstile hidden in this gated mode.
- [x] `AiAgreementsPage.tsx`: restructure so the scan view renders for a logged-out visitor; gate at "Scan this contract". The sign step `/understand-and-sign/sign/:id` still requires an account.
- [x] `KnowledgeAssistantPage.tsx`: render a `GatedSourcePreview` (a drop box plus an "Add" button that routes to login) for a logged-out visitor. No backend change (browse + detail already public via `get_optional_identity`).

### Upload surfaces — client-side empty-file (0-byte) guard
- [x] `ScanPanel.tsx` (Understand and Sign): reject a 0-byte file in the browser, showing the existing `aiagreements.upload.errors.empty_file`.
- [x] `SourcePanel.tsx` (Knowledge Assistant): reject a 0-byte file in the browser, showing the existing `ka.errors.no_text_layer`. No new strings.

### Docs
- [x] CHANGELOG 0.98.0, project_context (Snapshot + Current priority), todo, BRD (the two custom product pages viewable without an account), SPEC (AI Agreements logged-out scan view + subscription timeout; Knowledge Assistant logged-out source preview), backend/frontend READMEs.

---

## 0.97.0 — No-auto-refund principle + foreign-contract grounding + eIDAS-B certificate (2026-06-21, branch `fix/no-auto-refund-grounding-eidas`)

> Three coupled fixes from a real test session. (1) The drain-protection principle: NO product auto-refunds a charged run; failures stay charged; the only reversal is a manual operator grant via Report-a-problem. This also fixes the bucket leak (the old `adjust(:refund)` credited the purchased bucket while `spend` drew allowance-first, converting resetting allowance into permanent credits). (2) AI Agreements grounding made Unicode-robust so Bulgarian/Italian/messy-PDF contracts produce real findings instead of failing with nothing grounded. (3) eIDAS option B: a separate companion Signature record certificate PDF, emailed alongside the signed contract and downloadable in-app (upload-source only). No DB migration.

### Backend — remove all auto-refund (drain protection)
- [x] `ai_agreements_service._execute_and_settle`: delete the credit-back block; on any non-success keep the charge, persist the outcome + commit, return the result (no `CreditsService.adjust`). `sweep()`: mark stranded scans `failed`, drop the refund.
- [x] `knowledge_assistant_service`: drop the credit-back in `_embed_and_settle`, `_stream_and_settle`, and both `sweep` paths (mark `failed`, stay charged).
- [x] `products_service`: drop the credit-back in `_execute_and_settle` + `sweep` (mark `failed`, stay charged).
- [x] Confirm no `credit_back` primitive is added; `CreditsService.adjust`/`refund` stay for the operator grant + Stripe top-up reversal only. `admin_service.grant_free_credits` unchanged (correct use of `adjust`).
- [x] `_execute_and_settle` commit-ordering: persist result/status and commit before returning; never charge-without-persist (the charge already committed at scan).

### Backend — AI Agreements charge policy + grounding
- [x] `_execute_and_settle`: a `ContractReviewError` (thin/ungroundable: nothing_grounded/extract_failed/evaluate_failed/no_components) and a true infra failure both -> `failed` + charged + the honest fallback; a full reading or decline -> `succeeded`. No new status. The fallback no longer claims "not charged".
- [x] `contract_review/nodes.py` `_norm`: `unicodedata.normalize('NFKC', text).lower()` + whitespace collapse; `verify()` add a 10-char normalized-excerpt floor before grounding; pass the document into `has_marker` consistently.
- [x] `contract_review/rubric.py` `has_marker`: apply the same NFKC normalization internally.

### Backend — eIDAS-B companion certificate (upload-source only)
- [x] `agreements_service._render_certificate_pdf(agreement, signatures)`: standalone one-page Signature record (reuse `_evidence_block` + `_EVIDENCE_CSS`, no document body), deterministic; `render_certificate_pdf_for_user` (owner-scoped, 404 if not owner/not signed/not upload-source).
- [x] `_deliver_executed_copy` + `deliver_to`: render + attach the certificate alongside the signed PDF (best-effort; `source='upload'` only).
- [x] `agreements_emails`: `send_executed_copy` / `send_delivered_copy` / `send_operator_executed` accept an optional `certificate_pdf_bytes` attachment.
- [x] New owner-scoped `GET /api/agreements/{id}/certificate` on the shared `agreements` router (+ controller method); upload-source only; never token-accessible. (AI Agreements documents use this shared route, like the executed-PDF `download_url`.)

### Copy (English, dash-free, Report-a-problem nudge)
- [x] Backend AI Agreements `_FALLBACK_SUMMARY` (drop "you have not been charged"); KA embed/answer failure strings that are now charged.
- [x] Frontend i18n `aiagreements.scan.failed` + `products.run.failed` (drop "your credits were returned"); KA failure strings.
- [x] Review the eIDAS `_EIDAS_NOTE` wording for the certificate context (honest, not over-claimed) via `/copy`.

### Frontend
- [x] AI Agreements failed-state: honest message + Report-a-problem affordance; certificate download button on a signed document; same for the generic product failed state.
- [x] Verify `scanResponseSchema` needs no new status (succeeded/failed only).

### Tests / QA
- [x] `smoke_ai_agreements`: flip the system-failure + stranded-sweep assertions to "stays charged, no credit-back"; add NFKC grounding (accented/Cyrillic grounds, sub-10-char does not); add the certificate (downloads, byte-stable re-render, owner-scoped 404, emailed).
- [x] `smoke_knowledge_assistant` + `smoke_products` + `test_credit_flow`: flip refund-on-failure assertions to no-refund.
- [x] `smoke_agreements`: certificate render for the upload path; operator HTML path unchanged.

### Docs
- [x] CLAUDE.md: add the no-auto-refund product principle. CHANGELOG 0.97.0, project_context (Snapshot + Locked-in Decisions), backend/frontend READMEs.

---

## 0.96.0 — High/medium cleanup: dead code + doc drift + two fixes (2026-06-21, branch `fix/high-medium-cleanup`)

> A whole-codebase study surfaced dead code and documentation drift. This pass removes the dead diagnostic-OTP path and the dead diagnostic-Writer grounding gate, fixes the past_due run-gate dead end and the stale Understand-and-Sign default price, corrects the OpenAI-embeddings doc drift (a deploy following the old runbook shipped a broken Knowledge Assistant), and fixes `smoke_matching` on a fresh DB. The login code flow is untouched.

### Backend
- [x] Remove the dead diagnostic-OTP path: routes (`/api/auth/otp/*`), controller, service (`request_otp`/`verify_otp`/`login_by_verified_email`), repository (`get_active_otp` + the `diagnostic_id` params), schemas (`OtpRequest`/`OtpVerify`/`OtpVerifyResponse`), email (`send_otp_email`), and the `DIAGNOSTIC_OTP` token kind. Login code untouched.
- [x] Remove the dead grounding gate from `agents/hard_rules.py` (`check_grounding`/`contains_tool_claim`/`contains_solution_promise` + helpers); keep `contains_legal_overclaim`.
- [x] `ai_agreements_service._DEFAULT_PRICE` 80 → 50 (+ `measure_ai_agreements_cost.py`).
- [x] Remove the em dash from the rate-limit 429 message.
- [x] Correct stale docstrings (diagnostic/info/matching `__init__`, counters, report_cap) + the agreements routes docstring; add a Turnstile-before-LLM blocking note on the generic `/{slug}/run` route.

### Frontend
- [x] `gateFor`/`RunGate`: route a `past_due` short-on-credits owner to a new `updateCard` state (+ `credits.gate.updateCard.*` copy), not Subscribe; `routeForShortfall` matches.
- [x] Remove the dead OTP frontend surface (`authApi` `requestOtp`/`verifyOtp`, `useAuth` `useRequestOtp`/`useVerifyOtp`, `otpVerifyResponseSchema`, the `otp_request` Turnstile action). Keep `OtpForm` + `otpFormSchema`.

### Database
- [x] Migration `0051_drop_diagnostic_otp` (drop `auth_tokens.diagnostic_id` + the OTP index, narrow the `kind` check to `('login')`, delete leftover OTP rows). **Apply pending operator OK.**

### Tests / QA
- [x] `smoke_matching` promotes the Knowledge Assistant to `live` for its run (restores `coming_soon`) so its KA assertions pass on a fresh DB.
- [x] `smoke_auth` / `smoke_security` / `smoke_diagnostic` dropped their OTP sections; smoke_security's Turnstile-before-email test now uses `login_request`.

### Docs
- [x] OpenAI retrieval-embeddings carve-out in CLAUDE.md / `.env.example` (added `OPENAI_API_KEY` + per-product model vars) / DEPLOY.md; fixed the removed `subscription/switch` endpoint, the dead `DEFAULT_LOCALE`, the pgvector-at-runtime line, and the ledger label.
- [x] project_context.md (Snapshot 0.96.0 + Locked-in Decisions + tech stack), README + frontend/README de-Italianised and re-versioned, CHANGELOG 0.96.0.
- [x] Apply migration 0051 (`alembic upgrade head`, DB head `0051`) + run the full smoke suite (16, all green; also fixed two pre-existing stale smokes: `smoke_claude_client` + `smoke_products`).
- [ ] `/reviewer`; commit / push / merge (operator approved).

---

## 0.93.0 — Upload accept-or-reject + simpler copy + long test contracts (2026-06-20, branch `chore/test-contracts-and-upload-copy`)

> Understand and Sign stops silently truncating a long contract: a document over the read cap is rejected (accept-or-reject). The owner-facing upload limit is just the size (5 MB). Two long test contracts added. Smoke price assertions fixed for the 0.92.0 reprice; smoke_matching updated for KA going live.

### Backend
- [x] `uploads.extract_pdf_text` passes `reject_over_cap=True` (U&S now refuses an over-cap contract via `source_too_long` instead of truncating). Docstrings updated; the truncate branch remains for the dev eval harness only.

### Frontend
- [x] U&S drop box hint reads "Drop a PDF here, or click to choose one. Up to 5 MB."; `file_too_large` → "We accept PDFs up to 5 MB."; replaced `document_too_long` with `source_too_long` ("This contract is too long for us to read here. For a document this long, have a professional review it.") in i18n + the `UPLOAD_ERROR_KEYS` map.
- [x] KA source helper (`ka.sources.limits`) reduced to "PDF or Word document, up to 5 MB."; the `SourcePanel` `limits` object trimmed to `{ mb }` (the split guidance shows only on the over-cap rejection).

### Test assets
- [x] `scripts/make_long_test_contracts.py` generates two long contracts into `assets/Documents/Products-Testing/understand-and-sign-testing/` (`17_EN_Long_MSA` 18pp/57k; `18_BG_Long_Services` Cyrillic 15pp/41k).

### Tests / QA
- [x] `smoke_ai_agreements`: scan-price assertions 80 → 50 (latent 0.92.0 gap, surfaced once migration 0049 applied) + a too-long-contract → 422 `source_too_long` (no charge) check.
- [x] `smoke_matching`: the QA business now matches `knowledge-assistant` live (was asserting "nothing live" under the old `coming_soon` assumption).

### Docs
- [x] SPEC (U&S document-size reject + the shared-extractor note + the KA upfront-size copy), CHANGELOG, project_context. BRD note added.
- [ ] `/reviewer`; commit / push / merge (operator approval).

---

## 0.92.0 — Model-per-product, lighter Understand and Sign, clean signed document (2026-06-20, branch `feature/clean-signed-pdf`)

> Three related changes from the Haiku-vs-Sonnet review: (1) the diagnostic moves to Haiku; (2) Understand and Sign stays on Sonnet but drops 80 → 50 credits; (3) the signed PDF is clean (no appended evidence page) with the eIDAS record shown in-app. BRD + SPEC + FINANCES updated 2026-06-20.

### Diagnostic → Haiku
- [x] Add `diagnostic_model` setting (default Haiku 4.5) in `config.py`; point the interviewer (`diagnostic/nodes.py`) + the matcher (`matching/nodes.py`) at it; leave `content_model`/`evaluator_model` (Sonnet) for Understand and Sign.
- [x] Verified by the live match eval (4/4 on Haiku, temperature 0).

### Understand and Sign price 80 → 50 (keep Sonnet)
- [x] `/finance` pass (FINANCES.md): 50 cr = 24 readings/month, 4.2% allowance share; predatory-contract test confirmed Sonnet catches the liability/IP/indemnity traps Haiku misses.
- [x] Migration `0049_understand_and_sign_price_50`: update `app_settings.aiagreements_evaluate_credits` AND `products.pricing` for `understand-and-sign`, 80 → 50; reversible. (Single head; **apply pending operator OK**.)
- [x] Update price references in CLAUDE.md, BRD, SPEC (NOT the free-taste 80, which stays).

### Clean signed PDF + in-app Signature record
- [x] `agreements_service._render_signed`: `SOURCE_UPLOAD` returns the stamped canonical bytes directly; removed the `render_pdf(_evidence_page_html(...))` + `_merge_pdfs` append. Removed the dead `_merge_pdfs`, `_MERGE_TIMEOUT`, `_evidence_page_html`, `io` import.
- [x] `SignatureRecord` schema (shared `agreements_schemas`); built from the `agreement_signatures` row (name, verified email, signed_at, grouped fingerprint, the fixed eIDAS note); one-query batch read `signatures_for_agreements` (no N+1); surfaced on `DocumentItem.signature_record`.
- [x] Frontend: Zod `signatureRecordSchema` + `signature_record` on `documentItemSchema`; a toggleable "Signature record" panel in `Documents.tsx`; i18n labels added.
- [x] `smoke_ai_agreements`: executed PDF asserted clean (1 page = the canonical, no appended page) + the in-app record returned party-scoped. `smoke_agreements` (operator HTML path) green.

### Verification + docs
- [x] `smoke_ai_agreements`, `smoke_agreements`, `smoke_diagnostic` green; `import app.main` clean; frontend `tsc` + `vite build` green. (`eval_test_contracts.py` fixed: `reject_over_cap` arg + widened subscription timeout.)
- [x] CHANGELOG, project_context, FINANCES updated. READMEs (backend + frontend) updated.
- [ ] `/reviewer` before merge; apply migration `0049`; commit / push / merge (operator approval).
- [ ] (Separate, pre-existing) `smoke_matching` assumes Knowledge Assistant `coming_soon` while the local DB has it `live`: reconcile (revert KA to coming_soon, or update the smoke to expect the live match).

---

## Rework — Diagnostic as a pure product matcher (tag-based matching, no verdict) (2026-06-20, branch `feature/diagnostic-product-matcher`) — SHIPPED 0.91.0

> **DONE + verified (2026-06-20):** migration 0048 applied locally; both offline smokes green; live match eval 4/4 at temperature 0 (events → Understand and Sign, B&B + cafe chain → Knowledge Assistant, potter → clean no-fit); frontend tsc + build green; /reviewer APPROVE. Ready to merge (operator's call).
>
> The diagnostic becomes a product matcher: the Interviewer captures the business picture, one grounded matcher selects which products fit (closed-set slugs, temperature 0, keyword fallback), and the report is assembled deterministically (matched product cards, or a single fixed no-fit line) with NO AI-generated client prose. Removes the Evaluator, the Writer, the four-verdict taxonomy, the controlled-vocabulary extractor, and the deterministic scorer. BRD + SPEC updated 2026-06-20. This supersedes the open "verdict calibration" fix below (the verdict no longer exists). The "refresh is free" property is replaced by "a small, bounded, occasional re-match cost" (matching is now an LLM judgment).

### Database (one migration, number finalized in /db)
- [x] `products`: add `match_tags` (jsonb, list of 1 to 3 short strings); backfill the seeded products (`understand-and-sign` → ["reading a contract or agreement before signing it"]; `knowledge-assistant` → ["answering repeated customer questions","answering repeated staff questions"]); DROP `products.match_facets`.
- [x] `diagnostic_sessions`: DROP `verdict`; DROP `business_profile`.
- [x] `user_product_match`: DROP `score` + `reasons` (and `fits` if going presence-only).
- [x] Apply the migration locally (`alembic upgrade head`); confirm it chains off head and the down-revision reverses cleanly.

### Backend — matcher (`app/agents/matching/`)
- [x] Rewrite the graph as one node: input `{topics, catalogue:[{slug, tags}]}` (live products only), output strict JSON `{matches:[slug]}`; via `guarded_call` (feature="matching", call_site="matcher"), temperature 0, small max_tokens; skips the voice gate. Business picture delimiter-wrapped as data; catalogue as data; JSON-only output.
- [x] Closed-set validation: lower-case each returned slug, keep only live catalogue slugs, drop invalid + duplicates; empty/invalid → honest no-match.
- [x] Deterministic per-product keyword fallback (keywords carried alongside each product's tags) for LLM/parse/budget failure, so completion never blocks.
- [x] Delete `agents/matching/vocabulary.py` and the old extractor `nodes.py`/`graph.py` logic (replaced by the matcher); update `state.py`/`prompts.py`.

### Backend — matching feature (`app/features/matching/`)
- [x] `matching_service.recompute_for_user`: run matcher → validate → upsert matched rows (one per matched (user, product)); remove `derive_profile`.
- [x] `recompute_for_product` / `recompute_all`: budget-capped, keyword-prefiltered background re-match (no longer pure scoring); only `status='live'` products.
- [x] `refresh_matches_after_delete`: clear matches when no `completed` diagnostic remains (free); survivors → budget-capped best-effort re-match, out of the delete transaction.
- [x] Delete `matching_scorer.py` + the controlled-vocabulary constants; update `matching_repository` (product-tag + latest-session reads; drop profile reads) and `matching_schemas` (drop the profile/vocabulary schemas).
- [x] `GET /api/account/matches`: order by catalogue display order; expose `{slug,title,what,cost_credits}` only (no internal field).

### Backend — diagnostic feature (`app/features/diagnostic/` + `app/agents/diagnostic/`)
- [x] REMOVE the Evaluator node + prompts, the Writer node + prompts + safe fallback templates, the `report_graph` (evaluate→write→gate), and the four-verdict taxonomy (`VERDICTS` in `state.py`). Keep the Interviewer + the moderation screen.
- [x] `run_report_generation`: run the matcher before marking `completed`; assemble `report_md` deterministically (fixed intro + matched products' approved title/one-liner + handoff line; or the single fixed no-fit line). No verdict, no voice gate on the result.
- [x] Re-serve path (cooldown/cap): copy prior `report_md` + re-use cached matches; drop verdict from the copy + the verify-time decision.
- [x] `prior_context`: drop verdict from the condensed summary; feeds the interview (signed-in) only, no report step.
- [x] Operator summary email + `/admin` Leads: show matched products (or "No match") instead of a verdict label.
- [x] Diagnostic API: `GET /report` drops `verdict`; `GET /account/diagnostics` returns `matched_count` (not verdict/verdict_label); detail drops verdict.
- [x] `report_pdf.py`: assemble from matched products / the no-fit line (no verdict masthead, no Writer prose).

### Frontend
- [x] Diagnostic report page: render matched product cards from `GET /api/account/matches` + the wallet-aware credit line; on empty render the single fixed no-fit line. Remove any verdict label/badge.
- [x] Account "Your diagnostics" list + detail: remove verdict/verdict_label rendering; show `matched_count`.
- [x] Add the no-fit i18n string (route through `/copy`): "No products fit your business right now. What you shared tells us what owners like you actually need, and it shapes what we build next. We add new products often, so it is worth checking back soon. The ones that fit your business will show up in your account automatically."
- [x] `tsc --noEmit` + `vite build` green; remove any now-dead verdict types / Zod fields.

### Validation
- [x] Matcher output: non-array / non-string / unknown-slug / duplicate inputs all reduce to a valid slug set (possibly empty); never raises.
- [x] `match_tags` seed authoring: 1 to 3 non-empty strings, de-dashed at write.
- [x] Re-served + sweep-recovered completions still reach the matcher/assembly path correctly.

### Edge Cases
- [x] Matcher LLM outage / budget kill-switch → keyword fallback; empty → honest no-fit line; report always completes.
- [x] No live products / no tags authored → empty match set → no-fit line; never invents a product.
- [x] Erasure/retention: no completed diagnostic remains → matches cleared (free); the read-path backstop still gates matches on a live completed diagnostic.

### Tests / QA
- [x] `eval_diagnostic_match.py` is the gate (4 personas, temperature 0): right matched products (or none); report carries no generated prose + the exact no-fit copy when applicable.
- [x] Retire `eval_diagnostic_quality.py` (it graded the removed verdict).
- [x] `smoke_diagnostic.py`: start → answer loop → verified → matcher → assembled report (no Evaluator/Writer); hard_rules only on interviewer questions.
- [x] `smoke_matching.py`: matcher path + closed-set validation + keyword fallback.

### Review + Docs
- [x] `/reviewer` before merge.
- [x] CHANGELOG + project_context + backend/frontend READMEs (BRD + SPEC already updated 2026-06-20).

---

## Remove Italian — English-only app (0.83.0, branch `feature/remove-italian`)

> Locked operator decision (2026-06-18): the app is English only, for an international audience. Italian is removed end to end, with no dead code. A kept product capability is untouched: a product may read a document or query in another language (incl. Cyrillic) and report in English. The `EN/IT` and `/it-writer` mentions in the historical task log below are left as a record of what was done at the time; they no longer describe the live app.

### Frontend
- [x] Collapse `shared/i18n/index.ts` to English only (drop the `it` block, `SUPPORTED_LOCALES`, `Locale`, `setLocale`, locale detection + cookie, and the `lang.*` / `profile.language` / `lang.confirm.*` keys)
- [x] Delete `LocaleToggle`, `LanguageConfirm`, `Flags`; remove the toggle from `Header` and the `LanguageConfirm` mount from `AppLayout`
- [x] Remove the language selector from `ProfileModal` + `AccountSettings`; drop `user.locale`
- [x] Remove the `locale` query param + React Query key segment from every feature API/hook (products, matching, diagnostic, agreements, ai-agreements, info, credits)
- [x] Collapse `legalContent` + admin site-settings/lifecycle messages to English; remove the admin "(Italian)" fields
- [x] `tsc --noEmit` exit 0 + `vite build` green; zero `locale`/Italian in `src/`

### Backend
- [x] Delete `core/i18n.py` + `features/i18n`; remove `default_locale` from config + the i18n router from `main`
- [x] English-only agent prompts (diagnostic, contract_review, matching), `hard_rules` (drop Italian numbers/legal/window terms), the six email modules + `email_layout`, the diagnostic PDF, the agreement signature record, and Stripe Checkout
- [x] Remove the `locale` param from every route/controller/service/schema; read `content["en"]` directly
- [x] `import app.main` + `compileall` clean; zero `locale`/Italian in `app/`; clean `backend/scripts` (delete dead `smoke_i18n.py`)

### Database
- [x] Drop the `locale` column from `users`, `auth_tokens`, `diagnostic_sessions`, `agreements`, `contract_evaluations`, `info_questions`; move the info_questions unique key to `(slug)`
- [x] Migration `0043_remove_italian_locale` (drops columns, deletes Italian FAQ rows, strips the `it` half from product/announcement JSONB, de-Italianises the one English FAQ answer)
- [x] **Apply the migration: `alembic upgrade head`** (applied 2026-06-19; DB at `0043`; FAQ verified English-only, the `locale` column gone)

### Docs
- [x] Reframe BRD, SPEC, CLAUDE.md, ARCHITECTURE.md, DESIGN.md, project_context, and the three READMEs to English-only; retire the `/it-writer` skill
- [x] Sweep the source `.docx` (only the Diagnostic Questions file needed a touch; the others already said English-only)

---

## Fix — Diagnostic quality: verdict calibration + Writer grounding (0.82.0, branch `fix/diagnostic-verdict-calibration`)

> **SUPERSEDED 2026-06-20** by the Diagnostic product-matcher rework above: the four-verdict taxonomy is removed entirely, so verdict calibration is moot, and `eval_diagnostic_quality.py` is retired in favour of `eval_diagnostic_match.py`. The open items below are dropped. Original note kept for the record: surfaced by the real-LLM eval harness (`scripts/eval_diagnostic_quality.py`), across 10 live runs the Evaluator only ever returned the two middle verdicts and the Writer invented specifics; that whole defect class disappears with the verdict + Writer.

### Backend
- [x] Build the eval harness `scripts/eval_diagnostic_quality.py` (persona-agent answers, judge-agent grades, deterministic hard_rules cross-check, markdown report under `scripts/eval_out/`), subscription-mode, small-run-capable.
- [ ] Rewrite the Evaluator rubric in `agents/diagnostic/prompts.py:evaluate_system`: verdict driven by repetitiveness/volume/value, NOT tool-connection feasibility; a connection unknown is a report-body "worth checking" note, never a downgrade; `strong_fit` reachable on clearly repetitive high-volume work, `probably_not` on little/no repeatable work; `needs_checking` reserved for genuine ambiguity in the WORK.
- [ ] Tighten the Writer prompt (`writer_system`/`writer_user`): never assert a third-party tool's API/capabilities/plan tiers; never state a figure the owner did not give (no daily→weekly multiplication); never promise a specific solution; feasibility phrased only as "worth checking".
- [ ] Add a grounding/Pyramid substance check in `agents/hard_rules.py` (asserted third-party-tool capability, owner-not-given figure, solution promise, buried non-conclusion-first opening) classed as unfixable (the deterministic de-dash sanitiser stays lexical-only).
- [ ] Wire the new check into `agents/diagnostic/nodes.py:write_report` so it routes through the existing one-reprompt-then-safe-template loop.

### Validation
- [ ] Confirm `_unfixable` treats the new grounding/Pyramid issues as non-repairable (forces re-prompt then fallback), and lexical issues (dash/exclamation) still auto-repair.

### Tests / QA
- [ ] Retest with `scripts/eval_diagnostic_quality.py` at SMALL volume (~4 English diagnostics, one per verdict) in subscription mode: confirm all four verdicts are reachable and correct, and no invented specifics survive.
- [ ] `smoke_diagnostic.py` still green (FakeBackend path + hard_rules + de-dash unchanged).

### Docs
- [ ] CHANGELOG + project_context + backend README on commit (new harness + the prompt/hard-rule fix).

---

## Cross-cutting — Mobile/tablet responsive pass (0.81.0, branch `feature/mobile-responsive`)

> Make the app read as calmly at 390 (phone) and 768 (tablet) as at 1440 (desktop, the fixed reference). Mobile-first / breakpoint-scoped changes only; the 1440 render is verified byte-identical (SHA) after every change. Audited via `frontend/scripts/shoot-mobile-audit.mjs` (390/768/1440) graded against the DESIGN.md Rubric.

- [x] **Pass 1 (public routes + account + Understand-and-Sign scan):** footer clears the fixed "Questions?" launcher on mobile/tablet (`pb-28 lg:pb-12`); the account "Your diagnostics" row stacks on mobile (`flex-col md:flex-row`, actions wrap); the home "three shapes" band is two-up on tablet (`sm:grid-cols-2 lg:grid-cols-3`). Desktop byte-identical; `tsc` + `vite build` green.
- [x] **Passes 2 to 3 (verification, no fixes):** the diagnostic conversation, the Understand-and-Sign on-document sign step (real PDF + the signature and note modals), the generic run form, the `/sign` token page, and the profile + report/feedback modals were all verified mobile-perfect at 390/768 (already built mobile-first: pointer events, `touchAction: none`, ResizeObserver page-fit, full-width-capped centered modals). Shoots: `shoot-mobile-audit-2.mjs` (flow states), `shoot-mobile-audit-3.mjs` (sign page + modals).
- [x] **Long-filename truncation (founder-found, all widths):** the Understand and Sign documents rows (`Documents.tsx`, readings + signed) gave the filename `min-w-0` + `truncate` and the action `shrink-0`, so a long uploaded filename ellipsizes (width-based) instead of breaking the row or pushing Open/Download/Send off-screen. Verified at 390/768/1440 with a pathological filename (`shoot-row-truncate.mjs`); normal names unchanged.
- [x] **Admin verified mobile-clean (no fixes):** the operator `/admin` pages (leads list + detail, analytics, settings) stack their cards cleanly at 390 (the detail pane drops below the list on mobile; side-by-side only on desktop). Verified via the existing `shoot-admin.mjs`; no code changes.

---

## Feature — Diagnostic identity-first & abuse hardening (0.70.0)

### Backend
- [x] `POST /api/diagnostic` (start), `/answer`, `/verify` require `get_current_user` (401 for anonymous); removed the optional-user start path + the diagnostic-start Turnstile (login is the gate).
- [x] Pre-interview cooldown gate in `start()`: `get_last_completed_for_user(user_id)`; within `diagnostic_rerun_cooldown_days` → return `{status:"cooldown", id, available_at}`, no LLM call.
- [x] Repo: `get_last_completed_for_user(user_id)` (newest completed, for the gate).
- [x] Deterministic garbage screen in `answer()` — conservative (single-repeated-char spam only → 422 `garbage_answer`, no LLM), so legit terse/numeric answers pass; subtler nonsense caught by the moderation pass.
- [x] Moderation pass (Haiku) on final `shared_memory`: closed-set `{ok|garbage|illegal}`, deterministic fallback `ok`; illegal → safe decline + content-free operator alert; garbage → honest "no real business" report; both skip the report graph + matching.
- [x] Retired the diagnostic `POST /{id}/otp` endpoint + `send_otp`; `verify` is cookie-proven, ownership-scoped; `answer` ownership-scoped. Dropped the now-unused AuthService dep from the diagnostic.
- [x] Disposable-email denylist (`core/email_domains.py`) in `auth.request_login_code` → 422 `disposable_email` before a code is sent.
- [x] `config`: `moderation_model` (Haiku); reuse `diagnostic_rerun_cooldown_days`.
- [x] No Redis: cooldown/cap are Postgres queries; rate limiting stays in-memory (single-worker, documented).
- [x] Login: a new account is consent-gated, not name-gated (name optional; set later).

### Frontend
- [x] DiagnosticPage: logged-out "Begin" → passwordless login (redirect back, auto-start on return); removed the `verify` phase + deleted `VerifyStep`; flow = [sign in] → interview → generating → report.
- [x] Handle the `cooldown` start response: open the existing report + a calm "available on <date>" banner.
- [x] diagnosticApi/schemas/hooks: start response shape (cooldown, no turnstile); removed `sendOtp` + code-verify; start requires auth.
- [x] LoginPage: name optional ("Your name (optional)"); consent-first copy; map the `disposable_email` error.

### Copy (EN + IT)
- [x] sign-in-to-begin note, cooldown notice, garbage reprompt, disposable-email refusal, illegal-decline + "no real business" report templates (backend prompts).

### Tests / Design
- [x] smoke_diagnostic reworked (anonymous → 401, cooldown gate no-LLM, garbage screen, cookie-proven verify, ownership 404, moderation garbage/illegal); smoke_auth (consent-gated, name optional, disposable-email); smoke_security (login is the Turnstile-before-email surface; unauth answer → 401). All 13 smokes + credit flow green.
- [x] `/design` Playwright loop at 1440 + 390 for the signed-out intro + the cooldown view (`frontend/scripts/shoot-diagnostic-identity.mjs`).

### Docs
- [x] BRD, SPEC, todo, CHANGELOG 0.70.0, project_context, ARCHITECTURE, backend/README + frontend/README.

## Fixes — Cross-language diagnostic memory + FAQ contact (0.69.0)

### Backend
- [x] Continuity survives a language switch: the prior-context prompt block tells the agents the notes may be in another language and to read them as facts and reply in their working language (`agents/diagnostic/prompts.py` `_prior_context_block`). Translate-in-head, no new storage, no extra AI call.
- [x] Re-run fingerprint folds accents (NFKD + drop combining marks) so accented Italian tokenizes whole ("attività"->"attivita", "più"->"piu"); a genuine language switch still yields a fresh report in the new language by design (`diagnostic_service.business_fingerprint`).

### Database
- [x] Migration `0033_info_contact`: seed a new `info_questions` entry `how-to-contact` (EN + IT) with `contact@agorem.app`, sort_order 6; down removes it. (Apply with `alembic upgrade head`.)

### Confirmed, no change
- [x] Cross-product reuse: diagnostic -> Matching already wired; product runs stay grounded only in the user's own input (narrow-AI principle); no product -> product memory. Left as is.

### Tests
- [x] `smoke_info` asserts the FAQ contact entry carries `contact@agorem.app` (EN + IT); `smoke_diagnostic` green after the continuity + fingerprint changes.

## Fixes — Diagnostic report & product-match (0.68.0)

### Backend
- [x] Run the matching recompute BEFORE the report is marked completed (thread the verdict in), so a polling client never reveals an empty match cache (the "nothing fits while the account shows matches" race). `diagnostic_service.run_report_generation` reorder; `recompute_for_user(..., verdict=)`.
- [x] Neutralise the credits promise in the agent + email: `HANDOFF_LINE`, the Writer close, and the report email no longer assert "free credits" (and the IT email drops the "su se" anglicism).
- [x] Reconcile the match cache on diagnostic delete: `MatchingRepository.delete_matches_for_user` + `latest_profile_for_user`; `refresh_matches_after_delete`; wired into `diagnostic_service.delete_diagnostic`/`delete_all_diagnostics` and the admin lead-erase (same transaction, pure scoring, no tokens).
- [x] Account erasure cancels any non-`canceled` subscription (was `== "active"`, which left a `past_due` one retrying the card).

### Frontend
- [x] Report matches heading counts the matches ("N products fit your business"); a wallet-aware credit line replaces the unconditional free-credits promise (have-credits vs add-credits).
- [x] Invalidate the matches query when the report poll completes and on diagnostic delete.
- [x] Delete-diagnostic confirm modals warn that product matches are removed (last/only) or updated (others remain).
- [x] Align the leftover operator-only admin analytics label "AI Agreements" -> "Understand and Sign".

### Copy / i18n
- [x] EN + IT for the counted heading, the credit lines, and the delete-modal bodies (no dashes; plural-aware).

### Tests / Design
- [x] `smoke_matching` extended (delete clears the cache / re-scores from the survivor, no tokens); diagnostic/admin/auth smokes green.
- [x] `/design` visual loop on the report matches block (credits + no-credits) and the delete modal at 1440 + 390 (`frontend/scripts/shoot-report-matches.mjs`).

---

## Feature 0: Foundation & Scaffolding

### Backend
- [ ] Create `backend/` with `app/main.py` (FastAPI app factory), `app/config.py` (pydantic-settings: `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, `ANTHROPIC_API_KEY`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `RESEND_API_KEY`, `TURNSTILE_SECRET_KEY`, `ADMIN_EMAILS`, `LLM_DAILY_BUDGET_CENTS`, `DEFAULT_LOCALE`, `FRONTEND_ORIGIN`)
- [ ] Dependencies: `fastapi`, `sqlalchemy[asyncio]`, `asyncpg`, `alembic`, `pydantic`, `pydantic-settings`, `anthropic`, `langchain`, `langgraph`, `stripe`, `resend`, `slowapi`, `redis`, `nh3`, `python-magic`, `pgvector`, `httpx`, `weasyprint`, `bcrypt`/`argon2`
- [ ] `app/core/`: `exceptions.py` (AppException + NotFound 404 / Validation 422 / **Forbidden 403** / Unauthorized 401 / Conflict 409 / RateLimit 429 / Payment 402), `security.py` (JWT encode/decode, cookie helpers), `dependencies.py` (`get_session`, `get_current_user`, `get_current_operator`, `get_locale`), `rate_limit.py` (slowapi + Redis, per-IP/session/user), `turnstile.py` (`verify(token, action, ip)` via httpx siteverify), `sanitize.py` (`sanitize_text` via nh3), `security_headers.py` (CSP/HSTS/nosniff/frame middleware), `logging.py`, `i18n.py` (`resolve_locale`)
- [x] `app/core/claude_client.py` — single entry point (`guarded_call`/`guarded_stream`): per-call `max_tokens` + wall-clock timeout + daily budget kill-switch + model selection; **two auth backends via `CLAUDE_AUTH_MODE`** — `api` (prod, Anthropic API) / `subscription` (local dev, `claude-agent-sdk` + `claude` CLI, no API spend); `FakeClaudeBackend` injection seam; budget/`llm_usage` accounting applies to api mode. `smoke_claude_client.py` PASS (offline). *(Redis reserve+reconcile + `llm_usage` row → Security feature)*
- [ ] `app/core/email.py` — Resend client + localized templates registry (EN/IT)
- [ ] `app/core/stripe_client.py` — Stripe SDK wrapper (create Checkout Session, verify webhook over raw body)
- [ ] `app/db/base.py` (`Base`, `TimestampMixin`), `app/db/session.py` (`create_async_engine(pool_size=10, max_overflow=10, pool_pre_ping=True, pool_recycle=3600)`; `async_sessionmaker(expire_on_commit=False, autoflush=False)`; `get_async_session` commits at the request boundary; webhook route reads the raw body before any body-consuming middleware)
- [ ] `app/agents/hard_rules.py` — shared post-processor (no price / no guarantee / no invented detail / Pyramid soft-check + safe fallback)
- [ ] `app/core/events.py` — in-process SSE `EventBus` (per-resource ring buffer + subscriber queues + heartbeat + terminal events) for the diagnostic report stream
- [ ] `app/core/jobs.py` — background-task runner (spawn + registry + `pending→running→terminal` lifecycle in short-lived sessions) for any long work; **zombie sweep in `main.py` lifespan** on startup
- [ ] Wire feature routers in `main.py`; CORS locked to `FRONTEND_ORIGIN` (credentials, no wildcard); security-headers + rate-limit middleware; global exception handlers (no internals on the wire); `GET /api/health` (no DB) + `GET /api/ready` (`SELECT 1`)

### Frontend
- [ ] Scaffold `frontend/` (Vite + React 19 + TS); deps: `@tanstack/react-query`, `zustand`, `zod`, `react-hook-form` + `@hookform/resolvers`, `axios`, `react-router-dom`, `class-variance-authority` + `clsx` + `tailwind-merge`, `sonner`, `framer-motion`, `react-i18next`, `@marsidev/react-turnstile`, `react-markdown` + `remark-gfm`; dev: `tailwindcss` + `postcss` + `autoprefixer`, `vitest` + `@testing-library/react` + `msw`, `@playwright/test`, `eslint`, `typescript`
- [ ] Tailwind config with Agorem tokens (cream `#F4EEE0`, warm-black `#1C1813` as `ink`, Cormorant Garamond `font-serif`, Inter `font-sans` — set as `@layer base` defaults); soft radius; 4-pt spacing; `prefers-reduced-motion` global CSS gate (see ARCHITECTURE.md)
- [ ] `shared/lib/cn.ts` (`twMerge(clsx(...))`); `shared/api/client.ts` Axios (`withCredentials: true`, error-normalising interceptor → `Error(message)`); `providers/` (QueryClient: `staleTime 30s`, `refetchOnWindowFocus false`, `retry 1`); `router/` (public + `/account/*` ProtectedRoute via `useMe()` + `/admin/*` OperatorRoute)
- [ ] `shared/components/ui/` CVA primitives (themed cream/ink): Button, Input, Textarea, Select, Card, Badge, Heading, Text, Spinner, PageLoader, Pagination, ToggleSwitch, ToggleGroup, TagInput, ConfirmModal, InfoTooltip, Container, ErrorBoundary, Toast (sonner)
- [ ] `shared/components/motion/` Framer Motion presets: PageTransition, FadeIn, AnimatedList/Item, AnimatedModal, LoadingState, SkeletonPulse (ease `[0.25,0.46,0.45,0.94]`, 0.25–0.4s, reduced-motion-aware)
- [ ] `shared/components/brand/`: `Wordmark` + `AlphaIcon` (SVG, warm-black on cream)
- [ ] `shared/i18n/` with `en`/`it` resource bundles + `useLocale`
- [ ] Load fonts (Cormorant Garamond, Inter); set α favicon

### Database
- [ ] PostgreSQL 17 + pgvector; `createdb`, `CREATE EXTENSION vector`; Redis (rate-limit + LLM-budget counters)
- [ ] Alembic init; base migration with `app_settings` seed (`founding_phase=true`, `credit_eur_rate=1`, `credit_packs`, `llm_daily_budget_cents`, `llm_kill_switch=false`)
- [ ] `TimestampMixin` + UUID PK convention applied to all models

### DevOps (later, via `/devops`)
- [x] **Launch deployment decision (2026-06-10): single worker, no Redis** (stack: Neon Postgres + Render backend + Vercel frontend). The backend runs as exactly one worker on one instance, so the in-memory rate-limit / LLM-spend kill-switch / report cap are correct and global, and the in-process SSE bus works; `REDIS_URL` is left unset. `main.py` logs a loud startup warning if production has no Redis. DEPLOY.md §4 + §5 document the Render start command and why more than one process needs Redis. Redis + the Redis-backed SSE bus + report cap are deferred to a scaling pass.
- [ ] Dockerfiles (backend, frontend), docker-compose (pgvector/pg17 + redis + backend + frontend)
- [ ] `.env.example` listing all required vars (incl. `REDIS_URL`, `TURNSTILE_SECRET_KEY`, `ADMIN_EMAILS`, `LLM_DAILY_BUDGET_CENTS`); `.env` gitignored
- [x] GitHub Actions CI (**0.143.0**): backend `alembic upgrade` + `pytest` (192) on a pgvector service + advisory `pip-audit`; frontend `tsc --noEmit` + `vite build` + advisory `npm audit`; both required on every push + PR. Deferred: `ruff`/`mypy` | `eslint`/`vitest`, and Playwright e2e (toolchains not yet configured). See Testing & CI

---

## Feature 1: Localization (EN / IT)

### Backend
- [x] `get_locale(request)` dependency: cookie > `Accept-Language` > default `en` (IP-geo deferred — no provider wired)
- [x] `POST /api/i18n/set` (sets `agorem_locale` cookie), `GET /api/i18n/resolve`
- [ ] Pass resolved locale to every client-facing emitter (diagnostic agents, info, report email, agreement default) — lands with each feature

### Frontend
- [x] `react-i18next` setup with `en`/`it` bundles; active locale via i18next state + `agorem_locale` cookie (1y) (no redundant Zustand slice — see CHANGELOG)
- [x] Header EN/IT toggle; switching re-renders without hard reload
- [x] First-visit dismissible language-confirm prompt (non-blocking)
- [x] Extract all visible strings into i18n keys (no hardcoded English) — for all built surfaces

### Validation
- [x] Coerce any non-`{en,it}` locale to `en` (resolve coerces; `set` rejects invalid → 422)
- [x] Toggle always available (never lockable)

### Edge Cases
- [x] Missing/garbled `Accept-Language` → `en`; IP-geo down → skip
- [ ] Report email locale frozen at diagnostic completion (independent of later toggles) — diagnostic feature
- [ ] Mid-diagnostic switch: next turn switches; transcript not retranslated (documented) — diagnostic feature

---

## Feature 2: Site Shell & Marketing Pages

### Backend
- [x] `GET /api/site/config` → `{ founding_phase, default_locale }` (reads `app_settings`)

### Frontend
- [x] `AppShell` = `Header` + `Footer` + `<Outlet/>` (+ first-visit `LanguageConfirm`)
- [x] `Header`: wordmark (links home), nav (Home/How it works/Products/About), EN/IT toggle, quiet sign-in link, subdued diagnostic CTA, responsive mobile menu (auth-aware account link lands with `auth`)
- [x] `Footer`: α icon, one-line about, language toggle, placeholder legal links (`/legal/privacy|terms|gdpr` → "coming soon")
- [x] `HomePage`: founding-phase hero variant + standard hero variant (switch on `founding_phase`); single primary "Begin the diagnostic" CTA; short explanation; Stiliyan proof line
- [x] `HowItWorksPage`: four steps (describe → diagnose → build → maintain); honesty note; standalone-software boundary line; diagnostic CTA
- [x] `AboutPage`: brief human bio of Stiliyan (EN/IT); diagnostic CTA
- [x] Brand 404 page (single "Back home" action)
- [x] Lazy-load all routes

### Validation
- [x] One primary CTA per page (review rule)
- [x] Legal placeholder routes render

### Edge Cases
- [x] `GET /api/site/config` fails → default to **standard** hero (never advertise a closed offer)
- [ ] Signed-in → "Account" link; signed-out → "Sign in" — auth-aware wiring lands with `auth`

### Redesign (2026-06-04): rich scrolling Home + consolidation

> The original thin centred hero reads as sparse/unfinished. SPEC now defines one rich single-scroll Home (now **six** bands, consolidated from eight), held to the `DESIGN.md` Rubric via the `/design` Playwright visual loop; the standalone How it works page retired into a Home section, a short About kept, Products kept and elevated as a co-equal path. Frontend-only (reuses `GET /api/site/config`). Brand fixed: cream + sand, warm-black ink, Cormorant + Inter, the α favicon-only (off the page); no dark mode/neon/hype, no price, dash-free EN+IT.

#### Design tokens / primitives
- [x] Add a `sand` warm-cream surface token to `tailwind.config.js` (+ `boxShadow.soft`, pulse/float keyframes); keep cream as the base surface
- [x] Add a `Section` band primitive (full-bleed, cream/sand variant, vertical rhythm) + soft warm elevation + hairline `ink/10` cards
- [x] Type scale via `Heading` + className overrides (large Cormorant display in the hero)

#### Home section components (`features/pages/components/home/`)
- [x] `Hero`: founding/standard from `useSiteConfig`; headline = what Agorem does (founding offer demoted to a pill + note); CTA + scroll cue + trust line; α mark focal (`HeroMark`) + paper grain
- [x] `WhyAutomate`: one honest problem/hook band (no hype)
- [x] `Offer`: four cards with quiet line icons (diagnostic → `/diagnostic`, custom software, automations → `/products`, maintenance); no price
- [x] `HowItWorks`: four-step band + honesty note + boundary line; `id="how-it-works"`
- [x] `Proof`: honest substance band, NO vanity stats
- [x] `DiagnosticBand`: explains + invites the free diagnostic
- [x] `Founder`: condensed Stiliyan line (the α treatment is being reworked)
- [x] `ClosingCta`: final "Begin the diagnostic" band

#### Compose + routing + nav
- [x] Rewrite `HomePage` to compose the eight bands as one scroll; calm `FadeIn` reveals, reduced-motion aware
- [x] Retire the `/how-it-works` route; redirect old URL → `/#how-it-works`; remove `HowItWorksPage`
- [x] Header: left-aligned, large real `agorem.svg` logotype, sticky + condense on scroll; "How it works" → Home anchor; mobile menu
- [x] Section-anchor deep link + hero scroll cue, both `prefers-reduced-motion` aware
- [x] `AboutPage` kept short (CTA retained)

#### i18n / Validation / Edge Cases
- [x] EN + IT strings for every new visible string; dash-free; never a price
- [x] One primary CTA per band; secondary cues subdued
- [x] No invented metrics/statistics/hype anywhere
- [x] Reduced-motion: reveals + smooth-scroll degrade to no animation
- [x] Mobile: offer/proof grids stack; nav collapses
- [x] Verify `tsc --noEmit` + `vite build` green

#### Premium polish (2026-06-04)
- [x] Hero focal: dropped the floating α and the chat mockup; the hero is now **type-led** (the headline is the hero, no focal object). The α is favicon-only, removed from page content.
- [x] Grounding system: a reusable `BandHeader` (hairline eyebrow + heading) + per-band grounding (offer cards on a hairline, how-it-works as steps on a left rail, a divided proof rack, an anchored finale); the float animation removed.
- [x] Founder band: floating α removed; rebuilt as a grounded card with an "SG" monogram avatar tile.
- [x] Navbar: a left vertical rail was tried and reverted to the top bar (operator preference).
- [x] Founding offer removed from the hero (BRD/SPEC noted).
#### Design system + consolidation + visual loop (2026-06-04)
- [x] Establish the **design canon**: `DESIGN.md` (8 laws + a gradeable Rubric + the component inventory) as a foundation canon, anchored in CLAUDE.md beside ARCHITECTURE.md
- [x] Add a world-class **`/design` skill** (Jobs/Ive simplicity + Dieter Rams rigor); retire `/uiux`; update CLAUDE.md routing
- [x] Make the **Playwright visual loop** a reusable system: committed `frontend/scripts/shoot.mjs` + `npm run design:shots`, `.design-shots/` gitignored, the frontend-only "Design pipeline" rule in CLAUDE.md
- [x] **Consolidate the Home 8 → 6 bands**: merge the two end CTA bands into one `ClosingCta`; fold the founder into the Trust band; delete `DiagnosticBand` + `Founder`
- [x] **Minimal nav**: wordmark + Products + a quiet ink diagnostic action; About moved to the footer; the filled header CTA removed (it competed with the hero primary)
- [x] **Slim footer**: remove the α from the page, remove the duplicate locale toggle
- [x] **Elevate Products** as a co-equal path (hero secondary action, an Offer card, the close; copy frames it as possibly the fastest way in)
- [x] **Rewrite the copy** EN+IT on the Pyramid Principle ("honest" cut from ~8 uses to a couple; fluff removed; dash-free; no price)
- [x] Run the visual loop, grade vs the Rubric at 1440/390; fix the two defects found (all bands invisible without scroll; header double-CTA); `tsc` + `vite build` green
- [x] **Export the reusable pipeline** to `assets/Claude-Skills-v2/` (CLAUDE/DESIGN/ARCHITECTURE templates + 11 skills incl. `design` + the shoot tool + README, generic)
- [x] Operator sign-off on the Home (0.18.0 merged via PR #1; the further world-class pass below approved 2026-06-04 as an amazing start with more to do)

#### World-class design pass (2026-06-04, branch `feature/home-design-polish`, v0.19.0)
- [x] One **numbered, left-anchored editorial grid**: rebuilt `BandHeader` (index + hairline + kicker + title); all content bands left-anchored (ended the center/left whiplash); bands 01 to 04
- [x] **Recompose the navbar**: grouped right cluster (flag locale pill + hairline divider + quiet Sign in + solid CTA), balanced left nav (Products + How it works); composed, not "thrown"
- [x] **Flag locale toggle**: `Flags` (EN Union Jack + IT tricolour, inline SVG, `useId` clip) + `LocaleToggle` flag pill
- [x] **Products restored as a co-equal hero path** (a solid secondary button, was a buried grey text link)
- [x] **Grounded hero** (eyebrow + baseline rule + proof line) instead of floating in empty space
- [x] **The one dark moment**: `ClosingCta` on an `ink` `Section` surface + a dark `Footer` (cream type, `inverse`/`inverse-outline` buttons); the single contrast moment
- [x] Depth: soft shadow on cards + a hairline system; offer-card arrow links (right-sized)
- [x] **Design-system amendment in DESIGN.md** (§5a the dark moment, `ink` surface, `inverse` buttons, flag control, `BandHeader` spine); CLAUDE.md design summary updated to match; brand palette unchanged (no new colours, no `.docx` change)
- [x] Visual loop at 1440/390, graded vs the Rubric (fixed the oversized-arrow defect); `tsc --noEmit` + `vite build` green
- [ ] Further design refinement (more surfaces, ongoing) + apply the system to Products/Account/Diagnostic/Admin where it helps

#### Alignment + cream/black rhythm (2026-06-05, branch `feature/home-alignment-dark`, v0.20.0)
- [x] **Fix alignment:** unify the hero + all content bands to one `max-w-5xl` left spine (was 6xl/5xl/4xl); verified as one left edge by a code audit + the visual loop
- [x] **Cream/black alternating rhythm as the brand signature** (operator decision): cream → 01 (black) → 02 (cream) → 03 (black) → 04 (cream) → close (black) → footer; bands 01 + 03 dark via `BandHeader onDark`
- [x] **Retire `sand` from section surfaces** (it reads as flat grey at band scale); keep it only for small accent chips
- [x] `Kicker` + `BandHeader` gained an `onDark` option (cream type on black)
- [x] Review-panel polish: band 01 body `/70` to `/80`, navbar breathing; kept Products co-equal + the offer-card depth (operator decisions over two purist findings)
- [x] Update the constitution: DESIGN.md §5a to the cream/black rhythm (+ law 8 / palette / Rubric / anti-ref); CLAUDE.md design summary matched

#### Client-facing redesign — foundation + Diagnostic (2026-06-05, branch `feature/site-design-rhythm`, v0.21.0)
- [x] Shared primitives: `PageHeader`, `DocumentSheet`, `FormSection`, `ChoiceToggle`, `Markdown` document variant (DESIGN.md §6)
- [x] Diagnostic intro grounded via `PageHeader`; the held generating moment (no centered spinner)
- [x] Conversation: a calm one-question screen with a finite 7-segment progress spine + a grounded serif question (fixes "a bunch of ask-me questions")
- [x] Report: a designed assessment document via `ReportDocument` (ink verdict masthead + styled prose in a `DocumentSheet`); contact form on `FormSection` + `ChoiceToggle` (fixes "plain text on a field")
- [x] Saved diagnostics (`YourDiagnostics`) = a hairline rack reusing `ReportDocument` (bare); logic byte-identical; `tsc` + `vite build` green; visual loop at 1440/390
- [x] **Diagnostic report PDF + document look (v0.22.0):** on-screen `ReportDocument` gains the Agorem wordmark letterhead; new owner-only `GET /api/account/diagnostics/{id}/pdf` (`report_pdf.py` builds an Agorem-letterhead document, markdown → safe HTML subset, WeasyPrint via `core/pdf.py`); Download action on the live + saved report; validated with a real PDF render
- [ ] Follow-up: an offline `smoke_diagnostic` PDF assertion (inject the fake PDF backend)
- [x] **Branded transactional emails (v0.23.0):** `core/email_layout.py` shared shell (cream card + agorem wordmark header + ink footer strip + serif headings + ink code box / button); applied to the login code, diagnostic code, the assessment + operator summary, and the agreement emails; EN+IT; verified by rendering
- [x] **Products (storefront) on the system (v0.24.0):** grounded catalogue (`PageHeader` + icon/`CostChip` cards + "Use this" arrow) + a dark cross-sell close; detail with the run result as a `ResultDocument` (titled sheet) + a hairline history rack; restyled run `<select>`; new `CostChip`/`ResultDocument`/product glyph
- [x] **Account on the system (v0.25.0):** ink `AccountHeader` (balance as the display moment) + cream content; `WalletCard` to pack-picker only (Stripe wiring intact); hairline racks; contact on `FormSection`/`ChoiceToggle`
- [x] **Login on the system (v0.26.0):** the email/code/name machine in a focused premium auth card + a larger serif code field; wiring unchanged
- [x] **The last client pages on the system (v0.27.0):** Sign as a real document (`DocumentSheet` + Agorem wordmark letterhead + an "Agreement" label, one calm action panel; token machine + sanitised HTML/no rehype-raw unchanged); the Info panel gains an ink header strip over the hairline FAQ + chat (logic unchanged); About on the home rhythm (cream intro + founder tile, then a warm-black closing band); the 404 a dark statement band (one inverse "Back home"); Legal on the grounded `PageHeader` spine
- [x] **Graceful in-brand error handling (v0.27.0):** an `ErrorBoundary` (`shared/components/ui/`) — `PageErrorBoundary` around the routed Outlet (keeps the cream shell), `RouteErrorBoundary` as the `errorElement` on both layouts, a calm cream fallback with one action, and a chunk-load "a new version is ready" Refresh path; EN+IT; verified via a temporary throw in the visual loop
- [x] **Design fixes from operator review (v0.27.1):** a brand `Select` listbox replaces the native `<select>` (unstylable open menu, inconsistent per browser/OS) with a calm cream popover (field-token trigger, hairline + soft-shadow menu, checked row, accessible + reduced-motion), used by the product run form; the ink account header tightened (greeting to `level 2` so the credit balance is the sole display moment, number + Top up on one baseline, reduced band padding)
- [x] **The assessment as a real document (v0.28.0):** `ReportDocument` (screen) + `report_pdf.py` (PDF) rebuilt into one designed document — wordmark letterhead, ink verdict masthead, a particulars rack (Prepared for / Reference `AGM-…` / Date), the Writer's conclusion as a serif executive-summary lead under a hairline, the prose, and an "SG" signature sign-off; business summary + reference + date plumbed (saved report + PDF; live shows reference + date); verified with a real WeasyPrint render + the visual loop at 1440/390 (see also Feature 6 for the custom top-up shipped the same version)
- [x] **Scroll to top on navigation (v0.28.1):** a `ScrollToTop` (mounted in `AppLayout` + `AdminLayout`) resets the window to the top on every route change so navigating from the bottom of one page no longer lands part-way down the next; a present `#hash` target still wins (the Home anchor keeps working); verified with Playwright
- The client-facing redesign rollout (PR #4, branch `feature/site-design-rhythm`) is complete: every page is on the design system (0.21.0 foundation + Diagnostic → 0.27.0 the last pages + error boundary; 0.27.1 two design fixes; 0.28.0 custom top-up + the assessment document; 0.28.1 scroll-to-top on navigation).

---

## Feature 3: Passwordless Accounts & Auth

### Backend
- [x] `users`, `auth_tokens` models + migration (`0002_auth`: citext email, kind check, bcrypt secret_hash, indexes)
- [x] `auth_service`: `request_magic_link(name,email)`, `verify_magic_link(token)` (selector.verifier `<id>.<secret>`), `request_otp(email,diagnostic_id)`, `verify_otp(...)`; bcrypt hashing, TTLs (link 30m / OTP 10m), single-use, **durable** attempt cap
- [x] User upsert by lowercased (citext) email; `last_login_at` on verify
- [x] JWT issue (httpOnly, Secure-in-prod, SameSite=Lax, 30d) + `logout` (clear cookie); real `get_current_user` loads the User ORM
- [x] `account_service`: `me()` (user + wallet/agreements **0 placeholders** until those features land), `update_contact(channel, phone)`
- [x] Routes: `/api/auth/magic/request|verify`, `/api/auth/otp/request|verify`, `/api/auth/logout`, `/api/account/me`, `/api/account/contact`
- [x] Email templates: magic link, OTP code (EN/IT, calm/no-hype)

### Frontend
- [x] `LoginPage` (name + email, one screen) → "check your email"
- [x] `/auth/callback` route: posts token → sets session → redirect `/account` (StrictMode-safe)
- [x] `OtpForm` component (6-digit) reused by diagnostic
- [x] `AccountPage` (tiny): wallet balance + top-up entry, signed documents list, contact preference editor, sign out
- [x] Auth Zustand slice + `useAuth`; `ProtectedRoute` guard for `/account/*`
- [x] Header sign-in/account link wiring (auth-aware); sign-out

### Validation
- [x] Email RFC-valid/lowercased; name 1–120; contact channel ∈ {email,whatsapp}; phone required iff whatsapp
- [x] OTP exactly 6 digits; magic token exact live-hash match
- [x] Reject expired/consumed/over-attempted with generic message

### Edge Cases
- [x] Latest valid token wins; older expired on new request (`expire_active_tokens`)
- [x] Already-consumed/expired link → calm "request a new one" screen
- [x] Email provider failure → generic "try again", no enumeration (best-effort send, always 204)
- [x] Concurrent verify → first wins (atomic `consumed_at` under `FOR UPDATE` row lock)
- [x] OTP-verified contact materializes into a user on first magic-link login (magic-link upserts; OTP doesn't create a user)
- [x] Timing equalisation on request endpoints (200ms floor, no enumeration)

### Change (2026-06-03): code login replaces the magic link (`0012_auth_code_login`)
- [ ] Migration `0012`: `auth_tokens` kind CHECK → `('login','diagnostic_otp')` (drop `magic_link` + delete stale rows); `users.name` → nullable
- [ ] `auth_service`: `request_login_code(email)` (kind=`login`, 6-digit, expire prior) + `verify_login_code(email, code, name?)` (existing user → log in; unknown email + no name → `needs_name`, code NOT consumed; + name → create user + consume); reuses the bcrypt + TTL + attempt-cap machinery
- [ ] Routes: replace `/api/auth/magic/request|verify` with `/api/auth/login/request|verify`; `login/request` Turnstile-gated (action `login_request`) + 5/min,20/day + timing-equalised; swap the magic-link email template for a login-code email
- [ ] Diagnostic `verify` (anonymous): upsert/link the user by the verified email + set the JWT cookie (logs them in); the controller sets the cookie; the signed-in path is unchanged
- [ ] `is_operator` synced on login verify (was on magic verify)
- [ ] Frontend: `LoginPage` email → `OtpForm` (code) → name field only when `needs_name`; remove `AuthCallbackPage` + the `/auth/callback` route; update `authApi`/`useAuth`; the `/sign` redirect still routes to `/login` then back; EN/IT strings; lands `/account`
- [ ] smoke_auth: request → verify → cookie; new-email `needs_name` then create; single-use/expiry/attempt-cap; identical email-step response (no enumeration). smoke_diagnostic: anonymous verify sets a session + creates/links the account

---

## Feature 4: The Diagnostic

### Backend
- [x] `diagnostic_sessions`, `diagnostic_messages` models + migration `0003_diagnostic` (status/verdict checks, shared_memory + covered_topics JSONB, FK cascade, `(session_id, sequence)` index); registered in `db/models/__init__.py`
- [x] **Genuinely agentic LangGraph system** in `app/agents/diagnostic/`: `state.py` (shared-memory TypedDict, `total=False`), `prompts.py` (EN/IT brand voice + seven-topic backbone + four-verdict rubric + Pyramid + the no-dash/no-AI-tell rules), `nodes.py` (pure async `interview_turn`, `evaluate`, `write_report`, `accept`/`fallback`; every call via `guarded_call`; robust JSON parse + in-node retry + safe fallbacks), `graph.py` (two compiled singletons: `interview_graph`; `report_graph` = `evaluate → write_report → verification gate → accept | fallback` with a self-correction loop)
- [x] `agents/hard_rules.py` extended: voice verification (price/guarantee/hype/exclamation/Pyramid) **+ dash detection** and a deterministic `dedash`/`sanitize_voice` pass guaranteeing no em/en/double dash reaches the client
- [x] `diagnostic_service`: create session + first question (Turnstile verified BEFORE the first LLM call); `answer()` (sanitize, row-locked, invoke `interview_graph`, persist memory+messages, detect completeness, turn-cap guard); `send_otp()`/`verify()` wrapping `AuthService` (flip session → `verified`, record email+`verified_at`, spawn report job); `run_report_generation()` background (`report_graph` via `astream` + SSE progress → de-dash → persist verdict+report → email visitor + Stiliyan → `completed`; always completes, never strands)
- [x] `contact()` storing optional phone/channel/wish-box
- [x] Diagnostic emails (EN/IT): report (conclusion-first, dash-free) + operator summary (business picture + verdict + contact + wish)
- [x] SSE via `core/events.py`: progress (`evaluating`/`writing`) + terminal `report_ready`
- [x] Boot zombie sweep (wrapped so it can't abort boot): re-spawn orphaned generations; purge stale non-terminal sessions (>24h)
- [x] Routes: `POST /api/diagnostic` (Turnstile), `POST /{id}/answer`, `POST /{id}/otp`, `POST /{id}/verify`, `POST /{id}/contact`, `GET /{id}/report` (403 until verified), `GET /{id}/events` (SSE), `GET /{id}`; rate-limited (LLM_START / LLM / AUTH / DEFAULT)

### Frontend
- [x] `DiagnosticPage`: full-screen calm conversation; one question at a time; answer box; progress feel without a wall of fields
- [ ] Turnstile gate before start — deferred to the `security` feature (the `@marsidev/react-turnstile` widget + site key); the call sends `turnstile_token: null` for now and the backend enforces/bypasses server-side
- [x] Email-capture + OTP step (reuse `OtpForm`)
- [x] Report view (renders `report_md` via the new `Markdown` primitive WITHOUT `rehype-raw`, conclusion-first); Stiliyan hand-off close; live SSE status with polling fallback + "taking longer" reassurance
- [x] Optional contact + "wish a tool could do" single box (fill or skip)
- [x] New shared primitives: `Textarea`, `Markdown`
- [x] React Query hooks (`useStartDiagnostic`, `useAnswerDiagnostic`, `useSendOtp`, `useVerifyDiagnostic`, `useReport`, `useSubmitContact`); EventSource hook for streamed report status
- [x] EN+IT strings for every visible diagnostic string (dash-free); swept existing copy of em dashes
- [x] Register `/diagnostic` route (replaced Placeholder)

### Validation
- [x] Block answers on completed/abandoned; block report fetch before verified (403)
- [x] Answer ≤4000 chars, sanitised before prompt; wish-box capped
- [x] Locale fixed at creation

### Edge Cases
- [x] Inactivity > 24h → purged (no resume at MVP)
- [x] Per-turn LLM wall-clock cap (60s) + graceful fallback; no stack trace
- [x] Idempotent report generation (one verdict/report per session; row-locked re-check)
- [x] Hard-rule/voice violation persists → safe templated report for the verdict + deterministic de-dash
- [x] `probably_not` renders gracefully
- [x] Prompt-injection in answers treated as data (sanitised + delimiter-wrapped)
- [x] Hard cap on interview turns (loop guard)

### QA
- [x] `scripts/smoke_diagnostic.py` (offline FakeClaudeBackend, limiter off, captured email): Turnstile-before-LLM, full interview → awaiting_verification → OTP → verified → report; each verdict branch; hard_rules + de-dash pass (asserts NO banned dash in output); idempotent generation; 403 before verified; prompt-injection sanitised; SSE terminal event. **PASS.**

---

## Feature 4.1: Diagnostic Re-use Policy & Continuity (cooldown, multi-business, cross-session memory, GDPR)

> From the BRD/SPEC update of 2026-06-02. **Slice A** ships inside `diagnostic` + `security` with no `admin` dependency. **Slice B** waits for the Operator Dashboard.

### Slice A — Database
- [x] Migration `0004_diagnostic_reuse`: add `diagnostic_sessions.business_fingerprint` (text, nullable) + index `ix_diagnostic_sessions_email_status_completed` (email, status, completed_at); add model column
- [x] Seed `app_settings`: `diagnostic_rerun_cooldown_days` = 14, `diagnostic_verified_retention_months` = 24 (read helper `DiagnosticRepository.get_int_setting`)

### Slice A — Backend (continuity)
- [x] Optional current-user resolver `get_optional_identity` on `POST /api/diagnostic` (cookie → `AuthIdentity` or None); passes `user_id` to `create_session`; controller/route wired (anonymous start unchanged)
- [x] `DiagnosticState.prior_context` (TypedDict) + nodes read `state["prior_context"]` if present (interview_turn + writer); absent → behave as today
- [x] `build_prior_context` in the service: loads latest 1–2 in-retention `completed` sessions (by `user_id` if signed in, else verified `email`), condenses each `shared_memory` + verdict, `sanitize_text` + delimiter-wrap (with `>>>` de-fang), injected into graph initial state (report for all; interview for signed-in, re-seeded each turn)
- [x] `business_fingerprint(shared_memory)` helper (normalised name + sector + core activity, sorted token set); set on the session at `completed` (generated and re-served paths)

### Slice A — Backend (verify-time decision)
- [x] Signed-in verify: `POST /{id}/verify` accepts no code when a cookie user owns the session (`session.user_id == current_user.id`); ownership-checked; anonymous path unchanged (`{email, code}`)
- [x] Per-verified-email/day report cap: hashed `sha256(lower(email))` daily counter (`core/report_cap.py`, in-memory fallback mirroring `claude_client`), default 5; on breach re-serve latest same-business report (never 429)
- [x] Cooldown lookup at verify: same email + matching `business_fingerprint` within `diagnostic_rerun_cooldown_days` → copy prior `verdict`/`report_md` onto this session, mark `completed`, **suppress** operator email, emit SSE terminal; else spawn generation (seeded with `prior_context`). Unified through `run_report_generation(reuse=...)` under the report-persist row lock; idempotent
- [x] Skip the duplicate operator summary on a re-served (in-window same-business) completion (`suppress_operator`)

### Slice A — Backend (account view + erasure + retention)
- [x] Account endpoints (ownership-scoped by `user_id`, in the diagnostic feature to keep `diagnostic → auth`): `GET /api/account/diagnostics` (list), `GET /api/account/diagnostics/{id}` (own full report; 404 if not owned), `DELETE /api/account/diagnostics/{id}` + `DELETE /api/account/diagnostics` (erasure, cascade). Magic-link verify backfills prior anonymous sessions (email match, `user_id` null)
- [x] Extend the boot/periodic sweep: `delete_expired_completed` purges `completed` email-attached sessions inactive beyond `diagnostic_verified_retention_months` (abandoned still 24h)

### Slice A — Frontend
- [x] "Your diagnostics" panel in `AccountPage` (`YourDiagnostics` component: list with verdict + date) + inline report viewer reusing the `Markdown` primitive; React Query hooks + ownership-scoped API (parse-at-boundary); delete one + delete all
- [x] Diagnostic flow: when signed in, skip the email/OTP step (verify directly, cookie-proven); show the report in-flow and note it is saved to the account
- [x] GDPR reuse notice: one in-locale line (EN/IT) at the email-capture step

### Slice A — Validation / Edge Cases
- [x] Same email + same business in window → re-serve, no new spend/email; different/ambiguous → fail open (new report + lead)
- [x] Per-email/day cap reached → re-serve latest same-business report, calm copy, never 429
- [x] Cross-session context reads only in-retention completed; signed-in verify ownership mismatch → falls back to OTP path
- [x] Account reads/deletes are ownership-scoped (cross-user → 404)

### Slice A — QA
- [x] Extended `scripts/smoke_diagnostic.py` (69 checks): cooldown re-serve (same fingerprint, no second generation, operator email suppressed), per-email/day cap (never 429), `prior_context` injected (writer + interview), signed-in skip-OTP + account-linked + prior_context at start, account list/get/delete ownership (cross-user → 404), magic-link backfill, retention purge. Run-unique emails keep it repeatable against the shared local DB

### Slice B — deferred (with the Operator Dashboard)
- [ ] Leads grouping by email/user_id + "N prior diagnostics" history + re-run signal in lead detail
- [ ] Operator delete (erasure) of a lead + its diagnostics (cascade)
- [ ] Operator settings UI for `diagnostic_rerun_cooldown_days` + `diagnostic_verified_retention_months`

---

## Feature 5: The Info Experience

### Backend — Slice 1: clickable Q&A (no embeddings)
- [x] `info_questions` model + migration `0005_info_questions` (unique (locale, slug); seed curated EN/IT Q&A; price question redirects to the diagnostic, never a number)
- [x] `app/features/info/` stack + `GET /api/info/questions?locale=` (active, ordered, locale-filtered); register router; rate-limited
- [x] `scripts/smoke_info.py` (13 checks): EN/IT questions, ordering, dash-free, cost answer price-free + diagnostic pointer, invalid locale → 422

### Backend — Slice 2: RAG chatbot (OpenAI embeddings)
- [x] `openai` + `python-docx` deps + `OPENAI_API_KEY`/`EMBEDDING_MODEL` config + `.env.example`; `app/core/embeddings.py` guarded client (OpenAI `text-embedding-3-small`, 1536-dim, lazy import) with a fake-injection seam for offline smoke
- [x] `info_documents`, `info_chunks` (`embedding vector(1536)`) models + migration `0006_info_corpus`; pgvector hnsw cosine index + `(locale)` index
- [x] `scripts/ingest_info.py`: `--from-questions` (public-safe baseline, EN/IT) + `--docx PATH --locale` (operator-curated); chunk + embed → `info_documents`/`info_chunks` (idempotent per source; hard chunk cap)
- [x] `app/agents/info_chatbot/`: retrieve in the service (pgvector cosine, locale-filtered, top-k + SQL threshold) → Claude-written grounded answer → hard_rules; decline/redirect when ungrounded or price asked; pure nodes
- [x] `info_service.chat` + `POST /api/info/chat`; rate-limit per-IP (10/min + 60/day), Turnstile-before-LLM on the first message (server contract; bypass in dev, fail-closed prod), token + history caps, input sanitisation + fence de-fang

### Frontend
- [x] Info panel reachable from any page (non-blocking) — `InfoPanel` mounted in `AppLayout`, calm floating launcher, reduced-motion aware, lazy fetch
- [x] Clickable common questions (expand instant `answer_md` via the `Markdown` primitive); EN/IT
- [x] Small chatbot UI (in-session multi-turn, last ~6 turns), localized; grounded answer (Markdown) / decline states; thinking indicator

### Validation
- [x] Message length-capped/sanitised; locale ∈ {en,it}; history capped (schema `extra="forbid"`)
- [x] Similarity threshold gates "grounded" (cosine distance ≤ 0.65, tunable)

### Edge Cases
- [x] Empty/low-similarity retrieval → graceful decline + diagnostic pointer (never fabricate)
- [x] Price/quote question → grounded cost answer redirects to the diagnostic; deterministic price backstop (no number ever ships)
- [x] Out-of-scope → polite scope decline
- [x] LLM/embedding failure → calm decline (never 500)
- [x] Prompt injection ignored as instructions (sanitise + delimiter-fence de-fang; history framed as untrusted data)

### QA
- [x] `scripts/smoke_info.py` extended to 25 checks: chatbot grounded vs decline, no-price, injection handled, embedding outage → graceful 200, Turnstile-before-LLM 403, validation 422; offline fakes; isolated self-cleaning test corpus

### Deferred (Security feature)
- [ ] Frontend Cloudflare Turnstile widget (the chatbot sends `turnstile_token: null` for now; backend enforces/bypasses)
- [ ] OpenAI embedding spend in the daily-budget ledger/kill-switch (cost is negligible; per-IP 10/min + 60/day bound it for now)
- [ ] Per-session chat cap (the open chatbot has no server session id; per-IP limits are the wall)

---

## Feature 6: Credits & Wallet

> **Abstract credits.** User-facing unit is the **credit** (integer). Wallets store `credits_balance`. Top-ups buy euro-priced packs via Stripe; euro (`amount_cents`) is recorded per top-up for accounting only. Rate in `app_settings.credit_eur_rate` (integer euro-cents-per-credit, default 1 → €5 = 500 credits), operator-set + versioned, never user-set.

### Backend
- [x] `wallets`, `credit_transactions`, `stripe_events` models (`app/db/models/credit.py`) + migration `0007_credits`: `wallets.credits_balance int default 0 check (>= 0)`; `credit_transactions(kind ∈ {topup,spend,refund,adjustment}, credits_delta int signed, balance_after_credits int check (>= 0), amount_cents int null, stripe_payment_intent_id text null, stripe_event_id text null, product_run_id uuid null, reverses_transaction_id uuid null, idempotency_key text unique, description text null)`; `stripe_events(stripe_event_id text unique)`
- [x] `credits_service` `credit_from_webhook(event)` + `spend(user_id, credits, run_id, idempotency_key)` + `adjust(...)` + `refund(...)` — all `SELECT … FOR UPDATE` the wallet via `_locked_post`, compute `balance_after_credits`, insert ledger, guarded-UPDATE balance (one short tx in a SAVEPOINT; no Stripe/email call while locked)
- [x] `spend` idempotency: fast key check + on duplicate `idempotency_key` return the **existing** transaction (catch the unique violation in the savepoint), never a second debit; guarded `UPDATE … WHERE credits_balance + :delta >= 0` (`rowcount==0` ⇒ insufficient) backs the lock
- [x] `create_topup(pack_id)` → resolve pack server-side → Stripe Checkout Session (`mode=payment`) for the pack's `amount_cents` with `metadata={user_id, pack_id}` + idempotency key; **never** trusts client-sent credits/amount. (No `pending` top-up row: the data model has only the 3 tables and the webhook is self-sufficient from `metadata.pack_id`; credits are frozen by the server-resolved pack definition, which carries explicit `credits`.)
- [x] Configurable preset packs + rate in `app_settings` (`credit_packs`, `credit_eur_rate`) — already seeded in `0001_base` (1 credit = €0.01; €5/€10/€20 packs); read by `list_packs`
- [x] Stripe webhook handler: verify signature with `STRIPE_WEBHOOK_SECRET` over the **raw** body (`await request.body()`, never `request.json()`; route reads it, no middleware consumes it) → 400 on bad signature; gate crediting on `payment_status=='paid'` for `checkout.session.completed`/`…async_payment_succeeded`; credit only from the verified webhook (never the `success_url`). (`payment_intent.succeeded` rail not used.)
- [x] Webhook crediting tx: insert `stripe_events.stripe_event_id` (UNIQUE) **first, same SAVEPOINT** as the wallet-ensure + ledger write → on any unique/FK violation roll the savepoint back + return 200 (no change); re-derive wallet + credits from `metadata.pack_id` server-side and assert `amount_total == pack.amount_cents`; second idempotency layer = partial-unique `stripe_payment_intent_id` where `kind='topup'` (refuses to credit a paid event with no `payment_intent`, so the layer is always armed)
- [x] Handle `checkout.session.async_payment_succeeded` (delayed methods); `async_payment_failed`/`unpaid` → no credit (ignored)
- [x] Manual refund path → reversing negative `refund` entry referencing the original (append-only; never edit/delete), capped to the **unrefunded remainder**; rejected if it would breach the 0 floor (operator resolves). Ledger-only at MVP (operator performs the euro refund in the Stripe dashboard per BRD "rare and manual"); a future admin endpoint that calls `Stripe Refund.create` must commit the row first + pass an idempotency key
- [x] Reconciliation: `reconcile(wallet_id)` asserts `SUM(credits_delta) == credits_balance` (exercised by `test_credit_flow`). Scheduled drift alerting deferred to `admin`/`devops`
- [x] Routes: `GET /api/credits/wallet` (own only) → `{credits_balance}`, `GET /api/credits/packs` → `{packs, credit_eur_rate}`, `POST /api/credits/topup {pack_id}` (auth + rate-limited) → `{checkout_url}`, `POST /api/credits/webhook` (unauth, signature-verified — only credits endpoint without a JWT; route reads the raw body directly), `GET /api/credits/transactions` (own only)
- [x] `account.me` wallet balance wired to the real wallet (was a 0 placeholder)
- [x] **Custom top-up amount (v0.28.0):** `create_topup` accepts `amount_cents` as well as `pack_id` (exactly one); validates against `credit_topup_min_cents`/`credit_topup_max_cents` (app_settings, service fallback €5/€1000), computes `credits = amount_cents // credit_eur_rate` (≥ 1), and freezes `{credits, amount_cents}` into the Stripe metadata. The webhook credits a custom top-up from that frozen metadata (assert `amount_total == metadata.amount_cents`), mirroring the pack path. `list_packs` also returns the bounds.

### Frontend
- [x] Wallet widget in `/account` (`WalletCard`): `credits_balance` (integer credits) + "Top up"
- [x] Top-up flow: credit-pack picker (€5/€10/€20 showing "€X = N credits") → Stripe Checkout (`window.location` to `checkout_url`) → UX-only `?topup=success` toast → balance refetches once the webhook settles (never credited from the redirect); `?topup=cancel` calm toast
- [x] **Custom amount field (v0.28.0):** below the packs, a euro input (within min/max) that shows the credits it grants and opens Checkout via `amount_cents`; client-side range validation, server-authoritative
- [x] Ledger view in credits (`Ledger`): top-up/refund rows show euro paid; spend shows credits; newest first
- [x] Copy everywhere reads in credits (EN/IT); euro shown only at the point of payment (pack labels)

### Database
- [x] Migration `0007_credits`: `wallets.credits_balance`; `credit_transactions` (credits_delta + balance_after_credits + amount_cents + stripe_payment_intent_id + stripe_event_id + product_run_id + reverses_transaction_id + kind + idempotency_key + description); `credit_eur_rate` + `credit_packs` already seeded in `0001_base`
- [x] Index `(wallet_id, created_at)`; UNIQUE `idempotency_key`; UNIQUE `stripe_events.stripe_event_id`; partial UNIQUE `stripe_payment_intent_id WHERE kind='topup'`
- [x] Migration `0013_topup_bounds`: seed `credit_topup_min_cents=500` + `credit_topup_max_cents=100000` into `app_settings` (v0.28.0; the service also falls back to these defaults if absent, so it works pre-migration)

### Validation
- [x] Top-up: `pack_id` ∈ active presets (unknown → 422); free-entry amounts rejected (`extra="forbid"`); credits + `amount_cents` read server-side from the pack
- [x] `topup` requires `get_current_user()` + per-IP (10/min) & per-user (20/day) rate limit (Security §2f); `wallet`/`transactions` reads derive `wallet_id` from the session (BOLA-safe; never client-supplied)
- [x] Spend: `credits > 0`; `balance_after_credits ≥ 0` else reject (also `CHECK (credits_balance >= 0)` + guarded UPDATE); idempotency key required
- [x] `credit_eur_rate` positive integer euro-cents-per-credit; operator-only; never re-prices past purchases (packs carry explicit credits)
- [x] Credits + conversion computed server-side only; client never sets credits granted

### Edge Cases
- [x] Duplicate / retried / out-of-order webhook → no double credit (event-id dedupe + payment-intent uniqueness) — asserted in `test_credit_flow`
- [x] `checkout.session.completed` with `payment_status=='unpaid'` → do not credit; wait for async-succeeded
- [x] Failed / abandoned payment → no ledger entry, no credit
- [x] Webhook before any local row settles → handler self-sufficient from `metadata` (re-derived server-side)
- [x] `stripe trigger` generic fixtures (no metadata) → don't crash; log + 200, no credit
- [x] Concurrent spends → `FOR UPDATE` + guarded update; never negative, never double-spend; lock tx stays short
- [x] Refund of spent credits → rejected if it breaches the 0 floor (operator resolves); original row untouched; capped to unrefunded remainder
- [x] `credit_eur_rate` change → historical rows keep recorded values; only future top-ups use the new rate

### Test Scripts (pre-MVP — see Testing & CI)
- [x] `scripts/test_credit_flow.py`: top-up → signed webhook → balance up once → resend SAME `event.id` → unchanged → new event same payment-intent → still once → second genuine payment credits → spend → debit + floor + idempotent → over-spend rejected → refund → reversing entry → double-refund rejected → `SUM(credits_delta) == credits_balance`; PASS/FAIL + `sys.exit(1)`
- [x] `scripts/seed_credits.py`: grant test credits via an `adjustment` entry (keeps reconciliation honest)
- [x] `scripts/smoke_credits.py`: endpoint contract (own-wallet-only reads, packs, topup → checkout_url via stubbed Stripe, webhook bad-sig → 400 / no-metadata → 200, crediting visibility, BOLA isolation, spend never negative)
- [x] Offline deterministic webhook test: synthetic event dict signed with the test secret, POST with a real `Stripe-Signature` header (full control of `event.id`, `metadata`, `amount_total`) — no network
- [x] Local Stripe loop (test mode, 2026-06-03): test keys + `stripe listen --forward-to localhost:8000/api/credits/webhook` (printed `whsec_…` in `backend/.env`); a real Checkout top-up (€5, card `4242…`) forwarded `checkout.session.completed` → signature-verified webhook → a `topup` ledger row credited the wallet. **Verified working.** (Production: live keys.)

---

## Feature 7: Products (Productized Automations)

### Backend
- [x] `products`, `product_runs` models (`app/db/models/product.py`) + migration `0008_products` (localized `content` JSONB, `pricing` JSONB `{type:'flat', credits:N}`, `input_schema` JSONB, `product_runs.cost_credits int`, `credit_transaction_id` (ON DELETE SET NULL), run status check, `(user_id, created_at)` + `(product_id)` indexes)
- [x] Product handler registry (`slug → handler`, `products_handlers.py`); seed migration seeds the content-generator product (flat 50 credits)
- [x] `app/agents/content_generator/` graph (state/prompts/nodes/graph): generate → verify gate → accept|reject, Claude via `claude_client.guarded_call` under `hard_rules` (`check_pyramid=False` for short posts) + `sanitize_voice`; calm on-brand post; input brief + platform; the brief is `sanitize_text`'d + `<<< >>>`-fenced. On a persistent voice violation it returns `ok=False` (the run refunds + fails; no fabricated post)
- [x] `products_service.run(slug, user, input)`: validate input via the handler model → compute `cost_credits` server-side → create run(pending) → `credits.spend(idempotency_key=run_id)` (charge committed in a short tx, wallet lock released before the LLM) → execute + settle under `asyncio.shield` on a FRESH session with an overall wall-clock cap → succeeded/failed; compensating credit-back via idempotent `credits.adjust(:refund)` on any failure (refund() is topup-only). Boot `sweep()` refunds + fails any run stranded in 'running' past 15 min
- [x] Routes: `GET /api/products`, `GET /api/products/{slug}`, `POST /api/products/{slug}/run` (auth + 10/min), `GET /api/products/runs` (own), `GET /api/products/runs/{id}` (own only; 404 if not owner). Static `/runs` paths declared before `/{slug}`

### Frontend
- [x] `ProductsPage` grid (`ProductCard`: title/what/who/**cost in credits**, localized) at `/products`
- [x] `ProductDetailPage` (what/who/cost-in-credits + a dynamic run form from `input_schema.fields` + single "Generate" action) at `/products/:slug`
- [x] Run result view (`Markdown` + copy) + run history (own runs, filtered to this product); insufficient-credits → `/account` top-up route; signed-out → sign-in prompt
- [x] React Query hooks (`useProducts`, `useProduct`, `useRunProduct`, `useRuns`); a run cross-invalidates the wallet

### Validation
- [x] Input validated per product schema (handler Pydantic model, `extra="forbid"`); size caps (+ 8000-char total cap on the run payload)
- [x] Run requires auth + sufficient credits; `cost_credits` computed server-side (never client-trusted)
- [x] Only active products runnable; unknown slug → 404

### Edge Cases
- [x] Insufficient credits → clean 402 + top-up, no partial charge (pending run rolled back)
- [x] Handler/LLM failure after charge → auto refund (idempotent `adjustment`) + run failed
- [x] Concurrent runs → independent spends (idempotency=run_id), no double-spend
- [x] Long-running product → sync with an overall wall-clock cap (`asyncio.wait_for`, 150s); async per-product still TBD
- [x] Output retrieval scoped to owner (non-owner → 404)
- [x] Request cancellation / crash mid-run → settle is shielded + on a fresh session, and a boot sweep refunds + fails any stranded run (from the adversarial review)

### Test Scripts
- [x] `scripts/smoke_products.py` (offline fake Claude): catalog + detail (localized), run charges once + on-voice output, insufficient → 402 no run/no charge, handler-fail → auto refund + failed, input validation 422, BOLA (cross-user run → 404), boot-sweep recovery + idempotency, ledger reconcile. All 8 smokes green

---

## Feature 8: Agreements & E-Signing

### Backend
- [x] `agreements`, `agreement_signatures` models + migration `0009_agreements` (frozen `document_html` + `document_sha256`, status check draft/sent/signed/void, `sign_token_hash`, `expires_at`, immutable 1:1 signature row with `inet` ip + ON DELETE RESTRICT)
- [x] `agreement_service.issue(title, body_html, locale, recipient_email)`: sanitise + de-dash + snapshot + sha256 + single-use `<id>.<secret>` sign token (bcrypt-hashed) + commit + email link
- [x] `view(token)` (status/expiry-branched, public-by-token); `sign(token, signer_name)` requires verified session email == recipient (else 403); row-locked status flip + immutable signature write + sha256 re-hash assert + commit-then-best-effort PDF render + emails + link user
- [x] Server-side PDF generation from frozen html (`core/pdf.py` guarded lazy WeasyPrint client + fake-injection seam; rendered on demand)
- [x] Shared `agreement_service.issue/void` (void draft/sent only; the `admin` feature will call them — single operator issuing surface; no client-facing issue route); `scripts/issue_agreement.py` issues for testing (reads the EN/IT docx)
- [x] Client routes: `GET /api/agreements/sign/{token}`, `POST /api/agreements/sign/{token}`, `GET /api/account/agreements` (own), `GET /api/agreements/{id}/pdf` (owner; 404 if not owner)
- [x] Email template: executed agreement copy (to client + Stiliyan), with the PDF attached; plus the sign-link email; `core/email.py` extended for attachments
- [x] Wire the real `agreements_count` into `GET /api/account/me` (was a `0` placeholder)

### Frontend
- [x] `SignPage` (`/sign?token=`): document alone on screen, calm/readable; name field + single "Sign" action
- [x] Route to login (magic link) if not verified, then back to sign (sessionStorage post-login redirect + email prefilled)
- [x] Confirmation + download; signed/expired/void/wrong-email/not-signed-in states
- [x] Account "Signed documents" list (view/download)
- [ ] (Operator issue/void UI lives in the Operator Dashboard — Feature 9, not here)

### Validation
- [x] Single-use (status-gated), time-limited token; recipient email == verified user email
- [x] `signer_name` 1 to 120, required; only `sent` (non-expired) agreements signable
- [x] Document body sanitised + de-dashed at issue (no script injection; no banned dash in stored text)

### Edge Cases
- [x] Re-open signed link → signed state + download, no re-sign (409 already_signed)
- [x] Expired/void → calm invalid screen
- [x] Signer email ≠ recipient → 403
- [x] Concurrent sign → first wins (row lock; loser gets 409)
- [x] PDF/email failure after status flip → stays signed; retry out of band (never un-sign)
- [x] `scripts/smoke_agreements.py` (offline, 43 checks) PASS; all 9 backend smokes green

---

## Feature 9: Operator Dashboard

> Internal feature key: `admin`. Protected `/admin` for the operator (Stiliyan) only. Reuses existing data (`diagnostic_sessions`, `agreements`, `wallets`, `credit_transactions`, `product_runs`) + a small leads/notes overlay. **No new payment logic.**

### Backend
- [x] Operator auth: `get_current_operator()` (runs `get_current_user`, then asserts email ∈ `ADMIN_EMAILS`, evaluated per request) applied to the WHOLE `/api/admin` router (constant-shape 403 for non-operators); `users.is_operator` synced on magic-link verify (allowlist is the authority; an env change needs a restart)
- [x] `admin_service` leads pipeline: list every diagnostic submission (keyset-paged; filter status/verdict/channel/date; `business_label` from `shared_memory`) + detail (business picture, full transcript, verdict + report, contact, wish-box, lead + notes, returning-business grouping)
- [x] Lead status `new → reviewed → contacted → won → lost` (enum membership only) + append-only operator notes (sanitised plain text, never editing the diagnostic)
- [x] Contact/follow-up: `channel_used` sets `contacted_at`; `next_action` + `next_action_at`; `last_reviewed_at` on any touch
- [x] Agreements lifecycle (delegates to shared `agreement_service.issue/void`): issue, list/detail, signature + eIDAS evidence view, operator (unscoped) PDF, void (draft/sent only; signed → 409)
- [x] Products & credit analytics (read-only ORM aggregates, windowed + range-capped): revenue = `SUM(amount_cents) WHERE kind='topup'`; top-ups count + credits; consumption = `-SUM(credits_delta) WHERE kind='spend'`; per-product run counts; active users = distinct `product_runs.user_id` ∪ (`credit_transactions → wallets.user_id`)
- [x] Settings actions: bounded free-credit grant (`credits.adjust`, cap default 100), manual match recompute. (Removed 0.60.0 to 0.63.0: `founding_phase` toggle, `credit_eur_rate` set, diagnostic windows, `info_questions` CRUD — managed by migration with safe defaults.)
- [x] Account moderation (0.61.0): deactivate (block + cancel subscription + email, idempotent, self/operator-guarded) / reactivate
- [x] Routes (all operator-guarded): `whoami`, `GET/PATCH/POST/DELETE /leads[...]` (list keyset-paged), `GET /analytics`, `POST /credits/grant`, `POST /products/recompute-matches`, `POST /users/deactivate|reactivate`. (Removed 0.60.0 to 0.63.0: `/agreements[...]`, `PATCH /settings/*`, `GET/POST/PATCH /info/questions`.)

### Frontend
- [x] `/admin` route tree (OUTSIDE `AppLayout`, no public chrome) behind the `AdminLayout` operator guard (`/whoami`: 200 ⇒ shell, 403 ⇒ "not available", 401 ⇒ login); calm cream/serif single-language chrome, not a SaaS dashboard
- [x] Leads pipeline: keyset-paginated list ("Load more"; 0.63.0) with status/verdict filters + a **sticky** detail pane that leads with the business picture (the diagnostic answers + wish), then status/channel/next-action + follow-up date + notes + erasure; transcript + report demoted to collapsed extras (0.63.0). Lead content verbatim in its locale.
- [x] Follow-up controls: status + channel + next action + a follow-up date picker
- [x] Analytics panel: revenue (recurring vs one-time), top-ups, consumption, run counts (self-explaining card), active users (quiet figures, date-range)
- [x] Settings (0.63.0): gift credits card (email + amount), recompute matches, account moderation (deactivate/reactivate). (Removed 0.60.0 to 0.63.0: Agreements panel, founding-phase toggle, credit-rate, diagnostic windows, info Q&A editor.)
- [x] React Query hooks (`useLeads` (infinite, 0.63.0)/`useLead`/`useUpdateLead`/`useAddNote`/`useDeleteLead`/`useAnalytics`/`useGrantCredits`/`useRecomputeMatches`/`useDeactivateUser`/`useReactivateUser`)

### Database
- [x] `users.is_operator bool not null default false` (synced on magic-link verify; backfilled in `0010_admin` from the allowlist)
- [x] `leads` (1:1 `diagnostic_sessions` on delete cascade, status + channel_used CHECKs, follow-up fields)
- [x] `lead_notes` (fk leads on delete cascade, `author_user_id`, body) — append-only
- [x] Index `leads(status)`, `leads(next_action_at)`, `lead_notes(lead_id, created_at)`; `0010_admin` backfills is_operator
- [x] `leads` row materialised lazily on first operator touch (`get_or_create_lead`); absence ⇒ implicit `new`

### Validation
- [x] Every `/api/admin/*` requires `get_current_operator()`; non-operator → 403 (constant-shape)
- [x] Lead `status` ∈ five-state enum (membership only); `channel_used` ∈ {email,whatsapp,call,other}; `next_action_at` any valid timestamptz
- [x] Operator notes / `next_action` length-capped + sanitised (stored + rendered as plain text)
- [x] Issued agreement body sanitised + de-dashed at issue (delegated to `agreement_service`)
- [x] `credit_eur_rate` set operator-only, positive int; analytics window `from ≤ to`, ≤ 366 days (tz-naive bounds coerced to UTC)

### Edge Cases
- [x] Non-operator with a valid client session hitting `/admin` or `/api/admin/*` → 403 (no data shape leaked)
- [x] Lead with no captured email/phone → detail renders (grouping empty, contact shown as not given)
- [x] In-flight session in pipeline → detail degrades (transcript-so-far, no report)
- [x] Analytics over empty dataset → calm zeros, no divide-by-zero
- [x] Issuing to an email with no account yet → allowed (links on first magic-link login)
- [x] Voiding an already-signed agreement → blocked (409; signed evidence immutable)
- [x] Founding-phase toggle is the same flag public Home reads — reflects immediately
- [x] `scripts/smoke_admin.py` (offline, 54 checks) PASS; all 10 backend smokes green; adversarially reviewed (3 fixes)

---

## Feature 10: Security & Abuse Protection

> Internal feature key: `security`. Cross-cutting **platform requirement**, not optional. Server-side input validation, text/HTML safety, LLM-cost controls, bot protection, prompt-injection defence, OWASP API hardening across every public + account-scoped + LLM-triggering surface.

> **Built & verified 0.16.0.** Most controls already shipped cross-cuttingly with Foundation + each feature; this pass was an audit + the gap fill: the `llm_usage` ledger (migration `0011`), the Redis-or-in-memory day-counter kill-switch (reserve→reconcile, atomic), embedding spend folded into the budget, the per-session chatbot cap, the frontend Turnstile widget, and the OWASP/dependency sweep. Adversarially reviewed (2 HIGH + 1 MED + 1 LOW fixed). Smoke: `smoke_security.py` (37 checks).

### Backend
- [x] **Input validation (never trust client):** Pydantic v2 `extra='forbid'` + `str_max_length` on every user string; control-char strip + NFC + trim; enum/format checks. Caps audited against §2a; **wish-box tightened 2000→1000** to match the SPEC
- [x] Shared `sanitize_text()`: **nh3** empty-allowlist strip → control-char strip → NFC → trim; applied before persistence/prompt (already in place; audited)
- [x] **No user file uploads at MVP** — documented (no multipart endpoint anywhere; SVG hard-blocked as user content); FUTURE-upload rule recorded in SPEC §2c
- [x] **Rate limiting** (`slowapi`, Redis-or-in-memory) per the §2f table; `429` carries `Retry-After` + calm body (already in place; audited). Added the chatbot **20/session** cap (`core/counters` + a client `session_id`)
- [x] Per-call `max_tokens` on **every** Claude call via `claude_client.guarded_call`; interview 16-turn cap; per-IP/day caps (audited)
- [x] **Global daily LLM-spend kill-switch:** `guarded_call`/`embeddings` reserve estimated cost in the day counter (`llm:spend:{date}`, Redis or in-memory) **atomically** (incrby-then-check-rollback), reconcile to actuals after; checks `llm_daily_budget_cents` + `llm_kill_switch` (app_settings, short-cached, config fallback); graceful deny; one `llm_usage` row per call (ok/error/blocked_budget/blocked_killswitch). **Embeddings now bill + count.**
- [x] **Budget estimator per-model + input-aware (0.57.0):** `claude_client` costs each call as input + output tokens times a per-model rate card (Opus/Sonnet/Haiku; unknown falls back to Opus, conservative), replacing the flat output-only `2 cents/1K` that ignored input and the model. The pre-call reserve estimates input from the prompt length; settle reconciles to real tokens. Matches the api-mode measurement for a Sonnet AI Agreements eval. `smoke_claude_client` updated; all 13 smokes green.
- [x] **Bot protection:** Turnstile verified server-side via `httpx` siteverify BEFORE any LLM/email work on diagnostic-start (existing) + chatbot first message (**server-side first-message detection, not client history**) + diagnostic `/{id}/otp` + auth `/otp/request`; `action` asserted; fail **closed** on outage; bypass in dev (no secret)
- [x] Email-OTP gate before the Evaluator/Writer report (existing; audited)
- [x] **Prompt injection:** user text as data, delimiter-fenced + de-fanged; `hard_rules` output gate (existing; audited)
- [x] **OWASP API hardening:** ownership 404 (sign-flow 403); JWT httpOnly+Secure+SameSite=Lax; CORS locked to `FRONTEND_ORIGIN`; secrets in env; no stack traces; ORM-only; Stripe webhook signature over raw body (all in place; audited)
- [x] **Security headers** middleware: CSP/HSTS/nosniff/frame-options/referrer/permissions (existing; audited)
- [x] Typed `ForbiddenException` (403) in the taxonomy (existing; audited)
- [x] **Dependency audit:** `pip-audit` (No known vulnerabilities) + `npm audit` (0)

### Frontend
- [x] `@marsidev/react-turnstile` (managed/invisible) via `useTurnstile(action)` on diagnostic-start, chatbot first message, diagnostic OTP request; token obtained lazily, sent in the body, `reset()` after submit, distinct `action` per surface; behind `VITE_TURNSTILE_SITE_KEY` (read only from env; `.env.example` ships the public dev test key; never siteverify from the browser)
- [x] Agent/markdown output via `react-markdown` without `rehype-raw` (existing; audited)
- [x] User-provided text rendered as plain text (existing; audited)
- [x] Per-field caps mirrored in Zod; calm validation (existing; audited)
- [x] Graceful "at capacity / bot check" copy (EN+IT) on kill-switch/rate-limit (chatbot inline message; toasts elsewhere)

### Database
- [x] `llm_usage(...)` append-only ledger + indexes `(created_at)`, `(feature, created_at)`, `(user_id)`; IP hashed; `user_id` ON DELETE SET NULL; `session_id` loose (NOT a FK). Migration `0011_llm_usage`
- [x] `app_settings` keys `llm_daily_budget_cents` + `llm_kill_switch` (seeded in `0001_base`; now read by the guard)
- [x] Rate-limit + budget + per-session counters live in Redis (in-memory fallback in dev) — no Postgres table

### Validation
- [x] Every user string passes the strict Pydantic model before any service/prompt use
- [x] nh3 sanitisation on all stored/rendered user text; agreement HTML sanitised at issue
- [x] Turnstile present + verified + `action` matched before any LLM/email call on gated endpoints
- [x] Per-call `max_tokens`; interview turn cap; daily budget checked (atomic reserve-before-call)

### Edge Cases
- [x] Turnstile fail / replay → reject before any LLM/email cost (one cheap round-trip)
- [x] Turnstile / Redis unreachable → fail **closed** for LLM endpoints (Turnstile); counters degrade to in-memory in dev
- [x] Rate limit exceeded → 429 calm copy, no internals
- [x] LLM daily budget exceeded → kill-switch denies new calls; existing verified reports still retrievable
- [x] Oversized / control-char / non-NFC input → rejected/stripped at the Pydantic boundary
- [x] User text with HTML / `javascript:` links → stored/rendered as inert plain text
- [x] Prompt-injection in any field → treated as data; `hard_rules` still pass
- [x] Account-scoped resource accessed by a non-owner → 404 (403 for token-addressed sign flow); no leak
- [x] (Future) any SVG/HTML/executable upload → hard-blocked regardless of declared content-type (policy documented; no upload surface exists)

---

## Feature 11: Matching (Diagnostic ↔ Product Fit)

> Internal feature key: `matching`. The bridge: a structured `business_profile` (derived once at diagnostic completion) × operator-authored product `match_facets` → a deterministic scorer caches `user_product_match`; the report leads with the products that fit and the account shows the same (the "products that fit you" block). The public catalogue carries no per-product mark (the chip was removed in 0.51.0; the fit signal lives only in the curated block). From BRD/SPEC 2026-06-06 (pivot pass 1). Design system unchanged; all client copy via `/copy` then `/it-writer`. Diagnostic stays decoupled (one hook at the single `mark_report` site). **Recompute is pure scoring (zero tokens); only the one-time per-diagnostic extraction spends tokens.**

### Database
- [x] Migration `0015_matching` (chains off `0014`, in `backend/alembic/versions/`): `products.match_facets jsonb not null default '{}'`; `diagnostic_sessions.business_profile jsonb null`; create `user_product_match(id, user_id fk users on delete cascade, product_id fk products on delete cascade, fits bool, score int, reasons jsonb default '[]', source_session_id fk diagnostic_sessions on delete set null, created_at, updated_at, unique(user_id, product_id), index(user_id))`
- [x] Backfill the seeded content-generator's `match_facets` in the migration (shape `do_my_work`; capabilities incl. `content_creation`)
- [x] `UserProductMatch` model (`app/db/models/`); add `Product.match_facets` + `DiagnosticSession.business_profile` columns to the models; register `UserProductMatch` in `db/models/__init__.py`

### Backend — matching module (`app/features/matching/` + `app/agents/matching/`)
- [x] Controlled-vocabulary constants (shapes; capabilities `{content_creation, customer_qa, staff_qa, document_extraction, data_entry, scheduled_task, screening, summarization}`; `volume_band`; `data_readiness`) shared by the extractor + scorer + schemas
- [x] `app/agents/matching/` extraction graph (`state.py`/`prompts.py`/`nodes.py`/`graph.py`): one `guarded_call` (small `max_tokens`) reads `shared_memory.topics` (EN or IT prose) → strict controlled-vocab profile JSON; robust JSON parse + in-node safe fallback; drop out-of-vocab tags; NO client voice gate (internal data) but via `guarded_call` (budget kill-switch); compiled singleton
- [x] Deterministic keyword fallback profile (when the extraction call fails / is over budget) so completion never blocks
- [x] `scorer.py` — PURE `score_match(profile, facets) -> (fits, score, reasons)`: weighted shape+capability overlap + gating (`min_volume_band`, `requires_data_readiness`, `requires_connectable_tools`, `verdict==probably_not` suppression); `fits = score >= THRESHOLD`; weights+threshold module constants; NO LLM
- [x] `matching_repository.py` (flush-not-commit): upsert `user_product_match` (per `user_id,product_id`); read latest `business_profile` per user; read active products + facets; read a user's matched products (fits-only, ordered by score, join filters `is_active`); ownership-scoped reads
- [x] `matching_service.py`: `derive_profile(session)` (LLM step + fallback), `recompute_for_user(user_id, source_session_id)`, `recompute_for_product(product_id)`, `recompute_all()`, `matched_products_for_user(user_id, locale)` (localized `{slug,title,what,cost_credits}`), `enrich_products_with_match(items, user_id)` (fits-only)
- [x] `matching_schemas.py` (profile/facets Pydantic `extra="forbid"`, `MatchOut{fits}`, `MatchedProduct`, `AccountMatchesResponse`), `matching_dependencies.py` (DI wiring), `matching_controller.py`, `matching_routes.py`
- [x] Route `GET /api/account/matches` (auth, ownership-scoped) → "products that now fit you"; register the router in `main.py`; rate-limited

### Backend — wiring into existing features
- [x] HOOK: in `diagnostic_service.run_report_generation`, AFTER the report commit (the single `mark_report` site — covers fresh / re-served / sweep-recovered), call `matching_service.recompute_for_user(...)` best-effort under `asyncio.wait_for`; failure logged + swallowed (NEVER strands the report) — the only diagnostic→matching coupling
- [x] Products enrichment: add `get_optional_identity` to `GET /api/products` + `/{slug}`; thread the optional user into `products_service.list_products`/`get_product_detail`; add `match: {fits} | null` to `ProductSummary` + `ProductDetail` (logged-out → null); never serialize `score`
- [x] Diagnostic report responses: add `matched_products[]` to `ReportResponse` (live poll), the SSE `report_ready` payload (`stream_setup` + the `run_report_generation` emit), and `AccountDiagnosticDetail`; built from the matching cache (fits-only, ordered, localized); empty → honest no-fit block; the four-verdict label becomes internal-only on the client (still in `/admin` + the operator summary)

### Backend — admin product management (clone the info-questions CRUD)
- [x] Admin product routes/controller/service/repo/schemas: `GET /api/admin/products`; `POST /api/admin/products` (create: slug+content+pricing+input_schema+match_facets+is_active+sort_order; slug-unique → `ConflictException`; de-dash client `content`); `PATCH /api/admin/products/{id}` (edit incl. `match_facets`, `is_active` release/retire)
- [x] `POST /api/admin/products/recompute-matches` (manual fallback → `recompute_all`); create/edit auto-call `recompute_for_product`
- [x] Add operator-only `Product` write methods (the products repo is read-only today)

### Frontend — client surfaces
- [x] ~~`features/products/schemas/products.ts`: add `match` to the product schemas; key the products query cache per viewer~~ **Reverted in 0.51.0:** the per-product `match` field, the per-viewer cache key, and the catalogue/detail enrichment were removed; the catalogue is uniform for every viewer.
- [x] ~~`ProductCard` + `ProductDetailPage`: a calm "Matches your business" chip~~ **Removed in 0.51.0** (the chip + `MatchChip` component deleted; the fit signal lives only in the report + account `MatchesBlock`).
- [x] `features/diagnostic/schemas/diagnostic.ts`: add `matched_products[]` to `reportResponseSchema` + `accountDiagnosticDetailSchema`
- [x] `ReportView`: a "products that fit you" block between `ReportDocument` and the wish block (reuse `ProductCard`/a compact list + each product's own copy), honest "nothing fits yet" copy when empty; the report leads with product fit (verdict label internal-only)
- [x] Account: a "products that now fit you" block (new `GET /api/account/matches` hook + api, parse-at-boundary) as a sibling card to `YourDiagnostics`
- [x] i18n: new keys `products.match.*`, `diagnostic.report.fits.*`, `account.matches.*` (EN via `/copy` then IT via `/it-writer`; `it: typeof en` parity)

### Frontend — admin
- [x] New `AdminProductsPage` (single-language English chrome, outside `AppLayout`) registered in the admin router + the `AdminLayout` NAV; list/create/edit products + a `match_facets` editor + a "Recompute all matches" button
- [x] React Query hooks (invalidate + toast) + Zod schemas in `features/admin` for the product CRUD + recompute; clone the `AdminSettingsPage` info-questions pattern

### Copy
- [x] `/copy` (English) on every new client string (chip label, "products that fit you" heading, no-fit line, account heading); voice gate (no dash/price/hype)
- [x] `/it-writer` (native Italian) mirroring the approved English; EN/IT key parity

### Validation
- [x] `business_profile` + `match_facets` validate against the closed vocabulary (Pydantic `extra="forbid"`; subset checks; out-of-vocab extractor tags dropped)
- [x] Match API exposes `fits:boolean` only; `score` never serialized to a client
- [x] Admin product create/edit: slug unique (1–64, lowercased), content `{en,it:{title,what,who}}`, supported pricing type, `input_schema {fields:[...]}`, `match_facets` valid; client `content` de-dashed at write
- [x] Matches require `user_id` (no orphan cache rows for anonymous sessions)

### Edge Cases
- [x] Extraction failure / LLM outage / budget kill-switch → keyword-fallback profile (or none); report still completes; matches absent until next recompute; never 500
- [x] Re-served (cooldown/cap) + sweep-recovered completions recompute too (same `mark_report` hook); profile derived from the new session's `shared_memory`
- [x] No products / no facets → `fits=false` for all → honest no-fit block; never invent a product
- [x] Retired product (`is_active=false`) excluded from scoring + filtered from `matched_products`; stale rows cleaned on next recompute
- [x] Cross-user access to matches → 404 (ownership from the session)
- [x] Erasure/retention: deleting a diagnostic/account or the verified-retention sweep removes `business_profile` + cascades `user_product_match`; deleting a product cascades its match rows  *(NOTE: the retention/stale **sweep** part was incomplete — it purged sessions but did NOT reconcile the match cache, orphaning rows; the FK only `SET NULL`s provenance. Closed by the "Orphaned-match invariant" block below.)*
- [x] ~~Logged-out browse → `match: null`~~ (0.51.0: the catalogue carries no `match` at all); recompute concurrency → idempotent per-`(user_id,product_id)` upsert, last write wins

### QA
- [x] `scripts/smoke_matching.py` (offline FakeClaude): scorer determinism + gating + verdict suppression; extraction fallback on LLM failure; `recompute_for_user` at the completion hook (fresh + re-served), `recompute_for_product`, manual recompute; ownership 404; the catalogue carries no `match` field (0.51.0); `matched_products` fits-only/ordered; admin product CRUD + de-dash + slug conflict
- [x] Re-run `smoke_diagnostic` / `smoke_products` / `smoke_admin` green (report `matched_products`, admin product routes; catalogue no longer enriched with `match`)
- [x] Frontend `tsc --noEmit` + `vite build` green; dash-lint clean; EN/IT parity
- [x] `/design` visual-loop check on the report's product-fit block + the chip at 1440/390 (Rubric passes; one fix: the ink masthead slimmed to a letterhead label strip now the verdict is internal-only; design system unchanged)
- [x] `/reviewer` (layer discipline, schemas-from-Zod, ownership 404, no float money, decoupled matching) + `/security` (ownership, no score leak, budget on the extraction call, de-dash on admin content) pass

### Orphaned-match invariant (BRD+SPEC 2026-06-17) — a "fits you" product shows only while a live `completed` diagnostic backs it

> Found in local data: a user with 0 completed diagnostics still had 1 fitting match. The UI delete path reconciles correctly, but `diagnostic_service.sweep()` (retention + stale purge) removed sessions without reconciling, and any out-of-band delete leaves the row (FK `SET NULL`). Fix in three layers: enforce on every write path, gate the read, clean up existing orphans. **Pure scoring everywhere — zero LLM tokens.**

#### Backend — write path (centralize the reconcile on every deletion path)
- [ ] `diagnostic_service.sweep()`: after `delete_expired_completed` + `delete_stale_unfinished`, reconcile the match cache for every affected owner in the SAME committed transaction (pure scoring, no tokens). Capture the affected `user_id`s from the purged rows (have the repo delete methods `RETURNING user_id`, or select the distinct owners before delete), then call `matching_service.refresh_matches_after_delete(session, user_id)` per distinct owner. Stale-unfinished sessions carry no `business_profile` (cannot back a match), but route them through the same reconcile for path-independence.
- [ ] Confirm the centralized entrypoint is the ONLY reconcile site: `delete_diagnostic` / `delete_all_diagnostics` (already via `_reconcile_matches`) and the admin lead-erase already call `refresh_matches_after_delete`; the sweep is the only gap. No new reconcile logic — reuse the existing function.

#### Backend — read path (defense in depth)
- [ ] `matching_service.account_matches(user_id, locale)`: return `{ products: [], has_diagnostic: false }` whenever `repo.has_completed_diagnostic(user_id)` is false, BEFORE the cache join — so a stale `user_product_match` row can never surface in the account or the report block. No client-contract change (an owner with no completed diagnostic already renders the "start the diagnostic" empty state). One cheap indexed EXISTS per account read.

#### Database — one-time cleanup
- [x] Migration `0040_orphan_match_cleanup` (chains off `0039_product_feedback`, in `backend/alembic/versions/`): **no schema change, data only.** `upgrade()`: `DELETE FROM user_product_match m WHERE NOT EXISTS (SELECT 1 FROM diagnostic_sessions d WHERE d.user_id = m.user_id AND d.status = 'completed')`. **MUST be NOT EXISTS, not NOT IN** — 116 legacy anonymous completed sessions carry a NULL user_id, and `NOT IN` against a NULL-bearing subquery deletes nothing (caught in verification). Idempotent. `downgrade()`: no-op. Cleared 37 real orphans globally (incl. the founder's account).

#### Non-goals / guards
- [ ] My Products (`contract_evaluations` / `product_runs`) is NEVER touched by a diagnostic delete or the sweep reconcile — the reconcile statements hit only `user_product_match`. Verify in code + assert in the smoke.
- [ ] Re-score-from-latest-survivor still works (delete one of several completed diagnostics → matches re-scored from the latest remaining `business_profile`, not cleared).

#### QA — extend `scripts/smoke_matching.py` (offline FakeClaude, zero tokens asserted)
- [ ] Delete the owner's LAST completed diagnostic → `user_product_match` rows cleared.
- [ ] Delete one of SEVERAL completed diagnostics → matches re-scored from the surviving latest profile (not cleared).
- [ ] Retention sweep path: a `completed` session past retention is purged by `sweep()` → its owner's match cache is reconciled (orphan cleared / re-scored), not left behind.
- [ ] `account_matches` returns empty when the owner has no `completed` diagnostic even if a stale `user_product_match` row is hand-inserted (read-path backstop).
- [ ] `contract_evaluations` / product-run rows untouched by a diagnostic delete (My Products survives).
- [ ] No `guarded_call` / LLM invocation occurs in any reconcile or sweep path (assert via the FakeClaude call counter).
- [ ] Migration `0040` smoke / replay: a hand-inserted orphan is gone after upgrade; a clean DB is unaffected; re-run is a no-op.
- [ ] `/reviewer` (layer discipline, reconcile centralized, no token spend, My Products untouched) + re-run `smoke_diagnostic` green.

---

## Feature 12: AI Agreements (the first self-serve product)

- [x] **Collapse secondary history + cap product grids — 0.80.0 (founder request 2026-06-17):** a shared `Disclosure` primitive (`shared/components/ui/Disclosure.tsx`, added to the DESIGN.md inventory with the rule "collapse history, cap-and-show the content that is the point of the page") collapses the reference lists, each closed by default with its count: the Understand and Sign documents (`Documents.tsx`), the account **Activity** ledger (`Ledger.tsx`), and **products you have used** (`YourProducts.tsx`, hidden entirely when empty). "Products that fit you" stays open. Product grids are capped with "Load more": the catalogue at `GRID_PAGE_SIZE` (12 to 6), the account's secondary grids at `ACCOUNT_GRID_PAGE_SIZE` (4; matches capped client-side in `MatchesBlock`, the heading still counts all). `<h2>` toggle button with `aria-expanded`/`aria-controls`, a rotating chevron, Framer height+opacity (reduced-motion aware). Frontend only: no new i18n strings, no behavior/endpoint/schema/migration change. `tsc` green; `/design` Playwright loop (documents + account/catalogue) at 1440/390 passes the Rubric.
- [x] **Polish 0.52.0:** the signed-PDF eIDAS evidence page redesigned into a calm "Signature record" (filename cleaned, the SHA-256 grouped, every legal field kept), the reading's four axes shown as a capitalized scorecard, the "Worth asking" question given its own box, and "Release or waiver" relabelled "Permission and release" (the Italian keeps the native "Liberatoria"). `/design` + `/copy` + `/it-writer` all run; frontend build + `smoke_agreements` + `smoke_ai_agreements` green.
- [x] **Hardening 0.53.0 (pre-launch):** the 1,200 monthly / 14,400 annual allowance reconciled across the code fallback + DEPLOY + README + RUNBOOK + memory (the live value since migration 0027); the operator agreement detail no longer 500s on an upload-source (AI Agreements) agreement (`document_html` optional end to end); dead/broken code removed (the unreachable `_switch` in `stripe_client`, the unused `get_lead_by_session_for_update`); stale "magic link" docstrings corrected. Affected smokes + the frontend build green.
- [x] **SHIPPED 0.55.0 (founder request 2026-06-10): a signed contract is final, and sending is one time.** Today the Sign step can be re-entered repeatedly (the backend IS safe: `agreements_service.sign_scanned_document` is idempotent and returns the existing signed document, so no duplicate signature is ever written, but `ai_agreements_service.can_sign` does not check "already signed", so the UI keeps offering Sign), and an executed copy can be emailed many times (only a per-user daily rate cap bounds it) to up to 20 recipients (`SendRequest` caps at 20, though SPEC Feature: AI Agreements already specifies `<= aiagreements_send_recipients_max`, default 10). Required:
  - **Sign once, then it is signed.** Once an evaluation has a linked signed agreement, `can_sign` is false and the UI shows the signed state (download / send), never the sign flow again.
  - **Send once per agreement.** After the first successful send, a second `POST /api/ai-agreements/agreements/{id}/send` is refused (a `sent_at`/`sent` flag on the agreement, `409 already_sent`). The owner may send now or later, but only once.
  - **At most 10 recipients.** Align `SendRequest.recipient_emails` 20 -> 10 and enforce the operator-tunable `aiagreements_send_recipients_max` (default 10) in the service.
  - When built, flow it `/brd` -> `/spec` -> `/db` (if a `sent_at` column is added) -> `/backend` + `/frontend` -> `/qa`; extend `smoke_ai_agreements` (re-sign not offered once signed, second send -> 409, more than 10 recipients -> 422).

> Internal feature key: `ai_agreements`. From BRD/SPEC 2026-06-06 (pivot pass 2). **Two jobs on a contract the owner already has: a professional grounded EVALUATION (paid AI) and SIGNING (free, up to two parties, owner-first). It does NOT write contracts (no drafting, no templates: the Narrow AI decision).** Bring-your-own by PDF upload (hardened) or paste; brought-in files become the owner's reusable library. The evaluation is a 5-node `agents/contract_review` agent (Sonnet all nodes, low temp), grounded by verbatim clause excerpts + a verifier, deterministic code-side score (band + axes to the owner, the 0-100 number operator-only). Generalises the existing signing engine IN PLACE (canonical-PDF artifact, 1-or-2 signatures) without breaking the operator path or `smoke_agreements`. Evaluation priced at 80 credits (worst-case-profitable; measure real consumption after build). Design system untouchable; client copy via `/copy` then `/it-writer`. **Hard-stop: no code until operator approves; backend smokes green before frontend.**

### Database (migration `0016_ai_agreements`, down_revision `0015_matching`)
- [x] ALTER `agreements`: add `issuer_user_id` (uuid null FK users ON DELETE SET NULL), `required_signers` (smallint default 1, CHECK in (1,2)), `source` (text default 'html', CHECK html|upload), `source_pdf` (bytea null), `canonical_pdf_sha256` (text null); ALTER `document_html` DROP NOT NULL; widen status CHECK to add `partially_signed`; index `ix_agreements_issuer_created`
- [x] ALTER `agreement_signatures`: drop UNIQUE(agreement_id); add `signer_role` (backfill 'counterparty', then NOT NULL + CHECK owner|counterparty); add composite UNIQUE(agreement_id, signer_role)
- [x] Backfill existing `agreements` (required_signers=1, source='html')
- [x] CREATE `contract_evaluations` (id, user_id FK users CASCADE, source CHECK upload|paste, source_pdf bytea, source_sha256, detected_type, overall_band, balance_score int [operator-only], result jsonb, rubric_version, status CHECK pending|running|succeeded|failed, attempt, cost_credits, credit_transaction_id FK, error, locale, created_at, completed_at) + indexes (user_id, created_at), (status)
- [x] Seed `ai-agreements` product row (sort_order 0, EN+IT content, match_facets shapes[transform_drop_in] capabilities[agreement_understanding]; drafting dropped per Narrow AI); UPDATE `content-generator` sort_order=1
- [x] Idempotent-seed `app_settings`: `aiagreements_evaluate_credits`=80, `aiagreements_admin_grant_max_credits`=100, `aiagreements_upload_max_bytes`=5242880, `aiagreements_upload_max_pages`=50, `aiagreements_doc_max_chars` (operator-set), `aiagreements_send_daily_max`=20 (all via `get_setting`+`int()` fallback)
- [x] `downgrade()`: leave `document_html` nullable (upload rows may exist); reverse the rest

### Backend — signing engine generalisation (in place, `agreements` feature; `smoke_agreements` is the regression gate)
- [x] `agreement` model + `AgreementSignature` updates (new columns; signer_role; composite UNIQUE)
- [x] `agreements_service.issue()`: add optional `issuer_user_id` + `required_signers` (defaults keep the 4-arg operator call byte-identical); render authoring HTML to a canonical PDF at issue, store `source_pdf` + `canonical_pdf_sha256` (source='html'); still set `document_html`/`document_sha256`
- [x] New `agreements_service.issue_from_pdf()` for verified uploaded bytes (source='upload', document_html NULL)
- [x] `agreements_service.sign()` role-aware: role by verified email (owner=issuer email/authed session, counterparty=recipient_email); preserve email-mismatch 403 verbatim; owner-first (409 `owner_must_sign_first`); per-role idempotency via composite UNIQUE under FOR UPDATE; integrity assert re-hashes stored canonical bytes vs `canonical_pdf_sha256`, fallback to `document_html` re-hash for legacy; flip to `signed` when count>=required_signers else `partially_signed` (+ email next signer)
- [x] `void()` allow `draft|sent|partially_signed`; `_build_executed_pdf` appends an eIDAS evidence page (one or two signers) onto the canonical PDF via `pypdf` (source='upload'), render-from-HTML fallback for legacy; deliver to all parties + issuer
- [x] `agreements_repository.list_for_issuer`; widen the view status enum to include `partially_signed`
- [x] Regression gate: `backend/.venv/bin/python -m scripts.smoke_agreements` green AFTER the migration, BEFORE any two-party/upload behaviour

### Backend — `contract_review` agent (`agents/contract_review/`: state, prompts, nodes, graph, rubric)
- [x] `rubric.py`: the versioned per-type checklist (10 components), the component weights + status->points table (with a one-line rationale per value), the closed red_flag_tag enum (descriptive, not normative), the band thresholds + floor rule, and the absence-marker variant sets
- [x] `extractor` node: pull clauses verbatim mapped to components + a `detected_type` guess (Sonnet, low temp)
- [x] `evaluator` node: apply the rubric -> per-component status + descriptive red_flag_tag + confidence + the agent's plain notes + suggested questions (Sonnet, low temp)
- [x] `verifier` node (blind): substring + support check on every `clause_excerpt` (code-side difflib/offset); independent absence marker scan; drop unsupported findings; cap absence at medium confidence ("does not appear to contain")
- [x] `score` node (pure code, no LLM): weights -> 4 axes + 0-100 number + 4-level band via the floor rule; suppress the number if too few applicable components
- [x] `writer` node: compose Marco's Pyramid-first plain-language report; `hard_rules` on its own words; one re-prompt then safe template
- [x] `detected_type` handling: `not_a_contract` -> calm decline (no components); `out_of_scope` (employment/non-compete/high-stakes) -> universals + band forced to `seek_professional_help` + escalation note; `unknown` -> universals only
- [x] All nodes via `guarded_call`, low temperature, tolerant JSON parse + closed-set coercion + one stricter retry + deterministic fallback; no DB in nodes
- [x] `hard_rules.contains_legal_overclaim` (word-boundary regex); run check_client_output(check_pyramid=False)+overclaim on the agent's OWN fields only (finding, why_it_matters, suggested_question, headline, plain_summary), NEVER on `clause_excerpt`; server-appended not-legal-advice disclaimer (EN+IT, dash-free); build-time unit test that each red_flag_tag's EN+IT label passes the overclaim check

### Backend — `ai_agreements` module (routes → controller → service → repository → schemas → dependencies)
- [x] Routes: `POST /upload`, `/evaluate`, `GET /evaluations[/{id}]`, `POST /sign-setup`, `/agreements/{id}/self-sign`, `GET /agreements` (in-product list); rate limits (`RATE_LIMIT_AGREEMENT_ACTION` on evaluate + upload, `RATE_LIMIT_SIGN` on self-sign); Turnstile-before-LLM on evaluate
- [x] Service: charge-then-execute-then-settle for the evaluation (`credits.spend` key `f'{id.hex}:{attempt}:charge'`, mark running in the SAME tx as the charge, run the graph under `shield`+`wait_for` on a fresh session; success=succeeded+stored result; system-failure=`credits.adjust` credit-back key `:refund` + failed); **signing has NO charge step**
- [x] Service: persist `contract_evaluations` owner-scoped; **re-display reads the stored result (no recompute, no charge)**; delegate issuing to `AgreementsService.issue`/`issue_from_pdf`; resolve issuer email for the executed copy
- [x] Service: boot `sweep()` covering `pending` AND `running` strandeds (shared `:refund` key, skip `cost_credits==0`, never touch signing)
- [x] 402 on insufficient credits with no charge/no stranded row; controller maps domain errors to typed `AppException`; ownership-scoped reads (cross-user → 404)

### Backend — hardened upload (`core/uploads.py`)
- [x] `verify_pdf`: size cap BEFORE full read (bounded chunks); `%PDF-` prefix + `python-magic` MIME; reject SVG/HTML/exe/DOCX/encrypted; page-count cap; reject a scanned/no-text-layer PDF with a calm message
- [x] `extract_pdf_text`: BOTH the `pypdf` parse AND `extract_text` in `to_thread`+`wait_for` under one wall-clock cap; incremental per-page + overall char cap (`aiagreements_doc_max_chars`)
- [x] Sanitised filename (UUID); store bytes in `bytea` outside web root; never rendered; served only as `application/pdf` attachment under an ownership check; `sanitize_text` + delimiter-fence the extracted text as data before any prompt

### Backend — admin free-credit grant
- [x] `AdminRepository.get_user_by_email` / `get_user_by_id` (net-new)
- [x] `admin_service.grant_free_credits` (operator guard → resolve → validate `1..aiagreements_admin_grant_max_credits` → `CreditsService.adjust` positive, kind='adjustment', idempotency-keyed); inject `CreditsService` into `AdminService` (`admin_dependencies`)
- [x] `GrantCreditsRequest`/`GrantCreditsResponse` schemas; `POST /api/admin/credits/grant` route (operator-guarded)

### Backend — wiring / misc
- [x] Register the `ai_agreements` router + the boot sweep in `main.py`
- [x] Ensure `ai-agreements` is OMITTED from `products_handlers.HANDLERS` so `POST /products/ai-agreements/run` → 404 (no charge, no run row)
- [x] `agents/matching/vocabulary`: add `agreement_understanding` capability tag (drafting dropped) + a contract/agreement keyword rule
- [x] `core/rate_limit`: add `RATE_LIMIT_AGREEMENT_ACTION`; promote the local sign limit to a shared `RATE_LIMIT_SIGN`
- [x] `requirements`: add `pypdf` (PDF parse + text extract + evidence-page append); confirm `python-magic`

### Frontend (separate `/frontend` + `/design` pass; design system untouchable)
- [x] `/products/ai-agreements` dedicated page via a slug-branch in `ProductDetailPage` (no router change)
- [x] Evaluate panel (upload-or-paste → the rendered evaluation: overall band + 4 axis chips, component breakdown collapsed/expandable, watch-outs, missing-or-worth-adding, questions-to-ask, the disclaimer; via `DocumentSheet`/`Markdown`); Sign chooser (self / send / both, confirmable recipient email); in-product "my agreements" list (issued ∪ signed) + saved evaluations
- [x] Reuse `SignPage` as-is for the counterparty (status enum widened to `partially_signed`)
- [x] New calm on-brand file-upload primitive composed from existing tokens (add to DESIGN.md component inventory via `/design`)
- [x] `402 → /account` top-up reuse; Zod schemas + hooks + api; EN/IT keys at parity; the 0-100 number is never fetched/shown (operator-only)
- [x] Reason-specific upload/paste rejection messages: the Axios client carries the server error `code` onto `ApiError`, and the upload/evaluate hooks map each code to a calm localized toast (too large / too many pages / encrypted / scanned-no-text / corrupt / not-a-pdf / empty / timeout / text-too-long) instead of one generic message; EN+IT via `/copy`+`/it-writer`; verified end-to-end with a Playwright upload-error harness
- [x] `/design` visual loop run on the live (auth-gated) `/products/ai-agreements` page (Playwright API-interception harness `scripts/shoot-authed.mjs`): passes the DESIGN.md Rubric at 1440 and 390 (Understand, Sign, and an opened Result state)

### Copy (`/copy` then `/it-writer`)
- [x] All new client strings EN+IT, dash-free, no price, no legal over-claim: product card, the Evaluate panel + the band/axis/status labels, the red-flag-tag display labels (each must pass the overclaim check), the not-legal-advice disclaimer + the escalation note, the sign-chooser copy, the owner-issued executed-copy email + the counterparty link email

### Validation
- [x] Request models `extra="forbid"` + caps (document ≤ `aiagreements_doc_max_chars`); upload validation (size before read, magic-byte true type, page cap, encrypted + no-text-layer rejected) → 422
- [x] Evaluator output: closed-set statuses/tags/type/band; every non-missing finding has a verbatim `clause_excerpt` validated in code; voice+overclaim gate on the agent's own fields only; the 0-100 number never serialised to a client
- [x] Ownership scoping (cross-user evaluation/agreement → 404; sign-mismatch → 403 the documented exception)

### Edge Cases
- [x] System failure during the evaluation → credit-back via `adjust` (idempotent), failed, calm fallback (never a guessed review)
- [x] Boot sweep credit-backs `pending`+`running` strandeds (shared `:refund` key), skips `cost_credits==0`, never touches signing
- [x] Insufficient credits → 402, no charge; signing never 402s; re-display is free
- [x] `not_a_contract` declined; `out_of_scope` escalated; scanned/no-text PDF refused calmly (no charge for a non-result)
- [x] `partially_signed` void (owner only) + expiry (owner's row retained, never reaches signed)
- [x] Tampered document/title legacy fallback keeps the existing 409s
- [x] Malicious PDF (zip/CPU bomb) bounded by the parse+extract wall-clock + char caps; never rendered
- [x] Per-owner send cap (`aiagreements_send_daily_max`) enforced server-side
- [x] GDPR: `source_pdf` owner-scoped, retention clock, CASCADE on owner delete, operator erasure path, privacy line (owner responsible for third-party docs)
- [x] Missing-clause false-positive bounded (medium confidence, "does not appear to", versioned marker variants)

### QA
- [x] `backend/scripts/smoke_ai_agreements.py` (offline FakeClaude + fake PDF): one evaluation = one row + one spend at the operator price; re-display charges nothing + returns the stored result; system-failure credit-back net zero + idempotent; insufficient → 402 no ledger row; **full signing flow debits ZERO credits + a 0-credit owner can still sign**; two-party owner-first (counterparty-first → 409); stranded running evaluation swept + credit-backed; upload rejects non-PDF/oversized/encrypted/no-text; every displayed `clause_excerpt` is a real substring of the input + a dash/price-bearing clause survives byte-identical while the agent prose is clean; absent clause → `missing` (not invented); non-contract declined + high-stakes escalated; `hard_rules`+overclaim on agent fields only + on each red-flag-tag label; score reproducible for fixed statuses; disclaimer always present; Turnstile before any `guarded_call`; cross-user → 404; `POST /products/ai-agreements/run` → 404 no charge
- [x] **`backend/scripts/measure_ai_agreements_cost.py`** (operator-requested): run a real evaluation (or a representative sample of contract sizes) and report actual input/output tokens per node + estimated euro cost per evaluation, to CONFIRM the 80-credit price is profitable even worst-case
- [x] Re-run `smoke_agreements` (operator single-signature path unchanged) + `smoke_admin` (the grant) + `smoke_products` green; frontend `tsc --noEmit` + `vite build`; dash-lint; EN/IT parity
- [x] `/design` visual loop on the live (auth-gated) `/products/ai-agreements` page at 1440/390 (2026-06-07): rendered via a Playwright API-interception harness (`scripts/shoot-authed.mjs`, localStorage pre-seeded to dismiss the language-confirm overlay); the Understand, Sign, and an opened Result state all pass the DESIGN.md Rubric; built strictly from existing primitives + tokens so it inherits the design system
- [x] `/reviewer` (3 WARN + 1 NOTE fixed: upload double-submit race row-locked, owner-self-sign-of-a-send-agreement guarded + regression-asserted, multipart switched to postForm, unused import removed) + `/security` (1 MEDIUM fixed: CSP-blocked PDF embed replaced with open-in-new-tab; money/upload/eIDAS/ownership/injection/score-leak clean; npm audit 0) pass

### Hardening (pivot pass 2b) — per-user daily upload cap + abandoned-upload retention

#### Database
- [x] Migration `0017_upload_hardening` (down_revision `0016_ai_agreements`): idempotent-seed `aiagreements_upload_daily_max`=40 + `aiagreements_upload_retention_days`=7 (no schema change); `downgrade()` deletes the two keys; verified down/up round-trip (2 -> 0 -> 2)

#### Backend
- [x] `ai_agreements_repository`: `count_uploads_since(user_id, since)` (count `source='upload'` rows created in the window) + `delete_abandoned_uploads(older_than)` (delete `status='pending'` AND `source='upload'` AND `cost_credits=0` AND `created_at < older_than`, return rowcount)
- [x] `ai_agreements_service.upload()`: `_enforce_upload_cap(user_id)` BEFORE any file read (count uploads in the last 24h vs `aiagreements_upload_daily_max`; at/over → `ValidationException` code `upload_cap`, 422, nothing read/stored)
- [x] `ai_agreements_service.sweep()`: also purge abandoned uploads older than `aiagreements_upload_retention_days` (keep succeeded/paid uploads + their `source_pdf`); both settings via `get_setting` + `int()` fallback; restructured so the purge runs every boot (no early return on no-stranded)

#### Frontend
- [x] Map the `upload_cap` code to a calm localized toast in the upload error map (`aiagreements.upload.errors.upload_cap`, EN+IT)

#### Copy
- [x] The `upload_cap` message via `/copy` then `/it-writer` (dash-free, no price, calm "try again later")

#### QA
- [x] Extend `smoke_ai_agreements`: with the cap lowered, the Nth+1 upload → 422 `upload_cap` and creates no row; the boot `sweep()` deletes an old abandoned upload (pending/upload/cost 0) but keeps a recent abandoned one and a succeeded/paid one. All `smoke_ai_agreements` (now 56 checks) + `smoke_agreements` regression gate green; migration down/up verified; `tsc`+py_compile clean

### Redesign (pivot pass: dead-simple two steps, Scan then Sign with REAL on-document signing) — DONE (2026-06-07): all 14 backend smokes + tsc + vite build green; /design loop passed at 1440/390; /reviewer APPROVE + /security LOW (fixes applied)

> The shipped product was too complex and the "signing" was fake (it appended a generic eIDAS evidence text page instead of placing a signature on the document). Redesign to TWO steps: **Scan** (the paid `contract_review` reading, unchanged) then **Sign** (place a real signature, drawn or typed, ON the document, free), then **download or email** to recipients. **Superseded / removed** (the original tasks above stay `- [x]` as genuinely-built history, but these surfaces are torn out now): the paste-text scan input, in-app contract authoring, the `sign-setup` self/send/both mode picker, the `self-sign`-by-mode + `partially_signed` PRODUCT flow, and the counterparty token counter-signing as a PRODUCT step (the operator back-office HTML token path stays, untouched). The `contract_review` agent, the 80-credit charge/credit-back/sweep, the hardened upload, and the eIDAS evidence model are KEPT. **Hard-stop: no code until the operator approves; new deps installed with permission; backend smokes green before frontend.**

#### Database (`/db`)
- [x] Migration `0021_agreements_signing` (down_revision `0020_drop_info_corpus`): ALTER `agreement_signatures` ADD `placements` jsonb null + `signature_png` bytea null (write-once enforced in code); ALTER `agreements` ADD `evaluation_id` uuid null FK `contract_evaluations` ON DELETE SET NULL; ALTER `contract_evaluations` ADD `filename` text null and tighten `source` CHECK to `('upload')` (paste removed; no prod 'paste' rows)
- [x] Idempotent-seed `app_settings`: `aiagreements_signature_png_max_bytes`=262144, `aiagreements_placements_max`=10, `aiagreements_placement_min`='0.01', `aiagreements_send_recipients_max`=10 (all via `get_setting`+`int()`/`float()` fallback); price `aiagreements_evaluate_credits` stays 80
- [x] `downgrade()` drops the two signature columns, `evaluation_id`, `filename`, the seeded settings, relaxes the `source` CHECK back; verify migration `0006` (pgvector) still replays; down/up round-trip on the dev DB

#### Backend — PDF signature stamping (`core/pdf.py`) (`/backend`)
- [x] Add `reportlab` + `Pillow` to `requirements.txt` (`pypdf` already present)
- [x] `core/pdf.py`: `stamp_signature(canonical_pdf_bytes, placements, signature_png) -> pdf_bytes` — a `reportlab` overlay per placed page merged onto the canonical page via `pypdf`, behind the existing guarded async (`to_thread`+`wait_for`) + fake-injection seam
- [x] Coordinate transform helper: normalised `{page,x,y,w,h}` (top-left origin, 0..1) -> PDF user-space points using the page MediaBox `(x0,y0,W,H)` with the y-axis flip (`y0 + (1-y-h)*H`) and `/Rotate` 90/180/270 handling; draw the PNG preserving aspect within the box
- [x] `build_executed_pdf`: stamp the placed signature(s) onto the canonical PDF then append the existing eIDAS evidence page (re-renderable deterministically from frozen bytes + frozen placements)

#### Backend — `agreements` engine (in place; operator HTML path byte-identical; `smoke_agreements` is the regression gate)
- [x] `agreement` model + `AgreementSignature`: add `evaluation_id` FK; add `placements` jsonb + `signature_png` bytea, write-once (set once, never updated)
- [x] `agreements_service`: a placed-signature sign path for `source='upload'` (record `placements`+`signature_png` on the signature row, copy canonical bytes from the linked evaluation so the signed doc is self-contained, integrity re-hash vs `canonical_pdf_sha256` then commit BEFORE stamping, never un-sign); operator HTML typed-name path unchanged
- [x] Regression gate: `smoke_agreements` green AFTER the migration, BEFORE any product signing change

#### Backend — `ai_agreements` module (fold + new sign/send; remove dead surfaces)
- [x] Fold upload+evaluate into ONE charged `POST /api/ai-agreements/scan` (multipart{file}+turnstile): validate+extract (422 before any charge, incl. `upload_cap`), then `credits.spend` (key `f'{id.hex}:{attempt}:charge'`) in the same tx as `status=running`, run the graph under `shield`+`wait_for` on a fresh session, settle; preserve credit-back (`:refund`) + boot sweep + idempotency keys exactly
- [x] `GET /api/ai-agreements/evaluations/{id}/pdf` — the owner's SOURCE pdf to render for reading + signing (owner-scoped, 404 else)
- [x] `POST /api/ai-agreements/evaluations/{id}/sign` `{signer_name, signature_png(base64), placements[]}` — create (or load) the linked agreement, integrity re-hash, write the immutable signature row + write-once placements/png, commit, then stamp; `RATE_LIMIT_SIGN`; role=owner; FREE
- [x] `GET /api/ai-agreements/agreements/{id}/pdf` — the EXECUTED pdf (stamped + evidence page); owner-scoped
- [x] `POST /api/ai-agreements/agreements/{id}/send` `{recipient_emails[]}` — email the executed pdf as an attachment via Resend; FREE; `<= aiagreements_send_recipients_max`, counted vs `aiagreements_send_daily_max`; owner-scoped
- [x] `GET /api/ai-agreements/documents` — the quiet 'your documents' list (owner-signed)
- [x] REMOVE the product surfaces: `POST /upload`, `/evaluate` (folded), `/sign-setup`, `/agreements/{id}/self-sign`, the in-product `/agreements` issued∪signed list as built; remove the paste branch; keep the operator/admin endpoints untouched
- [x] Repository: `filename` persisted on scan; reads for the documents list; the upload cap + abandoned purge unchanged

#### Frontend (`/frontend` + `/design`; design system unchanged)
- [x] Add `react-pdf`/`pdf.js` + `signature_pad`; configure the `pdf.js` worker for the Vite build; confirm the CSP allows the canvas worker (`object-src 'none'` must not break it); verify in the production build
- [x] New route `/ai-agreements` with addressable `/scan` and `/sign/:id` steps; remove the slug-branch in `ProductDetailPage` + the ad-hoc tab/result/history `useState`
- [x] Scan screen: one PDF `FileField` + Turnstile + a single "Scan this contract (cost)" action; render the existing `EvaluationResult`; one primary "Sign this contract"
- [x] Sign screen: read-only PDF viewer (`react-pdf`); a calm draw/type signature modal (`signature_pad`; a typed name rasterised to a PNG the same way); tap-to-place a draggable/resizable box; confirm -> `POST sign`
- [x] Post-sign: a download-or-send choice; send takes a recipient-email list (calm, capped)
- [x] Move history to a quiet 'your documents' surface; delete the Understand/Sign tabs, the paste input, and the self/send/both mode UI
- [x] Zod schemas + hooks + api for scan/sign/send/documents; `402 -> /account` reuse; the 0-100 number never fetched/shown
- [x] `/design` Playwright visual loop at 1440 and 390: the scan screen, the PDF viewer, the signature modal, tap-to-place, and the download/send choice — pass the DESIGN.md Rubric

#### Copy (`/copy` then `/it-writer`)
- [x] New EN strings (scan a contract, place your signature, draw or type, download or send, recipient emails, the eIDAS note on the new flow), calm/no-dash/no-hype/Pyramid; then idiomatic IT at EN/IT key parity; remove the dead paste/mode/counter-sign strings

#### Validation
- [x] `signer_name` 1..120; `placements` non-empty, length `<= aiagreements_placements_max`, each `page` in `[0,page_count)`, `x,y,w,h` in `[0,1]` with `x+w<=1`,`y+h<=1`, `w,h >= aiagreements_placement_min` (no zero-area)
- [x] `signature_png` Pillow-validated PNG (`format=='PNG'`), `<= aiagreements_signature_png_max_bytes`, dimension-capped; reject non-PNG (422)
- [x] `recipient_emails` valid + length-capped; ownership 404; the browser never sends PDF bytes (server owns/freezes)

#### Edge Cases
- [x] Coordinate correctness on a non-zero MediaBox origin + a rotated page (`/Rotate`) — signature lands where placed
- [x] Placement off-page / zero-area -> 422, nothing recorded
- [x] Stamp/render failure after the signature is recorded -> stays `signed`, re-render on demand, never un-sign
- [x] Email-delivery failure on send -> calm, retryable; download always works; signing unaffected
- [x] Re-sign attempt -> terminal; placements/png write-once -> re-render byte-stable
- [x] Tampered canonical -> 409 (integrity gate); legacy operator HTML fallback keeps `smoke_agreements` green

#### QA (`/qa`)
- [x] Coordinate-transform fixture unit tests: top-left vs bottom-right landing, a non-zero MediaBox origin, a rotated page
- [x] Overlay output: page count preserved, the hash gate ran, the evidence page appended; PNG validation; charge/credit-back/sweep invariants preserved; stub `reportlab` in the offline smoke
- [x] Update `smoke_ai_agreements` to the new flow: scan -> sign-on-document -> download/send debits ZERO beyond the scan + a 0-credit owner can still sign; placements+png write-once (second sign rejected); integrity 409; placement/PNG 422; send free + capped; no modes; no counterparty token in product; keep the existing grounding/decline/score/turnstile/cross-user/run-404 asserts
- [x] `measure_ai_agreements_cost` re-run to reconfirm the 80-credit margin (note: re-confirm in `CLAUDE_AUTH_MODE=api` before launch)
- [x] Re-run `smoke_agreements` (operator HTML path unchanged) as the regression gate; frontend vitest for the placement math + simplified flow; `tsc --noEmit` + `vite build`; dash-lint; EN/IT parity

#### Review (`/reviewer` + `/security`)
- [x] `/reviewer`: layer boundaries, the never-un-sign ordering, write-once freezing of placements/png, deletion of the dead paste/mode/counter-sign paths
- [x] `/security`: the integrity gate is unbypassable from the client (no client PDF bytes accepted), PNG embedding bounded (Pillow + caps), ownership/no-enumeration intact, Turnstile-before-LLM intact, CSP/pdf.js worker safe; `npm audit` + `pip-audit` clean

### Sign step: signer-placed free-text annotations (the human hand-completes; the app auto-fills nothing) — NEW (2026-06-08)

> The Sign step gains OPTIONAL short free-text notes the signer types (a date a contract does not pre-print, a printed name, a reference) and drags onto the page exactly like the signature. The signature stays REQUIRED; annotations are optional (zero or more). The app never auto-fills (no auto-date, no pre-fill, no templates, no form fields). Annotations are frozen write-once with the signature in the eIDAS evidence and stamped as REAL text (not an image). Reuses the existing place/drag/resize component + coordinate transform. **Hard-stop: backend smokes green before frontend; new deps only with permission (none expected: reportlab/Pillow already present).**

#### Database (`/db`)
- [ ] Migration `0022_agreement_annotations` (down_revision `0021_agreements_signing`): ALTER `agreement_signatures` ADD `annotations` jsonb null (write-once in code; null/[] when no notes); idempotent-seed `app_settings` `aiagreements_annotations_max=12` + `aiagreements_annotation_text_max=120` (min box size reuses `aiagreements_placement_min`); `downgrade()` drops the column + the two settings
- [ ] Verify migration `0006` (pgvector) still replays on the fresh chain; `downgrade -1` then `upgrade head` round-trips
- [ ] Add `annotations` (JSONB, nullable, write-once) to the `AgreementSignature` model (null for html rows)

#### Backend (`/backend`)
- [ ] `core/pdf.py`: extend the overlay builder so the SAME coordinate transform draws each annotation as REAL text (`reportlab`, warm-black ink, font size fitted to the box height, reduced if the string would overrun the box width, baseline-positioned); the fake-injection seam must cover text drawing too
- [ ] `agreements_service._record_signature`: gains an `annotations` param, frozen write-once on the signature row alongside `placements`/`signature_png`
- [ ] `build_executed_pdf`: stamp the signature PNG AND each annotation's text; re-render stays deterministic from frozen bytes + frozen `placements` + frozen `annotations`; operator HTML path byte-identical
- [ ] `ai_agreements` sign endpoint + service + `sign_scanned_document`: accept an optional `annotations` list and thread it through; the signature stays required (non-empty `placements` + valid `signature_png`)
- [ ] `agreements_schemas` / `ai_agreements_schemas`: add an `Annotation` schema ({text, page, x, y, w, h}) reusing the `Placement` coordinate validator; `SignRequest` gains `annotations: list = []`

#### Validation (Pydantic, `extra=forbid`)
- [ ] `annotations` optional list, `len <= aiagreements_annotations_max`; an empty/absent list is valid (sign with no notes)
- [ ] each `text` 1..`aiagreements_annotation_text_max` after `sanitize_text` (nh3 + control-char strip + NFC); rejected if empty after strip -> 422
- [ ] each annotation placement validated by the same rules as a signature placement (page in `[0, page_count)`; box in `0..1`; `x+w<=1`, `y+h<=1`; `w,h >= aiagreements_placement_min`) -> 422 on violation
- [ ] signature still REQUIRED; annotations never substitute for it; ownership 404; no client PDF bytes accepted

#### Frontend (`/frontend` + `/design`)
- [ ] Sign view: an "Add text" action beside "Add signature"; a small typed-text input; the note renders as a draggable/resizable box via the SAME place/drag/resize component as the signature; support multiple notes; a quiet "remove" per note
- [ ] WYSIWYG: the preview renders annotation text with the server's metric basis (Helvetica, sized from the box height) so what is placed equals what is stamped
- [ ] Schema/api/hooks: the sign request gains optional `annotations[]` ({text,page,x,y,w,h}); types inferred from Zod
- [ ] i18n EN keys (add text, type your note, placeholder, remove, the line that the app fills nothing in) then IT, EN/IT parity preserved
- [ ] `/design` Playwright loop at 1440 and 390: placing a text note + a signature, dragging both, the done state; design system unchanged

#### Copy (`/copy` then `/it-writer`)
- [ ] New EN strings for adding/placing free text (calm, no-dash, no-hype, conclusion-first); make clear the signer types it and the app auto-fills nothing; then idiomatic IT preserving EN/IT key parity

#### QA (`/qa`)
- [ ] Coordinate-transform fixtures for text drawing: fit-to-box-height, a rotated page, a non-zero MediaBox origin
- [ ] Annotation validation: text cap, count cap, empty-after-sanitise, off-page/zero-area bounds -> 422
- [ ] Write-once freeze of annotations (a second sign rejected); the signature-still-required invariant; a sign with ZERO annotations still succeeds
- [ ] Update `smoke_ai_agreements`: a sign WITH annotations freezes the exact text + placements and stamps the text onto the page; a sign with NONE still works; over-cap/empty annotation -> 422; stub `reportlab` text drawing offline
- [ ] Re-run `smoke_agreements` (operator HTML path unchanged) as the regression gate; frontend vitest for the annotation placement math + the optional-annotations flow; `tsc --noEmit` + `vite build`; dash-lint; EN/IT parity

#### Review (`/reviewer` + `/security`)
- [ ] `/reviewer`: layer boundaries; the never-un-sign ordering preserved (annotations frozen before commit); write-once freeze of annotations
- [ ] `/security`: the integrity gate still unbypassable (no client PDF bytes); the signer-typed-only guarantee (no server-side auto-fill); annotation text sanitised; bounds + caps enforced; `npm audit` + `pip-audit` clean

### Rename to "Understand and Sign" + product-link fix (BRD+SPEC 2026-06-17, 0.77.0) — business identity only

> The product is "Understand and Sign" but its slug/URL/API path were still the codename `ai-agreements`. Rename the BUSINESS IDENTITY (slug + URL + API path + ledger labels) to `understand-and-sign`, centralize the slug to one constant per side, and adopt the canonical product-link pattern (nullable product_id FK SET NULL + product_slug snapshot, the 0039 product_feedback pattern) on `contract_evaluations` so the My-Products + feedback joins use product_id, not a literal. **Scope: business identity only — the internal source folders (`features/ai_agreements/`, `features/ai-agreements/`) and `aiagreements_*` setting keys stay (operator-approved).**

#### Database — migration `0041_understand_and_sign_rename` (chains off `0040_orphan_match_cleanup`)
- [x] `UPDATE products SET slug='understand-and-sign' WHERE slug='ai-agreements'`.
- [x] Backfill labels: `credit_transactions.product_slug` and `product_feedback.product_slug` `'ai-agreements'`->`'understand-and-sign'`.
- [x] `ALTER contract_evaluations ADD product_id uuid null fk products on delete set null, ADD product_slug text null`; backfill both from the renamed product; `CREATE INDEX ix_contract_evaluations_product (product_id)`. Down reverses (slug back, drop columns + index). Applied + verified (9 evals backfilled, ledger labels migrated).

#### Backend — business identity only
- [x] One slug constant `UNDERSTAND_AND_SIGN_SLUG = "understand-and-sign"` (`app/features/ai_agreements/constants.py`); all backend slug references read it.
- [x] `ai_agreements_routes`: prefix `/api/ai-agreements` -> `/api/understand-and-sign`.
- [x] `contract_evaluation` model: add `product_id` (nullable FK SET NULL) + `product_slug`; `ai_agreements_service` sets both on row creation (from the constant) and uses the constant for `get_product` + the ledger `product_slug`.
- [x] `auth_repository` My-Products union + `feedback_repository` use-count: join `contract_evaluations` by `product_id` / its own `product_slug` snapshot, NOT the literal `'ai-agreements'`. (feedback now sums both usage tables by product_id, slug-agnostic; `AI_AGREEMENTS_SLUG` constant removed.)
- [x] Keep internal module/dir names + `aiagreements_*` settings keys unchanged.

#### Frontend — business identity only
- [x] One slug constant (`src/shared/lib/products.ts`); route `/ai-agreements` -> `/understand-and-sign` (+ redirect from the old path); API base path updated in `aiAgreementsApi.ts`; the slug references read the constant. (DOM ids + the internal React-Query key namespace kept as codename.)
- [x] Keep the `features/ai-agreements/` folder name (codename).

#### QA
- [x] Extend `smoke_ai_agreements`: a scan sets `contract_evaluations.product_id` + `product_slug`; the four affected smokes (ai_agreements/matching/admin/credits) updated to the new slug/path. Applied `0041`; ai_agreements/matching/admin/credits/products/diagnostic/feedback smokes + `tsc`/`vite build` green.
- [ ] `/reviewer` + `/security`: one source of truth for the slug, the product link is by id, no behavior/pricing/signing change. (Self-reviewed; formal skill pass still open.)

#### Infra hardening (0.77.0, already implemented)
- [x] Boot guard: production + no `REDIS_URL` + `WEB_CONCURRENCY > 1` -> refuse to boot (was a silent foot-gun); one worker still boots with the existing warning. `config.web_concurrency` added; `main.lifespan` raises.

---

## Product-company pivot (2026-06-06)

> The site moves from a custom-software studio to a product company. Positioning, IA, and copy only; the design system is unchanged. Source: Brand Book v6, Product Document v12, Website Specification v9 + operator decisions. **Deferred to their own later passes (NOT here):** the Matching feature and AI Agreements as the first product. **Out of scope entirely:** the release-notification email system.

### Frontend (copy + components; design untouched) — DONE
- [x] `/copy` then `/it-writer`: Home EN+IT copy rewritten (`home.*`, `how.*`, `footer.about`, `about.*`, diagnostic intro); product-first, dash-free, native IT (calques fixed)
- [x] `Hero.tsx` / `ClosingCta.tsx` / `Header.tsx`: CTA priority swapped to products-primary, the diagnostic as the quiet finder
- [x] `Offer.tsx`: the three product shapes (new on-brand line icons); `HowItWorks.tsx`: the product-fit flow (no build/maintain)
- [x] `Footer.tsx` + `AboutPage.tsx`: product-company copy (Stiliyan stays the named engineer)
- [x] `AccountPage.tsx`: removed the contact form + the signed-documents section; kept diagnostics
- [x] Diagnostic frontend (`ReportView.tsx`): removed phone/channel capture (wish-only); close copy reframed (no promised reach-out)
- [x] `ConfirmModal` primitive replacing the native `confirm()` for delete-diagnostic / delete-all / void-agreement / delete-lead; warm danger tone; accessible + reduced-motion; verified via the /design visual loop
- [x] `index.html` `<title>` de-studio'd (was "custom software")

### Backend — DONE
- [x] Diagnostic: `POST /api/diagnostic/{id}/contact` -> `/wish` (phone + channel dropped); routes/controller/service/repository/schemas
- [x] Diagnostic agents: Writer hand-off / `HANDOFF_LINE` / `FALLBACK_REPORTS` reframed to a product invitation or honest no-fit (EN+IT); never invent a product
- [x] Operator notification email reframed (internal lead/demand capture, no promised contact)
- [x] `info_chatbot` + `content_generator` prompts de-studio'd
- [x] Auth/account: removed `PATCH /api/account/contact` + contact fields from `me`/schemas
- [x] Admin leads list/detail: removed the contact projection (kept `channel_used`)
- [x] LLM budget degrade message no longer promises contact

### Database — DONE
- [x] Migration `0014_drop_contact_fields` (drops the 4 contact columns; keeps `leads.channel_used`); models updated; **applied to the dev DB**

### Verify — DONE
- [x] Frontend `tsc --noEmit` + `vite build` green; EN/IT parity 235/235; dash-lint clean
- [x] Backend `smoke_auth` / `smoke_diagnostic` / `smoke_admin` green (incl. post-migration)

### Docs — DONE
- [x] BRD, SPEC, todo, CHANGELOG, project_context, CLAUDE.md one-liner, root/backend/frontend READMEs, ARCHITECTURE (drift reconciled), DESIGN.md §6 (ConfirmModal)

---

## Upcoming pivot passes (NEXT CHAT — each starts at `/brd`)

> Intentionally NOT built yet. Each is its own BRD -> SPEC -> todo -> code pass. The design system stays unchanged; all client copy goes through `/copy` then `/it-writer`. Suggested order: Matching, then AI Agreements.

### 1. Matching feature — IN PROGRESS (BRD + SPEC + todo done 2026-06-06; full task breakdown is **Feature 11** above)
- [x] BRD section "Feature: Matching (Diagnostic ↔ Product Fit)" after Products; Glossary entry + ordering comment + two Cross-Feature Decisions rows + Global Open Question #7 updated
- [x] SPEC section (8 subsections) after Products + Data Model Overview (`business_profile` / `match_facets` / `user_product_match`) + the diagnostic Writer/verdict deferrals reconciled (report leads with product fit; verdict internal-only; `business_fingerprint` clarified as re-run dedup only)
- [x] todo **Feature 11** (full layered task breakdown) — code next via `/db` + `/backend` + `/frontend`, then `/copy` + `/it-writer`, then `/qa` + `/reviewer`
- Locked decisions: extraction = a separate matching-owned step (one small `guarded_call` per diagnostic, budget-capped); the client report LEADS with product fit (the four verdicts go internal-only, still in `/admin`); recompute = automatic on product add/change + a manual admin button (pure deterministic scoring, **zero tokens**)
- Dependency baked in: the new admin product-management screen (create/edit/release/`match_facets` + the manual recompute) is part of Feature 11

### 2. AI Agreements — the first self-serve product — IN PROGRESS (BRD + SPEC done 2026-06-06; full task breakdown is **Feature 12** below)
- [x] BRD section "Feature: AI Agreements" after Agreements + reconciling deltas (Agreements engine generalised, Security upload rules, account scope, glossary multi-shape, Cross-Feature rows, Global Open Questions); CLAUDE.md upload rule reversed (operator: uploads allowed + hardened)
- [x] SPEC section "Feature: AI Agreements" (rewritten to the evaluator shape) + the "single OPERATOR surface" reword + the Security §2c upload-active rules + the generalised agreements data model (issuer_user_id, source/source_pdf/canonical_pdf_sha256, required_signers, partially_signed, signer_role) + `contract_evaluations` + Data Model Overview
- [x] `contract_review` evaluator designed (deep web research + adversarial critique) + operator-approved: 10-component checklist, deterministic score (band + axes to the owner, 0-100 operator-only), grounded-by-verbatim-excerpt + verifier, declines non-contracts + escalates high-stakes; Sonnet all nodes, 80 credits, worst-case-profitable
- [x] Narrow-AI principle + worst-case-profitable pricing principle recorded in CLAUDE.md + BRD Cross-Feature Decisions + appended to the Product Document + AI Agreements `.docx`
- [x] todo **Feature 12** (full layered task breakdown) — code next via `/db` + `/backend` + `/frontend`, then `/copy` + `/it-writer`, then `/qa` + `/reviewer` + `/security`
- Confirmed operator decisions (FINAL): **AI Create/drafting DROPPED** (narrow AI; the product never writes contracts); v1 = **Understand (a professional grounded evaluator) + Sign**, bring-your-own (PDF upload hardened, or paste) + reuse of the owner's own files; FULL two-party signing (self / send / both, max two, owner-first); credits pay for the **evaluation only** (80cr, Sonnet all nodes), signing INCLUDED (free), NO refunds; admin-granted free credits (not auto-on-registration); everyday low-stakes types only; engine refactored IN PLACE (operator path + smoke stay green); **measure real consumption after build** to confirm the margin

### Deferred indefinitely (operator will revive)
- [ ] Release-notification email system (notify registered users when a product ships; Resend + backend, no Klaviyo; opt-in consent + one-click unsubscribe + per-user idempotency). Out of scope until the operator brings it back.

### 4. Hybrid payment model (Plans, Credits & Usage) — IN PROGRESS (BRD + SPEC done 2026-06-07; full task breakdown below)

---

## Pivot pass 3: Hybrid payment model (Plans, Credits & Usage)

> From BRD/SPEC 2026-06-07 (Product Doc v13 + Website Spec v10). Credits-only → **hybrid**: a one-time **free taste** (80cr, once per verified email), a **€9.99/mo subscription** granting a **1000cr monthly allowance that resets**, and **credits for overage** (subscribe-first). One spendable balance = allowance (resets) + purchased (persists); spend **allowance-first**. Built on `feature/ai-agreements` (operator: keep one branch). Dev DB is resettable → **one clean migration**, no field sprawl. Money in integer cents, credits integer, never negative, idempotent webhooks.

### Database (one clean migration `0018_subscriptions`, down_revision `0017_upload_hardening`)
- [x] ALTER `wallets`: add `allowance_credits` int default 0 CHECK >= 0, `allowance_period_end` timestamptz null, `free_pass_granted` boolean default false
- [x] ALTER `credit_transactions`: add `bucket` text default 'purchased' CHECK in ('purchased','allowance'); widen `kind` CHECK to add 'free_pass','subscription_grant'
- [x] CREATE `subscriptions` (id, user_id uuid unique FK users, stripe_customer_id, stripe_subscription_id unique null, status CHECK active|past_due|canceled|incomplete, plan_credits int, price_cents int, current_period_end timestamptz null, cancel_at_period_end bool default false, created_at, updated_at)
- [x] Idempotent-seed app_settings: `subscription_price_cents`=999, `subscription_allowance_credits`=1000, `free_pass_credits`=80; `downgrade()` reverses
- [x] Reset the dev DB (`downgrade base` + `upgrade head`, or recreate) so the schema is clean (operator approved erasing dev data)

### Backend — credits model + service
- [x] `Wallet` model: add `allowance_credits`, `allowance_period_end`, `free_pass_granted`; `Subscription` model (new); `CreditTransaction`: add `bucket` + new kinds
- [x] `credits_service.spend`: allowance-first under FOR UPDATE (check `allowance+purchased >= cost`; deduct `min(cost, allowance)` then remainder from purchased; one negative `spend` row; `balance_after_credits` = new spendable; idempotent on key)
- [x] `credits_service.ensure_free_pass(user)` (shipped name) guarded by `free_pass_granted`; wired into the auth `_login` (covers code-login + diagnostic verify), best-effort; one wallet per user
- [x] `credits_service`: subscription upsert + `set_allowance(plan_credits, period_end)` (set, not add) for activate; `reset_allowance` for invoice.paid (idempotent per invoice id via stripe_events); `subscription_grant` ledger row with net delta (`plan_credits - allowance_before`)
- [x] `credits_service`: top-up **subscribe-first** gate (active subscription required else `subscription_required`); existing pack/custom crediting unchanged (bucket='purchased')
- [x] `credits_service`: wallet read returns allowance + period_end + purchased + spendable + subscription status; reconcile to **total spendable**

### Backend — Stripe + webhook
- [x] `stripe_client`: create `mode=subscription` Checkout (recurring Price id from config/env), create Billing Portal session
- [x] Webhook branches: `checkout.session.completed` (mode=payment → topup; mode=subscription → upsert sub + set allowance), `invoice.paid` (reset allowance, keyed by invoice.id), `customer.subscription.updated`/`deleted` (status + cancel_at_period_end); unknown events → 200 no-op; raw-body signature + event-id dedupe preserved
- [x] Config/env: the recurring Stripe Price id (test + live), `STRIPE_*` unchanged

### Backend — routes + wiring
- [x] `POST /api/credits/subscribe` (auth, 409 if active), `POST /api/credits/portal` (auth, 409 if none), `POST /api/credits/topup` (auth + active-sub gate), `GET /api/credits/wallet` (plan+buckets+sub), `GET /api/credits/transactions` (+bucket)
- [x] Free-pass grant wired into account creation (the `auth` verify/create path AND the diagnostic-verify upsert), best-effort, never blocks login
- [x] `products`/`ai_agreements`: spend path unchanged (allowance-first is internal); catalogue/detail return `can_run` for a signed-in viewer; 402 message routes subscribe-vs-topup

### Frontend
- [x] Account "plan card" (`PlanCard`): allowance left + reset date + purchased balance + spendable; Subscribe (Stripe Checkout) / Manage (Stripe Billing Portal) / Top up (gated to subscribers); past-due state; usage monitoring (header shows spendable)
- [x] Products detail + AI Agreements: a `RunGate` replaces an unaffordable product's action with the right route (subscribe if no plan, top up if out of allowance); a cheaper product still runs; the grid stays a calm browse surface (affordability lives at the point of action, by design); the free Sign tab stays open
- [x] Schemas/hooks/api for subscribe, portal, the new wallet shape (`useWallet(enabled)`, `useRunGate`, `useSubscribe`, `usePortal`, `useShortfallRoute`); 402 handling (subscribe vs top-up, read from the cached wallet); EN/IT key parity
- [x] Return-from-Stripe handling (subscribe + topup success refetch the wallet; never trusts the redirect; crediting is webhook-only)

### Copy (`/copy` then `/it-writer`)
- [x] All new client strings EN+IT, dash-free, no hype: plan card, subscribe/manage/top-up CTAs, allowance + reset wording, free-taste/welcome-credits ledger labels, neutral "not enough credits" 402 routes, the subscribe/top-up affordability gate; passed through `/copy` (machine voice-gate clean) then `/it-writer` (calques removed, parity enforced)

### QA
- [x] Extend `scripts/test_credit_flow.py`: subscribe → allowance set; invoice.paid → allowance reset (set-not-add) + idempotent on invoice.id; cancel → status only, purchased kept; free-taste granted once; allowance-first spend; cost>spendable refused while cheaper runs; top-up subscribe-first; reconcile `SUM == allowance + purchased`
- [x] Re-run `smoke_products` + `smoke_ai_agreements` + `smoke_credits` green (spend path now two-bucket); `tsc`+`vite build`; EN/IT parity; dash-lint

### Reviews
- [x] `/reviewer` (APPROVE, 0 blockers; removed an orphaned i18n key) + `/security` (LOW risk, 0 critical/high/medium) on the money path (subscription webhooks, allowance reset idempotency, spend-order correctness, subscribe-first gating, no client-trusted balance); `/design` visual loop passed at 1440/390 for the PlanCard states + RunGate

### Docs
- [x] CHANGELOG + project_context (version 0.32.0, feature row, locked decision) + backend/frontend READMEs + ARCHITECTURE (the two-bucket wallet + subscriptions table + allowance-first spend)
- [x] Finalize asset docs: Product Doc v13 + Website Spec v10 are the canonical operator docs (operator updated the .docx set; stale Website Spec v9 + old product/marketing files removed); BRD/SPEC reference the current versions

---

## Testing & CI

> Phased. **Pre-MVP (now):** backend validated via runnable **test scripts** in `scripts/` — smoke per feature, not a formal suite. **Post-MVP (at launch):** full unit + integration + E2E + GitHub Actions. AI output tested by asserting the agent is **invoked** + `hard_rules` **pass** — never the non-deterministic text.

### Pre-MVP — Test Scripts (`scripts/`)
- [x] One runnable async script per feature (`__main__` → `asyncio.run`, explicit PASS/FAIL, `sys.exit(1)` on failure). **Done (11):** `smoke_i18n.py`, `smoke_pages.py`, `smoke_claude_client.py`, `smoke_auth.py`, `smoke_diagnostic.py`, `smoke_info.py`, `smoke_credits.py`, `smoke_products.py`, `smoke_agreements.py`, `smoke_admin.py`, `smoke_security.py`
- [ ] In-process checks build real `{feature}_dependencies` wiring against a throwaway DB / rolled-back tx; endpoint checks drive the app via `httpx` `ASGITransport` against a disposable DB
- [ ] Inject `FakeClaudeClient` (canned, well-formed; records calls) → offline + free; assert agent invoked, token caps set, input sanitised before prompt, `hard_rules` pass, **Turnstile verified before any LLM call**, cross-user ownership → 404 — never exact prose
- [ ] `scripts/test_credit_flow.py` + `scripts/seed_credits.py` (Feature 6); Stripe **test mode** + `stripe listen`/`stripe trigger` + test cards (`4242…` ok, `4000…0002` decline) for local webhooks

### Post-MVP — Unit / Integration / E2E
- [ ] `pytest` config: `asyncio_mode = auto`, `asyncio_default_fixture_loop_scope = function`, `--strict-markers` (no AnyIO auto mode)
- [ ] Endpoint tests via `httpx` `AsyncClient` + `ASGITransport(app=app)` (not sync `TestClient`); `asgi-lifespan` only where lifespan is needed
- [ ] Real Postgres + pgvector test DB (info RAG needs `Vector` — no SQLite); `alembic upgrade head`; register pgvector in `env.py`; `CREATE EXTENSION` in the first migration
- [ ] Per-test isolation: outer transaction in `db_session` fixture, bind `AsyncSession`, yield, rollback; override the DB-session dependency (`get_session`) via `app.dependency_overrides`
- [ ] Override Claude with `FakeClaudeClient`; assert which verdict branch ran, token limits set, input sanitised, errors map to the right `AppException` — never exact text
- [ ] LangGraph nodes as plain async functions (state in → partial state out), model mocked; compiled-graph tests assert routing (Evaluator → one of four verdicts; Interviewer adapts; chatbot declines on low-similarity) — no DB in nodes
- [ ] `vitest` + RTL: TanStack Query hooks in a fresh `QueryClient` per test (`retry:false`); MSW stubs Axios; CVA primitives + components; assert i18n keys (EN + IT), Zod+RHF validation, accessible roles; types inferred from Zod
- [ ] Playwright E2E (revenue/trust-critical only): diagnostic start → answer → OTP unlock → report; agreement issue → sign (freezes version + eIDAS evidence); Stripe test-mode top-up → credit → product run; built FE + BE + seeded DB, Turnstile **test keys**, Stripe test keys, stubbed Resend
- [ ] Feature coverage: `admin` (operator guard 403, lead lifecycle, analytics joins) and `security` (Pydantic caps reject oversized/control-char/non-NFC, nh3 strips HTML, Turnstile before LLM, rate-limit 429, kill-switch graceful deny, cross-user ownership → 404)

### CI/CD — GitHub Actions (`.github/workflows/ci.yml`) — **shipped 0.143.0**
- [x] Triggers `push` (all branches) + `pull_request` (into `main`); backend + frontend jobs parallel; merges require both green. Plus `concurrency` cancel-superseded, `permissions: contents: read`, per-job `timeout-minutes` (backend 20, frontend 15)
- [x] **backend** (`ubuntu-latest`, pgvector service container health-checked w/ `pg_isready`, connect on `localhost:5432`, cache pip): install `requirements.txt` + `requirements-dev.txt` → `alembic upgrade head` (its own gate) → `pytest` (the full 192) → `pip-audit` (advisory). No Redis, no secrets (the suite forces the in-memory counters path; every external boundary is faked or lazy)
  - [ ] Deferred (toolchain not yet configured): `ruff check` + `ruff format --check` and `mypy`/`pyright`
- [x] **frontend** (cache npm): `npm ci` → `npm run build` (= `tsc --noEmit && vite build`, the authoritative TS/bundler gate) → `npm audit` (advisory)
  - [ ] Deferred (toolchain not yet configured): `eslint` and `vitest run`
- [ ] **e2e** (dedicated/nightly): build FE + run BE + seeded DB; cache Playwright browsers keyed on version; `playwright install --with-deps` on cache miss
- [ ] Secrets (`ANTHROPIC_API_KEY`, `STRIPE_*`, `RESEND_API_KEY`, `JWT_SECRET`, `TURNSTILE_SECRET_KEY`) via GitHub Secrets only where E2E needs them; the unit/integration gate stays offline + free with fakes/test keys
- [x] Keep real-LLM output-quality evals OUT of the blocking pipeline (the suite makes no LLM call; quality evals stay manual/nightly with soft thresholds)
- [ ] Flip `pip-audit` + `npm audit` from advisory to blocking once a clean dependency baseline is triaged

### Launch / production cutover (DevOps — set at deploy, NOT in dev)
- [x] **Backend dependencies locked (0.150.9).** `requirements.txt` + `requirements-dev.txt` pinned from loose `>=` bounds to `==` on the exact tested versions (the 206-test suite + smokes are green against them; `pip check` clean), satisfying the file's own "lock exact versions before deploy" note. This was the one code-level blocker from the production-readiness audit. (A later `pip-compile`/hashes move would also freeze transitive deps; the direct set is pinned now.)
- [x] **Auth doc-drift reconciled + small cleanups (0.150.9).** CLAUDE.md + ARCHITECTURE.md updated from the retired JWT-httpOnly-cookie / Axios-`withCredentials` / "no localStorage" wording to the shipped `localStorage` bearer token sent in the `Authorization` header (0.149.0). Deleted the dead unrouted `frontend/src/features/pages/pages/Placeholder.tsx`, removed a vestigial `withCredentials: true` on the diagnostic report `EventSource` (unauthenticated, keyed by the session UUID), and cleared a stale `todo:` comment in `products_schemas.py`.
- [ ] **Production Stripe (live keys):** swap the test keys for a live `STRIPE_SECRET_KEY` + a production webhook-endpoint signing secret (`STRIPE_WEBHOOK_SECRET`) on the deployed backend; verify a real live top-up credits the wallet. (Test-mode loop verified 2026-06-03.) Plus the deferred programmatic `Refund.create` admin endpoint (MVP refunds are ledger-only + manual euro refund).
- [ ] **Production Turnstile (real keys):** real `VITE_TURNSTILE_SITE_KEY` (frontend build) + `TURNSTILE_SECRET_KEY` (backend — it then fails CLOSED). Dev uses Cloudflare's always-pass test key.
- [ ] **Other production env:** `ENVIRONMENT=production`, `CLAUDE_AUTH_MODE=api` + `ANTHROPIC_API_KEY`, a non-default `JWT_SECRET`, `REDIS_URL` (the rate-limit / budget / per-session counters must survive multiple workers), `FRONTEND_ORIGIN`, a Resend **verified sending domain** for `EMAIL_FROM`.
- [ ] **Proxy client IP (rate-limit correctness):** set `FORWARDED_ALLOW_IPS` on the Render backend for **both staging and production** so uvicorn trusts `X-Forwarded-For` and the per-IP rate limits see the real client, not Render's proxy IP. A uvicorn/host env var, added in the Render dashboard, not in code. See DEPLOY.md §1 + §5 (0.148.0).
- [ ] **Deploy host:** WeasyPrint system libs (`brew install pango` on macOS / the Linux equivalent) so live agreement PDFs render.
- [ ] **Post-MVP test pyramid + CI:** see the **Testing & CI** section above (`pytest`, `vitest`, Playwright E2E, GitHub Actions) — all still open.

### Reviews (every merge)
- [ ] `/security` pass: JWT/cookies, rate limits, Turnstile-before-LLM, prompt-injection sanitisation, Stripe webhook signature + idempotency, eIDAS evidence immutability, ownership checks (404/403), CORS, security headers, SVG block
- [ ] `/reviewer` pass: layer discipline (routes→controller→service→repository, flush-not-commit), schemas-from-Zod, brand tokens only, credits in integers, no float money

---

## Feature: My Products (account section) — branch `feature/my-products`

> ✅ SHIPPED 0.36.0 (branch `feature/my-products`): backend + frontend done and verified (dev-DB checked, `tsc`/`vite build` green, `/design` loop passed at 1440/390). No migration (derived from existing succeeded records; both source tables already indexed on `(user_id, created_at)`).
>
> 🔧 0.89.1 (branch `fix/used-products-knowledge-assistant`): `list_used_products` gained a **third** usage source so the Knowledge Assistant appears here too — the owner's succeeded `knowledge_questions` (by `owner_user_id`) + succeeded `knowledge_sources` (under the owner's assistant), folded onto the `knowledge-assistant` slug (most-recent of either as last_used). Shared-model reads only (no feature import). Verified read-only against the real local data. No migration (DB head `0046`).

### Backend
- [ ] `auth_schemas.py`: `UsedProduct` (slug, title, what, who, cost_credits, active, last_used_at, run_count) + `AccountProductsResponse { products: [UsedProduct] }`
- [ ] `auth_repository.py`: `list_used_products(user_id) -> [(slug, run_count, last_used_at)]` — UNION ALL of `product_runs` (status='succeeded', JOIN products for slug) + `contract_evaluations` (status='succeeded', literal slug 'ai-agreements'), re-grouped by slug in Python (sum count, max last_used). Shared-model reads (no feature service import), mirroring `get_agreements_count`.
- [ ] `account_service.py`: `my_products(user, locale)` — fetch used tuples, load Product registry rows by slug, localize (`content.get(locale) or 'en'`), attach run_count + last_used_at, drop slugs with no registry row, order by last_used desc.
- [ ] `account_controller.py`: `my_products(user, locale)` -> `AccountProductsResponse`.
- [ ] `account_routes.py`: `GET /api/account/products` (auth via `get_current_user`, default rate limit, `get_locale`).

### Frontend
- [ ] `features/products/schemas/products.ts`: `usedProductSchema` (extends `productSummarySchema` + `last_used_at` + `run_count`) + `usedProductsResponseSchema`.
- [ ] `features/products/api/productsApi.ts`: `getUsedProducts(locale)` (`GET /api/account/products`) + `productsKeys.used(locale)`.
- [ ] `features/products/hooks/useProducts.ts`: `useUsedProducts()` (enabled when authed); invalidate `productsKeys.used` in the run + AI Agreements scan success handlers.
- [ ] `features/auth/components/YourProducts.tsx`: a `Card` section (mirrors `YourDiagnostics`) of `ProductCard`s + last-used meta + inactive marker + empty state; rendered on `AccountPage` after `MatchesBlock`, before `Ledger` (cream band, no card inversion).

### Copy
- [ ] i18n EN/IT (`/copy` then `/it-writer`): `account.products.title`, `account.products.empty`, `account.products.lastUsed` ("Last used {{date}}"), `account.products.inactive` ("No longer available"). Reuse `products.card.use`.

### Validation / QA
- [ ] Extend a smoke: a user with only a succeeded contract scan shows `ai-agreements`; a failed run is excluded; a free-taste (cost 0) succeeded run counts; cross-user isolation; ordering by last_used.
- [ ] `tsc` + `vite build` green; `/design` Playwright loop on `/account` at 1440/390 (auth-gated → `shoot-authed.mjs` pattern).

---

## Feature: List Pagination (Load More) — branch `feature/product-polish`

> Server-side "Load more" on the growing signed-in lists: account activity (ledger), Understand and Sign readings, and signed documents. `PAGE_SIZE = 5`. No migration (LIMIT/OFFSET over existing indexed orderings). Bundled with the design polish (full-width scan button + `WorkingState` loading) on the same branch.

### Backend — paged responses (limit + offset + has_more)
- [ ] `ai_agreements_schemas.py`: add `has_more: bool = False` to `EvaluationsListResponse` + `DocumentsListResponse`.
- [ ] `ai_agreements_repository.py`: `list_succeeded_for_user(user_id, *, limit, offset=0)` adds `.offset(offset)`.
- [ ] `agreements_repository.py`: new `list_signed_for_user(user_id, *, limit, offset)` (DB-level `status='signed'` + `ORDER BY signed_at DESC`, `LIMIT`/`OFFSET`), replacing the fetch-100-then-filter path.
- [ ] `agreements_service.py`: new `list_signed_for_user(*, user_id, limit, offset) -> [AccountAgreement]`.
- [ ] `ai_agreements_service.py`: `list_evaluations` + `list_documents` take `(*, limit=5, offset=0)`, request `limit+1`, slice, set `has_more`.
- [ ] `ai_agreements_controller.py` + `ai_agreements_routes.py`: thread `limit: Query(5, ge=1, le=50)` + `offset: Query(0, ge=0)`.
- [ ] `credits_schemas.py`: add `has_more: bool = False` to `TransactionsResponse`.
- [ ] `credits_repository.py`: `list_transactions(wallet_id, *, limit, offset=0)` adds `.offset(offset)`.
- [ ] `credits_service.py`: `list_transactions(user_id, *, limit=5, offset=0)` requests `limit+1`, slices, sets `has_more`.
- [ ] `credits_controller.py` + `credits_routes.py`: thread `offset: Query(0, ge=0)` beside the existing `limit`.

### Frontend — useInfiniteQuery + a shared Load more control
- [ ] `shared/components/ui/LoadMore.tsx` (+ barrel export): calm centered ghost button, spinner while loading, `common.loadMore` label.
- [ ] `shared/lib` (or a feature const): `PAGE_SIZE = 5` shared constant.
- [ ] `ai-agreements` api/schemas: `has_more` on the evaluations + documents schemas; `listEvaluations(limit, offset)` + `listDocuments(limit, offset)`.
- [ ] `useAiAgreements.ts`: `useEvaluations` + `useDocuments` move to `useInfiniteQuery`; `getNextPageParam` = accumulated count when `has_more`.
- [ ] `Documents.tsx`: flatten pages, render `LoadMore` per list when `hasNextPage`.
- [ ] `credits` api/schemas: `has_more` on `transactionsResponseSchema`; `getTransactions(limit, offset)`; `creditsKeys.transactions()` drops the `limit` arg (fixed page).
- [ ] `useCredits.ts`: `useTransactions` → `useInfiniteQuery`.
- [ ] `Ledger.tsx`: flatten pages, render `LoadMore` when `hasNextPage`.

### Copy
- [ ] i18n EN/IT (`/copy` then `/it-writer`): `common.loadMore` ("Load more" / "Mostra altri").

### Validation / QA
- [ ] `tsc` + `vite build` green; backend smokes (ai_agreements, credits) green.
- [ ] `/design` Playwright loop: a list with > 5 items shows "Load more"; clicking appends the next 5; the control disappears at the end (1440/390).

---

## Feature: Charge-on-decline + expanded test set (0.38.0) — branch `feature/charge-on-decline`

> A scan that runs is charged even if the document is not a contract; only a genuine system failure credit-backs. Plus the AI Agreements test fixtures grown to 9 covering every case (incl. a non-contract that declines and a Bulgarian one), with a Cyrillic-capable PDF maker. No migration.

### Backend (billing)
- [x] `ai_agreements_service._execute_and_settle`: `credit_back = status != "succeeded"` (drop `or declined`); the declined branch keeps its charge (removed `cost_credits = 0`); docstrings updated.
- [x] `smoke_ai_agreements`: a decline now asserts a net charge (`bal_before - 80`); a system failure still asserts net zero; `uid_a` seed raised to 1000 for headroom. Smoke green.
- [x] BRD + SPEC credit-model sections updated (a decline is a delivered reading and is charged; only a system failure is uncharged; an unreadable file is refused pre-charge).

### Test fixtures
- [x] `scripts/test_contracts_data.py`: 4 new entries (08 photo release, 09 contractor renovation, 10 non-contract invoice -> declines, 11 Bulgarian freelance) added to `TEST_CONTRACTS`; docstring updated.
- [x] `scripts/make_test_contract_pdfs.py`: Cyrillic support (register + embed a Unicode TTF subset for non-Latin-1 text; auto-detected per contract).
- [x] Generated 9 PDFs into `assets/Documents/Agreements/`; verified the Bulgarian text layer extracts as Cyrillic via the app's own extractor.

### Docs
- [x] CHANGELOG 0.38.0, project_context (version + priority + date), backend README.

### Validation (live, subscription mode)
- [x] Evaluated all 9 fixtures through the real graph (2026-06-09). The decline (invoice), foreign-language (Bulgarian, read correctly as `freelance_service`), and escalation (predatory SaaS + employment) paths all work. The 4 longer contracts needed a raised per-call timeout (subscription CLI latency; the prod 120s cap is correct for api mode). Results recorded in `scripts/test_contracts_data.py` (VALIDATION block).

### Open (operator's call)
- [x] **DECISION (operator chose "soften both"): soften the rubric so an ordinary fair contract can read `looks_balanced`.** Done in 0.39.0 (branch `feature/rubric-soften`): per-type calibration + a signature-blank prompt fix; guardrail keeps predatory/out-of-scope escalating.
- [ ] Soften the decline copy to acknowledge the read was charged (currently the message is the honest "this is not a contract"; the cost is shown up front and the spend appears in the ledger). Would go through `/copy` + `/it-writer`.

---

## Feature: Rubric calibration / soften (0.39.0) — branch `feature/rubric-soften`

> A fair everyday contract should be able to read "balanced", not always "several points to review". Per-type calibration + a signature-blank prompt fix. Guardrail: predatory/out-of-scope still escalate.

### Backend
- [x] `rubric.py`: `TYPE_OPTIONAL_COMPONENTS` + `TYPE_BENIGN_FLAGS` (`simple_nda`, `release`) + `relax_for_type(components, detected_type)` (missing-optional -> not_applicable; drop benign flags; new list).
- [x] `nodes.py` score node: apply `relax_for_type`, return the relaxed components (so write/display agrees with the score).
- [x] `prompts.py` evaluator: do not flag `unfilled_blank` for signature-line blanks (only a substantive blank); mark a clause a type does not need as `not_applicable`, not `missing` (NDA/release liability + payment).

### Validation
- [x] `smoke_ai_agreements` green (no regression).
- [x] Re-validated in subscription mode: clean NDA + release moved `several_points_to_review` -> `few_things_to_clarify` (scores 71->78, 57->73); predatory SaaS still `seek_professional_help` (score 20, guardrail held). They reach "a few things to clarify", not "looks_balanced" (remaining gap: broad `vague_scope`, outside scope).

### Docs
- [x] BRD + SPEC (per-type calibration) + CHANGELOG 0.39.0 + project_context + backend README + `test_contracts_data.py` VALIDATION update.

---

## Feature: Italian test coverage + locale-aware eval runner + stored results (0.40.0) — branch `feature/rubric-soften`

> Until now only the English path (plus a Bulgarian-input/English-report doc) was tested. Add an Italian set run with an Italian report so the Italian writer path is exercised end to end, make the runner locale-aware, and store + analyse both EN and IT results in a committed markdown artifact. Test-coverage only, no product behavior change, no migration.

### Test fixtures
- [x] `TestContract` gained a `locale` field (default `"en"`); the contract text's own language is independent of the report locale.
- [x] `scripts/test_contracts_data.py`: 5 Italian entries (`locale="it"`) mirroring the key cases: `12_IT_Freelance` (fair), `13_IT_OneSided` (predatory), `14_IT_NDA` (clean, relax_for_type), `15_IT_NotAContract` (fattura -> declines), `16_IT_Employment` (out-of-scope, escalates). Docstring updated. Italian text is Latin-1 only, so Helvetica renders it (no Unicode font needed; only the Bulgarian one needs that).
- [x] Generated all 14 PDFs into `assets/Documents/Agreements/`.

### Runner
- [x] `scripts/eval_test_contracts.py`: invokes the graph with each contract's own `locale` (not a hardcoded `"en"`); added `--locale en|it` and `--md PATH`; writes a markdown report (a summary table + per-contract detail) quoting headline/summary verbatim in the run locale (so the Italian rows prove Italian output).

### Validation (live, subscription mode)
- [x] Evaluated all 14 fixtures (9 EN + 5 IT) through the real graph; the Italian writer path produces idiomatic Italian output (the IT NDA reached `looks_balanced`, the first fixture to hit the top band); the decline (15) and escalation (13, 16) paths work in Italian. Results stored in `assets/Documents/Agreements/EVALUATION_RESULTS.md` and summarised in the `test_contracts_data.py` VALIDATION block. Recorded the run-to-run variance (the clean EN NDA drifted few_things -> several_points) and the conservative read of "IP on full payment" (12). (Subscription CLI is slow on the long Italian docs, so the per-call timeout was raised for the run; the prod 120s cap is correct for api mode.)

### Docs
- [x] SPEC (validation approach: locale-aware runner, EN+IT, stored artifact) + backend README (the locale-aware runner) + CHANGELOG 0.40.0 + `test_contracts_data.py` VALIDATION block + project_context (version + date).

---

## Feature: Decline-without-disclaimer + honest loading state (0.41.0) — branch `feature/rubric-soften`

> Two operator-spotted polish fixes on Understand and Sign. A non-contract decline read/interpreted nothing, so the appended legal-advice disclaimer was confusing; remove it on a decline. And the loading state's breathing skeleton lines read as stuck; rebuild it as an honest progress panel. No migration.

### Decline disclaimer
- [x] `contract_review` decline node returns an empty `not_legal_advice` (it interpreted nothing, so the line would mislead); the prompt comment + nodes docstring updated.
- [x] `EvaluationResult` decline branch never renders the disclaimer (so older stored declines read clean too).
- [x] `smoke_ai_agreements`: a decline now asserts NO disclaimer; the docstring wording moved from "always present" to "present on a reading, absent on a decline".
- [x] BRD + SPEC clarified (the disclaimer is on a real reading; a decline shows none).

### Loading state (`/design`)
- [x] `WorkingState` rebuilt: one clear caption (what is happening now) + a slim ink progress track that trickles forward with deceleration (never a fake exact percentage, holds near the end until the real result arrives). Driven by the real streamed phase where known (`activeStep`, the diagnostic), by a calm timer for the single-request scan. Cream/ink only, reduced-motion aware. No new strings.
- [x] `DiagnosticPage` passes both captions + `activeStep` from the real stream phase.
- [x] `tsc` green; `/design` Playwright visual loop on `/ai-agreements` during a scan at 1440 and 390 (auth-gated shoot), Rubric passes at both widths.

### Docs
- [x] CHANGELOG 0.41.0 + project_context (version + date).

---

## Feature: vague_scope calibration + decline copy acknowledges the charge (0.42.0) — branch `feature/scope-calibration-decline-copy`

> The two follow-ups left open after 0.41.0, now closed. The evaluator over-applied `vague_scope` (a reflexive vagueness flag held fair contracts at `few_things_to_clarify`); calibrate it so a clearly described everyday scope reads `clear` and a genuinely fair contract can reach `looks_balanced`. And the non-contract decline now acknowledges that a reading uses credits, so a paid non-contract read is not a surprise. No migration.

### vague_scope calibration (`/backend`)
- [x] `prompts.py` evaluator: judge the scope by whether the work/goods/service are identified clearly enough that the parties know what was agreed, not by detail; an ordinary scope (names the service or deliverables, or refers to a brief/quote/schedule) is `clear`; reserve `vague_scope` (and `worth_checking` on the scope) for a scope that is genuinely undefined, self-contradictory, or that leaves the core to a missing document. Guardrail unchanged (predatory/out-of-scope still escalate; the flag still fires when warranted).
- [x] BRD + SPEC updated (the reading flags only what materially matters; a fair contract can reach `looks_balanced`).

### Decline copy (`/copy` + `/it-writer`)
- [x] `prompts.py` `NOT_A_CONTRACT_MESSAGE` EN + IT reworded: conclusion first (not a contract, nothing to read), then a calm note that a reading uses credits once it runs even when the document is not a contract (no number, no euro price; true as the standing rule, the free taste aside), then the guidance to bring a real agreement. Gate-clean (EN + IT `check_client_output` issues []); IT idiomatic, no calques. BRD + SPEC updated.

### Validation
- [x] `smoke_ai_agreements` green (decline still declines + carries no disclaimer with the new copy).
- [x] Full 14-contract live re-run (subscription mode) regenerated `EVALUATION_RESULTS.md`: the calibration lifted three clean contracts (EN NDA, EN release, IT NDA) to `looks_balanced` and the IT freelance to `few_things`, while every predatory/out-of-scope contract still escalated and both invoices declined. VALIDATION block + CHANGELOG validation updated with the new bands.

### Docs
- [x] BRD + SPEC + backend README + CHANGELOG 0.42.0 + project_context (version + date) + `test_contracts_data.py` VALIDATION block.

---

## Feature: Annual subscription + account masthead redesign (0.43.0) — branch `feature/annual-subscription`

> Product Document v14 adds an annual plan beside the monthly one: three months free (pay 9, get 12, ~25% off, ~EUR 90/yr vs 120), the annual allowance a yearly pool (not a monthly reset). Plus the account page redesign so the ink masthead carries the plan summary instead of empty space. Source: Product Document v14. Migration: subscriptions.interval + two app_settings.

### Product doc
- [x] Make `Agorem_Product_Document_v14.docx` canonical: removed the superseded v12 + the "update for v12" intermediate; bumped "Product Document v12" citations to v14 (BRD source line, copy skill).

### Backend (`/backend` + `/db`)
- [ ] `config.py`: add `stripe_subscription_annual_price_id`.
- [ ] Migration: `subscriptions.interval` (text, default 'monthly'); seed `subscription_annual_price_cents` (default 9x monthly) + `subscription_annual_allowance_credits` (default 12x monthly) in `app_settings`. Down reverses.
- [ ] `Subscription` model: `interval` column.
- [ ] `credits_service.create_subscription_checkout(user_id, interval)`: pick the price id by interval (reject unknown), carry `metadata.interval`; `_activate_subscription` reads the interval -> sets `plan_credits` (monthly allowance vs annual pool) + `price_cents` + stores `interval`; the yearly-pool reset comes free (annual `invoice.paid` fires yearly). `list_packs` returns the annual price + allowance + months-free saving.
- [ ] Expose `interval` on the wallet/me subscription response (`credits_schemas` + `account` me). `subscribe` controller/route + schema take the optional `interval`.

### Frontend (`/design` + `/frontend`)
- [ ] **Account masthead redesign:** the ink header carries the plan summary (name, interval Monthly/Annual, allowance left + renew/pool, credits to spend) + the one action (Top up / Manage, or Subscribe). Fill the dark band; do not crowd (DESIGN.md one-idea + one-action).
- [ ] Subscribe flow offers **Monthly vs Annual** with the calm "save three months (about 25% off)" line; `useSubscribe(interval)`; the packs/offer hook reads the annual price + allowance.
- [ ] `/design` Playwright visual loop on `/account` at 1440 and 390 (auth-gated shoot, both monthly-active and no-plan states), Rubric passes at both widths. `tsc` + `vite build` green.

### Content (`/copy` + `/it-writer`)
- [ ] FAQ: add the annual saving ("an annual plan is three months free, about 25% off"). New i18n keys for the interval choice + plan summary + savings (EN + IT), gate-clean.

### QA + docs
- [x] `smoke_credits` extended: subscribe routes monthly vs annual price (+ rejects an unknown interval), and activation grants the 12000 yearly pool at the 8991 annual price. Migrations 0024 + 0025 apply + reverse cleanly; `test_credit_flow` still reconciles. Green.
- [x] CHANGELOG 0.43.0 + project_context + READMEs (backend + frontend).

## Feature: Activity labels + diagnostics CTA + plan switching + dunning (0.44.0) — branch `feature/account-billing-polish`

> Four account/billing improvements off the live account page. (1) the activity log names the product each spend paid for, localized; (2) the empty "Your diagnostics" invites running one; (3) monthly↔annual switching via the Stripe portal, mirrored by the webhook; (4) dunning polish. The annual Stripe test-mode Price was created for the operator (€89.91/yr on the existing product) and wired to `STRIPE_SUBSCRIPTION_ANNUAL_PRICE_ID`.

### Activity labels (`/db` + `/backend` + `/frontend` + `/copy` + `/it-writer`)
- [x] Migration 0026: add `credit_transactions.product_slug` (text, null); backfill existing spends (generic via `product_run_id`→`product_runs`→`products.slug`; AI Agreements via `contract_evaluations.credit_transaction_id` → literal `ai-agreements`). Down drops the column.
- [x] `credit.py`: add `product_slug` column. `spend(... , product_slug=None)` passes it to `add_transaction` (repo gains the param).
- [x] Record at spend in both callers: `products_service` passes `product.slug`; `ai_agreements_service` passes `"ai-agreements"`.
- [x] `list_transactions(user_id, locale, ...)` enriches each spend with `product_title` from the products registry (repo gets `get_products_content_by_slugs`); controller/route take `locale`; `TransactionOut` gains `product_slug` + `product_title`.
- [x] Frontend: `getTransactions(locale)`, `transactionSchema` gains `product_slug`/`product_title`, `Ledger.tsx` shows "Used · {title}" on spends; new i18n key for the labelled spend (EN + IT).

### Diagnostics CTA (`/frontend` + `/copy` + `/it-writer` + `/design`)
- [x] `YourDiagnostics` empty state: a short why-line + a button (`Link to /diagnostic`) instead of a dead "none yet". New i18n keys `account.diagnostics.emptyLede` + `account.diagnostics.start` (EN + IT).

### Plan switching (Stripe-native) (`/backend`)
- [x] Enable `subscription_update` in the Stripe billing portal config (both prices on the product; proration) so "Manage plan" offers switch + card + cancel.
- [x] Webhook `customer.subscription.updated`: read `items.data[0].price.id`, map to interval, update `interval`/`plan_credits`/`price_cents` (unknown price id → leave as-is). `update_subscription_state` gains optional plan fields. The prorated `invoice.paid` resets the allowance to the new plan.

### Dunning polish (`/backend` + `/frontend`)
- [x] Webhook handles `invoice.payment_failed` → mark `past_due` (idempotent on `event.id`). Masthead past-due copy made a clear update-card path (already routes to the portal).

### QA + docs
- [x] `smoke_credits` extended: a synthetic `customer.subscription.updated` carrying the annual price switches a monthly sub to annual (interval/plan_credits/price updated); `invoice.payment_failed` marks past_due. `test_credit_flow` still reconciles. tsc + vite build green. `/design` loop on `/account` at 1440/390.
- [x] CHANGELOG 0.44.0 + project_context + READMEs. (Merged via PR #15. DEPLOY.md updated with the live portal-switch config + the new webhook events.)

## Feature: Pricing pass, monthly allowance bump + annual clarity (0.45.0) — branch `feature/pricing-allowance-bump`

> After a `/finance` unit-economics analysis, two operator-approved levers + the annual-clarity fix. Prices unchanged; allowances bumped. New `/finance` skill added.

- [x] New `/finance` skill (`.claude/skills/finance/SKILL.md`): worst-case-margin pricing analyst, grounded in app_settings + token caps + the model price card (never the €0 subscription-mode ledger); registered in CLAUDE.md.
- [x] Migration `0027`: `subscription_allowance_credits` 1000 → 1200, `subscription_annual_allowance_credits` 12000 → 14400 (= 12x; annual stays three months free). Down restores. Up/down verified.
- [x] Frontend: `PlanCard` annual detail uses `subscription_annual_allowance_credits` (was the monthly one); `plan.choose.annualDetail` template → "for the year" (EN + IT). Stripe Product description corrected to 1,200 / 14,400.
- [x] Tests made allowance-agnostic: `test_credit_flow` + `smoke_credits` read the configured allowance and derive expected balances (robust to future price changes). Both green.
- [x] BRD + SPEC current-behavior numbers updated (1000 → 1200, 12000 → 14400). CHANGELOG 0.45.0 + project_context + backend README (migration head).
- [x] `/finance` skill gained the **usage-cadence** principle (daily tools cheap enough to use daily within the allowance; occasional/high-stakes can be higher) and now reads + maintains a new **`FINANCES.md`** (the financial canon at repo root: per-product cost/price/margin/cadence/uses-per-month + the why behind each price + a measure-before-launch checklist). CLAUDE.md's pricing principle points to it.
- [x] Migration `0028`: content generator `products.pricing.credits` 50 -> 20 (a daily tool; ~60 runs/month within the allowance). AI Agreements stays 80 (occasional). `smoke_products` made price-agnostic (reads the catalog price). Up/down verified; green.
- [x] DEPLOY.md: added the "confirm real `api`-mode product costs before production (we test together)" prerequisite. CHANGELOG 0.45.0 + project_context + backend README (head 0028) updated.
- [ ] Measure-first before launch: confirm each new product's worst case via a heaviest `CLAUDE_AUTH_MODE=api` run before it ships, and flip FINANCES.md to "measured". (AI Agreements measured 2026-06-10.)

## Feature: Account & catalogue UX (0.46.0) — branch `feature/pricing-allowance-bump` (stacked on the pricing pass)

> Operator-reported (2026-06-09): four account/catalogue refinements, all on the current branch (folds into PR #16). BRD + SPEC updated first (Matching, Products, My Products, List Pagination, Diagnostic, Credits). Decisions: defer product filtering (the diagnostic is the finder; revisit ~12+ products); pagination via the shared `LoadMore` (grids use a larger `GRID_PAGE_SIZE = 12` batch, row lists keep `PAGE_SIZE = 5`). No DB migration (all reads / query-params / strings).

### Matching empty-state fork + invite (`/backend` + `/frontend` + `/copy` + `/it-writer` + `/design`)
- [ ] Backend: `MatchingRepository.has_completed_diagnostic(user_id)`; `MatchingService.has_diagnostic(...)`; `AccountMatchesResponse` gains `has_diagnostic` (controller computes it only when products is empty); `matching_controller` sets it.
- [ ] Frontend: `accountMatchesSchema` gains `has_diagnostic`; `MatchesBlock` (account context) renders three states: grid / honest "nothing fits yet" (has_diagnostic) / single invite + Start CTA (no diagnostic). Report context unchanged. New i18n `matches.account.inviteTitle` + `matches.account.inviteBody` (Start reuses `cta.diagnostic`).

### Diagnostic re-run cadence in the account (`/frontend` + `/copy` + `/it-writer`)
- [ ] `YourDiagnostics`: when it has items, a quiet "refresh every 14 days" line + a re-run link to `/diagnostic`; when empty, the panel hides (the matches invite is the single CTA). New i18n `account.diagnostics.rerunHint` + `account.diagnostics.rerun`.

### Activity label: drop the bare "Used" (`/copy` + `/it-writer`)
- [ ] i18n: `credits.ledger.spentOn` → "{{product}}" (product name alone, EN + IT); `credits.ledger.kind.spend` fallback → "Credits used" / "Crediti usati" (no bare "Used"). No code change in `Ledger.tsx` beyond the strings.

### Catalogue pagination (`/backend` + `/frontend`)
- [ ] Backend: `ProductsRepository.list_active_products(*, limit, offset)` (fetch `limit+1`); `ProductsService.list_products(*, locale, limit, offset) → (items, has_more)`; controller threads `has_more`; route adds `limit`/`offset` (default 12, 1..50 / >=0); `ProductsResponse` gains `has_more`.
- [ ] Frontend: `productsResponseSchema` gains `has_more`; `getProducts(locale, limit, offset)`; `useProducts` → `useInfiniteQuery` (GRID_PAGE_SIZE); `ProductsPage` flattens pages + renders `LoadMore`. `GRID_PAGE_SIZE = 12` added to `shared/lib/pagination.ts`.

### Account "products you have used" pagination (`/backend` + `/frontend`)
- [ ] Backend: `AccountService.my_products(user, locale, *, limit, offset) → (items, has_more)` (Python slice of the bounded grouped set); `AccountProductsResponse` gains `has_more`; controller + route add `limit`/`offset` (default 12).
- [ ] Frontend: `usedProductsResponseSchema` gains `has_more`; `getUsedProducts(locale, limit, offset)`; `useUsedProducts` → `useInfiniteQuery`; `YourProducts` flattens pages + renders `LoadMore`.

### QA + docs
- [x] `smoke_matching` extended (no-diagnostic owner → has_diagnostic false; ran-but-no-fit owner → true; matched-product check made price-agnostic) + `smoke_products` extended (catalogue page cap + has_more); `smoke_credits` green. tsc + vite build green; `/design` loop on `/account` (no-diagnostic + active states) and `/products` at 1440/390.
- [ ] CHANGELOG 0.46.0 + project_context + READMEs; folds into PR #16.

### Deferred (recorded, not built)
- [ ] Product filtering: deferred until the catalogue is large (~12+ products), built then on the products' operator-authored fit facets (BRD Products Open Questions, resolved 2026-06-09).

## Feature: Diagnostic redesign + nav + product-doc cleanup (0.47.0) — branch `feature/pricing-allowance-bump` (stacked)

> Design + docs pass (no backend logic, no migration). The diagnostic reads as a conversation, the header loses "How it works", and the product-document citations are consolidated to v14.

- [x] Diagnostic: removed the visible count (no question number, no total, no 7-segment spine, no big numeral); intro lede "Seven short questions" -> "A short conversation"; each question stage alternates cream/black (the Home rhythm) via a full-bleed `Section` keyed on the internal question index; calm "In your words" eyebrow. `Conversation` + `DiagnosticPage` rewritten. New `Textarea` `ink` tone for the black stages. i18n: removed `diagnostic.progress`, added `diagnostic.interview.kicker` (EN + IT).
- [x] Header: removed the "How it works" nav link (and the now-dead nav scaffolding); wordmark-left + controls-right, matching the spec's minimal-nav intent.
- [x] Product Document: consolidated every live "Product Doc v8/v12/v13" citation to v14 (BRD decisions table + `vocabulary.py` comment), plus Brand Book v6 -> v7 and Website Spec v9 -> v10; history left intact. Memory saved.
- [x] BRD + SPEC: diagnostic "no count shown + conversational + cream/black stages" recorded. CHANGELOG 0.47.0 + project_context + frontend README.
- [x] Verified: `tsc` + `vite build` green; i18n dash-clean + EN/IT parity; `/design` loop on the diagnostic (intro + cream question + warm-black question) at 1440/390 on the prod build.

## Feature: Account band rhythm (0.48.0) — branch `feature/pricing-allowance-bump` (stacked)

> Operator (2026-06-09): the account should rotate cream/black per section like Home (e.g. Activity black). Because DESIGN.md forbids inverting a card, this is a cards-to-bands restructure, not a recolour. Frontend only, no migration, no new strings.
- [x] Converted the account to full-bleed alternating `Section` bands: ink masthead -> cream (plan/top-up action when relevant + "products that now fit you") -> warm-black **Activity** -> cream ("products you have used") -> warm-black "your diagnostics" (when any) -> footer continues the final black. Card-grids stay cream (no inverted cards); list sections are the black bands. Activity is the reliable separator so the rhythm holds in every state.
- [x] `Ledger` / `YourDiagnostics` / `MatchesBlock`(account) / `YourProducts` render bare (no outer Card); `Ledger` / `YourDiagnostics` / `LoadMore` gained a `dark` form; expanded report on a dark band renders as a cream `DocumentSheet`. `AccountPage` orchestrates the Sections + visibility (plan/topup, has-diagnostics).
- [x] `tsc` + `vite build` green; `/design` loop on `/account` (active, no-plan, no-diagnostic) at 1440/390 passed the DESIGN.md Rubric. CHANGELOG 0.48.0 + project_context + BRD/SPEC + frontend README.

## Content generator removed (0.58.0) — branch `feature/remove-content-generator`

> Operator (2026-06-11): kill the content generator product entirely (the idea is not being built), remove all its code so nothing dead lingers. Keep the shared products framework (AI Agreements is a registry product in it). Discussed + approved the testing approach first: keep the generic run-engine smoke forever via a transient fake product.
- [x] Migration `0029_remove_content_generator`: delete the row outright (its `product_runs` first to clear the `RESTRICT` FK, then the row; `user_product_match` cascades; `credit_transactions.product_slug` labels kept; downgrade re-seeds best-effort). Historical `0008`/`0015`/`0016`/`0028` left untouched.
- [x] Deleted `app/agents/content_generator/` (the whole graph dir); gutted `products_handlers.py` to `HANDLERS = {}` (removed the import, `ContentGenInput`, `_run_content_generator`, and the entry) + cleaned the now-unused imports; generic `products_service.py` comment de-content-gen'd.
- [x] Frontend: removed `ContentGlyph` + its slug map entry (`icons.tsx`); removed the six `products.fields.*` / `products.platform.*` i18n keys from EN and IT in lockstep; replaced the content-generator design-shoot mocks (`shoot-account.mjs`).
- [x] Smokes: rewrote `smoke_products` to seed a transient fake product + register an offline fake handler (full charge/run/refund/sweep coverage, zero residue); repointed `smoke_matching` (positive-fit fixture) and `smoke_admin` (product lookup) to AI Agreements. The matching vocabulary keeps `content_creation` (general capability, no live product behind it).
- [x] Docs swept: BRD, SPEC, FINANCES, ARCHITECTURE, CLAUDE.md, DEPLOY, READMEs, project_context, CHANGELOG. Backend imports clean; frontend build green; smokes green; zero content-generator references in code or live docs.

## Feature: Operator Leads simplification (0.64.0) — branch `feature/simplify-leads`

> Founder feedback (2026-06-14, while testing): the Leads panel is an over-built sales CRM. Strip it to a client list (grouped by email) where each finished diagnostic carries just the answers, the report, a simple contacted yes/no, and one editable notes box. Remove the status pipeline, the verdict shown in the admin view, the contact channel, the follow-up date, and the last-reviewed stamp; notes go from append-only multi-row to a single editable box. Verdict stays in `diagnostic_sessions` (matching + client report); only its admin surface is removed. BRD + SPEC updated first.

### Database (`/db`)
- [x] Migration `0031_simplify_leads`: on `leads` DROP `status`, `channel_used`, `contacted_at`, `next_action`, `next_action_at`, `last_reviewed_at` (+ CHECK `leads_status_valid` + `leads_channel_used_valid`, indexes `ix_leads_status` + `ix_leads_next_action_at`); ADD `contacted` boolean not null default false; ADD `notes` text null.
- [x] In the same migration, FOLD existing notes into `leads.notes` (concatenate each lead's `lead_notes` bodies oldest-first) BEFORE dropping the `lead_notes` table; then DROP `lead_notes`.
- [x] Down migration: best-effort reverse (re-add the dropped `leads` columns + recreate `lead_notes`; cannot re-split the folded notes). Verify up + down on local DB; smokes green against a fresh `alembic upgrade head`.

### Backend (`/backend`)
- [x] `db/models/lead.py`: `Lead` = id, session_id (unique FK cascade), `contacted` bool, `notes` text, timestamps; remove `LEAD_STATUSES`/`LEAD_CHANNELS`, the six dropped columns, their CHECK constraints + indexes. Delete the `LeadNote` model. Update `db/models/__init__.py`.
- [x] `admin_repository.list_leads`: select `status='completed'` sessions with an email (COALESCE session.email, linked user's email), group case-insensitively by email, one client per group with inline per-diagnostic summaries, ordered by latest_at desc, `offset`/`limit` + `has_more`. Drop the status/verdict/channel filters + keyset cursor.
- [x] `admin_repository`: `get_lead_detail` returns session content + `contacted` + `notes` (no verdict/status/channel/follow-up, no prior-diagnostics); `get_or_create_lead` seeds `contacted=false`; `update_lead` writes `contacted`/`notes`. Delete `add_note`, `list_notes`, `list_prior_diagnostics`.
- [x] `admin_service`: `list_leads` (grouping), `get_lead_detail` (slimmed), `update_lead` ({contacted?, notes?}, `sanitize_text` notes + cap ~4000), keep `delete_lead`. Remove `add_note`. Keep `_business_label` deriver.
- [x] `admin_schemas`: `ClientSummary` {email, latest_at, diagnostic_count, contacted_count, business_label, diagnostics:[{session_id, created_at, contacted, business_label}]}, `ClientsListResponse` {clients, has_more}; slim `LeadSessionView` (no verdict); `LeadDetailResponse` {session, contacted, notes}; `LeadPatch` {contacted?: bool, notes?: str (cap 4000)}. Remove `LeadStatus`/`LeadChannel`/`NextAction`/`LeadSummary`/`LeadObject`/`LeadNoteObject`/`PriorDiagnostic`/`NoteCreate`.
- [x] `admin_controller` + `admin_routes`: GET `/leads` (limit/offset, no filters), GET `/leads/{session_id}`, PATCH `/leads/{session_id}` {contacted?, notes?}, DELETE `/leads/{session_id}`. REMOVE POST `/leads/{session_id}/notes` and the status/verdict/channel query params.

### Frontend (`/frontend` + `/design`)
- [x] `features/admin/schemas/admin.ts`: `clientSummary` + `clientsList` + slimmed `leadDetail` (session + contacted + notes); remove the status/verdict/channel/follow-up/lead_notes shapes.
- [x] `adminApi` + `useAdmin`: `getLeads` (offset/limit), `getLead`, `patchLead` {contacted?, notes?}, `deleteLead`; remove `addLeadNote`.
- [x] `AdminLeadsPage` redesign (run the `/design` Playwright loop at 1440 + 390 against the DESIGN.md Rubric): a client list grouped by email (email, latest date, business snippet, "X diagnostics, Y contacted"); expand a client to its diagnostics; open a diagnostic to the answers + report + a Contacted yes/no toggle + a single editable notes box (debounced save) + erase. Remove the STATUS/CHANNEL/VERDICT maps, the status/verdict filters, and the follow-up form.

### Copy (`/copy`)
- [x] English admin labels for the new controls (calm voice, no dashes). No `/it-writer` (the `/admin` chrome is single-language English; lead content stays verbatim in its locale).

### QA (`/qa`)
- [x] Update `scripts/smoke_admin.py`: list groups by email + shows only completed-with-email; detail has no verdict/status; PATCH {contacted, notes} toggles + edits; notes sanitised + length-capped; the removed POST `/notes` endpoint is gone; per-diagnostic delete still works; operator guard (401/403/200 + revocation) intact.

### Docs
- [x] CHANGELOG 0.64.0 + project_context (version + migration head `0031`) + `backend/README` (endpoints + migration) + `frontend/README` (admin leads description); mark these tasks done.


## Fix: dark-mode email rendering (0.65.0) — branch `fix/email-dark-mode`

> Founder feedback (2026-06-14): the transactional emails render perfectly on desktop Gmail (light) but the Gmail mobile app force-inverts the cream/ink brand into muddy colours. Cause: the email declared no colour scheme. Chosen fix: declare colour-scheme support + an intentional dark variant (the brand's dark half).
- [x] `core/email_layout.py`: add `color-scheme`/`supported-color-schemes` meta + a `<head>` `<style>` `@media (prefers-color-scheme: dark)` block overriding surfaces/type by class (inline styles stay the light default); add the em-* classes to the shell + builders; dark = ink surface, cream type, the code box/button flip to cream panels.
- [x] Verified by rendering the real email HTML at light + dark in Chromium (agreement + sign-in-code emails); import + the email-touching smokes (auth, security, agreements, ai_agreements) pass.
- [ ] Confirm on the Gmail iOS app with a real test send (the one client that cannot be verified from a local render).
- [x] CHANGELOG 0.65.0 + project_context + backend README.

## Feature: Drop self-serve plan switching + show the two credit buckets (0.66.0) — branch `feature/drop-plan-switching`

> Founder feedback (2026-06-14): mid-subscription monthly↔annual switching (our scheduled in-account switch and Stripe's portal switch together) produced confusing proration (a ~€170 monthly→annual preview in the portal, an artifact of mixing both paths). Decision: keep annual, but pick the interval at signup; change it later by cancelling and resubscribing. Also surface the wallet's two buckets (allowance resets, purchased persists) on the account masthead, since the spendable total alone hid the distinction.

### Frontend
- [x] `AccountHeader`: break the spendable total into two lines, the resetting allowance + reset date and the purchased credits kept; render the previously-unused `plan.active.purchased` string (now `{{credits}}`, locale-formatted).
- [x] `PlanCard`: remove the active-plan "Change your plan" switch card (+ `useSwitchInterval`, `switchPlan`, the now-unused `formatDate`); an active/past-due plan renders nothing. Keep the no-plan monthly/annual choice + Subscribe.
- [x] Remove `useSwitchInterval` hook, `switchInterval` API call, `switchIntervalResponseSchema`.
- [x] Rename "Manage plan" → "Manage billing" (EN + IT); remove the `plan.switch.*` i18n strings (EN + IT).
- [x] `/design` Playwright loop on `/account` at 1440 + 390 (active + no-plan): two-bucket breakdown reads clean, switch card gone, "Manage billing" fits. `tsc` clean.
- [x] Move the no-plan subscribe chooser into the ink masthead (`PlanChooser`; `ChoiceToggle` gains an `inverse` tone); delete the cream `PlanCard`; move the subscribe-return handler to the always-mounted `AccountPage`; remove the orphaned `plan.none.lede` (EN + IT). `/design` loop green at 1440 + 390 (no-plan + annual + active); `tsc` clean.

### Backend
- [x] Remove `POST /api/credits/subscription/switch` (route + controller `switch_interval` + service `switch_subscription_interval`).
- [x] Remove the Stripe schedule helpers (`schedule_interval_switch`, `pending_switch_price_id`, `cancel_scheduled_switch`) + their orphaned private helpers in `stripe_client.py`; keep cancel + portal + checkout + webhook verify.
- [x] Remove `SwitchIntervalRequest`/`SwitchIntervalResponse` schemas. Keep the webhook `customer.subscription.updated` re-map (still valid for a Stripe-side price change). Import check passes.
- [x] `smoke_credits`: remove the in-account-switch block; the webhook-sync test stays. All credits checks pass.

### Stripe / ops
- [x] Disable "Customers can switch plans" in the Stripe Customer Portal (test mode); same in live mode at launch (DEPLOY §2d already documents this).
- [x] Reset the tangled test subscription (release schedule + cancel in Stripe; sync the local DB to canceled + clear leftover allowance, keep purchased credits).

### Docs
- [x] BRD (Core Functionality + Success Criteria + Constraints), SPEC (§1 flow, plan-switch bullet, edge case, webhook handler, API list), DEPLOY (§2b note + §2d), CHANGELOG 0.66.0, project_context (version + date), backend + frontend README.

## Feature: Profile, Consent & Privacy (GDPR) (0.67.0) — branch `feature/profile-consent-privacy`

### Database
- [x] Migration `0032_profile_consent`: add `terms_accepted_at`, `terms_version`, `marketing_opt_in`, `marketing_opt_in_at`, `deleted_at` to `users`. Applied, at head.

### Backend
- [x] `User` model: the five new columns; `config.terms_version`.
- [x] Consent at creation: `verify_login_code` + the diagnostic verify require `terms_accepted` for a new account (422 `consent_required`); `get_or_create_user` stamps consent + marketing only on insert (returning logins never overwrite).
- [x] `PATCH /api/account/me` (name / locale / marketing / consent backfill) + `DELETE /api/account/me` (erase: cancel sub, delete diagnostics, anonymise the user; keep financial + signed agreements). `me` returns `marketing_opt_in` + `profile_complete`.
- [x] `smoke_auth` extended (consent required, marketing recorded, `profile_complete`, PATCH edit + `extra=forbid`, DELETE then 401 + email frees up); diagnostic + auth-touching smokes send consent. All smokes + credit flow green.

### Frontend
- [x] `Checkbox` primitive + reusable `ConsentFields` (required Terms+Privacy with linked legal pages + optional marketing).
- [x] Consent at the login name step and the diagnostic verify step.
- [x] `ProfileModal` (completion gate, with a Sign out escape) + `AccountSettings` (edit name/language/marketing + delete account) on the account; schema/api/hooks for profile update + delete.
- [x] Real legal pages: `LegalPage` + `legalContent.ts` (Terms / Privacy / AUP, EN + IT) at `/legal/{terms|privacy|acceptable-use}`; footer updated; placeholder removed.
- [x] `/design` loop green at 1440 + 390 (profile modal, settings card, legal pages); `tsc` clean.

### Copy
- [x] EN + IT strings (consent, profile, settings, legal); legal documents drafted + reviewed by a multi-agent workflow (zero banned dashes, EN/IT parity, grounded in the real stack).

### Docs
- [x] BRD (new feature + auth constraint update), SPEC (new feature), CHANGELOG 0.67.0, project_context (version), backend + frontend README.

## Feature: Activity ledger clarity + subscription lifecycle (planned) — branch `feature/activity-staging-flagged-toast`

> SPEC: Plans, Credits & Usage. Make the activity log read as the whole account history: relabel operator/seed grants, and record subscription started / renewed / canceled / payment-failed with monthly-vs-annual on each row. Migration numbers are provisional; `/db` finalizes (head is `0033_info_contact`).

### Database
- [x] Migration `0034_subscription_ledger`: widen `credit_transactions.kind` CHECK to add `subscription_started`, `subscription_renewed`, `subscription_canceled`, `subscription_payment_failed` and drop `subscription_grant`; backfill existing `subscription_grant` rows → `subscription_renewed`; add nullable `interval` text column CHECK (`monthly`|`annual`). `kind='adjustment'` unchanged. Down reverses (collapse the four back to `subscription_grant`, drop `interval`).

### Backend
- [x] `credit.py` model: update the `kind` CHECK to the new set; add the `interval` column.
- [x] `credits_service` `checkout.session.completed` (subscription) → write a `subscription_started` row (`bucket='allowance'`, `credits_delta = plan_credits - allowance_before`, `amount_cents` = first invoice, `interval`).
- [x] `credits_service` `invoice.paid` → write a `subscription_renewed` row (`interval` + `amount_cents`), idempotent on `invoice.id`; first activation invoice absorbed by the started row.
- [x] `credits_service` `customer.subscription.updated`/`.deleted` → on transition into `canceled`, write ONE `subscription_canceled` informational row (`credits_delta=0`, `interval`); guard against the `.updated`/`.deleted` pair + re-delivery writing two.
- [x] `credits_service` `invoice.payment_failed` → write ONE `subscription_payment_failed` informational row (`credits_delta=0`, `interval`), idempotent on `invoice.id`.
- [x] `GET /api/credits/transactions` + schema: include `interval` on subscription rows.
- [x] Admin analytics: revenue = `SUM(amount_cents)` over `kind IN ('topup','subscription_started','subscription_renewed')`; `revenue_subscriptions_cents` is the two subscription kinds.

### Frontend
- [x] Credits Zod schema: extend the `kind` enum + add optional `interval`.
- [x] `Ledger.tsx`: render euro on `subscription_started`/`subscription_renewed`, label monthly vs annual from `interval`, and show no credit figure on `subscription_canceled`/`subscription_payment_failed`.

### Copy
- [x] `/copy` (EN) then `/it-writer` (IT): new i18n keys for the four subscription kinds; relabel `adjustment` → "Credits granted"; ensure the annual case never reads "Monthly credits" / "Crediti mensili". EN/IT key parity, dash-free.

### Tests
- [x] Extend `scripts/test_credit_flow.py`: assert started/renewed/canceled/payment_failed rows + `interval`, idempotency (re-delivered invoice/cancel writes no extra row), annual vs monthly labelling source, and that the reconcile invariant (`SUM(credits_delta) == allowance + purchased`) still holds with the zero-credit rows.

## Feature: Product staging / visibility (draft / coming soon / live) — SHIPPED 0.71.0, lifecycle SUPERSEDED by 0.72.0

> SPEC: Products + Matching + AI Agreements. A per-product `status` gated by environment so a product can be built in dev, shown as "Coming soon" in production, and only run when `live`. Enforced server-side on every run path.
> **Superseded 2026-06-16 (0.72.0):** the environment gating below is replaced by the operator-managed lifecycle (see the next section). The server-side enforcement, the `status`/`runnable` response fields, the matching `live`-only pool, and the AI Agreements own-path check all carry forward; only the control axis changes (operator/beta-identity, not dev-vs-prod).

### Database
- [x] Migration `0035_product_status`: add `products.status` text NOT NULL `server_default 'live'` CHECK (`draft`|`coming_soon`|`live`). Existing `ai-agreements` row stays `live`. Down drops the column.

### Backend
- [x] `product.py` model: add `status`.
- [x] `products_repository`: filter by environment (`settings.is_production`) — prod: `is_active AND status != 'draft'`; dev: `is_active`.
- [x] `products_service`: expose `status` + derived `runnable` in list/detail responses; `run()` hard-blocks non-live in prod BEFORE charge (404 for `draft`, `409 product_not_live` for `coming_soon`); dev allows any visible product.
- [x] `matching_repository`: restrict the recommendation pool to `is_active AND status='live'` (the recompute triggers skip non-live products).
- [x] `ai_agreements_service.scan`: add its OWN live-check on the `ai-agreements` product `status` before upload work + charge (it bypasses `products_service.run`).

### Frontend
- [x] Products Zod schema: add `status` + `runnable`.
- [x] `ProductCard`: render a `coming_soon` product as a dimmed, non-link card with a "Coming soon" badge (reuse `common.comingSoon`).
- [x] `ProductDetailPage`: when not `runnable`, replace the run form with a calm coming-soon note.
- [x] AI Agreements scan panel: handle `409 product_not_live` with the calm coming-soon message.

### Copy
- [x] Reuse `common.comingSoon`; any new microcopy via `/copy` + `/it-writer`.

### Tests
- [x] Smoke (env-aware): a `draft` is 404 in prod / visible in dev; a `coming_soon` is visible + non-runnable in prod (`409`, no charge) + runnable in dev; a `live` product runs. Matching never recommends a non-live product. AI Agreements scan is blocked (no charge) when the product is non-live in prod.

## Feature: Operator-managed product lifecycle (0.72.0) — branch `feature/product-lifecycle-admin`

> SPEC: Products + Operator Dashboard. Evolve the 0.71.0 env-gated status into an operator-managed lifecycle (draft / coming soon / beta / live / maintenance) controlled at runtime from `/admin`, with a beta tester email allowlist and operator-written client-visible coming-soon / maintenance messages. The operator can run any product in any status (charged to his own credits); every run is always paid (status gates access, never price). Also: outbound mail sender `hello@` → `no-reply@`.

### Database
- [x] Migration `0037_product_lifecycle`: widen `products.status` CHECK to add `beta` + `maintenance`; add `beta_emails` jsonb NOT NULL `default '[]'`; add `lifecycle_messages` jsonb NOT NULL `default '{}'`. Down: collapse `beta`→`coming_soon` and `maintenance`→`live`, restore the 0035 CHECK, drop the two columns.
- [x] `product.py` model: update the CHECK to the 5 values; add `beta_emails` + `lifecycle_messages` columns.

### Backend (run-gating rework — identity, not environment)
- [x] `products_service`: replace `_is_production`/`_runnable(product)` with identity-based gating — `_is_operator(email)` (config allowlist), `_runnable(product, email)` (operator→any; `live`→all; `beta`→email in `beta_emails`; else false). Drop the env axis.
- [x] `products_repository`: replace `include_drafts` (env) with operator-awareness — operator sees all incl. `draft`; others see `is_active AND status != 'draft'`.
- [x] `products_routes`/`controller`/`service`: thread the optional caller into list + detail via `get_optional_identity`; `run()` blocks non-runnable BEFORE charge (`404` draft for non-operator, `409 product_not_live` for coming_soon/beta-non-tester, `409 product_maintenance` for maintenance).
- [x] `products_service`: detail response gains `notice` (locale-resolved coming-soon/maintenance message, or null when runnable); summary keeps `status`+`runnable`.
- [x] `ai_agreements_service._ensure_runnable(user)`: rework to the same identity+status gate (operator/`live`/`beta`-by-email), reading the `ai-agreements` product `status`+`beta_emails`; `409 product_maintenance` for maintenance. Repo: extend the product-status read to also return `beta_emails`.
- [x] `products_schemas`: add `notice` to detail; status enum stays a string (5 values).

### Backend (admin Products panel)
- [x] `admin_repository`: `list_products()` (all products + `run_count` via `product_runs` count + `beta_count`); `get_product_by_slug()`; `update_product_lifecycle(slug, …)` (status/beta_emails/lifecycle_messages, flush).
- [x] `admin_service`: list/detail/update product lifecycle — normalise `beta_emails` (lowercase/trim/dedupe, cap 50, validate), sanitise + de-dash messages (≤500), validate status; 404 unknown slug.
- [x] `admin_controller` + `admin_routes`: `GET /api/admin/products`, `GET /api/admin/products/{slug}`, `PATCH /api/admin/products/{slug}` (operator guard + rate limit, mirroring the grant-credits slice).
- [x] `admin_schemas`: `AdminProductSummary`, `AdminProductDetail`, `AdminProductUpdateRequest` (`extra="forbid"`, all optional, ≥1 required), responses.

### Frontend (admin Products panel)
- [x] Admin Zod schemas: product summary / detail / update request.
- [x] `adminApi` + `useAdmin`: `adminKeys.products` / `.product(slug)`; list query, detail query, update mutation (invalidate + toast).
- [x] Nav: add `{ to: '/admin/products', label: 'Products' }`; routes `/admin/products` + `/admin/products/:slug` (lazy).
- [x] `AdminProductsPage`: list every product with a status badge, price, tester count, run count; link to detail.
- [x] `AdminProductDetailPage`: status `Select` (5 options), beta-emails editor, coming-soon + maintenance message fields (EN + IT), Save (PATCH); an "Open / test this product" link to `/products/:slug`; a hint to Recompute after toggling `live`.

### Frontend (client-facing states)
- [x] Products Zod: add `notice` to detail.
- [x] `ProductCard`: label by status — coming_soon/beta → "Coming soon"; maintenance → "Temporarily paused".
- [x] `ProductDetailPage`: when not runnable, show `notice ?? t(status==='maintenance' ? 'products.maintenance.body' : 'products.comingSoon.body')`; distinct maintenance treatment.
- [x] AI Agreements page: fetch the product detail up front; when not runnable show the `notice`/coming-soon/maintenance state instead of the upload form; keep the `409` toast as a safety net (add `product_maintenance`).

### Copy (EN + IT)
- [x] `/copy`: generic `products.maintenance.body` + `aiagreements.scan.maintenance` + `common.maintenance` (calm, no dashes, no hype, answer-first); confirm coming-soon strings still fit beta.
- [x] `/it-writer`: native Italian counterparts; EN/IT parity.

### Config / ops
- [x] Outbound mail sender `hello@agorem.app` → `no-reply@agorem.app` (`config.py`, `.env.example`, `DEPLOY.md`); inbound stays `contact@`.

### Tests / Design
- [x] Smoke (`smoke_products` + `smoke_ai_agreements` + a new admin-products check): operator runs any status (charged); a non-tester is blocked on `beta` (`409`, no charge) while a tester runs; `coming_soon`/`maintenance` blocked (no charge), `maintenance` returns `product_maintenance` + the reason; `draft` 404 for a non-operator, visible+runnable for the operator; matching never recommends non-live; the admin PATCH validates status/emails/messages and de-dashes. Reconcile invariant + all 13 smokes green.
- [x] `/design` Playwright loop at 1440 + 390 for the new admin Products list + detail, and the client coming-soon / maintenance states.

### Docs
- [x] BRD, SPEC, todo, CHANGELOG 0.72.0, project_context, backend/README + frontend/README.

## Feature: Flagged diagnostic findable in /admin (planned) — branch `feature/activity-staging-flagged-toast`

> SPEC: The Diagnostic + Operator Dashboard. Persist a queryable moderation flag, make the flagged-alert email honest, and surface flagged sessions in `/admin` (marker + filter + deep link). The verdict stays hidden.

### Database
- [x] Migration `0036_diagnostic_moderation_flag`: add `diagnostic_sessions.moderation_flag` text null CHECK (`illegal`) + partial index `ix_diagnostic_sessions_flagged` WHERE `moderation_flag IS NOT NULL`. Down drops both.

### Backend
- [x] `diagnostic` model + repository: set `moderation_flag='illegal'` on the flagged finalize path (do NOT overload `verdict`).
- [x] `diagnostic_emails.send_flagged_alert`: reconcile the copy (content not in the email but reviewable in the dashboard; names the session reference) via `/copy`; decide whether it stays EN-only (operator chrome).
- [x] `admin_repository`/`admin_service` `list_leads`: add per-diagnostic `flagged` + per-client `flagged_count` + a `?flagged=true` filter; `get_lead_detail` returns `flagged`. Verdict stays hidden.
- [x] `admin_schemas`: add `flagged` / `flagged_count` fields.

### Frontend
- [x] Admin Zod schemas: add `flagged` / `flagged_count`.
- [x] `AdminLeadsPage`: a flagged marker on the offending diagnostic + a flagged filter toggle.
- [x] New deep-link route `/admin/leads/:sessionId` that opens the session via the existing detail endpoint (so the alert's reference is clickable).

### Tests
- [x] Smoke: an illegal-flagged session sets `moderation_flag`, appears with the flagged marker, `?flagged` narrows the list, detail returns `flagged`, and `/admin/leads/:sessionId` resolves; verdict is never exposed in any admin response.

## Feature: Toast double-fire fix (planned) — branch `feature/activity-staging-flagged-toast`

> SPEC: Plans, Credits & Usage (edge case). Stripe-return confirmation toasts must fire exactly once. Dev-only impact (React StrictMode); production build unaffected.

### Frontend
- [x] Add a `useRef` run-once guard to the `?subscribe` effect in `AccountPage.tsx` and the `?topup` effect in `WalletCard.tsx`; keep the `setSearchParams(..., { replace: true })` param clear but do not rely on it for de-duplication.

## Feature: Site Announcement & Maintenance Mode (0.73.0) — branch `feature/site-announcement-maintenance`

> SPEC: Site Announcement & Maintenance Mode. Two operator-managed, runtime, site-wide states (no .env, no deploy): a dismissible announcement bar and an enforced maintenance mode (blocking modal + server 503 on spend/write paths, operator-exempt). Stored in app_settings; rides on GET /api/site/config + a new admin GET/PATCH /api/admin/site.

### Database
- [x] Migration `0038_site_settings`: seed two `app_settings` rows `site_announcement` + `site_maintenance` = `{"active":false,"message":{"en":null,"it":null}}` (idempotent `on_conflict_do_nothing`). Down deletes both. No schema change.

### Backend (public read)
- [x] `pages_schemas`: extend `SiteConfigResponse` with `is_operator: bool`, `announcement {active, message:{en,it}}`, `maintenance {active, message:{en,it}}`.
- [x] `pages_service` + `pages_dependencies`: inject a repo/session so `get_site_config` reads the two `app_settings` rows; compute `is_operator` from a passed email.
- [x] `pages_routes` + `pages_controller`: thread `get_optional_identity` into `GET /api/site/config` (email -> is_operator).

### Backend (enforcement)
- [x] `core/maintenance.py`: `MaintenanceException` (503, `service_under_maintenance`); a short-TTL cached `is_maintenance_active()` reader (mirror `core/llm_budget._load_guard_from_db`: ~15s cache, own session, fail-open); `require_app_available` dependency (operator-exempt via `get_optional_identity` + `admin_email_list`).
- [x] Add `require_app_available` to the spend/write routes ONLY: products run; ai-agreements scan/sign/send; agreements sign; diagnostic start/answer/verify; credits topup/subscribe. Leave auth, webhook, portal, all GETs, diagnostic wish, and `/api/admin/*` untouched.

### Backend (operator write)
- [x] `admin_repository.set_setting(key, value)`: `pg_insert(...).on_conflict_do_update` upsert + flush.
- [x] `admin_service`: `get_site_settings()` (read the two rows) + `update_site_settings(data)` (toggle active, merge message sides via `_clean_message` (sanitize + dedash), re-check ≤500 post-dedash, `set_setting`).
- [x] `admin_controller` + `admin_routes`: `GET /api/admin/site` + `PATCH /api/admin/site` (operator-guarded, rate-limited).
- [x] `admin_schemas`: `SiteMessage`, `SiteMessagePatch`, `SiteSettingsResponse`, `SiteSettingsUpdateRequest` (`extra="forbid"`, ≥1 field).

### Frontend (shell)
- [x] `pages` Zod `siteConfigSchema`: add `is_operator` + `announcement` + `maintenance`.
- [x] `useSiteConfig`: shorter `staleTime` + periodic refetch so a toggle reaches open tabs; a `useSiteStatus` hook exposing `{ announcement, maintenance, isOperator }`.
- [x] `AnnouncementBanner` (in `AppLayout`, before `Header`): dismissible top bar, message resolved to current language with a translated default, dismissal in `localStorage` keyed to the message hash; never on `/admin`.
- [x] `MaintenanceModal` (in `AppLayout`, `createPortal`, z above all): full-screen blocking modal when `maintenance.active && !isOperator && pathname !== '/login'`; resolved message or translated default; never on `/admin`/`/login`/for the operator.

### Frontend (admin Site settings)
- [x] Admin Zod: site settings response + update schemas; `adminApi` `getSiteSettings`/`updateSiteSettings` + `adminKeys.site()`; `useSiteSettings`/`useUpdateSiteSettings` hooks (invalidate + toast).
- [x] `AdminSettingsPage`: a new "Site" Card section: announcement toggle + EN/IT message, maintenance toggle + EN/IT message, Save.

### Copy (EN + IT)
- [x] `/copy`: default `maintenance.body` + `announcement` fallback + any modal/banner chrome strings (calm, no dashes, answer-first); `/it-writer` native Italian; EN/IT parity.

### Tests / Design
- [x] Smoke `smoke_maintenance` (or extend `smoke_pages` + `smoke_admin`): site config carries the flags + is_operator; admin PATCH toggles + de-dashes + clears; a non-operator spend call returns 503 during maintenance with no charge while the operator passes; auth/webhook/portal/GET/wish stay open; cached reader propagates. Reconcile + all smokes green.
- [x] `/design` Playwright loop at 1440 + 390: the announcement bar + the maintenance modal + the admin Site section.

### Docs
- [x] BRD, SPEC, todo, CHANGELOG 0.73.0, project_context, backend/README + frontend/README.

## Feature: Operator diagnostic exemption (0.74.0) — branch `feature/product-feedback-and-reports`

> SPEC: The Diagnostic §1a/§5. The allowlisted operator (by his authenticated email, `is_operator_email`) is exempt from the diagnostic reuse limits, for testing: the 14-day rerun cooldown and the per-email/day report cap. Keyed off the signed-in user record (not a typed email), so it cannot be spoofed; the global AI-spend ceiling still applies; no normal-client path changes.

### Backend
- [x] `diagnostic_service.start()`: before the cooldown query, `if is_operator_email(current_user.email): skip` the cooldown gate entirely (always a fresh interview). Email comes from the authenticated user record.
- [x] Verify-time report cap: `if is_operator_email(email): skip reserve_report_slot` (no slot consumed, never re-served).

### Tests
- [x] Extend `smoke_diagnostic`: an operator email starts back-to-back diagnostics with no cooldown and no per-day cap; a normal user still hits both (unchanged).

## Feature: Product Feedback & Problem Reports (0.74.0) — branch `feature/product-feedback-and-reports`

> SPEC: Product Feedback & Problem Reports + Operator Dashboard. One combined feature, two client doorways (a post-3-uses feedback prompt, an always-available "Report a problem"), surfaced to the operator as a `/admin` inbox with an unviewed badge + mark-viewed, plus operator-tunable threshold + per-kind email toggles. New `product_feedback` table; no AI, no spend.

### Database
- [x] Migration after head `0038_site_settings`: create `product_feedback` (id uuid pk, user_id fk users on delete cascade, product_id fk products null on delete set null, product_slug text not null, kind text check `('feedback','problem')`, useful bool null, message text not null, viewed bool not null default false, viewed_at timestamptz null, created_at, updated_at).
- [x] Indexes: `ix_product_feedback_created (created_at desc)`; partial `ix_product_feedback_unviewed (created_at desc) WHERE viewed=false`; `ix_product_feedback_user_product (user_id, product_id)`.
- [x] Seed two `app_settings` rows idempotently (`on_conflict_do_nothing`): `feedback_prompt_threshold` = 3, `feedback_email_notify` = `{"feedback":true,"problem":true}`. Down drops the table + deletes the two rows.
- [x] `ProductFeedback` SQLAlchemy model (`db/models/`), `@fileoverview`, `Mapped[]`, CHECK on kind.

### Backend (client write)
- [x] New `features/feedback/` (routes/controller/service/repository/schemas/dependencies), each `@fileoverview`.
- [x] `POST /api/feedback` (`get_current_identity`): body `{ product_slug, kind, useful?, message }` (`extra="forbid"`). Resolve slug → product (404 unknown); `sanitize_text` + cap ≤2000 (empty-after-sanitise → 422); `useful` only with `kind='feedback'` (else 422); **no de-dash, no AI**.
- [x] Feedback dedupe: a second `kind='feedback'` for the same `(user, product)` → 409 `ConflictException`; `problem` unlimited.
- [x] Best-effort operator email via `core/email.py` to `admin_email_list[0]` when `feedback_email_notify[kind]` is on; an email failure is logged, never fails the 201.
- [x] Per-user rate limit on `POST /api/feedback` (a few/hour); add to the Security rate-limit table. NOT maintenance-guarded (no `require_app_available`).

### Backend (should-prompt + admin)
- [x] Fold `should_prompt_feedback: bool` into the products run response and the ai-agreements scan response: `count_succeeded_uses(user_id, slug) >= threshold AND NOT feedback_exists(user_id, product_id, kind='feedback')` (reuse the My Products union; `feedback_exists` = cheap EXISTS).
- [x] `GET /api/admin/feedback?limit=&offset=&kind=&unviewed=` → `{ items:[{ id, kind, product_slug, product_title, client_email, useful, message, viewed, created_at }], unviewed_count, has_more }` (newest first; `product_title` by slug, EN; `client_email` from users).
- [x] `PATCH /api/admin/feedback/{id}` `{ viewed }` → set `viewed` (+ `viewed_at` when true, null when false); 404 unknown id.
- [x] Extend `GET/PATCH /api/admin/site` schemas + service to also carry `feedback_prompt_threshold` (int 1..50) + `feedback_email_notify` (`{feedback?,problem?}` merge) — one settings surface; read via `get_int_setting`/`get_setting`, write via `set_setting`.

### Frontend (client)
- [x] `features/feedback/` Zod schema + `api` + `hooks` (mutation invalidates relevant keys + `toast`).
- [x] `FeedbackModal`: shown after a successful run when `should_prompt_feedback` and not locally dismissed (localStorage flag per slug); optional "Was this useful?" yes/no + textarea; submit `POST /api/feedback` (kind=feedback); dismiss sets the local flag.
- [x] `ReportProblem` link + modal on the product surface (ProductDetailPage + AI Agreements page), available any time; submit `POST /api/feedback` (kind=problem).
- [x] Add `should_prompt_feedback` to the products run + ai-agreements scan Zod response schemas.

### Frontend (admin)
- [x] Admin Feedback inbox page/section (`/admin/feedback`): newest-first list, kind + unviewed filters, mark viewed / not-viewed control, Load-More pagination; admin Zod schemas + `adminApi` + hooks.
- [x] Unviewed-count badge on the admin nav Feedback entry (from `unviewed_count`).
- [x] Extend the admin settings form (`SiteControls`/`AdminSettingsPage`) with the feedback threshold input + the two per-kind email toggles (same `useSiteSettings`/`useUpdateSiteSettings`).

### Copy (EN + IT)
- [x] `/copy` EN for the FeedbackModal (title, useful yes/no, textarea placeholder, submit, dismiss, success toast), the ReportProblem modal (title, placeholder, submit, success toast), and any client confirmation; calm, answer-first, dash-free.
- [x] `/it-writer` native Italian counterparts; EN/IT key parity. Admin chrome stays English (not i18n).

### Design
- [x] `/design` Playwright loop at 1440 + 390 (EN + IT, dash-free): the FeedbackModal, the ReportProblem modal, and the admin Feedback inbox; pass the DESIGN.md Rubric.

### Tests
- [x] `smoke_feedback.py`: submit feedback/problem (sanitise, cap, `useful`-with-feedback-only → 422, unknown slug → 404, second feedback → 409); `should_prompt_feedback` flips at threshold and after a row exists; admin list + `unviewed_count` + mark viewed; email notify on/off (stubbed); not blocked during maintenance.
- [x] Extend an admin smoke for the `GET/PATCH /api/admin/site` feedback-knob round-trip. All smokes + credit flow green.

### Docs
- [x] BRD, SPEC, todo, CHANGELOG 0.74.0, project_context, backend/README + frontend/README.

## Feature: Feedback rework — manual links, no auto-prompt, abuse hardening (0.95.0) — branch `feature/feedback-manual-links`

> Operator decision 2026-06-20 (BRD + SPEC updated). REMOVE the automatic after-3-uses feedback prompt end to end (it imposed a per-product implementation tax: every product is "used" differently). Feedback becomes a manual link the client opens himself, sitting beside the existing "Report a problem" link on each individual product page; the `/products` catalogue is untouched. Drop the once-per-product limit; add a 24h exact-duplicate guard + a per-user daily rate cap. No table change, no new columns.

### Backend (removals — the 3-use auto-prompt machinery)
- [ ] Remove `should_prompt_feedback` from the product-run response: `products_schemas.py` (ProductRun response field), `products_service.py` (the `self._feedback.should_prompt_feedback(...)` call + `replace(...)`), `products_controller.py` (the mapping).
- [ ] Remove `should_prompt_feedback` from the AI Agreements scan response: `ai_agreements_schemas.py` + `ai_agreements_service.py` (the same `should_prompt` compute, ~lines 218-227).
- [ ] Remove `should_prompt_feedback(...)`, `_count_succeeded_uses(...)`, and `DEFAULT_PROMPT_THRESHOLD` from `feedback_repository.py`.
- [ ] Remove the `feedback_prompt_threshold` admin surface: `_FEEDBACK_THRESHOLD_KEY` + its get/set in `admin_service.py`; the `feedback_prompt_threshold` fields in `admin_schemas.py` (settings-read default 3, update field `ge=1/le=50`, and the at-least-one-field guard that referenced it).

### Backend (additions / changes)
- [ ] Drop the once-per-product 409 check (`feedback_exists`) for `kind='feedback'` in `feedback_service.submit`.
- [ ] Add `recent_duplicate(user_id, product_id, kind, message, within=24h) -> ProductFeedback | None` to `feedback_repository.py`.
- [ ] In `feedback_service.submit` (both kinds): before persisting, if `recent_duplicate(...)` returns a row, return success referencing the existing row (idempotent, create nothing). Keep sanitise/cap/`useful`-guard/404 ordering.
- [ ] Add `RATE_LIMIT_FEEDBACK_DAILY = "20/day"` to `core/rate_limit.py`; keep `RATE_LIMIT_FEEDBACK = "10/hour"`.
- [ ] Stack both `@limiter.limit(RATE_LIMIT_FEEDBACK)` and `@limiter.limit(RATE_LIMIT_FEEDBACK_DAILY)` on `POST /api/feedback` in `feedback_routes.py`.

### Frontend (removals)
- [ ] Remove the auto-open trigger (`if (res.should_prompt_feedback && !isFeedbackDismissed(...)) setFeedbackOpen(true)`) from `ProductDetailPage.tsx` and `AiAgreementsPage.tsx`.
- [ ] Remove the `should_prompt_feedback` Zod field from `products.ts` and `aiAgreements.ts`.
- [ ] Delete `features/feedback/lib/dismissal.ts` (`isFeedbackDismissed`/`dismissFeedback`) and its uses; `FeedbackModal.close()` no longer calls `dismissFeedback`.
- [ ] Remove the `feedback_prompt_threshold` control from `SiteControls.tsx` + its Zod field in `features/admin/schemas/admin.ts`.

### Frontend (manual links on each product page, signed-in only)
- [ ] `ProductDetailPage.tsx` (generic products): render quiet "Share feedback" + "Report a problem" links (both modals already imported), passing the page's `slug`; show only when authenticated.
- [ ] `AiAgreementsPage.tsx` (Understand and Sign): same two quiet links, passing `UNDERSTAND_AND_SIGN_SLUG`; show only when authenticated.
- [ ] `KnowledgeAssistantPage.tsx` (KA owner page, currently has NEITHER): import + wire both `FeedbackModal` + `ReportProblemModal`; render the two quiet links with the KA slug; show only when authenticated.
- [ ] Do NOT touch `ProductsPage` (the `/products` catalogue carries no link).

### Database
- [ ] (/db decides) optional cleanup migration: drop or leave inert the `feedback_prompt_threshold` `app_settings` row. No table change, no new columns. No migration required by the feature itself except this optional cleanup.

### Copy
- [ ] `/copy` EN for the new "Share feedback" link label (calm, dash-free); "Report a problem" label already exists; existing modal copy unchanged.

### Validation
- [ ] Submit unchanged for: 401 signed-out, kind∈{feedback,problem}, message sanitised + 1..2000 (422 empty/over), `useful` only with `kind='feedback'` (422 otherwise), unknown slug 404.
- [ ] New: identical (user, product, kind, message) within 24h → one row (idempotent success); per-user 10/hour + 20/day enforced.

### Edge Cases
- [ ] Same feedback text twice within a day → one row (the 24h guard).
- [ ] Signed-out visitor on a product page → neither link rendered.
- [ ] Catalogue page → never shows the links.
- [ ] Product page renders both links even if the client has not used the product (no use-count anymore).

### Tests
- [ ] Update `scripts/smoke_feedback.py`: drop the `should_prompt_feedback`/threshold/once-per-product (409) assertions; add the 24h exact-duplicate idempotency check; assert valid submit still works + both rate-limit decorators present. Offline (FakeClaudeClient, no AI/spend).
- [ ] Re-run the touched smokes (feedback/products/ai_agreements/admin) + `tsc --noEmit` + `vite build` green.

### Docs
- [ ] CHANGELOG 0.95.0, project_context (version + status + date), backend/README + frontend/README; BRD + SPEC already updated.
- [ ] `/reviewer` before merge.

## Feature: Transactional & Lifecycle Emails (0.75.0)

### Backend (welcome email — auth feature)
- [x] `auth_repository.get_or_create_user` returns `(User, created: bool)` by capturing the `pg_insert(...).on_conflict_do_nothing` `rowcount` (1 = inserted); update the single caller (`auth_service._login`).
- [x] `credits_service.ensure_free_pass` returns `int` (credits granted this call; 0 if the wallet pass was already granted); thread it up through `auth_service._grant_free_taste` (returns the int).
- [x] `auth_service._login`: compute `is_new = existing is None and created`; when `is_new`, send the welcome email best-effort (wrapped so it never blocks login), passing `to=user.email, name, locale=user.locale, free_credits=granted, diagnostic_url=f"{frontend_origin}/diagnostic"`.
- [x] New welcome sender `auth_emails.send_welcome_email`: branded shell, EN + IT (gender-neutral "Ti diamo il benvenuto"), answer-first; states account ready + the free credits (number when >0) + a link to begin the free diagnostic.

### Backend (payment + lifecycle emails — credits feature)
- [x] New `features/credits/credits_emails.py`: senders for subscription started, renewed, cancellation-scheduled, ended, top-up succeeded, payment failed. Branded shell, EN + IT, answer-first, **credits + dates only, never euro prices**; EN/IT month-name map so dates render as words (no hyphenated ISO). `@fileoverview`.
- [x] `credits_repository.get_user(user_id) -> User | None` (select the shared `User` model; no auth-feature import, no cycle).
- [x] Hook each webhook handler on its success path AFTER the savepoint (skip on `duplicate`/`ignored`), best-effort via `_notify_user` (wrapped, never raises into the webhook):
  - [x] `_credit_topup` → top-up email (`credits_added` = grant, `balance_after` from the `_post` return).
  - [x] `_activate_subscription` → started email (`interval`, `plan_credits`).
  - [x] `_reset_allowance_from_invoice` (non-create path only) → renewed email (`interval`, `plan_credits`, `period_end`).
  - [x] `_sync_subscription_state` → cancellation-scheduled email on `cancel_at_period_end` false→true while active (`period_end`); ended email on the transition into `canceled`.
  - [x] `_mark_past_due_from_invoice` → payment-failed email (`account_url = f"{frontend_origin}/account"`), once per failed invoice.

### Copy (EN + IT)
- [x] EN for every new subject + body (welcome + the 6 payment/lifecycle emails); calm, answer-first (Pyramid, lead with the new value not a restatement of the subject), dash-free, hype-free, no euro price.
- [x] Native Italian counterparts (informal "tu", consistent with "la diagnosi"); EN/IT parity across both email modules; lint clean (zero dashes).

### Operator (no code — Stripe Dashboard)
- [x] Documented the Stripe Dashboard toggles (customer emails: successful payments + refunds; subscription settings: finalized invoices + receipts) in backend/README + handed to the operator; verify in Test mode, then Live.

### Tests
- [x] `smoke_account_emails.py`: captures at the `send_email` boundary (real HTML); brand-new account → one welcome (with the free-credit figure), returning login → none; each webhook handler → exactly one matching email on first processing, none on a duplicate; create-invoice skip; cancellation-scheduled vs ended split; payment-failed once per invoice; every rendered body dash-free; raising send never breaks login/webhook. Full smoke suite (15) green.

### Docs
- [x] BRD, SPEC, todo, CHANGELOG 0.75.0, project_context, backend/README (the new email modules + the Stripe-receipts note).

## Feature: Checkout Localization (0.76.0)

### Backend
- [x] `stripe_client.create_checkout_session` + `create_subscription_checkout` take a `locale` (default `auto`) and pass it as the Stripe Checkout session `locale`; add `set_customer_locale(customer_id, locale)` (best-effort).
- [x] `credits_service.create_subscription_checkout` + `create_topup` accept `locale`, pass it to Stripe, and freeze it into the Checkout metadata; on subscription activation, best-effort set the customer's `preferred_locales` from `metadata.locale` (en/it) so recurring invoices + receipts are localized.
- [x] `credits_controller` (subscribe + topup) + `credits_routes` (`/subscribe`, `/topup`) resolve the owner's locale via the `get_locale` dependency (locale cookie) and thread it through. No frontend change (the cookie rides on the request).

### Tests / Docs
- [x] `smoke_credits` extended: subscribe + top-up pass the chosen locale to the Checkout page and freeze it in metadata; the activation webhook sets the Stripe customer's locale. `test_credit_flow` + the full suite stay green.
- [x] BRD (Localization surfaces), SPEC (Plans/Credits System Logic), CHANGELOG 0.76.0, project_context, backend/README.

## Feature: Credit clarity — ended-plan state + in-context product balance (0.78.0) — branch `feature/credits-clarity-account-product`

> SPEC: Plans, Credits & Usage. Two display-only clarity gaps, no behavior change. Credit-spend policy confirmed by the operator 2026-06-17: purchased credits stay spendable after cancellation (subscribe-first governs buying, not using). The cancellation emails (scheduled + ended) already exist and are wired; a missing email locally is the Stripe webhook not being forwarded (`stripe listen`), not a code bug — no email work in this feature.

### Frontend — Gap A (account ended-plan state)
- [x] `AccountHeader.tsx`: derive an `ended` flag (`status === 'canceled'`) alongside `active`/`pastDue`.
- [x] Render an ended **plan strip** (ink) instead of the never-subscribed `PlanChooser` when `ended`: a calm `plan.ended.title` (or `titleNoDate`) using `current_period_end`, `plan.ended.body` (subscription credits stopped, purchased credits stay spendable), the big spendable number kept, and the re-subscribe chooser below.
- [x] `PlanChooser` gained a `showIntro` prop (default true); the ended strip renders `<PlanChooser showIntro={false} />` so it supplies its own heading rather than the generic `plan.none`.

### Frontend — Gap B (in-context balance on a product page)
- [x] New `ProductBalanceNote` (`features/credits/components/`): reads the existing `useWallet` query and renders a muted line (have · cost · reset), reset clause only when `subscription.status==='active'` with an `allowance_period_end`; returns null until the wallet loads; optional `className`.
- [x] `ProductDetailPage.tsx`: `{isSignedIn && <ProductBalanceNote cost={p.cost_credits} className="mt-3" />}` under the cost row.
- [x] `AiAgreementsPage.tsx` ScanStep: the cost row wrapped in a `space-y-2` div with `<ProductBalanceNote cost={costCredits} />` beneath the CostChip (only reached when signed in).

### Copy (EN + IT)
- [x] `/copy` EN: `plan.ended.title` / `titleNoDate` / `body` and `products.balance.line` / `withReset`; answer-first, calm, dash-free, no euro price; made interval-neutral ("subscription credits", "More credits arrive on") so an annual subscriber is never mislabelled "monthly".
- [x] `/it-writer` native Italian counterparts; EN/IT key parity (tsc enforces `typeof en`); lint clean (no dashes, no calques).

### Design
- [x] `/design` Playwright loop at 1440 + 390 (EN + IT): the account ended state and both product-balance surfaces (generic product + Understand and Sign scan); passes the DESIGN.md Rubric. New committed shoot `frontend/scripts/shoot-credits-clarity.mjs` (API-intercept, mocks a canceled + an active wallet).

### Fixed (post-review, operator-reported)
- [x] The active masthead now always states when the monthly credits reset: the reset date falls back to the subscription's `current_period_end` when the wallet's `allowance_period_end` is unset (AccountHeader + ProductBalanceNote), and the allowance line drops the redundant "this month"/"this year" (`plan.active.allowance(Year)`, EN + IT) so it reads "1,200 credits left · Resets 17 July 2026". Re-shot the active masthead (EN + IT, 1440/390) to confirm.

### Tests / Docs
- [x] Frontend type-check + build green (`tsc` + `vite build`); no backend code change (no new endpoint, no migration), so backend smokes unaffected.
- [x] BRD, SPEC, todo, CHANGELOG 0.78.0, project_context, frontend/README. `/reviewer` APPROVE (0 blockers, 0 warnings).

## Feature: Model C — subscription-gated credit usage (0.79.0) — branch `feature/model-c-subscription-gated`

> SPEC: Plans, Credits & Usage. Using any credits requires the subscription to grant spend (active/past_due, or the pre-subscription free taste); on cancellation credits are preserved but FROZEN (never destroyed), unfreezing on resubscribe. Operator-decided 2026-06-17 against Model A (keep usable) and Model B (Splice-style expire). Pre-launch only (changes terms). No schema change for the gate.

### Backend
- [x] `credits_service.spend()`: after `lock_wallet`, before the floor check, loads `get_subscription_by_user` and enforces the access gate via `grants_spend` (no subscription row = free taste, or status `active`/`past_due`). A frozen wallet with balance > 0 raises `PaymentException("subscription_inactive", code="subscription_inactive")`; the short case raises `insufficient_credits` (both codes explicit). `adjust`/`refund`/webhook crediting are not gated.
- [x] Module-level `grants_spend(sub)` helper reused by spend() and the controller's wallet read (no drift).
- [x] `WalletResponse` gained `usable_credits: int` (= spendable when `grants_spend` else 0); computed in `credits_controller.wallet()`. `spendable_credits` stays the raw held total.

### Frontend
- [x] `useCredits.ts`: `grantsAccess(wallet)` (`subscription == null || status active/past_due`); `gateFor` → `canRun = grantsAccess && spendable >= cost`, `needs = isActive ? 'topup' : 'subscribe'`. `usable_credits` mirrored in `walletSchema`. RunGate + page consumers unchanged.
- [x] Pre-cancel notice: the active-state "Manage billing" button opens a `ConfirmModal` (`plan.manageNotice.*`) before `portal.mutate()`; the past-due "Update card" button is not gated. (Implemented as `plan.manageNotice.*`, a billing-portal heads-up that names the cancel consequence.)
- [x] Account masthead copy reflects Model C: `plan.ended.body` (frozen-but-safe), `plan.active.endsOn` (+ freeze caveat), `plan.active.purchased` simplified (dropped "yours to keep"). Big spendable number still shows the held total.
- [x] Point-of-purchase disclosure: PlanChooser (`plan.offer.disclosure`) + WalletCard (`credits.topup.disclosure`).

### Copy (EN + IT)
- [x] `/copy` EN then `/it-writer` IT: `plan.ended.body`, `plan.active.purchased`, `plan.active.endsOn`, `plan.manageNotice.*`, `plan.offer.disclosure`, `credits.topup.disclosure`. Dash-free, no euro price; "yours to keep"/"sempre tuoi" removed. (`plan.pastDue.body` left as-is: past_due keeps access, so no freeze caveat; `credits.gate.subscribe.body` already accurate.)
- [x] Legal: `legalContent.ts` Terms "Credits and payment" (EN + IT) states using any credits needs an active subscription and purchased credits are preserved-but-frozen on cancellation. (Privacy's delete-forfeits-credits text stays accurate.)
- [x] FAQ migration `0042_info_model_c`: updates `what-does-it-cost` (EN + IT) and inserts a new `credits-on-cancel` entry at sort_order 3 (others shift down); reversible. Applied + verified.
- [x] Emails (`credits_emails.py`): `send_subscription_ended_email` + `send_subscription_canceled_scheduled_email` + `send_topup_email` reworded (credits frozen-but-safe, usable while subscribed), EN + IT. Welcome free-taste copy unchanged (free taste is exempt).

### Design
- [x] `/design` Playwright loop at 1440 + 390 (EN + IT): the ended account state, the pre-cancel modal, the top-up disclosure, and the frozen-user product gate (subscribe, not run); passes the Rubric. New committed shoot `frontend/scripts/shoot-model-c.mjs`.

### Tests / Docs
- [x] `test_credit_flow` gained Model C assertions: frozen wallet → `subscription_inactive` + credits preserved; `usable_credits` = 0 when frozen; resubscribe unfreezes spend; `usable_credits` == spendable once active. Full smoke suite (credits/ai_agreements/products/matching/admin/feedback/diagnostic/account_emails) + `tsc` + `vite build` green.
- [x] BRD, SPEC, todo, CHANGELOG 0.79.0, project_context (DB head 0042), backend/README + frontend/README, FINANCES.md (Model A/B/C decision recorded). `/reviewer` before merge.

## Feature: Run gate — three clean one-button states (0.94.0) — branch `feature/run-gate-states`

> SPEC: Credits & Wallet (client run gate). The unaffordable-product gate becomes three one-button states that each carry the owner to the account page (the single money surface), with minimal copy, splitting the `resubscribe` (canceled, frozen) case out from `subscribe`. Frontend only; the backend spend gate (`subscription_inactive` vs `insufficient_credits`) is unchanged.

### Frontend
- [ ] `useCredits.gateFor`: compute three-way `needs` (`topup` active+short, `resubscribe` frozen/canceled, `subscribe` never-subscribed or past_due); widen the `RunGate` type to include `resubscribe`
- [ ] `RunGate.tsx`: render the three states (one calm line + one button), each navigating to the account page (`subscribe`/`resubscribe` → `?subscribe=needed`, `topup` → `?topup=needed`)

### Copy
- [ ] Minimal gate strings (dash-free, no balance lecture): `credits.gate.{subscribe,topup,resubscribe}.{body,cta}`

### Validation
- [x] `tsc --noEmit` + `vite build` green; signed-out owners still see the sign-in CTA, not the gate
- [x] End-to-end gate simulation (`scripts/simulate_subscription_gate.py`, offline, no Claude tokens): the four owner journeys (free taste → Subscribe; free drained → Subscribe; subscribe → allowance drained → Top up; cancel → Resubscribe → resubscribe unfreezes) all pass, asserting the frontend `gateFor` and the backend 402 code agree at each step

## Feature: Operator Dashboard — Accounts view (0.85.0) — branch `feature/admin-accounts`

> SPEC: Operator Dashboard (Accounts). Point-in-time account-base metrics + a searchable, moderatable list of every account; relabels the windowed analytics "active clients" to "active in window". Read-only (block/unblock reuse the existing deactivate/reactivate); NO migration. Admin chrome is operator-internal English (plain literals, not the i18n layer).

### Backend
- [x] `admin_repository.account_metrics()`: five COUNTs — total_users (`deleted_at IS NULL AND is_operator=false`), active_subscriptions (those users with `subscriptions.status IN ('active','past_due')`), unsubscribed_users (those users with no active/past_due sub), blocked_accounts (`is_active=false AND deleted_at IS NULL`), deleted_accounts (`deleted_at IS NOT NULL`).
- [x] `admin_repository.list_accounts(search, status, limit, offset)`: non-deleted users (operator included, `is_operator` flagged) left-joined to their single subscription, `created_at` desc, each `{ user_id, email, name, subscription_status|none, is_active, is_operator, created_at, last_login_at }` + `has_more` (fetch limit+1). `search` = CITEXT `ILIKE %q%` on email, `%`/`_` escaped; `status` = all/active/blocked filter on is_active.
- [x] `admin_schemas`: `AccountMetricsResponse`, `AccountSummary`, `AccountsListResponse`.
- [x] `admin_service.account_metrics()` + `list_accounts(...)` (read-only; compose the repo; validate search/limit/offset).
- [x] `admin_controller` + `admin_routes`: `GET /api/admin/accounts/metrics` and `GET /api/admin/accounts?search=&status=&limit=&offset=`, both under `get_current_operator`, rate-limited like the other admin reads. Declare `/accounts/metrics` before any param route.

### Frontend
- [x] Admin Zod (`schemas/admin.ts`): `accountMetricsSchema`, `accountSummarySchema`, `accountsListSchema` (+ inferred types).
- [x] `adminApi`: `getAccountMetrics()`, `listAccounts(search, limit, offset)` + `adminKeys.accountMetrics()` / `adminKeys.accounts(params)`.
- [x] `useAdmin` hooks: `useAccountMetrics()`, `useAccounts(params)`.
- [x] `AdminAccountsPage` (`/admin/accounts`): five metric Figures up top, then a search input + an All/Active/Blocked `ChoiceToggle` filter + paginated account list (Load-More), each row showing email, name, subscription state, a blocked badge, joined/last-login; a Block / Unblock action per row reusing `useDeactivateUser`/`useReactivateUser` behind a confirm. The operator's own row is marked (Operator badge) and has no Block action.
- [x] Add the **Accounts** entry to the admin nav (`AdminLayout`) + the route in the router; lazy-load the page.
- [x] Relabel `AdminAnalyticsPage` "Active clients" Figure to "Active in window" (+ a one-line muted sub: period activity, not subscribers).

### Validation
- [x] `search` trimmed + capped ≤ 254, `%`/`_` escaped; `status` one of all/active/blocked (default all, else 422); `limit` 1..100 (default 25); `offset` ≥ 0; metrics endpoint takes no params.
- [x] Both endpoints 403 for a non-operator; block/unblock keep the existing guards (one of user_id/user_email; not self/operator → 422; unknown → 404).

### Edge Cases
- [x] Empty/unmatched search → empty list + `has_more=false`, no error.
- [x] A just-blocked account stays in the list (is_active=false, unblockable) + appears in blocked (and unsubscribed) counts; a just-deleted account leaves the list but stays in the deleted count.
- [x] `subscription_status='none'` for an account that never subscribed; metric cross-sections may overlap (blocked ⊆ unsubscribed), not a partition.

### QA
- [x] Extend `smoke_admin.py`: seed users (subscribed active/past_due, canceled, never-subscribed, blocked, deleted, operator); assert each metric count (operator counted); assert the list includes the operator's own row (flagged) + excludes deleted, the All/Active/Blocked filter narrows, search filters by email + escapes wildcards, pagination `has_more` works; assert deactivate flips is_active + bumps blocked_accounts, reactivate reverses it. All smokes green (41 admin checks pass).
- [ ] `/design` Playwright loop at 1440 + 390 on `/admin/accounts` (operator-internal): passes the DESIGN.md Rubric. (Deferred: the page is built entirely from already-graded admin primitives in the existing AdminLayout; run before any visual sign-off.)

## Feature: Cookie Notice (0.86.0) — branch `feature/cookie-notice`

> SPEC: Cookie Notice. A calm, dismissible, non-blocking bottom banner stating Agorem uses only essential cookies, no tracking, with a link to the Privacy Policy. Informational only (no accept/reject; only strictly-necessary cookies are set). Frontend-only; NO backend, endpoint, model, or migration; no stored consent.

### Frontend
- [x] `CookieNotice.tsx` (`features/pages/components/`): bottom-fixed dismissible banner mirroring `AnnouncementBanner` — `useState` seeded from `localStorage` (`agorem_cookie_notice_v1`), `framer-motion` fade-up, `prefers-reduced-motion`, `typeof localStorage` guard. "Got it" persists the version flag + hides; "Cookie details" links to `/legal/privacy`. Calm cream/ink, soft rounding, one action.
- [x] Mount `<CookieNotice />` once in `AppLayout` (public shell only, never `AdminLayout`).
- [x] i18n strings: `cookie.notice.body`, `cookie.notice.accept` ("Got it"), `cookie.notice.details` ("Cookie details"), `cookie.notice.label` (aria region). English, on-voice, dash-free.

### Validation
- [x] None (no input; single dismissal action).

### Edge Cases
- [x] `localStorage` blocked/unavailable → banner shows each visit, "Got it" is a no-op persistence, never errors (guarded `typeof localStorage`).
- [x] Never rendered on `/admin`; stacks with the announcement bar (top) and below the maintenance modal.
- [x] Bumping `agorem_cookie_notice_v1` re-shows the notice after a material cookie-policy change.

### QA
- [x] `tsc` + `vite build` green; `/copy` on the new strings (`hard_rules` gate ALL CLEAN, no dashes/hype).
- [ ] `/design` Playwright loop on the banner at 1440 + 390 (deferred: mirrors the `AnnouncementBanner` pattern + brand primitives; run before visual sign-off).

## Feature: Knowledge Assistant (0.87.0) — branch `feature/knowledge-assistant`

> **Status (0.87.0):** Backend, frontend, DB, finance, the offline smoke, AND the pre-merge passes (`/design`, `/copy`, `/security`, `/reviewer`) are DONE and green (`smoke_knowledge_assistant.py` all checks; neighbouring smokes green; `tsc` 0 + `vite build` green; migration verified up + down; DB head `0045`). The `/design` visual loop ran on both screens at 1440 + 390 (the public ask page now opens with a grounding serif title over a single calm transcript; the owner page is one lifted card with the source list in a `Disclosure` over flat hairline sections; the signed-out CTA is the primary button). `/security` + `/reviewer` closed a per-account caps race (the unused `FOR UPDATE` row lock is now wired so concurrent source-adds reserve the counters under it at charge time; settle/sweep release on failure), added the timing floor to the public `room_meta` GET, and removed the dead `owner_label` field. `/copy` found the strings already clean. **0.88.0 tuning:** the answer node is pinned to **temperature 0** (anti-hallucination); both charge points were **measured in `api` mode** and the prices confirmed (keep 5 cr/question + 1 cr per ~1,000 chars, FINANCES.md flipped to measured); the catalogue card now shows "5 credits" instead of "0" (migration `0046_ka_card_price`, display-only). **0.89.0 upload robustness + loading state:** `.docx` uploads fixed (detected by ZIP magic `PK\x03\x04`, not the unreliable 4096-byte head mime, then validated by python-docx); over-cap sources now refused with a "split it into smaller files" message instead of silent truncation (AI Agreements keeps truncate via a `reject_over_cap` flag at the extraction boundary, its smoke verified unchanged); the upload box states the limits upfront (5 MB, ~50,000 chars ≈ 25 pages); adding a source shows the shared `WorkingState` loading panel. `smoke_knowledge_assistant` (new docx-magic + over-cap-refused + truncate-preserved checks) + `smoke_ai_agreements` green; no migration (DB head `0046`). **Remaining before launch (need the operator):** promote the product `coming_soon` -> `live`, plus a dedicated copy/pricing pass for the card's fuller per-question + per-source wording.

> SPEC: Knowledge Assistant. The second product (Answer for me). The owner drops in info (PDF, DOCX, text) and gets ONE shareable hosted link that answers visitors' questions from that info only, in the asker's language, honestly declining when absent. Capped RAG: OpenAI `text-embedding-3-small` (1536-dim) + pgvector; Claude (Haiku) answers. One assistant per account. Optional rotatable room password. Two charge points (embed + per question, the owner pays). Anonymous ephemeral askers (content-free question rows). Feature key `knowledge_assistant`; graph `agents/knowledge_answer/`.

### Database (done — migration 0045, verified up + down)
- [x] Four models in `db/models/knowledge_assistant.py` (KnowledgeAssistant 1:1, KnowledgeSource, KnowledgeChunk Vector(1536), KnowledgeQuestion content-free) + registered in `models/__init__.py`.
- [x] Migration `0045_knowledge_assistant`: tables + HNSW `vector_cosine_ops` index + seed product (`coming_soon`, sort 2) + seed 20 app_settings (finance-approved). `CREATE EXTENSION IF NOT EXISTS vector`. Applied + reversed on local dev DB.
- [x] `/finance`: 5 cr/question (Haiku), 1 cr per 1000 chars embed; FINANCES.md updated; measure-before-launch item recorded.
- [x] `requirements.txt`: add `openai>=1.40`; pgvector reclassified runtime.

### Backend
- [x] `core/embeddings.py`: `guarded_embed(texts, *, feature, call_site)` → OpenAI `text-embedding-3-small`, batched, under `asyncio.wait_for`, reserved/settled via `llm_budget` (counts into the kill-switch + an `llm_usage` row, `model='text-embedding-3-small'`); a `FakeEmbeddings` (deterministic, hash-seeded) seam for offline smokes. Add the OpenAI embedding rate to `llm_budget`'s rate card.
- [x] `config.py`: add `openai_api_key`, `openai_embedding_model='text-embedding-3-small'`.
- [x] `core/uploads.py`: add `extract_document_text(data, *, kind)` — PDF (existing path) + DOCX (`python-magic` true-type + `python-docx` off-loop under a wall-clock cap); SVG/HTML/exe/images/spreadsheets/`.doc`/`.xlsx` refused; no-text refused.
- [x] `core/security.py`: a `room_pass` JWT purpose (`{assistant_id, pv, exp}`, TTL from settings) — mint + verify helpers.
- [x] `core/rate_limit.py`: add `RATE_LIMIT_KNOWLEDGE_ASK`, `RATE_LIMIT_KNOWLEDGE_UNLOCK`, `RATE_LIMIT_KNOWLEDGE_EMBED` tiers.
- [x] `agents/knowledge_answer/`: `state.py`, `prompts.py`, `nodes.py` (`route_after_retrieve` code; `answer` Claude Haiku grounded-only + asker-language + Pyramid + `hard_rules`; `decline` honest no-LLM), `graph.py` (compiled singleton). Pure nodes, no DB; retrieval injected by the service.
- [x] `features/knowledge_assistant/constants.py`: `KNOWLEDGE_ASSISTANT_SLUG = "knowledge-assistant"`.
- [x] `knowledge_assistant_schemas.py`: Pydantic v2, `extra="forbid"`, all caps (assistant/source/ask/unlock/password/room-meta shapes).
- [x] `knowledge_assistant_repository.py`: owner-scoped assistant/sources; lazy create-or-get; pgvector top-k retrieval (`embedding.cosine_distance`, filter assistant_id + distance ceiling); `count_questions_since` (cap); `list_stranded_*`; `purge_question_rows`; `lock_*` for the charge.
- [x] `knowledge_assistant_service.py`: chunking; embed sequencing (charge-then-embed-then-settle per source, incremental, credit-back on system failure); suggested-questions (Haiku, capped sample, bundled); ask sequencing (resolve token → room-pass gate → Turnstile → rate/cap → embed question + retrieve → charge owner → graph → settle; calm degrade on owner-frozen/cap; never store text); password set/clear + `password_version` bump; share-token mint/rotate (sha256); per-account caps; boot `sweep()` (stranded embed + question credit-back + content-free purge).
- [x] `knowledge_assistant_controller.py`: thin HTTP adapter; typed `AppException` (402/403/404/409/422); the calm `available:false` ask shape (not a 402 to a stranger).
- [x] `knowledge_assistant_routes.py`: owner routes (get/create, sources CRUD, password, link regenerate) under `get_current_user`; public routes (`GET /ask/{token}`, `POST /ask/{token}/unlock`, `POST /ask/{token}`) no auth, Turnstile-before-LLM, timing-floored; rate-limit decorators.
- [x] `knowledge_assistant_dependencies.py`: `get_knowledge_assistant_controller()` wiring repo → service (+ CreditsService) → controller on one session.
- [x] `main.py`: register the router + the boot sweep (in lifespan, guarded like the others).

### Frontend
- [x] `features/knowledge-assistant/` owner page (`/knowledge-assistant`): drop-in source surface (PDF/DOCX/text), source list (add/replace/remove with shown cost), suggested-questions preview, the shareable link (copy), the room-password control (set/change/clear), regenerate-link. API (`api/`), hooks (TanStack Query), Zod schemas, the dedicated route (lazy).
- [x] Public ask page (`/ask/:token`, standalone no-account layout, Agorem identity): room-meta fetch; password gate when required (unlock → hold room pass in memory); ask box + suggested questions; answer render (`react-markdown`, no `rehype-raw`); in-visit history held in browser only; calm "temporarily unavailable" state; invisible Turnstile per ask.
- [x] Router: public `/ask/:token` (outside the auth guard); `/knowledge-assistant` in the product routes; product card links.
- [x] Single exported slug const mirroring the backend.

### Design
- [x] `/design` Playwright loop on BOTH new surfaces (owner config + public ask) at 1440 + 390, graded against DESIGN.md (`frontend/scripts/shoot-knowledge-assistant.mjs`). Findings fixed: the empty ask state floated (added a grounding serif title + "You could ask" label); the asker chat turn was a right-aligned messenger bubble (now one calm transcript column); suggestion chips were full-pill (now canonical `rounded-md`); the owner page was four stacked shadow cards (now one lifted "Your information" card with the source list in a `Disclosure`, over flat hairline-divided sections); the signed-out CTA is now the primary button. Rubric passes at both widths.

### Copy
- [x] `/copy` all client strings (owner UI, public ask UI, the calm unavailable + decline + honest-no-answer lines) + the `knowledge_answer` answer/suggested-question prompts: audit found the feature already clean (no banned dashes, no price, no hype, conclusion-first, every visible string from i18n).

### Validation
- [x] Source: `<=` size cap (bounded read), true type (PDF/DOCX only), extracted text non-empty + `<= knowledge_source_max_chars`; paste 1..cap after sanitise; per-account source/char caps (409 before charge).
- [x] Password: 6..`knowledge_password_max_chars`, bcrypt-stored, never returned. Ask: question 1..cap sanitised; history `<= knowledge_history_max_turns` (4); Turnstile required; room pass required iff password set.
- [x] Ownership: cross-user owner read → 404; unknown/rotated token → 404 (timing-floored).

### Edge Cases
- [x] Embed system failure → source `failed`, chunks rolled back, credit-back (idempotent), calm message.
- [x] Answer system failure → question row `failed`, credit-back, safe fallback (never a guess/500).
- [x] No relevant chunks → honest decline; owner out of credits / unsubscribed / cap reached → calm `available:false`, no answer, no charge, no 402 leaked.
- [x] Password rotation mid-session → stale `pv` → 401 `room_locked`; brute force → rate-limited + timing-floored.
- [x] Bot flood (open room) → Turnstile + per-IP + per-assistant cap + kill-switch. Malicious DOCX/PDF → off-loop wall-clock cap, text-only. Prompt injection → delimiter-wrapped data, never instructions.
- [x] Boot sweep credit-backs stranded embed + question; purges content-free rows past retention.

### QA
- [x] `scripts/smoke_knowledge_assistant.py` (offline, `FakeEmbeddings` + `FakeClaudeClient`): the full assertion list in SPEC §8 green, incl. (after the caps-race refactor) the source counter is 1 after one add (no double-count) and the per-account cap still returns 409 before charge.
- [x] `scripts/measure_knowledge_assistant_cost.py`: **measured 2026-06-19 (`api` mode, 0.88.0)** — worst-case synthetic + the real Agorem Brand Book. Both prices confirmed (keep 5 cr / 1 cr per 1,000 chars); recorded in FINANCES.md. (A literal Cyrillic run stays optional.)
- [x] `/security` audit + `/reviewer` pass before merge: confirmed via a verified multi-agent audit. Fixes applied: the per-account caps race (wire the `FOR UPDATE` lock + reserve counters at charge time), the `room_meta` timing floor, and removing the dead `owner_label` field. Copy was clean.

## Feature: Knowledge Assistant — Chat UX upgrade (live streaming chat + owner-curated suggestions + cost clarity) — branch `feature/ka-chat-ux`

> ✅ SHIPPED 0.90.0: all three landed and verified. Backend (guarded_stream temperature; streaming ask via a detached shielded task + a single text/event-stream POST; suggested-questions reshape to {text,active} + seed-only-when-empty + PUT; costs in owner GET; migration 0047) + frontend (live chat consumed via fetch/ReadableStream; suggested-questions editor; cost panel). `/design` + `/steve` pass applied (no α on the page, rounded-md chips, owner page opens with the product not the price), Playwright 1440/390. smoke_knowledge_assistant extended + green (caught a real bug: the seeding referenced the un-imported guarded_call); smoke_ai_agreements green; tsc + vite build green. DB head 0047.
>
> ✅ REFINED 0.90.1 (branch `feature/ka-suggested-and-costs`, frontend only, no migration): after viewing 0.90.0 on real data, the suggested-questions editor was recomposed (collapsed in a `Disclosure`, each question a plain writing line with a quiet Hide/Show + Remove link, capped at 6 with a "you can add N more" cap line; the black pill toggles removed); and **per-product cost displays were removed in favour of the catalogue only**, the KA owner cost panel (`CostPanel` deleted), the Understand and Sign balance line + "80 credits / to scan a contract" cost chip + the scan button's "(80 credits)", so price now appears only on the all-products catalogue, where the KA card shows the metered range "5 to 10 credits". `tsc` + `vite build` green; `/design` loop 1440/390 on the KA owner page (collapsed + open), the catalogue, and the Understand and Sign scan page.
>
> BRD + SPEC: Knowledge Assistant (this pass). Three changes, operator-approved 2026-06-19: (1) the public `/ask/{token}` becomes a real live chat, the answer streams token-by-token via `guarded_stream` over a single self-contained `text/event-stream` POST (multi-worker-safe, shielded task owns settlement); (2) suggested questions become owner-curated (seeded once when empty, then edit/toggle/remove/add, cap 6, askers see active only), `suggested_questions` jsonb reshaped to `list[{text,active}]`; (3) up-front cost clarity on the owner page (a `costs` object in the owner GET + the shared wallet read), like Understand and Sign. No pricing change.

### Backend
- [x] `core/claude_client.py`: add a `temperature` param to `guarded_stream` (first caller; temp 0 for the answer). Keep reserve/settle + `llm_usage` identical to `guarded_call`.
- [x] `agents/knowledge_answer/`: add `stream_answer(question, history, chunks, *, max_tokens) -> AsyncIterator[str]` calling `guarded_stream` (Haiku, temp 0, token cap); keep `answer_system`/`answer_user`/decline message/`generate_suggested_questions`. The graph's single `respond` node is superseded by the stream for the live path (keep a non-stream fallback only if the smoke needs it).
- [x] `knowledge_assistant_service.py` ask: split into pre-work (resolve/password/Turnstile-already-verified/cap/embed/retrieve/create row/charge) returning either a degraded result or `(question_id, async delta iterator)`; stream via a shielded background task that pushes deltas to an `asyncio.Queue`, runs `sanitize_voice` on the full text, settles `succeeded`, or credit-backs + `failed`; the controller wraps it in a `StreamingResponse` (SSE frames: `token` then terminal `done{answer,available}`). Degraded → one `done{available:false}` frame, no charge.
- [x] `knowledge_assistant_controller.py` + `_routes.py`: ask route returns `StreamingResponse` (text/event-stream), Turnstile still verified in the route before the controller. Keep 401 `room_locked` as non-stream JSON.
- [x] Suggested questions: `_embed_and_settle` seeds ONLY when `suggested_questions` is empty (wrap as `[{text,active:true}]`, ≤6); never overwrite on later sources. New `PUT /suggested-questions` (owner) replaces the list (≤6, each text sanitize+de-dash+len-cap, non-empty). `room_meta`/`unlock` return only active texts; owner GET returns full `[{text,active}]`.
- [x] Owner GET: add `costs:{question_credits, embed_credits_per_unit, embed_unit_chars}` (read from `app_settings`).
- [x] Schemas: `SuggestedQuestion{text,active}`, `UpdateSuggestedQuestionsRequest{questions:[...]}`, `CostsView`, update `AssistantView.suggested_questions` to `[SuggestedQuestion]`, add `costs` to the GET wrapper.

### Frontend
- [x] Rebuild `AskPage` as a live chat: message bubbles (visitor right, assistant left with α avatar), an "answering" typing state, auto-scroll to newest, enter-to-send, disabled-while-answering, active-suggestion chips that send on tap; consume the stream via `fetch` + `ReadableStream` reader (parse `event:`/`data:` frames), append deltas to the in-flight assistant message, swap to the final de-dashed text on `done`. Ephemeral local state only.
- [x] `useAsk` (or a new `useAskStream`): POST + read the streamed body; expose onToken / onDone / onError. Keep history (capped) sent with each ask.
- [x] Owner page: a `SuggestedQuestionsEditor` (list ≤6 with toggle active/inactive + inline edit + remove + add; count x/6; saves via the new PUT) and a cost panel (reads `costs` + `ProductBalanceNote`/wallet) stating the embed rate + per-question price + balance.
- [x] Schemas (Zod): `suggestedQuestion{text,active}`, `costs`, update the assistant schema; `useUpdateSuggestedQuestions` mutation (invalidate the assistant query + toast).

### Database
- [x] Migration `0047_ka_suggested_questions_curation`: reshape `knowledge_assistants.suggested_questions` list[str] -> list[{text,active:true}] (truncate to 6); idempotent-seed `knowledge_suggested_question_max_chars=160`. up + down verified.

### Validation / Edge Cases
- [x] Suggested-questions PUT: >6 or empty text → 422; de-dash each; only active served publicly.
- [x] Streaming: ≥1 `token` then one terminal `done` (de-dashed final), charged once; degraded (no credits/capped) → one `done{available:false}`, no charge; asker disconnect mid-stream → background task still settles (no charge-without-settle, no double charge).
- [x] Seed only when empty; a second source does not overwrite curation.

### Design / Copy / QA
- [x] `/design` + `/steve`: the chat room + owner page; Playwright loop 1440 + 390 against the DESIGN.md Rubric.
- [x] `/copy`: all new strings (chat greeting/placeholder/answering/unavailable, suggested-questions editor, cost panel), English, dash-free, no hype.
- [x] `/qa`: extend `smoke_knowledge_assistant.py` (FakeClaudeClient `guarded_stream` deltas; streamed terminal de-dashed; degraded no-charge; seed-once; PUT cap/empty 422 + active-only public; `costs` in owner GET). `tsc` + `vite build` green.

## Feature: SEO & Discoverability (0.138.0) — branch `feature/seo-discoverability`

### Frontend
- [x] `frontend/src/shared/lib/seo.ts`: route → `{title, description, noindex}` map + `resolveMeta(pathname)` (exact routes, product/detail prefixes, soft-404 noindex default). Production base `https://agorem.app`. Strings sourced from existing approved copy, dash-free.
- [x] `frontend/src/shared/components/Seo.tsx`: dependency-free head manager. Sets `document.title`; upserts `description`, `canonical`, `robots`, OG, Twitter on route change. Props mode for fixed metadata; location mode otherwise.
- [x] Render `<Seo />` once in `AppLayout` (public tree); `<Seo noindex>` in `AdminLayout` and the `/ask` `Shell`.
- [x] `frontend/index.html`: static baseline (description, robots, canonical, OG/Twitter, `theme-color`, apple-touch-icon, `Organization` + `WebSite` JSON-LD). Existing `<title>` unchanged.
- [x] `frontend/public/robots.txt`: allow public, disallow `/admin` `/ask/` `/account` `/sign`, point to sitemap.
- [x] `frontend/public/sitemap.xml`: the 10 public indexable URLs.

### Validation / Edge Cases
- [x] Private/operator routes (`/account`, `/login`, `/sign`, `/admin/*`, `/ask/:token`) emit `noindex, nofollow`; unmapped paths noindex.
- [x] No visible on-page copy changed (meta strings are snippet/social-card only).

### QA
- [x] `tsc --noEmit` + `vite build` clean; `public/` assets emitted to `dist/`.
- [x] Runtime verification in headless chromium across 9 routes: correct per-route title/description/canonical/og:title, private routes noindex, JSON-LD present.

### Docs / Pipeline
- [x] BRD Cross-Feature Decision row (Discoverability/SEO); SPEC Shared Conventions subsection; CHANGELOG 0.138.0; project_context bump + status row; frontend README.
- [x] Cheap fix: corrected the stale BRD "Diagnostic resume" decision row (was "No resume at MVP"; now records the 2026-06-30 reversal).

### Brand assets (0.138.1)
- [x] `frontend/scripts/gen-brand-assets.mjs`: Chromium renders the canonical marks with the real Cormorant Garamond; pure-Node ICO packer (no new dependency); reproducible.
- [x] `public/og-image.png` (1200x630): wordmark on cream + site descriptor; wired to `og:image`/`twitter:image` (+ width/height) in `index.html` and `SITE_IMAGE` in `seo.ts`.
- [x] Favicon set from the α mark: `favicon.ico` (16/32/48 PNG-embedded), `favicon-16x16/32x32/48x48.png`, `apple-touch-icon.png` (180), `android-chrome-192x192/512x512.png`, `site.webmanifest`; full set referenced in `index.html`.
- [x] Verified by reading each rendered PNG back (α optically centered, OG matches the wordmark reference); `tsc` + build clean; assets emit to `dist/`; ICO structure validated (type 1, 3 entries, 32bpp).

### Follow-ups (not blocking, launch-prep)
- [ ] Prerendering or static generation for search engines that do not run JavaScript (adds a build dependency; decide in launch-prep).
- [ ] Post-deploy: Google Search Console (verify `agorem.app`, submit `/sitemap.xml`, request indexing) + Bing Webmaster Tools.

## Feature: Backend Test Suite — Money/Credits (pytest) — branch `feature/backend-tests-money`

> First real pytest suite (the post-MVP gate begins here). Principle: never assert LLM text; test the deterministic machinery. Money/credits engine first (highest risk, fully deterministic). Ports + extends `scripts/test_credit_flow.py`. SPEC: Cross-Cutting → Testing & CI §3.

### Harness
- [ ] `requirements-dev.txt`: `pytest`, `pytest-asyncio` (httpx already in `requirements.txt`); install into `.venv`.
- [ ] `pytest.ini`: `asyncio_mode = auto`, session-scoped loop, `--strict-markers`.
- [ ] `tests/conftest.py`: point `DATABASE_URL` at `agorem_test` before any app import (refuse a non-`test` DB); create the DB if missing + `alembic upgrade head`; truncate-between-tests autouse fixture (preserve seeds); disable the rate limiter; an `httpx` `ASGITransport` client fixture; a user-factory + Stripe-webhook signing helpers; force the in-memory counters path (no `REDIS_URL`).

### Unit (pure, no DB)
- [ ] `grants_spend()` Model C predicate (None / active / past_due → True; canceled / incomplete → False).
- [ ] `_map_stripe_status`, `_epoch_to_dt`, `_interval_for_price_id` edge cases.

### Integration (real `agorem_test` Postgres)
- [ ] Top-up webhook double-idempotency (event-id + payment-intent), amount assertion, paid-only, bad signature → 400.
- [ ] `spend` allowance-first, idempotent on key, floor → `insufficient_credits`, never negative; bucket selection.
- [ ] Model C: frozen (canceled) wallet → `subscription_inactive`, credits preserved; re-subscribe unfreezes.
- [ ] Subscription lifecycle: subscribe sets allowance; `invoice.paid` resets set-not-add + idempotent; dunning → `past_due` (one row per invoice); cancel → one zero-credit row, purchased survive.
- [ ] `refund` reverses a top-up (partial, cumulative cap, original untouched); `adjust` operator grant; **no-auto-refund**: `refund` of a spend → `NotFoundException`.
- [ ] free taste granted once; `create_topup` subscribe-first gate + amount validation.
- [ ] Ledger invariant `SUM(delta) == allowance + purchased` after every op + a **seeded-random fuzz** of mixed ops; buckets never negative.

### Run + docs
- [ ] Suite green via `.venv/bin/python -m pytest` against `agorem_test`.
- [ ] CHANGELOG + project_context + READMEs; commit to the branch.

### Deferred to the next tiers (noted, not in this batch)
- [x] Cost/security tier: `llm_budget` reserve/reconcile + kill-switch, `sanitize`, `hard_rules` de-dash/voice, `uploads` true-type. **Done in 0.140.0** (the multi-worker boot guard slips to a later tier).
- [x] Product-run engine: charge → execute → settle ordering + **no-auto-refund settle + boot sweep**. **Done in 0.141.0.**
- [x] Auth, ownership-authz, agreements eIDAS, route-level trust journeys. **Done in 0.142.0.**
- [x] The GitHub Actions CI workflow (`.github/workflows/ci.yml`): the CI capstone. **Done in 0.143.0** (backend pytest + pgvector service + advisory pip-audit; frontend tsc + build + advisory npm audit; both required on every push + PR). Lint/type/vitest/e2e gates deferred until those toolchains are configured.

## Feature: Backend Test Suite — Auth + Agreements (eIDAS) Trust (pytest) — branch `feature/backend-tests-auth-agreements`

> Fourth pytest tier (0.142.0). The identity + signing trust contract, endpoint-level over the real app (httpx + ASGITransport), no LLM. The login code + emails are captured (the `capture_login_code` + `agreements_env` fixtures); the PDF is a fake backend. SPEC: Cross-Cutting → Testing & CI §3.

### Harness
- [x] `tests/auth_helpers.py` (ASGI clients anon + session-cookie, `create_user`, `issue_agreement`/`void_agreement`, row readers, `expire_login_token`) + `capture_login_code` + `agreements_env` conftest fixtures (restored after).
- [x] `auth_tokens` added to the truncate (no user FK, so the user CASCADE does not clear it).

### Tests (44, deterministic, no LLM)
- [x] `test_security.py` (10): JWT session token + purpose-bound room pass (forged/expired/wrong-purpose → None) + bcrypt (malformed hash → False, distinct salts).
- [x] `test_auth.py` (20): email step reveals nothing (204 any email, code generated either way, no user row, disposable refused); new email needs consent (name optional + nameless); single-use/attempt-cap (burn rejects correct code)/expiry/latest-valid-wins; session cookie gates `/me`; operator allowlist gates `/admin`; free taste once (idempotent); deletion frees the email.
- [x] `test_agreements.py` (14): sanitised frozen doc (script stripped, de-dashed, href intact) + view by token; sign requires verified session whose email MATCHES recipient (401/403, no evidence row); successful sign flips status + immutable signature row + frozen exact hash; re-sign/tampered/expired/void/unknown-token/cross-user-PDF refused; PDF-render failure after the flip never un-signs; concurrent first-wins.

### Review + run
- [x] Adversarial review (three skeptic lenses + completeness critic, each verified); six confirmed gaps folded in + completeness gaps.
- [x] Suite green twice (192 tests total); CHANGELOG + project_context + SPEC + READMEs; commit to the branch.
- [ ] **Operator follow-up (flagged, not changed):** (1) a DB trigger/constraint on the `AgreementSignature` row would be defence-in-depth (a schema decision); (2) spec + cover the `/api/agreements/sign/{token}/pdf` endpoint.

## Feature: Backend Test Suite — Product-Run Engine (pytest) — branch `feature/backend-tests-product-run`

> Third pytest tier (0.141.0). The credit-spending path: charge → execute → settle + no-auto-refund. A FAKE handler is injected into HANDLERS (the `register_handler` fixture), so a run executes deterministically with no LLM call against the real CreditsService + DB. SPEC: Cross-Cutting → Testing & CI §3.

### Harness
- [x] `tests/products_helpers.py`: `seed_product` (unique `test-*` slug, swept by the harness), `run_product`, fake runners (ok/failing/slow), `insert_run`, ownership-scoped reads, `respend_for_run` (idempotency).
- [x] `register_handler` conftest fixture (inject + restore a fake handler); `_clean_db` sweeps `test-*` products (the `products` seed table is preserved, not cleared by the user CASCADE).

### Tests (22, deterministic, no LLM)
- [x] Pre-charge refusals stay UNCHARGED, no persisted run: unknown (404), coming_soon/maintenance/beta-non-tester (409), inactive (404), no-handler (404), bad-input (422), insufficient-credits (402 rollback), Model C frozen wallet (402 subscription_inactive).
- [x] Successful run charges EXACTLY the server cost; full audit linkage both directions, keyed on run id, idempotent; free product runs with no wallet/subscription.
- [x] No-auto-refund (0.97.0): handler failure + timeout stay charged, ledger reconciles, exactly one spend, no credit-back.
- [x] Boot sweep recovers stranded 'running' across users in isolation without crediting back; recent + terminal untouched.
- [x] Ownership: non-owner 404; `list_runs` newest-first + owner-scoped.

### Review + run
- [x] Adversarial review (three skeptic lenses + completeness critic, each verified); five confirmed gaps folded in + completeness gaps.
- [x] Fixed stale `products_handlers.py` docstrings (claimed refund; the engine keeps the charge).
- [x] Suite green twice (148 tests total); CHANGELOG + project_context + SPEC + READMEs; commit to the branch.

## Feature: Backend Test Suite — Cost & Security Floor (pytest) — branch `feature/backend-tests-cost-security`

> Second pytest tier (0.140.0). The deterministic abuse/cost machinery. Principle: never assert LLM text; control the LLM boundary with a `FakeClaudeBackend` below `guarded_call` + a `BudgetEnv` that installs the budget seams (no DB row, no Redis, no Anthropic). SPEC: Cross-Cutting → Testing & CI §3.

### Harness
- [x] `tests/cost_helpers.py`: `FakeClaudeBackend` (controllable mode/usage/error/sleep, records calls) + `BudgetEnv` (in-memory counter + controllable budget/kill guard + in-memory `llm_usage` sink, restored on teardown).
- [x] `conftest` fixtures `budget_env` + `fake_claude` (install/restore the global singletons cleanly; verified no leak into the money tier).

### Tests (deterministic, no LLM)
- [x] `sanitize` (13): HTML stripped, control chars dropped (newline/tab kept), NFC, trim, links inert; agreement-HTML allowlist drops script/style/iframe/handlers + full `noopener noreferrer`.
- [x] `hard_rules` (19): price/guarantee/hype/exclamation/legal-overclaim/pyramid detectors across branches + boundaries; the **no-em-dash guarantee** under a seeded `sanitize_voice` fuzz (no banned dash/`!` survives, human hyphen kept).
- [x] `uploads` (34): true-type gating (SVG/HTML/exe/spoofed-MIME never pass), size cap, filename hardening, image magic, real PDF/`.docx` for encrypted/over-page/empty/over-char-cap(paragraph+table)/bad-page/bad-image/downscale/vision-block.
- [x] `llm_budget` (17): reserve/settle/reconcile (down/up/equal/zero-release), kill-switch + ceiling (mode-blind, atomic rollback, exact ledger rows), concurrency race, in-memory counter never-negative, `hash_ip` + request-context correlation.
- [x] `guarded_call`/`guarded_stream` (15): denies before backend reached, error/timeout releases reservation, non-billed → €0, token cap reaches backend, stream settles once in `finally` (char fallback + early close + delta timeout), rate-card + block-reservation math.

### Review + run
- [x] Adversarial multi-agent review (one skeptic per file + completeness critic, each verified); 16 confirmed gaps folded in.
- [x] Suite green twice via `.venv/bin/python -m pytest` (126 tests total, ~20s, deterministic).
- [x] CHANGELOG + project_context + SPEC + READMEs; commit to the branch.
- [x] Operator follow-up: `hard_rules.contains_guarantee` missed `100%` when a space followed the `%` (the trailing `\b` needs a word char). Fixed in 0.140.1: `100%` is now its own regex alternative (`\b100\s*%`), with a regression test (`100% certain`, `we are 100% sure`, and a `2100%`-statistic negative).

## Staging QA Fixes — branch `fix/staging-qa-fixes`

### Knowledge Assistant room controls (frontend only, no backend/schema/API change)
- [x] Fix the password row alignment: the `Input` wrapper is the flex child, and it held a `label` plus a `maxLength={128}` counter row, so `sm:items-end` aligned Save/Cancel to the bottom of the counter, not the field.
- [x] Remove the `label` that duplicated the section heading directly above it (replaced by `aria-label`, no i18n key added).
- [x] Turn the password counter off (`showCount={false}`); a 128-char cap on a password field is noise, and it was what unaligned the row.
- [x] Give both fields one shared width (`w-full sm:w-[28rem]`) so they are the same size and left-aligned, with their buttons inline beside them. `className` on `Input` reaches the inner `<input>` (already `w-full`), never the wrapper, so neither field had ever been widened.
- [x] Add `ShareLinkField`: middle-truncate the share link, pinning the last 10 characters (the token tail that changes on regenerate) and ellipsising the head.
- [x] Make `ShareLinkField` a display, not an input (CSS cannot middle-truncate an `<input>` value), and disable selection so an incomplete URL can never be copied; expose the full URL via `sr-only`, `title`, and Copy link.
- [x] Verify on the rendered page at 1440 and 390, against both the production (66-char) and local-dev (68-char) URL shapes: widths equal, head ellipsised, tail is the real last 10 characters, no field or page overflow. `tsc` clean.

### `backend/.env.example` dotenv trap (config only, no application code change)
- [x] Diagnose: `python-dotenv` 1.2.2 strips a trailing ` # comment` only after a NON-empty value; after a bare `KEY=` it returns the comment text as the value.
- [x] Fix `REDIS_URL` (the boot blocker: `slowapi` raised `unknown storage scheme` at import).
- [x] Fix `STRIPE_WEBHOOK_SECRET` (silent: every webhook signature check would fail, credits never landing in a wallet).
- [x] Fix `STRIPE_SUBSCRIPTION_PRICE_ID` and `STRIPE_SUBSCRIPTION_ANNUAL_PRICE_ID` (bogus Price ids to Stripe Checkout).
- [x] Add a warning note at the first occurrence, and the same warning to `backend/README.md` Environment.
- [x] Verify `.env.example` parses 27 variables with zero comment-as-value, and that non-empty lines still strip their inline comments.
- [ ] Open follow-up: pin `python-dotenv` (transitive via `pydantic-settings`, so the 0.150.9 exact-pinning never covered it). The `.env.example` fix is version-independent, so this is hardening, not a correctness need.

### Turnstile "Bot check required" race (frontend only, no backend/schema/API change)
- [x] Diagnose: `verify_turnstile` raises `"Bot check required"` only when the token is ABSENT (a present-but-bad token gets `"Bot check failed"`), so the browser was sending null. All six `useTurnstile` surfaces read `turnstile.token` synchronously at submit time while Cloudflare's script solves asynchronously behind `appearance: 'interaction-only'`.
- [x] Reproduce headlessly before changing anything: an early submit sends `token_sent=NULL` and is 403'd; waiting 8s sends a token and succeeds (the user's workaround); Cloudflare unreachable leaves the token null forever.
- [x] Add `getToken()` to `useTurnstile`: an awaitable single-use token that resolves when the widget solves, or null after an 8s timeout.
- [x] Add `solving` (button pending state, no double-submit) and `enabled` (a site key is configured, so a null token in dev still means "the server decides").
- [x] Fix `onError`: it left the token null for the life of the page, so one transient Cloudflare error broke the surface until reload. It now releases the waiters AND re-arms the widget.
- [x] Migrate all six surfaces off `turnstile.token`: login, KA add-source, KA unlock, KA ask, Understand and Sign scan, Invoices read.
- [x] On the KA ask, await the token BEFORE pushing the chat bubbles and clearing the box, so a check that could not run leaves the asker's question exactly where they typed it.
- [x] Refuse a genuinely-failed check locally with a calm i18n line instead of sending a request the server would reject. The old raw server string reached the toast in English, bypassing i18n, and blamed the reader's browser.
- [x] `/copy` gate on the new string: shipped "We could not finish the security check. Please try again in a moment." (first person, owns the failure, states transience), linted through the real `hard_rules` gate.
- [x] Commit `frontend/scripts/verify-turnstile-race.mjs` as a regression harness, and falsify it against the pre-fix code (it fails 5 of 6 checks there, reporting the reported symptom exactly).

### Social link preview (frontend metadata + one generated asset, no rendered on-page string changed)
- [x] Diagnose: the card carried the pre-refactor line "simple automations where AI agents do the work", which is the first thing seen when the link is pasted into LinkedIn, WhatsApp, X, Facebook, Telegram, Viber, or Messenger.
- [x] Establish that the card comes from the STATIC block in `index.html`, not `<Seo>`: `Seo.tsx` upserts its OG tags inside a `useEffect` and no link-preview scraper runs JavaScript.
- [x] Take the card from the home hero, word for word: `og:title` = `home.hero.headline`, `og:description` = `home.hero.sub`, image tag = `home.hero.kicker`. Nothing new written.
- [x] Drop the brand from `og:title` (the platform renders `og:site_name` and the domain itself, and the title is the one line no client truncates).
- [x] Regenerate `og-image.png`: the old sentence was baked into the pixels, and on LinkedIn and WhatsApp the image is the largest element. The tag is the CATEGORY, not the hook, so it complements `og:title` instead of repeating it directly beneath itself.
- [x] Update `site.webmanifest` and the `Organization` JSON-LD; add the missing `og:image:alt` and `twitter:image:alt`.
- [x] Restore the three favicons the generator rewrote with antialiasing noise, so only `og-image.png` and `site.webmanifest` changed.
- [x] Verify, do not assume: assert the three shipped strings are byte-identical to the three hero i18n keys, parse the built `dist/index.html` the way a scraper reads it (no JS) to confirm the old phrase is gone, and run every new string through the real `hard_rules` gate.

### Social preview follow-ups (flagged, not changed)
- [ ] **Every shared URL previews as the home page, and `og:url` is always `https://agorem.app/`.** Scrapers do not run JS, so the per-route metadata added in 0.138.0 is invisible to them. Sharing a product page shows the home card. Fixing it needs prerendering or SSG (the standing 0.138.0 follow-up).
- [ ] **The old phrase "where AI agents do the work" still lives in three client-facing places**, left alone because the operator scoped this change to the social card: the FAQ answer seeded in the DB and shown in the `InfoPanel` (`0069_faq_refresh`, needs a new migration), the Terms of Service body (`legalContent.ts`, never edited without explicit approval per CLAUDE.md), and the canonical one-liner in CLAUDE.md and the `/copy` skill. Client-facing copy therefore disagrees with itself until this is closed.

### Turnstile on the diagnostic start (backend + frontend + tests, no schema change, no migration)
- [x] Confirm the intent already exists rather than inventing it: SPEC §380 specifies `POST /api/diagnostic { turnstile_token }`, BRD requires the check "before the first AI call on a diagnostic", and CLAUDE.md makes Turnstile-before-any-LLM-call mandatory. The code had simply never implemented it.
- [x] `StartDiagnosticRequest` gains `turnstile_token` (optional in the model: dev has no secret and bypasses, production fails closed). The model was `extra="forbid"` and empty, so sending a token would previously have 422'd.
- [x] `diagnostic_routes.start_diagnostic` calls `verify_turnstile(..., action="diagnostic_start")` BEFORE `controller.start`, mirroring the `ai_agreements_routes` precedent, so a refusal never seeds an interview or reaches a Claude call.
- [x] Frontend `begin()` awaits `turnstile.getToken()` (the 0.150.11 pattern), never a synchronous read, so a click that beats the widget waits instead of being 403'd. Both call sites go through it: the Begin button and the post-login autostart effect.
- [x] Begin button carries `disabled={turnstile.solving}`; the token is `reset()` after each submit (single-use); a check that cannot run is refused locally with `common.botCheck.unavailable`.
- [x] Delete the stale `diagnosticApi.ts` comment "no Turnstile token on start", and the dead-code status of the `diagnostic_start` action.
- [x] 9 tests (`tests/test_diagnostic_turnstile.py`), no Claude call and no network: the controller is a spy via `app.dependency_overrides`, `siteverify` is a fake HTTP client. Missing token / explicit null / failed siteverify / token minted for another action are each 403 with `start_calls == 0` and zero session rows; a valid token reaches the controller; siteverify gets the secret + token + remoteip; dev bypasses; production without a secret fails closed; the backend action string is asserted equal to the frontend's.
- [x] Falsify the tests: with the `verify_turnstile` line removed, 6 of the 9 fail. Full suite green (215).
- [x] Verify in a real browser, not only in tests: Begin clicked 200ms after load (before the widget solves) waits and sends a real token, reaching the first question; with Cloudflare unreachable no request is sent, the calm toast appears, and the visitor stays on the intro.
- [x] Correct the 0.150.11 note: the diagnostic was never "unauthenticated". `start`/`answer`/`verify` have carried `Depends(get_current_user)` since 0.70.0. The missing bot check was real; the exposure was authenticated, not an open door.
- [x] Reconcile `backend/README.md` and `frontend/README.md`, which both described the wiring incorrectly.

### Voice-gate follow-up (flagged, not changed)
- [ ] `hard_rules` passed the rejected copy as well as the shipped copy: the gate detects banned tokens, not passive voice or misplaced blame. Consider whether the voice gate should grow a register check, or whether that stays a human review step.

### Production OOM fix (0.152.2, no schema change, no migration)
- [x] Diagnose the Render memory-limit restart with measurement, not guesswork: subprocess peak-RSS runs against the app's real `_downscale_image_sync` proved one 48 MP phone photo cost ~541 MB (JPEG) to ~763 MB (HEIC) on a ~180 MB idle baseline; no traffic spike or concurrency needed. The 20 MB byte cap bounds bytes, not pixels (a 1.3 MB smooth JPEG decodes to 250+ MB).
- [x] Reorder the decode (`core/uploads.py`): header pixel check → JPEG `draft()` → `thumbnail` (the only full decode, pre-shrunk for JPEG) → `exif_transpose` → `convert("RGB")` on the small image. Measured: 48 MP JPEG +541 → +96.8 MB.
- [x] Per-format pixel cap on the header BEFORE any pixel is allocated (`Image.open` reads only dimensions, HEIC included): JPEG/MPO 60 MP, PNG 50 MP, HEIF 26 MP (libheif decodes ~12 B/px, no reduced-scale mode), WebP 12 MP (libwebp is ~19 B/px through the dual-canvas `WebPAnimDecoder`; the review caught the first draft's 50 MP WebP cap admitting a +559-693 MB decode, and a solid lossless 48 MP WebP is under 2 KB, a repeatable one-request OOM). Every default phone photo passes; an over-cap photo is refused pre-charge as `image_too_large` at ~2-5 MB peak. `Image.DecompressionBombError` maps to the same calm refusal.
- [x] All decodes on a dedicated single-thread pool (`ThreadPoolExecutor(max_workers=1)`) so at most ONE decode ever executes. A pool, not a semaphore: the review proved the semaphore draft leaked on timeout (`wait_for` cannot cancel a thread, so the gate released while the zombie decode kept its hundreds of MB and the batch loop's next file decoded beside it). Proven by test: a timed-out decode forces the next one to queue behind it, never beside it.
- [x] Verify decode-order edge cases by running them: EXIF orientation 6 comes back portrait after the reorder; palette (mode P) PNGs convert before resize (Pillow forces NEAREST on P-mode) so read quality is unchanged; 24 MP iPhone-default HEIC passes at ~280 MB (the worst admitted decode); 48 MP HEIC / 73 MP anything / 15.6 MP WebP refused at ~2-5 MB.
- [x] New rejected-file line `invoices.errors.image_too_large` ('a photo too large to read, so please use a smaller copy'), dash-free, fragment style matching its siblings.
- [x] Stop the 1.5 s review poll dragging every held document out of Postgres per tick: `list_reads_for_batch` defers `source_bytes` by default; `discard` opts in (`include_source=True`) for its already-released check; `confirm` and the sweep only SET the column to None, which needs no load.
- [x] Close the two pre-existing bugs of the same class the review found: `lock_read` (FOR UPDATE selected the full row, and SQLAlchemy repopulates a deferred column onto the identity-mapped object, so confirming a 50-PDF batch would pin ~500 MB in the request session) and `list_stranded_running_reads` (the boot sweep loaded every stranded read's full bytes right after a crash, risking a boot crash loop) both defer `source_bytes` now.
- [x] Bound `EventBus._buffers` (`core/events.py`): an `OrderedDict` LRU capped at 512 resources, move-to-end on emit, least-recently-emitted evicted; previously every diagnostic session's ring buffer (holding the full report text) lived for the life of the process.
- [x] Reclaim the Sentry boot-memory tax (~26 MB, measured 181.8 → 155.7 MB idle, ~1,095 fewer modules): integrations become an allowlist (`auto_enabling_integrations=False` + Starlette/FastAPI/SQLAlchemy/asyncpg/httpx imported lazily inside `build_init_kwargs`); the AI integration modules are never imported at all, structurally stronger than 0.152.0's `disabled_integrations`, which imported them at module scope and dragged the OpenAI SDK + langchain into boot memory. The review caught the first allowlist draft silently dropping the httpx breadcrumbs (Turnstile siteverify, Anthropic API calls); restored. `RedisIntegration` deliberately excluded (redis loads lazily, only when `REDIS_URL` is set, which the single-worker deploy leaves unset); MCP dropped knowingly.
- [x] Re-pin the tests: `test_observability.py` asserts the allowlist shape + a structural `sys.modules` test that the AI integration modules never import; `verify_sentry_backend.py` re-run clean (real config no leak, no AI integration active; `--falsify` still bites). Full suite 273 green; frontend build green.

## Backlog (future, post-launch, not yet specced)

- [ ] **Admin marketing tab.** A simple `/admin` surface to compose and send an English email (the app is English only) to registered users who opted in to marketing; include an unsubscribe link. Depends on a marketing opt-in field + an unsubscribe mechanism (the auth / consent / profile pass provides the opt-in). Flows `/brd` -> `/spec` before building.
