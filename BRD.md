# BRD — Agorem (agorem.app)

> Business Requirements Document. **WHAT** we're building and **WHY**. Owned by the human; AI assists drafting.
>
> Every feature gets its own section. New features always enter here first — never skip straight to SPEC.
>
> Source of truth: `assets/Documents/` (Brand Book v9, Product Document v17, Website Specification v10, Marketing Plan v16, Product AI Agreements v2, Diagnostic Questions). Nothing here is invented beyond those documents; unknowns are recorded as **Open Questions**. Where Brand Book v9 still carries residual studio language, Product Document v17 and Website Specification v10 are the authority on positioning and pricing (the hybrid subscription + credits model).

## Product One-liner

`agorem.app` is the public web app for Agorem, a **product company** that makes simple automations where AI agents do the work, ready-made and usable by any business. The site sells these **products** on a **subscription, monthly or annual, with credits for overage**, and nothing else. Its job is to (1) make the right business want to describe itself, (2) run a free conversational **diagnostic** that points the owner to the products that fit him, or tells him honestly that none fit yet, and (3) let him register, taste one product free, subscribe, and use the products, topping up credits only if he exceeds his monthly allowance. Custom one-off software is not sold here; it lives quietly off the site and is never marketed on the brand. The whole thing is calm, one-button, cream-and-serif, and works in **English** for an international audience. The founder, Stiliyan Goshev, is the named engineer behind the products.

## Why This Exists

The market is loud with two kinds of AI seller: non-technical operators wiring fragile no-code tools, and developers bolting AI onto code nobody can maintain. Agorem is the quiet opposite. It makes a small, growing library of honest, simple automations a business can try and use today, told truthfully, with no hype and no setup pain. The website is the storefront and the proof. The diagnostic is the honest front door: it gives the owner a genuine read on whether automation helps and which ready-made products fit, and it doubles as the demand sensor, because every business that describes its repetitive work is naming the product worth building next. Custom and freelance work still exists, but it lives off the site (on Upwork, for income) and is never advertised on the brand. The website, start to finish, is a place to find and use products.

## Non-Goals (deliberate, MVP)

- **No custom or freelance work sold on the site.** `agorem.app` is a product business and nothing else. Custom one-off software still earns income, but it lives quietly off the site (on Upwork) and is never marketed on the brand. For the rare high-value case that no product fits, Stiliyan may offer custom work privately and case by case, off-platform, never advertised here.
- **No client build-management console.** Clients never touch GitHub, hosting, or databases; the site exposes none of that. (Stiliyan's own internal Operator Dashboard is a separate, operator-only feature, see Feature: Operator Dashboard.) The client-facing site is the storefront, the diagnostic, the account, and the signing surface, not a project portal.
- **No custom-project price quoting anywhere on the site.** The agents never quote a price for bespoke work, because bespoke work is not sold here. Product **credit costs** are shown plainly on each product card; that is the only price on the site. Every "what would a custom build cost?" path leads back to the free diagnostic and the products that fit.
- **One account-level subscription, never per-product subscriptions.** A single monthly plan grants an allowance usable across every product, with credits for overage; products are never sold as their own recurring plans.
- **One AI provider for generation and reasoning: Anthropic.** Anthropic Claude is the sole provider for everything the agents write or reason about; there is no other AI provider for any generated word. **Embeddings are the one narrow exception, for retrieval only:** the Knowledge Assistant product embeds the owner's sources with OpenAI (`text-embedding-3-small`) so its retrieval engine can find the relevant pieces, because Anthropic has no embeddings service. OpenAI is used solely for these retrieval embeddings, never to generate or reason about anything, and is named on the sub-processor list. (This exception previously existed only for the Info Experience chatbot's grounded search, which was removed in 0.32.2; it now powers a live product. The Info Experience is a clickable Q&A only, which needs no AI.)
- **No dark mode, no inverted theme, no second visual system.** One surface (cream), one ink (warm black). See CLAUDE.md Design System.
- **English only in the product.** The site and the agents are English only, serving an international audience. There is no Italian, no Bulgarian, and no in-app language toggle. (A product may read a document the owner brings in another language and report on it in English, but the app's own interface and every agent reply are English.) Bulgarian diagnostic questions are a private reference for direct conversations.
- **No paid advertising / ad-tracking pixels.** Growth is organic (word of mouth, LinkedIn/Upwork outreach, content). The site needs no ad infrastructure.
- **No general-purpose CMS.** Marketing pages ship with the build, and the clickable info Q&A entries are seeded in code/migration (the dashboard's info-Q&A editor was removed 0.63.0; the operator manages that content the same way as products). There is no heavyweight CMS.
- **No A/B testing framework, no analytics maze.** Calm and simple; the diagnostic itself is the feedback engine.

## Personas (Users)

| Persona | Who | What they do here |
|---|---|---|
| **Marco** (the customer) | Small-business owner or operations lead, roughly 30 to 50, anywhere in the world (the audience is international, served in English), up to about 50 staff, drowning in repetitive work, no technical team and no time to hire one. Defined by the shape of his problem, not his sector. | Browses the products, or runs the free diagnostic to find which products fit him. Registers, tastes one product free, then subscribes (€9.99/month) to use the products on a monthly allowance, topping up credits only if he exceeds it. His plan, balance, product history, and any documents live in his account. |
| **Visitor (undecided)** | Anyone still deciding — not ready to give an email. | Reads the info Q&A (no email required), browses Products. |
| **Asker** (anonymous) | A guest, customer, or member of staff the owner sends to his Knowledge Assistant link. Never an Agorem customer, never registers. | Opens the owner's shareable assistant link (entering the room password if the owner set one), asks questions in plain language in any language, gets grounded answers. Anonymous and ephemeral: no account, no stored history; each visit is a fresh conversation. The owner's credits, not the asker's, pay for each answer. |
| **Stiliyan** (the operator/founder) | The named engineer behind the products; the face of the brand. | Works the whole pipeline from the **Operator Dashboard** (`admin` feature): reviews every diagnostic submission, reads demand to decide what to build next, manages products, and watches revenue and credit usage. Any custom work he takes on happens privately, off-platform, and is never surfaced on the site. |

## Glossary

- **Diagnostic** — the free, conversational assessment on `agorem.app`. The Interviewer asks the seven questions conversationally into one shared picture of the business; from that picture, Matching selects which products fit (or none). The report shows the matching products or an honest no-fit line, with no AI-written assessment.
- **The seven questions** — the fixed interview backbone (what the business does/how it earns; biggest repetitive time-sink; who does it + hours; step-by-step walkthrough; tools used today; where the information lives; what solving it would be worth). The Interviewer asks them conversationally and adapts. The seven are an internal backbone only: the visitor is never shown a question number, a total, or a progress bar, so how many remain is never revealed, and the interview reads as a conversation rather than a numbered quiz. The question stages share one calm cream surface throughout (no cream/black flipping), and both starting the diagnostic and the wait between questions show a calm loading screen (a caption that steps to narrate the work, no percentage) rather than a greyed button, so the person never stares at their just-cleared answer box.
- **Match result** — which catalogue products fit a business, or none. Replaces the earlier four-verdict read (removed 2026-06-20); the diagnostic now selects the fitting products, not a readiness verdict.
- **Pyramid Principle** — Barbara Minto's top-down structure: conclusion first, then the supporting reasons. A fixed standard for ALL client-facing agent output.
- **Result** — the diagnostic's result: the ready-made products that fit the business, shown on screen as product cards (each in its own approved title and one-liner) inviting the owner to try them with free credits, or a single honest "nothing fits yet" line. It is also emailed, with no price and no invented detail. It is **not a document**: there is no reference number, no signature, no letterhead, and **no downloadable PDF**. A diagnostic result has no life off the platform (unlike a signed contract), so it lives where the next action is, on the screen. There is no AI-written assessment. It never pitches a custom build and never promises a follow-up call.
- **Product** — one of Agorem's own ready-to-use automations, sold by credits on `agorem.app`. Products are the core of the business. Each is simple enough for a non-technical owner to use on the first try, takes one of the three product shapes, and doubles as a portfolio piece. The library grows one finished product at a time toward a deep catalogue.
- **The three product shapes** — every product takes one or more of: **Do my work** (configure it once, press a button, get the output), **Answer for me** (configure it once, share a link, others serve themselves), and **Transform what I drop in** (drop in a file or document, get structured output back). Most products are exactly one shape (AI Agreements is **Transform what I drop in**: drop a contract in, get a professional read and a signed document back). If an idea fits a shape it can be a product; if it does not, it is not one.
- **Matching** — how the diagnostic becomes a personal recommendation: each product carries one to three operator-authored tags describing the work it handles, and Matching reads the business against those tags to select the products that fit an owner. Shown as the products-that-fit block that leads the diagnostic report and appears in his account, or an honest "nothing fits yet". It is not shown as a per-card mark on the public catalogue (the catalogue stays uniform for everyone). Refreshed as the catalogue grows (plus a manual operator control), with no re-interview; a re-match is a small, bounded, occasional cost (it runs only when a product launches), never a per-day cost. See Feature: Matching.
- **Credits** — the single **abstract integer** usage unit, spent across any product. Credits reach an account three ways: a one-time **free taste** on registration (default 80), the **monthly allowance** a subscription grants (default 1200, resets each period), and **top-ups** for overage (euro-priced packs or a custom amount via Stripe, at a central operator-set rate, default 1 credit = €0.01). Spend draws from the allowance first, then purchased credits. The user-facing unit is credits; euros (the subscription charge and each top-up) are retained for accounting.
- **Subscription / allowance** — the plan (operator-set) that grants the credit **allowance** (default 1200 per month), available **monthly** (default €9.99/month) or **annual** (three months free, about 25% off, default nine times the monthly price). The monthly allowance resets each month; the annual allowance is a yearly pool (twelve times the monthly) that resets once a year. It does not roll over. The subscription is the normal way to use the products; credits are overage on top of it (subscribe-first).
- **Free taste** — the one-time credit grant (default 80) every new account gets on registration, once per verified email, usable on any one product: a real, complete result, enough to see a product work, not to run a business on.
- **Knowledge Assistant** — the second product: the owner drops in his information (PDF, Word `.docx`, or pasted text) and gets one shareable, hosted assistant link that answers other people's questions from that information only, 24/7, in the asker's language, honestly saying when it does not know. The **Answer for me** shape. One assistant per account.
- **Source** — one document or text block the owner adds to his Knowledge Assistant. Each source is its own unit, embedded once and charged once; updates are per source, never a full rebuild.
- **Room / room password** — the Knowledge Assistant's shareable public surface (the "room") and the optional shared password that gates it. Off by default (the link is open); when set, opening the link asks for the password before any question. The owner can rotate it whenever he likes, which immediately locks out everyone who had the old one. One shared secret, never per-person logins for askers.
- **RAG (retrieval-augmented generation)** — the Knowledge Assistant's engine: embed each source once (OpenAI, retrieval only), then for each question retrieve the few most relevant pieces and have Claude answer from those. Keeps per-question cost flat as the owner loads more, keeps answers grounded, and is capped deliberately so the product stays small and profitable.
- **Agreement** — a contract an owner brings to the **AI Agreements** product: he scans it, signs it on the document (a drawing or his typed name), and downloads or sends it; a valid simple electronic signature under EU eIDAS. (Stiliyan can also issue one from the Operator Dashboard, the back-office path.)
- **Founding phase** — a studio-era launch concept (a free MVP build for the first few clients) that the product-company model supersedes with the **free allotment of credits** every owner receives on registration to try a product without commitment. The operator flag is retained but dormant and no longer drives the Home. (Whether to remove it entirely is a Global Open Question.)
- **Info experience** — the open, no-email clickable Q&A (the small scoped chatbot was removed in 0.32.2).
- **Operator Dashboard** — Stiliyan's private `/admin` surface (`admin` feature): the leads/diagnostics pipeline, follow-up tracking, credit/product analytics, and the Settings controls (gift credits, recompute matches, account moderation). Operator-only; never client-facing. (The agreement-lifecycle, founding-phase, and info-Q&A controls were removed across 0.60.0 to 0.63.0.)
- **Security & Abuse Protection** — the cross-cutting platform requirement (`security` feature): server-side input validation + sanitization, rate limiting, a global daily LLM-spend kill-switch, Cloudflare Turnstile, prompt-injection defense, and OWASP hardening. Invisible to honest visitors.
- **House Style / Client Brand Applied / Client Frontend Provided** — the three design tiers (context for "how it works" copy, not a site feature at MVP).

---

## Features

<!-- Feature sections, in this order:
  1. Language (English only)         key: i18n
  2. Site Shell & Marketing Pages    key: pages
  3. Passwordless Accounts & Auth    key: auth
  4. The Diagnostic                  key: diagnostic
  5. The Info Experience             key: info
  6. Credits & Wallet                key: credits
  7. Products (Productized Automations) key: products
  8. Matching (diagnostic ↔ product fit) key: matching
  9. Agreements & E-Signing          key: agreements
 10. AI Agreements (first self-serve product) key: ai_agreements
 11. Operator Dashboard              key: admin
 12. Security & Abuse Protection     key: security   (cross-cutting platform requirement)
-->

## Feature: Language (English only)

> Internal feature key: `i18n`. Foundational. Every other feature renders through it.

### Overview

The entire site and the agents work in **English only**, serving an international audience. There is no language detection, no in-app language toggle, and no per-user language setting. The visitor reads everything in one consistent language: English. (This is a change from the earlier English-and-Italian plan; Italian has been removed across the application.)

### Business Goal

English is the widest net, and a single language keeps the product simple, fast to ship, and consistent. Agorem serves owners internationally in one clear language rather than maintaining a half-translated experience. Removing the second language removes a whole class of friction (mixed-language screens, wrong-language emails, translation drift) and lets every word be carefully written once.

### User Problem

- A visitor needs the site, the diagnostic conversation, and his report to read clearly and consistently, with no half-translated screens.
- A second language that is even slightly out of date or inconsistent reads as careless, the opposite of "premium operator".
- The owner should never have to hunt for a language control or be guessed at; he simply reads the site as written.

### User Value

- Everything he reads (pages, the diagnostic conversation, his report on screen and by email, his account, the payment surface) is in one consistent language, carefully written.
- No language prompt and no toggle to fuss with; the experience is the same for everyone.

### Core Functionality

- One language only: **English**. No Italian, no Bulgarian, no third language, and no in-app language switch.
- All client-facing copy ships as static English strings; there is no locale on any request, no detection, and no set-language endpoint.
- Every surface is English: marketing pages, the info Q&A, the diagnostic conversation, the report (on screen and emailed), the account area, agreement text, and the payment surface (the Stripe checkout page and the receipts/invoices).
- The **Interviewer** operates fully in English. The matcher that selects the fitting products is internal and produces no client-facing prose.
- A **product** may read a document the owner brings in another language (his own contract, including a non-English or Cyrillic one) and report on it in English; that is a product capability, not the app's interface language.

### Success Criteria

- Every visitor, anywhere, lands on an English site with no detection step and no prompt.
- No client-facing screen, email, agreement, or agent reply is anything but English.
- There is no language toggle, no set-language endpoint, and no per-user language field anywhere in the product.

### Constraints

- One language only. Adding a second requires a BRD change.
- Public marketing **content posts** are out of scope (those live on social, English only per the Marketing Plan); this feature is about the **site and agents**.
- A product reading a foreign-language document the owner brings in is allowed and reports back in English; the app's own interface and every agent reply stay English.

### Open Questions

- Legal pages (Privacy, Terms, Acceptable Use) are now real, Agorem-specific English content; the footer's GDPR link maps to the Privacy Policy. (No second-language version is needed.)

---

## Feature: Site Shell & Marketing Pages

> Internal feature key: `pages`. The calm public surface every visitor sees first.

### Overview

One calm public surface built around a single rich, scrolling Home that tells the whole Agorem story in one read, plus a **Products storefront** that is the heart of the site, and a short About, plus the shared header and footer. It is built to a single rule: on any screen it is instantly clear what this is and what to do next, with one obvious action and nothing that does not earn its place. The Home folds in what used to be the separate How it works and About pages, so a visitor gets the full picture without hunting across the site. The Diagnostic, account, and signing surfaces are their own features; this feature is the shell, the scrolling Home, the Products entry, the short About, and their shared calls to action.

### Business Goal

Turn the right visitor into someone who uses a product. The site is the storefront for Agorem's ready-made automations, and the home of the free diagnostic that helps a visitor find the products that fit him. Its calm restraint is itself the proof that Agorem is a serious product brand, not another vendor selling magic.

### User Problem

- Marco is wary and time-poor; he gives a stranger about two seconds and ignores anything generic or cluttered.
- Most AI sites bury the point under hype, competing buttons, and noise; Marco needs to grasp what this is and what to do next instantly.
- He needs to see that a real, named engineer stands behind the work before he trusts it.
- A page that is too sparse reads as unfinished or amateur and loses him as fast as clutter does; he needs enough substance to take it seriously while still grasping the point at a glance.

### User Value

- Every page answers one question and offers one obvious action, no clutter, no decision fatigue.
- He sees a ready-made product he can try today with free credits, and, if he is unsure which one fits, a free honest diagnostic that points him to it. He starts small with no leap of faith, no sales call, and no custom project.
- A single honest line, Stiliyan by name, tells him a real engineer stands behind the products.
- The Home reads as one calm story (what Agorem is, why it matters, the products it offers, how it works, and the one step to take) in a single scroll, so he never has to dig.

### Core Functionality

- **Header (every page):** the real `agorem` wordmark top-left (links home); a **minimal** nav kept to what matters, with **Products as the prominent path** and a quiet diagnostic finder; a quiet sign-in link that becomes a small account link once signed in (never prominent). About moves to the footer. How it works is no longer its own page; it is a section of the Home. (No language toggle: the site is English only.)
- **Footer (every page):** a single line about Agorem and a quiet row of links (About, Privacy, Terms, GDPR), plus a quiet row of **social links** (Facebook, X, LinkedIn) the operator sets at runtime from the dashboard. A social link left empty simply does not appear, so the footer never shows a dead icon, and adding or fixing an address is a runtime edit rather than a frontend rebuild and redeploy. No α (it is favicon and app icon only, never page decoration) and no language toggle (the site is English only).
- **The Home, one scrolling story (six bands):** a single page a visitor reads top to bottom, each section one idea. The Home keeps its existing band structure and design exactly; only the content and the order of emphasis change. In order:
  1. **Hero:** a confident, type-led headline that states what Agorem makes (simple automations where AI agents do the work, no hype, no price), **one primary action to browse the products**, a quiet second path (the free diagnostic that finds the products that fit you), and a quiet trust line naming Stiliyan. The hero does not surface any founding-phase offer.
  2. **Why automate (the hook):** one honest statement of the problem Agorem solves (the repetitive work eating an owner's week) and why a ready-made automation is worth trying, in plain, confident language.
  3. **What changes (the three outcomes):** the band that makes the payoff concrete. It does not list what Agorem offers (the catalogue lives on the Products page); it names what an owner gets back when a product takes work off his plate: hours back, money kept, and the job off his mind. The free diagnostic is named as the quiet way to find which product fits. **No custom-software path appears here.** No price beyond what product cards carry in the storefront.
  4. **How it works:** the product-fit flow in plain words (describe your business, get an honest diagnosis, get matched to the products that fit and try them with free credits, and the library keeps growing), closing on the honesty note that the read is genuine (sometimes nothing fits yet, and it says so). This folds in the old How it works page. No build or maintain step. (The standalone-tool boundary, a product never touching your existing systems, lives in the Trust band, stated once.)
  5. **Why trust this:** substance without invented numbers (Agorem is pre-launch): the honesty promise, the concrete kinds of repetitive work Agorem's products take off an owner's hands, and the named engineer, Stiliyan, folded in as the human proof (this also carries the essence of the About page). Vanity statistics are deliberately not used; real figures appear here only once they are true.
  6. **Closing invitation:** a final, calm restatement of the one action (browse the products), with the diagnostic offered quietly beneath it as the finder.
- **Products page:** the storefront entry and the heart of the site (the grid, cards, detail, and wallet live in the `products` and `credits` features); reachable from the nav and from the Home.
- **About page:** kept but short, the fuller human story for anyone who wants it; ends with the primary action (browse the products), the diagnostic offered quietly.
- **The single primary CTA per surface:** **browse the products** is the one primary action, present on the Home and on every page; the free diagnostic is always the quiet second path (a calm "not sure which fits?" finder), never a competing primary. Strictly one primary button per surface.
- **Founding-phase flag:** dormant. It is superseded by the free allotment of credits every owner gets on registration; it does not lead the hero. (Whether to remove it entirely is a Global Open Question.)
- **Modern, fully in brand:** the Home keeps the existing brand and design system unchanged (cream surface, warm-black ink, Cormorant + Inter, the α mark, generous whitespace, the cream and warm-black band rhythm). This pivot changes content and emphasis only, never the visual system.

### Success Criteria

- A first-time visitor can read the Home top to bottom and come away knowing what Agorem is, the products it offers, how it works, who stands behind it, and the one step to take.
- The Home no longer reads as sparse or unfinished; it feels like a modern, premium site while staying calm and uncluttered.
- The primary action (browse the products) is the single most prominent element on the Home and on every page; the free diagnostic is present but visibly quieter, never a competing primary.
- No invented statistics and no hype appear anywhere; every proof point is honest.
- No custom-software, build-for-you, studio, or sales-call language appears anywhere on the site; custom work is invisible on the brand.
- The site renders the full brand (cream surface, warm-black ink, Cormorant + Inter, the α mark, generous whitespace, the cream and warm-black band rhythm) with no off-brand colour, no second visual system, and no dark mode. The visual system is unchanged by this pivot.
- Mobile-first and fully responsive.

### Constraints

- Pages at MVP: the scrolling Home, Products, and a short About, plus the Diagnostic, account, and sign surfaces from other features. The standalone How it works page is retired and lives as a Home section. No blog, no case-study library, no pricing page (product credit costs live on the product cards; no custom-project price appears anywhere).
- Strictly one primary action per page and per section; the primary is the products path, secondary cues (including the diagnostic finder) stay subdued.
- **No custom or freelance work appears anywhere on the site** (not the hero, the bands, How it works, the footer, or About). It lives off-platform and is never marketed here.
- No invented metrics or vanity statistics while pre-launch; every proof point must be honest. Real numbers may appear only once they are true.
- Brand and design system are fixed and unchanged by this pivot: cream surface, warm-black ink, Cormorant + Inter, the α mark, the band rhythm. No dark mode, no neon, no second visual system, no hype.
- Legal pages are real, Agorem-specific content (Privacy, Terms, Acceptable Use), linked from the footer.
- Mobile-first and fully responsive; Marco may arrive from a LinkedIn DM on his phone.

### Open Questions

- Does "Products" appear in the nav and grid before a second product is live? (Default: yes. AI Agreements is the launch product, so the grid is populated; the catalogue grows one finished product at a time.)
- When the standalone How it works page is retired, should its old address send visitors to the matching Home section, or simply disappear? (Default: send them to the Home section so any existing link still lands somewhere sensible.)
- About page contact surface: does it link out to LinkedIn/WhatsApp, or only route into the products and the diagnostic finder? (Default: routes to the products, with the diagnostic as the finder; "where to find Stiliyan" is answered in the info Q&A.)
- The exact primary-action label (for example "Browse products", "See the products", "Try a product") is a copy decision for `/copy`, not fixed here.

---

## Feature: Passwordless Accounts & Auth

> Internal feature key: `auth`. One passwordless account holding a client's credits, his diagnostics, and the products he has used (each product keeps its own outputs inside it). Foundation for `credits`, `products`, `agreements`, and the diagnostic's report-unlock.

### Overview

The site has accounts so a client can hold the credits he spends on products, revisit his diagnostics, and reach the products he has used. Each product keeps its own outputs and history inside it (for example, the agreements he created and signed live inside the AI Agreements product, not as a separate account section). Login is passwordless and code-based. One mechanism underpins everything (prove identity by email): a **one-time code (OTP)** sent to the inbox, used both to log in or register an account and to unlock a diagnostic report. The visitor types a short code where they already are, so it works the same across browsers and on mobile, with no link to open somewhere else. There is no password to create, reset, or remember.

### Business Goal

Remove every bit of account friction for a non-technical owner while still establishing a verified identity strong enough to (a) attach credits to a real person and (b) make a signature valid under eIDAS. One way in, nothing to memorise.

### User Problem

- Passwords are friction and a support burden; Marco won't create one to try a product or read a report.
- Yet credits represent money and agreements are legal — the system must know *who* this is, verifiably, by email.
- The same person appears in several flows (diagnostic, products, signing) and shouldn't be asked to identify himself in three different ways.

### User Value

- He enters his email, types the short code from his inbox, and he's in, in the same browser he started in, no password and no link to chase across devices. A first-time visitor is asked for his name once, right after the code.
- His one account quietly holds his credit balance, his diagnostics, and the products he has used, each product opening to its own outputs and history.
- One identity by email, nothing else to manage; no phone number to give, no contact settings to maintain.

### Core Functionality

- **Code login/registration:** the visitor enters his email; a one-time code is emailed; he types it to log in. If the email is new to the site he is asked for his name (one field) right after the code, then he is registered and in; if it already has an account he is logged straight in. The email step looks and behaves identically either way, so it never reveals whether an address is already registered. At registration the name step also takes the consent agreement (Terms + Privacy) (see Feature: Profile, Consent & Privacy).
- **One shared code mechanism:** the same one-time-code machinery unlocks a diagnostic report and logs a visitor into an account. **Completing a diagnostic logs the visitor in:** finishing it already proves the email by code, so the system creates or links the account and starts the session at that moment. The assessment is saved to the account and the visitor can go straight to products with no separate login. (A visitor who is already signed in is never asked for a code in the diagnostic.)
- **Session:** after a code is verified, the visitor holds a session until it expires; signing out clears it. The session is a secure sign-in token the app holds in the browser and presents on each request, **not a cookie** (reversed 2026-07-05, see Cross-Feature Decisions). This is what lets login work identically on every browser and device, including Safari and iPhones, when the website and the service behind it sit on different web addresses (where a cookie was silently blocked).
- **Account area (deliberately tiny, no settings sprawl; a calm stack of cream cards under the ink masthead, with the activity log at the bottom):**
  - **Credits** — current balance with an easy top-up (the wallet UI; logic lives in `credits`).
  - **Products that fit you** — the products the client's latest diagnostic pointed him to, as cards he can open and try (data owned by `matching`, from the single most recent diagnostic). This is the diagnostic's only presence in the account: there is no "Your diagnostics" history list, no per-diagnostic document, and nothing to download. Only the latest diagnostic is kept (a new one replaces the old), so there is no history to revisit. The fourteen-day re-run cadence is not shown here; it is shown on the diagnostic page itself, when he tries to run again. Erasing the stored answers is not a separate control: deleting the account erases them (the right to erasure), which is the honest boundary (the diagnostic is part of the account, not a thing you keep or discard on its own).
  - **Your used products** — the products the client has used; opening one shows that product's own outputs and history inside it (for example, the agreements he created and signed live inside the AI Agreements product). Each product owns its outputs; there is no separate documents-or-outputs section in the account.
  - **No contact section.** Email is the only contact detail; no phone number or preferred channel is stored.
- **Quiet entry point:** a sign-in link in the header; once signed in it becomes a small account link, never prominent.
- **One identity:** the email is the spine. The same verified email that logs a client in by code is the one that unlocks his diagnostic and underpins his signatures.

### Success Criteria

- A new visitor goes from "enter email" to "signed in" by typing one emailed code (and his name once), with no password and no link to open elsewhere.
- A returning visitor with a valid session lands straight in his account; an expired session sends him back to the one-screen login.
- A client's credits, his diagnostics, and the products he has used are always reachable from exactly one place, his account; a product's outputs (such as a signed agreement) live inside that product.
- Login and code-request responses don't reveal whether an email is already registered (no user enumeration), and their timing is equalised. The name is asked only after a valid code is entered, so someone who cannot read the inbox never learns whether an account exists.

### Constraints

- **Passwordless only.** No password field anywhere, no social login at MVP.
- The account holds credits, the client's own diagnostics, and the products he has used (each product holds its own outputs), plus a **tightly-scoped settings area** (name, marketing preference, delete account, see Feature: Profile, Consent & Privacy). No separate signed-documents section (those live inside the AI Agreements product) and no contact channels beyond email. The settings area stays minimal: no phone, no language setting (the site is English only), no broad preferences, no settings sprawl.
- **No magic links: account login is by emailed code only.** A code works identically across browsers and on mobile, where a link would open in whatever app owns the inbox (the wrong place).
- Email delivery is a hard dependency (login + diagnostic codes, report and agreement copies); a transactional email provider (Resend) must be configured.
- One-time codes are single-use, time-limited, and attempt-capped.
- Personal data handling must be GDPR-respectful (it's an EU-facing product); minimise what's stored and logged.

### Open Questions

- Session length / "remember me" duration? (Default assumption: a long-lived 30-day sign-in token, mirroring the example projects; confirm.)
- Is account creation possible *independently* of buying credits or signing (i.e. a bare "log in" with nothing to hold yet), or only reached through those flows? (Default: login is reachable any time, but the account simply shows empty states until there's something to hold.)
- ~~Does the diagnostic's OTP-verified email auto-create/link an account, or stay a lightweight contact record until the person later does a magic-link login?~~ **Resolved 2026-06-02; revised 2026-06-03 (code-login unification):** the diagnostic's code verification now **creates or links the account and logs the visitor in** at that moment (the email is proven), so the result is immediately his and the products that fit him show on his account with no separate login. An already-signed-in visitor's diagnostic is linked from the start (no code needed). A new account created via the diagnostic may have no name until the visitor sets one (the diagnostic never asks for a name); a new account created via login is asked for a name right after the code. Identity stays email-based throughout.

---

## Feature: Profile, Consent & Privacy (GDPR)

> Internal feature key: `account` (extends `auth`). The thin account layer that makes Agorem lawful: a tiny editable profile (name + marketing preference), recorded GDPR/terms consent at account creation, account deletion (the right to erasure), and the real Terms, Privacy, and Acceptable-Use documents. Built so the planned admin marketing tab can segment customers.

### Overview

Every Agorem account carries a small, editable profile (the person's name and a marketing preference) plus a recorded consent that they accepted the Terms and the Privacy Policy. Consent is taken at the moment an account is born; the profile is completed in a calm modal on first sign-in and editable any time from account settings, where the owner can also delete their account. The site's legal documents (Terms of Service, Privacy Policy, Acceptable Use Policy) are real, Agorem-specific content in English.

### Business Goal

Be lawfully compliant for an EU-facing product (recorded consent, a real privacy policy, the right to erasure) with the least possible friction and the least data. The product is English only, so every customer is emailed in English; there is no per-customer language to capture.

### User Problem

- Agorem must be GDPR and terms compliant before launch, which needs recorded consent, real legal pages, and a way to delete an account.
- A customer created by finishing the diagnostic has no name, so their record is incomplete.
- A customer has no way to correct their name, change their mind about marketing, or exercise their right to be forgotten.

### User Value

- A clear, one-tick agreement to plain-language Terms and a Privacy Policy that actually describes what Agorem does with their data.
- A tiny, calm profile they control: their name and whether they want occasional product news, changeable any time.
- The confidence that they can delete their account and personal data whenever they want.

### Core Functionality

- **Recorded consent at account birth.** Wherever an account is created (the registration name step, and the diagnostic email-verification step), the visitor ticks one required agreement: they accept the Terms (which include the lawful-use rules and the affirmation that they are at least 18 and authorised to act for their business) and the Privacy Policy. The acceptance is stored with a timestamp and the version of the terms agreed to.
- **No per-customer language.** The product is English only, so the account stores no language field; every email Agorem sends is in English. There is also no "country" field.
- **A calm profile-completion modal.** On sign-in, if the profile is incomplete (missing name, or no recorded consent), one modal asks for exactly what is missing: name and the consent tick, plus the optional marketing choice. The name is pre-filled when already known. It is the one place a new customer sets themselves up, and nothing more.
- **A tiny account-settings area.** From the account, the owner can edit their name, turn the marketing preference on or off, and delete their account. Nothing else (still no phone, no language setting, no contact channels, no settings sprawl).
- **Marketing preference (opt-in) and unsubscribe.** A clear, separate, default-off choice to receive occasional product news. It can be turned off any time in account settings; when Agorem later sends marketing email, every such email also carries a one-click unsubscribe link. Transactional email (codes, reports, receipts, agreement copies) is never marketing and has no opt-out.
- **Delete my account (the right to erasure).** From account settings, the owner can permanently delete their account. This cancels any active subscription, erases their personal data (name, diagnostics and reports), and signs them out. Two things are kept, anonymised, because the law requires it: financial records (payments and the credit ledger, for accounting and tax) and any agreements they have signed (legal evidence the other party relies on). The owner is told this plainly before confirming, and a confirmation email then follows (to the address captured before it is erased) stating plainly that the personal data is gone and naming the two things kept by law. Purchased credits are forfeited; self-deletion is not a refund path.
- **Real legal documents (English).** The Terms of Service, Privacy Policy, and Acceptable Use Policy are written specifically for Agorem, describing the actual data collected (email, name, consent, diagnostics, agreements, and payments via Stripe), the actual sub-processors (the AI provider, the payment processor, the email provider, the bot-check provider, the application host, and the database host), the legal bases, retention, and every data-subject right. They replace the placeholder pages and are linked from the footer and from the consent tick.

### Success Criteria

- No account can be created without a recorded consent (timestamp + terms version), via either the registration or the diagnostic path.
- The operator can list customers for the marketing tab (segmented by marketing preference, not language: the product is English only).
- A customer can edit their name, change their marketing preference, and delete their account, all from account settings.
- Deleting an account cancels the subscription, removes personal data, keeps the legally-required financial and signed-agreement records anonymised, and prevents further use of that account.
- The marketing preference defaults to off; a customer who never opted in is never sent marketing; an opt-out is always honoured.
- The Terms, Privacy, and Acceptable-Use pages carry real Agorem-specific content in English, accurately listing the data collected and the sub-processors used.

### Constraints

- **No language or country field is collected.** The product is English only, so there is no per-customer language; the marketing tab segments on the marketing preference. Billing country, where tax needs it, is captured by Stripe at checkout, not stored by Agorem.
- **No age or birth-date is collected.** Legal capacity (18+ and authority to act for the business) is affirmed through accepting the Terms, not stored as a field, in keeping with data minimisation.
- **Consent is granular and honest.** One required agreement covers the Terms (with lawful use) and the Privacy Policy; the marketing opt-in is a separate, default-off choice. Accepting one is never bundled into the other.
- **Erasure respects lawful retention.** Financial records and signed-agreement evidence are retained (anonymised) for the period applicable law requires; everything else personal is erased.
- **The settings area stays tiny.** Name, marketing preference, delete account. No language setting, no contact channels beyond email, no broader settings.
- **The legal text is Agorem-specific.** It is grounded in the real data practices; Agorem never fabricates compliance claims or invents retention figures it cannot support.
- The data controller is **Stiliyan Goshev, operating Agorem (agorem.app) from Bulgaria**; the data-protection contact is **contact@agorem.app**.

### Open Questions

- The exact statutory retention period for financial records under applicable accounting law (used in the Privacy Policy's retention section).
- Whether to host the database (Neon), the backend (Render), and the frontend (Vercel) in an EU region to minimise international-transfer exposure (recommended); the Privacy Policy discloses the non-EEA sub-processors with appropriate safeguards either way (no per-company location is asserted).

---

## Feature: The Diagnostic

> Internal feature key: `diagnostic`. The honest front door: the finder that points an owner to the products that fit, the lead and demand engine, and the first proof of how Agorem thinks.

### Overview

A focused, conversational space that feels like talking to a calm, sharp advisor, because that is what it is. One question at a time: the **Interviewer** asks the seven questions conversationally and adapts, building one evolving picture of the business. From that picture, **Matching** decides which of Agorem's existing products fit the business (see Feature: Matching). The report then shows the products that fit, for the owner to try, or says honestly that none fit yet. (Simplified 2026-06-20: the diagnostic is a pure product matcher. The earlier Evaluator verdict and the AI-written assessment are removed; the report contains no AI-generated client-facing prose, only the matched products or a single honest no-fit line.) The report appears on screen and arrives by email. It never pitches a custom build.

**Identity comes first (a cost and trust gate, revised 2026-06-15).** The conversation costs real AI money on every answer, before any payment, so a visitor proves a real email **before** the interview, not after. A signed-in owner begins straight away; an anonymous visitor signs in first with a one-time email code (the existing passwordless login, which also takes his consent; his name can come later). This single change means **no AI is spent until a real inbox is verified**, which removes nearly all bot and throwaway abuse, captures every diagnostic as a lead, and lets the system tell a returning owner he already has a recent assessment **before** spending anything. It adds a little friction at the door, accepted deliberately: the founder cannot afford an unbounded, unauthenticated AI bill.

### Business Goal

Point the owner to the products that fit his business, or tell him honestly that none fit yet, so he can try the right tool with free credits and no sales call. It is the brand's central promise (honesty first) made operational, and it does three jobs in ascending order of long-term value: **lead capture** (every completion leaves a qualified lead with a documented problem), **demand capture** (every "nothing fits yet" is a logged unmet need that shapes what gets built next), and **product matching** (the immediate value to the visitor). Early, with a small catalogue, it is mostly a discovery-and-lead engine; as the library grows it becomes mostly a matcher.

### User Problem

- Marco is tired of hype and afraid of being sold something that won't work; he wants the truth about whether AI even helps him.
- He doesn't want to fill in a wall of form fields or talk to a pushy salesperson; he wants a calm conversation that actually listens.
- He needs to know what happens next: which ready-made products fit him and how to try them.

### User Value

- A real conversation, one question at a time, that adapts to his answers and never asks the same thing twice.
- An honest read, including a clear "nothing fits yet", which earns trust even when the answer is no.
- A direct answer: the products that fit his business, ready to try, or an honest none. No essay to read, no advice to act on, just the matching products.
- A clear next step: the ready-made products that fit him, there to try with free credits, with no sales call and no custom pitch.

### Core Functionality

- **Entry from any page** via the single primary button; the screen clears to one calm conversation — no menu noise competing.
- **One question at a time:** the Interviewer asks; the visitor answers in his own words; the next question appears only after the last is answered. It adapts to what he says and probes for detail. The backbone is **the seven questions** (see Glossary / Diagnostic Questions doc), asked conversationally — not a fixed form.
- **Resume where he left off (no lost progress).** The owner is signed in before the interview begins, and the conversation, the picture of his business, what has been covered, and every answer, is saved after each turn. So an owner who closes the browser or steps away part-way through keeps his place: returning to the diagnostic picks up at the last unanswered question with everything he already said intact, never starting over and never re-asking what he has already answered. An in-progress diagnostic stays resumable for a bounded, operator-set window of inactivity; one left untouched well beyond that window is eventually cleared, and returning then begins a fresh conversation. A *completed* diagnostic is never resumed; it is governed by the existing fourteen-day re-run cooldown.
- **Gibberish does not advance the conversation.** When an answer is genuinely unintelligible (random characters, keyboard mashing, words with no meaning in context), the diagnostic does not pretend to understand it and move on. It keeps the visitor on the same question and asks again, gently and with an example, so an honest person who was unsure gets a second chance and a deliberate time-waster gets nowhere. After three unintelligible answers in a row it ends honestly ("we could not read your business") and that counts as a completed run, so the fourteen-day cooldown applies. One clear answer resets the count.
- **One shared picture of the business.** The Interviewer reads and writes a single evolving picture of the business as the conversation goes, so nothing is asked twice. That picture is what Matching reads to decide which products fit; there is no separate assessment agent.
- **The output is which products fit, decided by Matching, with no readiness verdict.** The diagnostic no longer reaches a four-way automatability verdict and no longer writes advice. From the captured business picture, Matching selects which catalogue products fit the business, or none (see Feature: Matching). The owner sees the products that fit, never a verdict label or a readiness grade. **Whether a tool can technically connect is never part of the decision**; it is a detail to verify later, never a reason to withhold a fit. A business with genuinely fitting work sees its products; a business whose work no product handles sees an honest no-fit. That a business has not yet written its process down is never a reason to withhold a fit, because documenting it for the first time is step one of using the product.
- **Email + code to unlock:** after the questions, the visitor enters an email and receives a one-time code; entering it reveals the assessment. Email is the only contact detail captured; no phone number or preferred channel is asked.
- **The report** appears on screen and is emailed: calm, no price, no invented detail. When products fit, it shows those product cards (each in its own approved title and one-liner) for the owner to try with free credits; it does not add an AI-written explanation of why. When nothing fits yet, it shows a single honest, fixed line and stops there; it does not enumerate the catalogue and does not promise a follow-up (the reach-out-when-something-fits flow is a deferred, separate feature).
- **The hand-off close:** the recommended products to try with free credits (or the honest "nothing fits yet"), and beneath it one optional line, "Is there something specific you wish a tool could do for you?", a single text box he can fill or skip. **This is the entire feedback and demand-capture system on the site.** No feedback button, no ratings, no second chatbot.
- **Guardrails (hard rules), now mostly structural.** Because the report carries no AI-written client prose, most prose risks disappear by construction: there is no place to quote a price, invent a custom build, claim certainty, promise contact, assert what a third-party tool can do, or state a figure the owner never gave. The one remaining AI step, choosing which products fit, can only ever select products that actually exist in the catalogue (any invalid selection is dropped), or honestly select none.
- **English:** the Interviewer and the assessment work fully in English.
- **Returning-visitor continuity.** When a business comes back, the diagnostic builds on what it already knows rather than starting from zero. For an anonymous visitor (identified only by the email he verifies at the end), the prior read informs the new assessment and the operator's view. For a **signed-in** visitor (already identified by his account), the conversation itself can pick up where it left off ("last time you mentioned X; has that changed?"). The seven questions are never silently skipped for an anonymous visitor. The prior picture is always English and is carried into the new conversation rather than lost.
- **A signed-in visitor's diagnostics live in his account.** If he is logged in, the diagnostic is attached to his account and every diagnostic he has run is viewable any time from his account, alongside his credits and the products he has used. Because he is already identified by login, he is not asked for an email code again to see his own report.
- **An empty diagnostics section invites the owner to run one.** When a signed-in owner has never run the diagnostic, the account does not leave a dead "none yet" line: it states briefly why the diagnostic is worth running (it finds the products that fit his business, free and with no sales call) and offers a single button that starts it.
- **Calm re-run handling (no duplicate noise).** Running the diagnostic again for the *same* business within a short window (default fourteen days, operator-set) re-serves the existing honest read with a quiet "your last read was recent" line, rather than producing a near-identical new report and a duplicate operator alert. A business changes over weeks, not hours. This is a soft convenience, never a lock: the conversation is always available, and a **different** business is always a full new diagnostic, so a person with several businesses is never blocked.
- **The operator is exempt from the diagnostic limits, for testing.** The person on the operator allowlist, recognised by his signed-in identity, can run the diagnostic freely: neither the fourteen-day re-run cooldown nor the per-day report cap applies to him, so he can test the conversation as often as he needs. This is keyed to his authenticated operator session (not merely to typing the operator email), so it cannot be abused, and the global daily AI-spend ceiling still applies. Every normal-client limit is unchanged.

### Success Criteria

- A visitor can complete the seven-question conversation, verify an email code, and receive a coherent on-screen + emailed report in English.
- A returning business gets a read that reflects what was learned before (continuity), and a person with multiple businesses can diagnose each one without being blocked.
- A signed-in visitor finds every diagnostic he has run in his account, and is not asked to re-verify his email to read his own report. A signed-in owner who has never run one sees, in his account, a short reason to run it and one button that starts it.
- An owner who closes the browser part-way through and returns to the diagnostic (within the resumable window) sees the same conversation continue from the last unanswered question, with nothing he already said lost and nothing already answered asked again, and with no extra AI spent to resume.
- A run answered with gibberish is held on the same question and stops after three unintelligible answers in a row (consuming the fourteen-day cooldown), so it never marches through all seven questions; a real person who gives one unclear answer and then a clear one continues uninterrupted.
- Every report shows either the products that fit (to try with free credits) or the single honest "nothing fits yet" line, 100% of the time, with no AI-written assessment in between.
- No client-facing report ever contains a price, a guaranteed outcome, invented build specifics, a promise of future contact, a claim about a third-party tool's capabilities, a figure the owner never gave, or a product that does not exist. Because the report shows only fixed copy plus real product cards, these are prevented by construction rather than caught after the fact.
- A fitting business reaches its products through the matcher, and a business no product fits reaches the honest no-fit line, confirmed by the matching eval at temperature 0 (the same input always yields the same matches).
- Stiliyan receives, per submission, a clear picture of the business (the shared memory, the matched products or an honest no-match, and the verified email) sufficient to read demand and decide what to build next.
- The optional "wish a tool could do" answer is captured when given and never required. No phone or channel is captured; email is the only contact detail. It is submitted only by the signed-in owner who ran that diagnostic, recorded once per diagnostic (a second attempt is refused, not silently overwritten), and offered only until it has been given; it cannot be submitted empty or written by anyone other than its owner.
- A diagnostic flagged as illegal is recorded as flagged and is findable by the operator in the dashboard (by a flagged marker and filter, and by the session reference in the alert), so the operator alert always points to something he can open. The alert itself carries no flagged content.
- The operator can run the diagnostic repeatedly for testing, unaffected by the fourteen-day cooldown and the per-day report cap, while every normal-client limit is unchanged.

### Constraints

- **Seven questions are the backbone** — asked conversationally and adaptively, not as a rigid form. The set is fixed; changing it is a BRD change.
- **No scores, no price, no promise shown.** The visitor sees the products that fit or an honest no-fit, never a numeric score, a price, a guarantee, or a readiness verdict. (The four-verdict taxonomy is removed; see Feature: Matching.)
- **The report contains no AI-written client prose.** It is assembled from fixed copy and the matched products' own approved wording. There is no assessment essay to verify, because none is generated.
- **The one AI decision is a closed-set selection, verified.** The matcher chooses only from the real catalogue; an invalid choice is dropped, and the choice is reproducible (it runs at the most deterministic setting). There is no free-form prose to re-prompt or to fall back to a template, because the report generates none.
- **A verified email is required to BEGIN the diagnostic (not just to see the report); the wish-box is optional. No phone or channel is captured (email only).** A signed-in owner begins straight away; an anonymous visitor signs in first with a one-time code (the passwordless login, which also records consent; the name is optional at this point and can be set later). The conversation, the report on screen, and the emailed copy all follow that single sign-in, with no second code.
- **The wish-box is a one-shot, owner-only capture.** The optional "wish a tool could do" note is submitted only by the signed-in owner who ran that diagnostic (the same identity gate as the rest of the flow, never an unauthenticated write and never addressable by a guessed diagnostic reference), and is recorded **once per diagnostic**: a wish can be set a single time, not overwritten again and again, and once set the box is no longer offered (so the "already sent" state survives a page reload, not just the current screen). It is rate-limited per owner like any other owner action, and an empty box cannot be submitted. This keeps the wish consistent with the identity-first diagnostic and prevents the single wish field from being rewritten or written by anyone other than its owner. (Hardened 2026-07-06 after staging QA found the submit was the one diagnostic write left unauthenticated, unowned, on the loosest per-address rate limit, and endlessly re-submittable; the fix adds no new data, no new contact channel, and no schema change, and does not change where the wish goes: the operator still reads it in the Leads pipeline.)
- The report is honest by construction; "nothing fits yet" must be a possible, gracefully-delivered outcome.
- No human-in-the-loop inside the flow: the agents produce the report directly. The operator may review leads afterward in the dashboard, but that review is internal and is never promised to the visitor.
- **The 14-day re-run cooldown is checked BEFORE the interview, not after.** Because identity is now known at the door, a returning owner whose last assessment is within the window is shown his existing report immediately, together with the date a new one unlocks, and no AI is spent. (Trade-off accepted: this is a per-owner gate, so an owner with several businesses waits the cooldown between them rather than running two back to back; reasonable while cost is the priority, revisited if multi-business demand appears.) The per-verified-email/day generation cap (default five) remains as a backstop. Calm copy throughout, never a harsh error.
- **Gibberish answers are caught per question, not at the end.** An answer that is genuinely unintelligible or not a real response (random characters, keyboard mashing, words with no meaning in context, whether a single repeated character or varied junk) does not advance the conversation: the visitor is held on the **same** question and asked again, gently, with a concrete example to help an honest person who is unsure what to write. A merely short or terse but sensible answer ("yes", "12 hours", "B2B software") is never treated as gibberish. After **3 unintelligible answers in a row**, the diagnostic stops with the honest "we could not read your business" outcome; that counts as a completed run, so the existing fourteen-day re-run cooldown applies (no separate blocking mechanism). A single genuinely clear answer resets the count, so a real person who fumbles once is never penalised. This holds the cost of a deliberate gibberish run to a few attempts rather than the full interview, and it spares a confused real person the experience of being marched through every question on nonsense. After the conversation, one cheap moderation pass still reads the final business picture: clearly illegal or abusive input is refused (no report, the operator is alerted), and a low-signal "not a real business" picture yields an honest "we could not read a business here" rather than a fabricated assessment.
- **A flagged-as-illegal diagnostic is recorded as flagged, so the operator can actually find it.** The flag is a stored, queryable mark on the diagnostic, not something buried inside an ordinary verdict, so the same flagged item the alert names is the one the operator opens in the dashboard (see Operator Dashboard). The operator alert stays **content-free**: it carries no flagged text, only enough to identify which diagnostic to open, and it makes plain that the content is not in the email but is kept for review in the dashboard (never implying the content was deleted). The flagged business picture and transcript are retained only so the operator can review them, on the diagnostic's normal retention clock, and are covered by the same erasure rights as any other diagnostic.
- **Throwaway email domains are blocked** at the sign-in step, so disposable inboxes cannot cheaply defeat the identity gate.
- **The operator is exempt from the cooldown and the per-day cap, for testing only.** The allowlisted operator, recognised by his signed-in identity (the authenticated session, never just the typed email, so it cannot be spoofed), can run the diagnostic as often as he likes. The exemption covers the fourteen-day cooldown and the per-verified-email/day report cap; the global daily AI-spend ceiling still applies to him. No normal-client limit changes.
- **The cost wall is the identity gate first.** No AI runs until a real email is verified; on top of that sit the per-owner cooldown (checked before the interview), the per-email/day cap, per-minute rate limits, and the global daily AI-spend ceiling as the final backstop. (Operationally, rate limiting runs in-process for now; the cooldown and caps are plain database checks on the account, so no external counter store is required.)
- **Resume is per-owner and bounded.** An in-progress diagnostic is resumable only by the signed-in owner who started it (it is tied to his account, never to a guessable link), and only while it is still in progress; once completed it is governed by the fourteen-day re-run cooldown instead of resumed. It stays resumable for a bounded, operator-set window of inactivity (a few days by default), after which a still-unfinished session is treated as abandoned, expired, and purged. So resume never becomes an unbounded store of half-finished sessions, and re-opening the diagnostic costs no extra AI: it replays the saved conversation, it does not re-run it.
- **GDPR commitments for storing + reusing the business picture.** The lawful basis is delivering the read and contact the visitor asked for. Because a prior read is *reused* on a return visit, that reuse is disclosed in one plain English line at the email step. Only the **most recent** completed diagnostic is kept per owner: a new one replaces the prior (no history pile-up), so reuse always reads the single latest picture. It is kept on a finite retention clock (default twenty-four months of inactivity) and then purged; an unfinished, in-progress diagnostic stays resumable for a bounded, operator-set window of inactivity (default three days) and is then expired and purged. A person erases their stored diagnostic by **deleting their account** (the right to erasure cascades to the diagnostic and its transcript); the operator can also delete on request. There is no separate per-diagnostic delete control, which also closes a spam path: a person cannot wipe their diagnostic and immediately re-run, because the fourteen-day cooldown is anchored to the kept diagnostic and only full-account deletion removes it.

### Open Questions

- How is "the shared memory" surfaced to Stiliyan for review? **Resolved:** both — a structured summary is emailed per completed diagnostic, AND every submission is readable in the **Operator Dashboard** (`admin`) leads pipeline.
- ~~Can a visitor resume an abandoned diagnostic later?~~ **Resolved 2026-06-30 (reverses the 2026-06-02 "no resume" decision):** **yes, resume is supported.** Because the diagnostic is now identity-first (the owner is signed in before the interview begins) and the conversation is saved after every answer, an owner who closes the browser or steps away part-way through and returns resumes at the last unanswered question rather than starting over, with no extra AI spent. Resume is per-owner and bounded: an in-progress diagnostic stays resumable for a bounded, operator-set window of inactivity (default three days) and is then expired and purged; a completed diagnostic is governed by the fourteen-day cooldown, not resumed.
- ~~Is there any rate-limit/abuse protection on starting diagnostics and sending codes?~~ **Resolved 2026-06-02:** the conversation's cost is walled *before* an email exists, by the Security feature (Cloudflare Turnstile before the first AI call, per-IP/session rate limits, per-call token caps, and the global daily AI-spend ceiling). The email-keyed controls (the soft re-run cooldown and the per-verified-email/day report cap) are pipeline/inbox hygiene applied *after* the email is verified, on hashed keys, never an enumeration oracle. A per-email cooldown cannot be the cost wall because the email is unknown during the interview.
- ~~Which model powers each step?~~ **Resolved 2026-06-20.** The diagnostic (Interviewer + the matcher) runs on **Haiku 4.5** (a 4/4 live match eval confirmed it; the diagnostic is free, and its only output is a closed-set product match, so the cheaper model is right). **Understand and Sign stays on Sonnet 4.6**: a live Haiku-vs-Sonnet test on a predatory contract showed Haiku misses the unlimited-liability, IP-hostage, and indemnity traps, which is exactly what that product exists to catch.

---

## Feature: The Info Experience

> Internal feature key: `info`. A light, open way to answer the questions a visitor has before they're ready to commit — separate from the gated diagnostic.
>
> **Update (0.32.2): the free-type scoped chatbot was removed; the Info Experience is now the clickable Q&A only.** It needs no AI, which makes Agorem Anthropic-only (the chatbot's OpenAI embeddings were its only non-Anthropic dependency). Anything specific points to the diagnostic. The chatbot capabilities described below are retired.

### Overview

A small open panel reachable from any page, never blocking the main flow: a short list of **clickable common questions** with instant written answers. It is open, no email required, because its purpose is to remove friction for people still deciding. The deep, gated diagnostic is where contact details are exchanged. (The free-type scoped chatbot was removed in 0.32.2; the clickable Q&A needs no AI, which is what makes the stack Anthropic-only.)

### Business Goal

Build trust and guide undecided visitors toward the free diagnostic by answering the pre-commitment questions (what Agorem is, what the products do, what it costs, what happens if nothing fits, and who Stiliyan is) instantly and honestly, without asking anything of the visitor in return.

### User Problem

- A visitor is not ready to hand over an email but still has real questions ("what does it actually do?", "what does it cost?", "who is this?").
- He needs answers he can trust, with zero friction and zero pressure.

### User Value

- The most common questions are one click away, answered instantly in writing.
- It costs nothing and asks nothing: no email, no signup, no pressure.

### Core Functionality

- **Clickable questions:** a short, curated list (how Agorem works, what it costs, what the products do, who Stiliyan is, and **how to get in touch** at contact@agorem.app), each opening an instant written answer. No AI, no cost, no friction.
- **Open by design:** no email required, ever. Its job is to reduce friction, not capture leads.
- **What it will not say:** it never gives a specific price; it points people to the free diagnostic, where real numbers come from.
- **English**, and a **calm placement**: a small panel reachable from any page that never blocks or competes with the single primary action.

### Success Criteria

- A visitor gets a trustworthy answer to a common question in one click, with no email.
- No answer ever contains a specific price.
- The panel is reachable from every page and never interrupts the main flow.

### Constraints

- **Operator-authored answers only** (the curated Q&A, DB-seeded by migration). No open-web browsing, no generated text, no speculation.
- **Never quotes prices**, always redirects price questions to the diagnostic.
- **No lead capture**: open, no email, no gating (the diagnostic is the only place contact details are exchanged).

### Open Questions

- None. The scoped chatbot and its OpenAI-embeddings corpus were retired in 0.32.2 (migration `0020_drop_info_corpus`); the OpenAI retrieval-embeddings exception to the Anthropic-only rule now powers the Knowledge Assistant product (see Cross-Feature Decisions).

---

## Feature: Plans, Credits & Usage

> Internal feature key: `credits`. A **hybrid** model: a monthly **subscription** grants a generous usage **allowance** (in credits), and **credits** cover any overage. One spendable balance per account, every product. Underpins `products`. Requires `auth`. (Supersedes the earlier credits-only model, 2026-06-07; sources: Product Document v17 + Website Specification v10.)

### Overview

Pricing is a **hybrid of a subscription and credits**, in three layers. (1) A **free taste**: every new owner gets a small one-time allowance (80 credits) on registration, enough to run one product once and see it genuinely work, no card required, granted once per verified email. (2) A **subscription** (€9.99/month) that grants a generous monthly **allowance** (1200 credits) which **resets each period**; this is how an owner uses the products regularly. (3) **Credits for overage**: if a subscriber uses up the monthly allowance, he tops up credits (euro-priced packs or a custom amount via Stripe) to keep going. Everything is denominated in the same **abstract credit** unit; products each cost a number of credits according to what their action actually costs. Spending always draws from the monthly allowance first, then from purchased credits, and **only while the subscription is active**: using any credits requires an active subscription, and if the subscription ends the credits are kept but paused (never destroyed), becoming usable again on resubscribe.

The credit is the user-facing unit by design: prices and the allowance read as plain whole numbers, the euro stays out of the moment of use, and the central rate can move without re-pricing every product. The subscription price and allowance, and the free-taste size, are operator-set. Money is tracked in euro behind the scenes (the subscription charge and each top-up) so accounting and invoicing stay exact.

### Business Goal

Make income **predictable** while never being underwater on a heavy user. The two models each fix the other's weakness: a flat subscription alone loses money on a user whose AI cost runs past the fee, and credits alone under-earn because a small business's real usage is low. Together, the subscription gives a predictable base and a capped allowance, and credits cover anything beyond the cap, so the heavy user pays his true cost. The €9.99 plan is priced against worst-case cost, with the whole monthly allowance consumed (credits are already priced the same way).

### User Problem

- A non-technical owner won't commit to a subscription before he has seen the product actually work.
- Unpredictable AI costs make a flat price scary for the business; pure pay-as-you-go is friction for the user.
- He wants to understand what he has: how much of this month's allowance is left, when it resets, and whether he can run a given product right now.

### User Value

- A real, free taste of one product first, no card, so he buys only after he has seen it work.
- One predictable monthly plan that covers normal use of every product, with one balance he understands.
- Clear visibility: how much of the month's allowance is left, when it resets, and whether he can run a given product right now. He only ever tops up credits if he genuinely exceeds the plan.

### Core Functionality

- **Free taste on registration** — every new account is granted a small one-time allowance (default 80 credits), once per verified email, usable on any one product. A real, complete result, never a crippled one; enough to taste a product, not to run a business on. No card required.
- **Subscription with an allowance, monthly or annual** — an owner subscribes through Stripe and chooses how he pays: **monthly** (default €9.99/month) or **annual**. Each billing period grants a generous allowance (default 1200 credits per month) that he spends across any product; the allowance **resets each period** (use it or lose it, it does not roll over). The subscription is the normal way to use the products.
- **Using the products requires an active subscription (credits are active while you are subscribed).** Both the monthly allowance and purchased credits can only be **spent while the subscription is active**. If the subscription ends, the credits are **not lost**: they are kept and simply pause, becoming usable again the moment the owner resubscribes. Nothing is destroyed and nothing expires; the subscription is the key that unlocks the credits the owner already holds. This is disclosed plainly **before any purchase**, so the owner always knows a subscription is required to use credits. (This is the standard tech-company pattern: the assets persist, access needs an active plan. Decided 2026-06-17, "Model C".)
- **The annual plan is three months free** — the annual subscription costs the same as nine monthly payments for a full year of access (about 25% off, roughly €90 a year against €120), so the owner saves three months. Its allowance is a **yearly pool**: the whole year's worth (twelve times the monthly allowance) is granted at the start of the year and resets once a year, not monthly, so the owner uses it at whatever pace he likes. Both plans are operator-priced; the annual price defaults to nine times the monthly so the three-months-free saving is exact.
- **Credits for overage, subscribe-first** — once subscribed, if the monthly allowance runs out he tops up **credits** (a preset pack or a custom euro amount, within operator-set bounds) via a one-time Stripe payment, converted to credits at the central rate; purchased credits persist (no monthly reset). Top-up is for overage on top of a subscription; a non-subscriber, past his free taste, subscribes rather than buying loose credits.
- **One spendable balance, two buckets** — the account spends from one balance made of the monthly **allowance** (resets) plus **purchased credits** (persist). Spending always draws from the allowance first, then from purchased credits, and only while the subscription is active. The free taste behaves like a small starting balance (the one thing usable before subscribing, once).
- **Products priced in credits; per-product affordability** — each product declares its credit cost. A run is allowed only when the spendable balance covers that product's cost. So an owner low on balance may not be able to start an expensive product yet can still run a cheaper one; the UI shows, per product, whether he can run it now.
- **Central euro→credit rate** — a single conversion rate (default 1 credit = €0.01) lives in one place, **operator-set and versioned**, never user-set; it applies to future grants/top-ups and never re-values existing balances.
- **Append-only ledger, in credits** — every movement (allowance grant/reset, free-taste grant, spend, top-up, operator grant, refund, and the subscription life events: plan started, renewed and charged, cancelled, and renewal payment failed) is an append-only entry recording the signed credit change, the bucket touched, and the resulting balance. Money movements (the subscription charge, each top-up) additionally record the euro amount and the Stripe reference, and every subscription movement records which plan it belongs to (monthly or annual). Events that move no credits (a cancellation, a failed renewal) are recorded as informational entries with a zero credit change. The balance is maintained transactionally, idempotent, never negative.
- **Stripe webhook reconciliation** — the subscription and every top-up are honoured only on Stripe's confirmation (webhook), never on client optimism; each grants its credits exactly once. The allowance resets from the subscription's billing-cycle event: monthly for a monthly plan, once a year (the yearly pool) for an annual plan.
- **Usage monitoring** — the account shows the plan, **how many credits the plan grants each period**, the allowance left and its reset date, and the purchased-credit balance; products show per-product affordability. Spend happens transparently as products run. The credit grant is stated plainly where the owner chooses a plan and on Stripe's checkout and portal pages, so he always knows what a plan gives, not only what is left. **On a product page, a signed-in owner also sees in context how many credits he has, what this product costs, and (when he is on a plan) when his allowance next resets, so he can judge affordability without leaving for the account.**
- **The activity log names what each credit paid for** — every spend in the account activity shows the product it paid for by name alone (for example "Understand and Sign"), in English, with no bare "Used" prefix (the word is redundant beside the product name and the credit figure), so he can see at a glance where his credits went. A spend whose product is no longer known still reads clearly.
- **The activity log reads as the whole history of the account, not only spends.** Each movement is named in plain language: the welcome credits, credits the operator granted (shown clearly as a grant, never a vague "adjustment"), each top-up (with the euro paid), and the full life of the subscription: when the plan started, each time it renewed and was charged (showing the euro and whether it is the monthly or the annual plan), and when it was cancelled or a renewal failed. Subscription entries always say which plan they belong to, so an annual renewal never reads as "monthly". Entries that moved no credits (a cancellation, a failed renewal) still appear as a dated, plainly-labelled note, carrying no credit figure, so the owner can always see what happened to his plan.
- **Choose the plan at signup; change it by resubscribing; fix a card** — the owner chooses monthly or annual when he subscribes. To change interval later he cancels (which takes effect at the end of the paid period) and subscribes again on the other plan; while a plan is active a second subscription is refused, so the choice is never ambiguous. Updating the card on file and cancelling both happen through Stripe's hosted portal, opened from the account. There is deliberately **no in-account interval switch and no mid-cycle proration**, so nothing surprising is ever charged. Every change updates the plan and the allowance on Agorem's side only on Stripe's confirmation, never on the redirect.
- **Failed payments are handled gracefully** — if a renewal charge fails (an expired or declined card), Stripe retries on its own schedule and the plan is marked "payment needs attention" rather than cut off; the account states this plainly with a one-step path to update the card. If every retry fails, the plan ends. Nothing is ever charged twice.
- **When a plan ends, the account says so plainly** — once a subscription has fully ended (whether cancelled by the owner and run to the end of the paid period, or ended after every renewal retry failed), the account states calmly that the plan ended and when, that the credits the owner holds are **kept and safe but cannot be used without an active subscription**, and offers a clear path to re-subscribe (which makes them usable again). It never silently looks like an account that never had a plan.
- **Cancelling is never a silent trap.** Because cancellation happens in Stripe's hosted portal (which Agorem does not control), the owner is told that cancelling pauses use of the products (credits kept but unusable until he resubscribes) through every surface Agorem does control: a calm in-app explainer shown **before** the handoff to the Stripe portal, the cancellation email, the scheduled-to-end and ended account states, and the FAQ / How-it-works / Terms / Privacy pages.
- **English** plan/wallet UI: balance, allowance, and product prices in credits; the subscription price and pack prices shown in euro at the point of purchase.

### Success Criteria

- A new account receives the free taste exactly once; a second account on the same verified email does not get it again.
- Subscribing grants the allowance once per period and resets it each new period (no rollover); the grant happens only on Stripe confirmation and never double-grants on a duplicate event.
- An owner can choose a monthly or an annual plan. The annual plan charges the discounted yearly price (three months free, about 25% off) and grants the **yearly allowance pool** (twelve times the monthly allowance), resetting once a year rather than monthly. The account makes the saving plainly visible at the point of choice.
- Running a product deducts the correct credits atomically, allowance-first then purchased; concurrent actions never drive the balance negative or double-spend.
- A product whose cost exceeds the spendable balance is refused with a clear "top up" path, while a cheaper product the balance can cover still runs.
- A top-up credits purchased credits only after Stripe confirms; a failed/abandoned payment never credits; a duplicate webhook never double-credits (idempotent).
- The ledger reconciles exactly to the displayed balance (allowance + purchased) at all times.
- Each spend in the activity log names the product it paid for, localized; a spend whose product is unknown still reads clearly.
- Operator-granted credits read as a clear grant (not a vague "adjustment"), and a top-up shows the euro paid.
- Every subscription life event appears in the activity in plain language: the plan starting, each renewal charge (with its euro amount and whether it is the monthly or annual plan), a cancellation, and a failed renewal. A monthly grant and an annual grant are never confused; an annual renewal never reads as "monthly".
- Confirmation messages shown after returning from Stripe checkout (subscription started, top-up added) appear exactly once, never doubled.
- The owner can always see how many credits a plan grants, both when choosing a plan and while managing the active one (not only the credits left), and the grant is visible on Stripe's checkout and portal pages.
- The plan interval (monthly or annual) is chosen when subscribing; changing it later is done by cancelling and resubscribing, so there is **no mid-cycle proration and never a surprise bill**. There is no self-serve in-account interval switch.
- A failed renewal marks the plan past-due rather than cancelling it while Stripe retries; the account shows a clear update-card path, a recovered payment restores the plan, and only an exhausted retry sequence ends it.
- The subscription requirement begins at the **first subscription**, not at registration: a never-subscribed owner spends his one-time free taste freely, with no subscription, until it runs out; from his first subscription onward an active subscription is required to spend any credit (allowance or purchased), so a canceled owner's positive balance is preserved but frozen until he resubscribes (at which point it spends normally again). When a run is refused, the product shows **one clean action** that carries him to the account page, never a balance lecture: **Subscribe** (never subscribed, out of credits), **Top up** (active plan, out of credits), or **Resubscribe** (canceled, credits frozen). The account page is the single place the plan and top-up live.
- Cancelling is never a silent trap: the owner is told, before the Stripe handoff, in the cancellation email, and in the account, that cancelling pauses use of the products until he resubscribes (credits kept, not lost); subscribing and topping up disclose "credits work while your subscription is active" before payment.
- Every surface that describes the model (FAQ, How it works, Terms, Privacy, the cancellation email, the point of purchase) states Model C consistently in English; no surface says or implies credits are usable without a subscription.
- When a subscription has fully ended, the account states it ended (with the end date), that the credits the owner holds are kept and safe but need an active subscription to use, with an easy re-subscribe that makes them usable again; it does not silently revert to looking like a never-subscribed account.
- On a product page, a signed-in owner can see in context how many credits he has, what the product costs, and (when he is on a plan) when his allowance next resets, without leaving for the account.
- The €9.99 plan is priced against worst-case product cost, with the entire monthly allowance consumed.

### Constraints

- **One account-level subscription, not per-product subscriptions.** There is a single plan that grants an allowance usable across every product; products are never sold as their own recurring plans. One plan, one allowance, one balance.
- **Subscribe-first, for both buying and using (Model C, 2026-06-17).** Beyond the one-time free taste, a subscription is required to **use** any credits, not only to buy them. Purchased credits are overage on top of a plan, and like the allowance they are spendable only while the subscription is active. When a subscription ends the credits are **preserved but frozen** (never destroyed, never expired); they become spendable again on resubscribe. **This supersedes the earlier 2026-06-17 note that purchased credits stayed spendable after cancellation** (that was the prior "Model A"; Agorem now uses Model C). Lawful and fair only because it is **disclosed clearly before purchase** and nothing is ever taken away (credits pause, they are not voided).
- **The credit is the user-facing unit.** Balance, allowance, and all product prices are abstract credits, whole integers, never fractional, never floats, never negative. Euro appears only at the subscription and the top-up, recorded (integer cents) for accounting.
- **The monthly allowance resets, the free taste and purchased credits persist (but are usable only while subscribed).** The allowance is use-it-or-lose-it each period; the free taste is one-time per verified email; purchased credits never expire and are never destroyed, but they can only be **spent while the subscription is active** (preserved and frozen when it is not, usable again on resubscribe).
- **The model is disclosed everywhere, in plain English.** Every surface that describes how credits and the subscription work, the FAQ, the How-it-works explanation, the Terms, the Privacy/legal pages, the cancellation email, and the point of purchase (before subscribing and before topping up), states Model C consistently: credits are yours and stay safe, and an active subscription is required to use them. The earlier "purchased credits, yours to keep" wording is replaced everywhere; no surface implies credits are usable without a subscription.
- **Central, operator-set, versioned conversion rate** (default 1 credit = €0.01); never user-set; applies to future grants/top-ups, never re-values existing balances.
- **Operator-set plan, allowance, free-taste size, and top-up bounds.** The subscription price (default €9.99), the monthly allowance (default 1200 credits), the free-taste size (default 80 credits), and the top-up min/max are all operator-set. The plan must stay priced against the worst-case cost of its allowance.
- **No expiry on purchased credits. No product ever auto-refunds a charged run** (the drain-protection principle, see Cross-Feature Decisions): a charged run stays charged on any outcome, including a system failure, and the only reversal is a manual operator credit grant through the Report-a-problem flow. Stripe payment refunds (a top-up reversed) stay rare and manual via a corrective ledger entry. The balance never goes negative; there is no in-product self-service refund.
- **Card updates and cancellation go through Stripe's hosted portal; there is no in-account plan-interval switch.** Interval is chosen at signup; to change it the owner cancels and resubscribes. Plan switching is disabled in the Stripe portal configuration as well, so neither path can produce a prorated mid-cycle charge. Agorem mirrors every result from the signature-verified webhook and never trusts the redirect. Retry cadence for failed charges is Stripe's dunning setting, not application logic.
- **Subscription life events that move no credits are informational ledger entries.** A cancellation or a failed renewal is recorded as a dated, zero-credit entry so the owner sees it in his activity; it never changes the balance and is never a credit movement. Monthly versus annual is recorded on every subscription entry so the activity can label it correctly (an annual renewal must never read as "monthly").
- Stripe is the only payment rail: the subscription is a recurring charge, top-ups are one-time payments. Webhook-driven, idempotent crediting; no client-trusted balance changes.
- EU VAT/invoicing handled via Stripe; the euro amount on each top-up is the accounting figure.

### Open Questions

- ~~Credit unit definition: is 1 credit = €0.01, or an abstract credit with a euro price?~~ **Resolved:** the balance and product prices are an **abstract credit** unit (whole integers). Euro converts to credits at a central, operator-set rate (default 1 credit = €0.01) at top-up time; the euro amount paid is retained on each top-up for accounting.
- ~~Refunds/expiry policy on credits?~~ **Resolved:** credits **do not expire**; refunds are **rare and manual** via Stripe (a corrective ledger entry).
- ~~Minimum top-up exact value and any preset amounts (€5/€10/€20…)?~~ **Resolved:** configurable preset credit **packs** (e.g. €5 / €10 / €20), **~€5 minimum**.
- ~~Should the operator be able to issue promotional/bonus credits (a positive non-purchase ledger adjustment) at MVP?~~ **Resolved 2026-06-06 (AI Agreements pass): in scope.** The operator can grant a small, bounded amount of free credits to a user from the Operator Dashboard (a positive ledger adjustment with an operator-set cap). This coexists with the automatic free taste below (the operator grant is a manual, case-by-case top-up; the free taste is automatic on registration).
- ~~Credits-only, or a subscription?~~ **Resolved 2026-06-07 (hybrid pivot, Product Document v17 + Website Spec v10):** a **hybrid** model. A €9.99/month subscription grants a 1,200-credit monthly allowance that resets each period; purchased credits cover overage (subscribe-first). This supersedes the credits-only model and the earlier "no subscriptions" decision.
- ~~When a subscription ends, can already-purchased credits still be spent?~~ **Resolved 2026-06-17 (Model C):** No. Using any credits requires an **active subscription**; on cancellation credits are **preserved but frozen** (never destroyed, never expired) and become spendable again on resubscribe. Disclosed clearly before purchase and reflected across the FAQ, How-it-works, Terms, Privacy, the cancellation email, the account states, and the point of purchase. This supersedes the brief earlier-2026-06-17 decision ("Model A") that purchased credits stayed spendable after cancellation. (The choice was made against two alternatives: Model A, credits usable forever; and Model B, Splice-style, where credits also expire after a grace period; Model C keeps the access gate without ever destroying paid credits.)
- ~~Is there an automatic free grant on registration?~~ **Resolved 2026-06-07: yes, the free taste.** Every new account is automatically granted a small one-time allowance (default 80 credits), once per verified email, usable on any one product. This **supersedes** the earlier "no automatic on-registration grant" decision. The defence against multiple accounts is one grant per verified email.
- The exact subscription price, monthly allowance, and free-taste size: operator-set values (defaults €9.99 / 1200 / 80), fixed at specification and seeding time and tunable later.
- Self-service subscription management (cancel, change card): MVP routes the owner to Stripe's hosted management; a richer in-app surface is a later enhancement.

---

## Feature: Products (Productized Automations)

> Internal feature key: `products`. Agorem's own ready-to-use automations, sold by credits. Requires `credits` + `auth`.

### Overview

Agorem's own ready-made automation products are the core of the business. A business pays with credits and uses one straight away, with no custom build and no waiting. Each is simple enough for a non-technical person to use on the first try, takes one of the three product shapes, lives on `agorem.app` under one brand, and doubles as a portfolio piece. The Products page is a calm grid of cards; tapping one opens a simple page to use it. The library grows one finished product at a time toward a deep catalogue.

### Business Goal

Make the products the business: a growing library of simple, honest automations that earn revenue without Stiliyan actively working, that prove Agorem ships (each product is live, usable portfolio), and that the diagnostic points owners straight to. Custom work is no longer the main act; it lives off the site as income, never the mission.

### User Problem

- Marco's repetitive task is exactly the kind a ready-made tool can take off his hands, and he would happily try one that solves it today.
- He's non-technical — anything with setup, configuration, or a learning curve loses him.
- He wants to see it work before committing (a live product is the strongest portfolio there is).

### User Value

- A ready-made tool he can use immediately — no custom build, no waiting, no setup.
- Dead-simple: usable by a non-technical person on the first try.
- Pay only for what he uses, from his one credit wallet.

### Core Functionality

- **Product registry:** a small, curated set of products, each with a plain title, one line on what it does, one line on who it's for, and its credit cost. The set grows over time (one product built at a time, finished and live before the next).
- **Product lifecycle, operator-managed (draft, coming soon, beta, live, maintenance).** Each product carries a lifecycle status that **the operator sets and changes himself from the Operator Dashboard at any time**, with no code change and no deploy. The status, not the environment, is the single source of truth for what a client may see and run. The five states:
  - **Draft** is invisible to clients; the product is being built.
  - **Coming soon** appears in the catalogue as a calm, non-runnable card so clients can see what is on the way and anticipate it.
  - **Beta** is runnable only by an operator-set allowlist of tester emails; every other client sees it exactly as coming soon. This lets the operator test a product with a few real people before opening it to everyone.
  - **Live** is fully usable by every client.
  - **Maintenance** is visible but temporarily not runnable, with an operator-written, client-visible reason (for when a live product breaks); the owner sees plainly that it is paused, not a silent failure.
  A new product is seeded as coming soon (or draft while it is still being built) and the operator promotes it (coming soon, then beta or live) and can pause it to maintenance or take it back at any point. This **supersedes the 0.71.0 environment-gating** (dev-versus-production was the wrong axis of control; the operator is the control now). It protects the live site (a half-built product never becomes a working, chargeable tool until the operator says so) AND gives the operator a steering wheel he can use mid-flight, which matters because a product that stops working cannot wait for a code change. (The "active/retired" switch that pulls a product out of the registry entirely is the off state of this same operator control.)
- **Status gates access, never price; the operator can test anything.** Every product is always paid: a run is charged to whoever runs it, in every status. The lifecycle status decides **who may run** a product, never **whether the run is free.** A beta tester is charged credits exactly like a live user. The operator can open and run **any** product regardless of status (draft, coming soon, beta, maintenance, live), charged to **his own** credits, which is how he tests a product before releasing it; "operator" (the signed-in admin), not the environment, is what makes an unreleased product reachable. The only way a run costs a client nothing is the operator granting that client free credits, an existing and separate control (gift credits in Settings). **Products are never created, priced, or edited in the dashboard:** a product's copy, input schema, and credit price are authored in code (migration seeds). The operator's Products surface is a **mirror of the public catalogue that also shows the products clients cannot yet see**, from which he controls only the status, the beta tester list, and the two client messages, and can open and test any product.
- **Products page (grid):** a calm grid of product cards — title, one-line what, one-line who, credit cost. Plenty of space; no clutter.
- **Product detail page:** what it does in plain words, who it helps, what it costs in credits, and a single action to use it.
- **Use a product (run):** the visitor provides whatever the product needs (e.g. a prompt/inputs), the product runs, credits are consumed per the action's cost, and the result is returned. Simple enough for first-try use.
- **Consumption integrates with `credits`:** running a product deducts the right amount atomically; insufficient balance routes to top-up.
- **One brand, one place:** every product lives on `agorem.app` under one brand, no separate domains or accounts. English only.
- **Reference product at MVP:** **AI Agreements** (the grounded contract reader and in-browser signing product), proving the platform end-to-end. (Specific products grow over time; the platform — registry, grid, detail, run, credit consumption — is the feature.)

### Success Criteria

- A signed-in client with credits can open a product, run it, get a result, and see the correct credit deduction — first try, no instructions needed.
- The Products grid renders the live set of products with title/what/who/cost; tapping a card opens its detail+use page.
- Running with insufficient credits routes cleanly to top-up and never silently fails or over-charges.
- At least one real product (AI Agreements) works end-to-end on launch.
- The operator can change any product's status from the dashboard (draft, coming soon, beta, live, maintenance), manage the beta tester email list, and write the coming-soon and maintenance messages, all without a code change or deploy, and the live site reflects it.
- A draft is invisible to clients; a coming-soon product shows as a non-runnable "coming soon" card; a beta product runs only for an allowlisted tester and shows as coming soon to everyone else; a live product runs for everyone; a maintenance product is visible but not runnable and shows the operator's reason. The operator can open and run any product in any status from his Products surface (charged to his own credits) to test it before release.
- No non-runnable product (draft, coming soon, beta for a non-tester, maintenance) can be run or charged through any path, including a product's own dedicated flow (such as AI Agreements' scan); the refusal is calm, never an error or a charge.
- Matching never recommends a product that is not live (a coming-soon, beta, or maintenance product is browsable where applicable but never suggested in a report).

### Constraints

- **Paid via the account plan, never per-product subscriptions.** A run spends from the account's spendable balance (monthly allowance first, then purchased credits); beyond the free taste, using products requires an active subscription. Products are never sold as their own recurring plans.
- **One product at a time** is built/finished before the next; no graveyard of half-built tools. (A product-development discipline, reflected in how the registry grows — not a runtime constraint.)
- **A non-runnable product is never runnable, enforced on the server, in every environment.** Hiding the run button is not enough: the server refuses to run or charge for any product whose status is not runnable for this client, on every path that can start a product (the generic product run and any product with its own dedicated flow, such as AI Agreements' scan). A draft is invisible; a coming-soon or maintenance product's action is refused with a calm message (the maintenance reason where set), never an error and never a charge. **Beta access is decided by the signed-in client's verified email against the operator's tester allowlist**; a non-tester is treated exactly as if the product were coming soon. **The operator is the one exception: a signed-in operator can run any product in any status (the test path), charged to his own credits.** The control is the operator (and, for beta, his allowlist), not the environment.
- **A run is always charged to whoever runs it, in every status.** Status never makes a run free. The operator pays his own credits when he tests; a beta tester pays normally; a live user pays normally. The single source of "free" is the operator's gift-credits control (Settings), which grants credits the client then spends; there is no free-because-it-is-beta path. Insufficient balance always routes to top-up, never a silent or zero-cost run.
- **Operator-only control.** Only the operator changes a product's status, its beta tester list, and its coming-soon/maintenance messages, from the guarded Operator Dashboard. Clients never see these controls.
- **Dead-simple UI** — non-technical first-try usability is a hard requirement.
- Every product also functions as a portfolio piece (it must be demoable/shareable).
- Per-action credit cost must reflect real underlying cost (AI/model usage) so the wallet stays self-regulating.
- Products are usable signed-in (credits require an account); browsing the grid/detail is open.

### Open Questions

- Are product *runs* synchronous (wait for result) or async (job + notify)? (Default: synchronous with a spinner for fast products; long-running products may need async/job handling — decide per product in SPEC.)
- How is per-product pricing configured — static per product, or metered by tokens/work at run time? (Default: each product declares a cost function; simple products use a flat per-run cost, heavier ones meter by work. Confirm in SPEC per product.)
- Do products store run history per user (so he can revisit outputs), or is output ephemeral? (Default: persist runs + outputs to the user's account for retrieval; confirm.)
- Which products launch first? (Per the plan, AI Agreements is the named first product; further products are operator decisions, captured as future BRD additions.)
- ~~How are products kept from leaking from development into production before they are ready?~~ **Resolved 2026-06-16 (0.71.0), then superseded the same day:** 0.71.0 shipped a per-product status (draft / coming soon / live) gated by environment and set in code/seed. That is now **superseded by the operator-managed lifecycle above**: the operator sets the status (draft / coming soon / beta / live / maintenance) from the dashboard at runtime, so the control is the operator and not the environment. The server-side enforcement guarantee (no non-runnable product is ever run or charged, on any path) carries forward unchanged.
- ~~How does a client learn that a product has released or broken?~~ **Resolved 2026-06-16: in-app/passive only for now.** A client learns a product's state from the product surface itself (the coming-soon card, the maintenance message). **Active email notifications** (emailing users that a product released or is under maintenance) are explicitly **out of scope here** and remain a later feature, dependent on the marketing/unsubscribe infrastructure already in the backlog.
- Should a product carry a richer "why it's coming" teaser, or just the generic coming-soon line? (Default: the generic line plus the operator's optional message; a per-product teaser is a later enhancement.)
- ~~How do owners find products as the catalogue grows past a handful?~~ **Resolved 2026-06-09:** the diagnostic is the finder, and the catalogue grid paginates (Load more) so it never becomes a wall. No category or usage filtering is added at MVP; it would clutter a small catalogue and the diagnostic already points each owner at what fits him. Filtering is deferred until the catalogue is genuinely large (revisit around a dozen-plus products), and would then be built on the products' existing operator-authored fit facets rather than a new taxonomy.

### Future Enhancement (recorded, not built at MVP)

**Diagnostic data-reuse in product config.** A product's guided config is meant to read from what the diagnostic already learned, so an owner who has run the diagnostic does not retype his business. The principle is fixed now so product config is designed for it from the start, even though the bridge itself is built later. It extends the structured business profile Matching already keeps.

- **The diagnostic is always optional, never a gate.** Every product works fully on its own through its own guided config. A product recommends the free diagnostic as a faster way to set itself up, and always offers a plain "skip and configure manually". The diagnostic is never required, because forcing it would be friction that loses the owner.
- **When a diagnostic exists, the product pre-fills the shared business core.** It reads the structured picture of the business the diagnostic already kept (the same picture Matching uses), pre-fills the parts a product shares, and lets the owner edit them; the owner then completes only the product-specific details the diagnostic could not know (for example a posting voice, screening criteria, or which platforms to use).
- **Captured once, reused as kept.** The business core is captured a single time, during the diagnostic, and reused exactly as stored. A product never re-reads the owner's diagnostic answers to reinterpret them into its own fields: a detail that maps to the stored picture is read from it, and a detail that does not is filled in by the owner. The capture repeats only if the owner retakes the diagnostic. This keeps the cost of reuse flat as the catalogue grows, because reuse is a plain read rather than fresh work per product.
- **Why it waits.** Products are built standalone first. The pre-fill bridge is added once a real product config and the diagnostic both exist and the shared fields are clear, so it is designed against real overlap rather than guessed in advance.

---

## Feature: Matching (Diagnostic ↔ Product Fit)

> Internal feature key: `matching`. The bridge between the diagnostic and the products: it turns the diagnostic's honest read into a concrete, personal recommendation and keeps it true as the catalogue grows. Requires `diagnostic` + `products` (+ `auth`).

### Overview

Matching makes "the products that fit your business" real. The diagnostic already learns a business well; Matching reads that business against each product to decide plainly whether it fits. (Simplified 2026-06-20: each product carries one to three operator-authored tags describing the work it handles, and Matching selects the products whose tags the business fits. The earlier approach, a universal vocabulary of shapes and capability tags scored by a formula, is removed.) The owner then sees the products that fit him, shown in one curated block: his diagnostic report leads with them (or an honest "nothing fits yet"), and his account shows the same. The public catalogue is not marked product by product (it stays uniform for everyone); the fit signal lives only where the surrounding block already says "products that fit your business", so it is made once and stays consistent. As Agorem adds products, each owner's fit is refreshed automatically, so a product built long after his diagnostic can surface to him without ever asking him to answer the questions again.

### Business Goal

Convert the diagnostic's deepest value — product matching — from a promise into a working mechanism, and let the growing library compound. Early, with a small catalogue, the diagnostic is mostly a lead-and-demand engine; Matching is what lets it become a matcher as the library grows, pointing each owner precisely at the tools that remove his repetitive work. It is also the warmest reason to return: a previous visitor can be shown that something now fits him, built for the exact problem he described, with no re-interview and no cold pitch.

### User Problem

- Today the report ends with a general "try the products" invitation; it does not tell the owner *which* products fit him, so he has to work it out himself.
- A business that completed the diagnostic before a relevant product existed has no way to learn, later, that the product is now there for him — short of running the whole diagnostic again.
- After the diagnostic, a signed-in owner has no single place that tells him at a glance which products are genuinely for his situation versus everyone's.

### User Value

- A personal answer, not a generic one: the report names the products that fit his business and lets him try them with free credits, or tells him honestly that nothing fits yet.
- A standing, quiet answer: the products that are genuinely for him gathered in one place, in his diagnostic report and his account.
- He never has to repeat himself: the fit is remembered and refreshed for him as new products arrive; the conversation is never run again just to re-match.

### Core Functionality

- **The business picture, kept once.** When a diagnostic completes, the picture of the business the conversation captured is remembered, so matching never needs to re-interview the owner. Matching reads this picture against the catalogue whenever it needs to.
- **Each product owns its tags.** Every product carries one to three plain-language tags that describe the work it handles (for example, "reading a contract or agreement before signing it", or "answering repeated customer questions"). These are authored by Stiliyan per product, not drawn from a fixed universal vocabulary.
- **An honest fit on the work itself.** Matching reads the business picture against each product's tags and selects the products whose work the business actually does. The owner is simply shown which products fit, never a number or a score. Whether the business has written its process down is never part of the decision: documenting it for the first time is step one of using the product, so "not documented yet" never blocks a fit.
- **The report is the matched products, nothing more.** It shows the products that fit the owner (each in its own plain title and one-liner) and invites him to try them, or, when nothing fits, shows a single honest fixed line: "No products fit your business right now. What you shared tells us what owners like you actually need, and it shapes what we build next. We add new products often, so it is worth checking back soon. The ones that fit your business will show up in your account automatically." There is no AI-written assessment and no per-product "why". The invitation stays honest about credits: only the live page knows the owner's wallet, so it shows his real credit state (the credits he has to try one now, or a calm nudge to add credits if he has none), while the emailed copy stays neutral ("you can try it, with no sales call"). The four-verdict read is removed entirely (it no longer exists, internally or anywhere).
- **A standing "products that fit you" view.** A signed-in owner sees the products that fit him gathered in one place: leading his diagnostic report and in a "products that now fit you" view in his account, both drawn from the same remembered fit. The public catalogue is not marked product by product; it stays the same calm grid for every viewer.
- **The account view knows where the owner is.** The "products that now fit you" view has three honest states, never one collapsed into another: the fitting products when there are any; a calm "nothing fits yet" once he has run a diagnostic but nothing matched; and, for an owner who has never run one, a single invitation to start the diagnostic, shown in the first place his eye lands and never repeated lower on the page. So a first-time visitor is invited to begin, not told misleadingly that "no products fit", and an owner who has finished is shown his matches rather than nagged to run it again.
- **Refresh on a growing catalogue, with no re-interview.** When Stiliyan adds or changes a product, every existing owner's fit is refreshed automatically (and on demand from a single control), so a newly added product reaches the owners it fits. Refreshing the fit never re-runs the diagnostic and never re-interviews anyone; the 14-day re-run cooldown is unrelated to it. A re-match is a small, bounded cost that runs only when a product launches (occasional), never a per-day cost.

### Success Criteria

- A signed-in owner who completed the diagnostic sees, in his report, the specific products that fit his business (or an honest "nothing fits yet"), and the same products gathered in his account.
- A business whose diagnostic predates a product still surfaces that product as a match after it is added, without the owner running the diagnostic again.
- The honest "nothing fits yet" outcome is shown as clearly and calmly as a positive match; no product is ever invented to manufacture a fit.
- Stiliyan can add a product, describe who it fits, and see matches update across existing owners — from the Operator Dashboard, with no engineering step.
- The owner never sees a numeric score, a price, or a custom-build pitch in any of it.
- No owner is ever shown a "fits you" product that no completed diagnostic backs, however his diagnostic was removed (account deleted, replaced by a newer run, or aged out automatically); an owner with no completed diagnostic sees no matches.

### Constraints

- **No score, no number, no price shown.** The owner sees only the qualitative list of products that fit, in the products' own plain copy. The internal fit reasoning is never surfaced as a percentage or rating.
- **Never invent a product.** A match only ever points at a product that exists in the catalogue; "nothing fits yet" is a first-class, honest outcome, never padded with a fabricated fit.
- **No re-interview to re-match, ever.** Matches are computed from the remembered business picture and the current catalogue, refreshed when products change, with no new diagnostic run. A re-match is a small, bounded, occasional cost (only when a product launches), never a per-day cost. The 14-day re-run cooldown is decoupled from matching.
- **A signed-in, owned thing.** A business profile and its matches belong to one account and are shown only to that owner; the same retention and erasure rules as his diagnostic apply. The matches always reflect the single most recent diagnostic: running a new one replaces the prior picture and re-scores the matches. Deleting the account removes everything (the diagnostic, its transcript, and the matches). There is no per-diagnostic delete in the account, so there is no "your matches will be removed" warning to show there.
- **A match is only ever shown while a current completed diagnostic backs it.** This rule holds no matter how the owner's diagnostics go away. Whether he removes them himself, or they age out of retention and are cleared automatically, his product matches are reconciled in the very same step: cleared if no completed diagnostic remains, re-scored from the most recent survivor otherwise. The owner is never shown a "fits you" product that no live diagnostic supports. As a safeguard, the "products that fit you" view shows matches only when the owner has a completed diagnostic to stand behind them, so even a stale leftover can never reach him; and on release, any owner whose diagnostics are already gone has his leftover matches cleared, so the rule holds for everyone from day one. Reconciling matches this way is a plain, repeatable comparison and never costs anything (no re-interview, no charge).
- **Removing a diagnostic erases the recommendation, never the record of use.** Clearing or re-scoring matches touches only what Agorem *suggests* to the owner. The products he has actually used or bought, and his credit and usage history, are a separate, durable record and are never affected by deleting a diagnostic.
- **English, calm voice.** Every new visible string (the "products that fit you" heading, the no-fit line) is English, dash-free, no hype, no price; the matched products are shown in their own approved wording.
- **Operator-authored tags; reproducible match.** Which work a product handles is set by Stiliyan as the product's tags. The match itself is decided by a grounded reading of the business against those tags, run at the most deterministic setting so the same business always yields the same products, with a plain keyword fallback if the AI step is unavailable. It is a judgement, but a repeatable and verifiable one, never a numeric score shown to the owner.
- **No generated client prose, so no hallucination is possible.** The only AI step is choosing which of the real catalogue products fit, a selection from a closed list (invalid choices dropped). The report itself is fixed copy plus the matched products' own approved wording. Because no client-facing sentence is generated, a wrong sentence cannot occur; a wrong match is caught by the matching eval at temperature 0 before a product is promoted to live.

### Open Questions

- For an owner who has run the diagnostic for more than one business, which business drives his matches? (Default: his most recent completed diagnostic; revisit if multi-business owners become common.)
- ~~Should the report show *why* a product fits?~~ **Resolved 2026-06-20:** no. The report shows the matched product cards only, with no generated "why"; the owner clicks in to see the product. This keeps the report free of generated prose.
- ~~How rich should a product's "who it fits" description be?~~ **Resolved 2026-06-20:** each product owns one to three plain-language tags describing the work it handles. The universal vocabulary (three shapes plus capability tags) and the readiness/volume gates are removed; "not documented yet" never blocks a fit.

*See also: the **Diagnostic ↔ product-config data-reuse** decision (Cross-Feature Decisions) and its future-enhancement note under Feature: Products. The same business profile Matching keeps will later pre-fill product config, read from what is stored rather than reinterpreted per product.*

---

## Feature: Agreements & E-Signing

> Internal feature key: `agreements`. Sign a build/maintenance agreement in-browser — one link, no third-party tool. Requires `auth`.

### Overview

Signing happens in the browser, with no third-party app, no printing, and nothing to send back. Two paths share one signing engine. In the **AI Agreements** product, an owner uploads a contract he already has, signs it on the document himself (drawing his signature or typing his name and placing it where the signature line is), and downloads it or emails the finished copy to the other side (the self-serve path, see Feature: AI Agreements). From the **Operator Dashboard**, Stiliyan issues a document and sends a link to the other party, who reads the exact document and signs it in the browser (the back-office path). Whoever signs, the app quietly records what makes the signature valid under EU eIDAS: the verified email, a timestamp, and the exact frozen document version, and the signed copy is delivered and kept in the account (a client's signed agreements live inside the AI Agreements product).

### Business Goal

Close the loop inside Agorem's own brand — one link, no DocuSign, a copy to both parties — turning "agree" into a calm one-action step and keeping the whole relationship on `agorem.app`. A valid simple electronic signature, recorded properly, without the client ever seeing the machinery.

### User Problem

- Third-party signing tools add friction, another login, and an off-brand detour at the moment trust matters most.
- Printing/scanning/emailing a contract back is exactly the kind of manual work Agorem exists to remove.
- The client needs a durable, retrievable copy of what he signed — and Agorem needs the signature to actually hold up.

### User Value

- He reads the exact agreement calmly, places his signature on the document (drawing it or typing his name), and presses Sign, done.
- The signed copy is his to download or email the moment he signs, and it is kept in his account; in the operator path both parties are emailed the executed copy.
- Every agreement he's ever signed is in one place, to view or download any time.

### Core Functionality

- **Two paths, one engine.** In the **AI Agreements** product, an **owner** uploads a contract he already has and signs it on the document himself (the self-serve path; the product never drafts or pastes a document). **Stiliyan** can issue one from the **Operator Dashboard** and send a signing link to the other party (the back-office path). Both run through the same shared signing service, so the freeze, the eIDAS evidence, and the validity are identical however the agreement reached signing. A brought-in document is verified at the moment it enters, exactly as an operator-authored one is sanitised when issued.
- **Read the exact document:** the signer sees the exact document, calm and readable, nothing else competing on screen (the owner sees his uploaded contract in the product; a recipient opens the operator's link).
- **Sign (place a real signature on the document):** the signer places his signature on the document, by drawing it or typing his name, and presses Sign. No printing, no third-party app, no sending back. Signing requires his identity to be email-verified (ties to `auth`).
- **Confirm & deliver:** a clear confirmation; the signed copy is available to download and email; in the product the owner keeps it inside AI Agreements, and the operator path emails both parties the executed copy.
- **eIDAS validity (invisible), and a clean signed document:** on signing, the app records the signer's verified email (the same email that logs him in by code), a timestamp, and the exact frozen version of the document signed, stored and fixed so it cannot be altered afterward. None of this is printed onto the document: the signed copy the parties download is their own contract with the signature placed on it, nothing appended. The evidence is shown inside the app as a calm **Signature record** on the agreement (verified email, date, and the document fingerprint), for the parties who can access it, and (for the AI Agreements upload path) is also provided as a **separate one-page Signature record certificate** the owner can download and that rides alongside the signed contract in the delivery emails, so the evidence travels with the document without marking up the contract. The client never sees the machinery on his own document; it simply works. This makes it a valid **simple electronic signature** for agreements of this kind. (This mirrors how serious e-sign tools work: the signature sits on the document, the audit trail is kept separately, never interleaved into the contract body.)
- **Storage:** signed agreements live inside the **AI Agreements** product, reachable from the client's used products in his account, to view or download any time. There is no separate account "Signed documents" section. Inside the product the owner sees both the agreements he has issued and the ones he has signed (see Feature: AI Agreements).
- **Language:** the document is issued and signed in English.

### Success Criteria

- A client opens an agreement link, signs with one action, and immediately has the executed copy in both his account and inbox; Stiliyan receives it too.
- Each signed agreement permanently stores: verified-email of signer, signing timestamp, and the exact immutable document version — none editable after signing.
- An unsigned/again-opened agreement shows its current state correctly (pending vs. signed); a signed one cannot be re-signed or altered.
- The signer must be email-verified before the Sign action is accepted.
- The downloaded signed copy is the original document plus the placed signature only, with no appended evidence page; the eIDAS record (verified email, timestamp, document fingerprint) is viewable in the app on the agreement and (for the upload path) downloadable as a separate Signature record certificate that is also emailed alongside the signed contract.

### Constraints

- **No third-party signing tool** — signing happens inside Agorem's own app.
- **Immutable evidence** — the signed document version + email + timestamp are frozen and tamper-evident; never editable.
- Signature is a **simple electronic signature** under eIDAS (not qualified/advanced) — adequate for agreements of this kind. This is a practical setup, not legal advice (do not over-claim legal weight in copy or code).
- Requires a verified email identity (`auth`) before signing.
- Executed copies are delivered by email (Resend dependency) and stored for retrieval.
- **The signature is placed on the document.** In the AI Agreements product the owner's signature (a drawing or his typed name) is fixed onto the uploaded contract where he places it; the signed file is the contract with his signature on it. The operator back-office path issues a document and a recipient signs it in the browser. Across both, the freeze, the per-signature eIDAS evidence, and the validity are identical. See Feature: AI Agreements.
- **The signed document is never altered with an evidence page.** The signed and downloaded PDF is the contract plus the placed signature only; the eIDAS evidence lives in the database and is shown in the app as a **Signature record**, never appended to or stamped through the document body. Scope: the self-serve upload path (the Understand and Sign product). For that upload path the evidence also travels as a **separate companion certificate PDF** (rendered on demand from the immutable signature record, so re-rendering is identical; nothing extra is stored), emailed alongside the signed contract and downloadable by the owner; recipients of a plain delivery, who have no account, receive it by email. It is a business record, honestly labelled a Signature record, never over-claimed as binding proof or independent cryptographic verification. The legacy operator HTML-source document keeps its current embedded-footer treatment and does not get a separate certificate.
- **No multi-party routing in the product.** The product records the owner's own signature and then delivers the file; it does not run a counter-signing workflow on others. The operator path is a single recipient signing one issued document.

### Open Questions

- Agreement authoring at MVP: issuing happens from the **Operator Dashboard** (resolved). Open: the authoring richness, a plain define-document + recipient + language form vs. a saved-template library with field substitution. (Default: ad-hoc define-a-document form at MVP; a template library is post-MVP.)
- ~~Document format: rendered markdown/HTML, or uploaded PDF?~~ **Resolved (AI Agreements pivot):** the self-serve product is an uploaded PDF, signed on the document; the operator back-office path keeps the rendered HTML/markdown snapshot. A signed PDF is generated server-side for download and email attachment.
- Revocation/expiry of an unsigned operator-issued signing link? (Default: links are single-purpose and may expire; confirm policy.)

---

## Feature: AI Agreements

> Internal feature key: `ai_agreements`. The first self-serve, credit-paid product on `agorem.app`. Two plain steps on a contract the owner already has, in order: **Scan** it (a professional, plain-language read of it, the paid AI work) and **Sign** it (place a real signature on the document, free), then download or send it. It never writes a contract. Composes `products` (catalogue + credits), `agreements` (the eIDAS signing engine), and `credits`. Requires `auth`.

### Overview

AI Agreements lets a small-business owner understand and sign a contract he already has, in two steps and nothing more. He uploads the contract as a PDF; the app reads it and flags the terms worth attention (**Scan**), then he signs the document itself the way he would with a pen, drawing his signature or typing his name and placing it on the page, and where a contract needs a line filled in by hand (a date it does not pre-print, a printed name) he can add his own short text and place that too. Then he downloads the signed file or emails it to the other side (**Sign**). The product never writes a contract and never fills one in for him; it reads the one he brings and lets him complete and sign it himself. It is the first product in the catalogue and the proof that the platform sells real, useful automations. Simplicity is the whole point: upload, sign, done.

### Business Goal

Ship Agorem's first self-serve, credit-paid product as something an owner instantly understands and trusts: scan a contract, then sign it. Turn a capability that already exists into revenue while staying true to the brand, a narrow automation, not an open-ended AI. We deliberately do **not** generate contracts: open-ended drafting hallucinates, varies run to run, and is the opposite of an automation (see the Narrow AI decision). The product charges for the **scan** (the professional read) and includes the signing, a real difference from the common tools, which charge for the send or the seat. The earlier version tried to be a full signing suite (drafting, a choice of signing modes, counter-signing links) and read as complex and unconvincing, and its signature was never actually placed on the document. This pass strips it to the two steps that matter and makes the signature real (it lands on the page where the line is), which is what makes the product feel like a tool worth paying for. It leads the catalogue, gives the diagnostic a concrete product to point owners to, and proves the platform end to end.

### User Problem

- Small businesses constantly receive and send simple contracts and dread two parts: understanding what they are signing, and signing it without a heavy tool, a printer, or a scanner.
- The owner is not a lawyer and is a little afraid of contracts. Today he pays for clunky signing software, fights through print, sign, and scan, or pastes a contract into a generic chatbot and hopes.
- Existing signing tools are overbuilt for him: accounts, fields, routing, templates, a choice of modes. He just wants to read it, sign it, and send it.

### User Value

- **Understand before signing.** He uploads the contract and gets a professional, plain-language read: an honest overall verdict, the specific clauses worth attention (each quoted from his own document), what looks missing, and the exact questions he can put to the other side.
- **Sign for real, on the document.** He signs the actual contract the way he would on paper, by drawing his signature or typing his name and placing it where the signature line is. If the contract has something he must fill in by hand, a date it does not already print, a printed name, he can add his own short text and place it too. He completes it himself, by hand; the app changes nothing on its own.
- **Send it or keep it, his choice.** Once he has signed, he downloads the finished PDF or emails it to one or more people, straight from Agorem. Afterwards his history shows who he sent it to and when, a real record rather than a bare "sent" mark.
- **One calm place** for the everyday contract work that used to mean a lawyer, a printer, and a separate signing tool.

### Core Functionality

The product is exactly two steps on a contract the owner already has. **Scan** is the paid AI work; **Sign** is the included finish. The product never writes a contract.

- **Scan (a professional read of the document, the paid step).** The owner uploads the contract as a PDF. A grounded evaluation agent reads it against a **fixed professional checklist** and returns a structured, plain-language assessment, not a freestyle opinion:
  - an honest **overall read** in plain words (one of four levels, from "looks balanced" to "worth professional help before signing"),
  - a calm **breakdown across a fixed set of components** (who is bound, scope, payment, term and renewal, termination, liability, IP and confidentiality, dispute and governing law, plus checks specific to the kind of contract, and an internal-consistency check), each marked clear, worth checking, needs attention, or missing,
  - the specific **clauses worth attention**, each **quoted from his own document** so he can see exactly what it refers to, with a plain reason it matters and a concrete question he can ask,
  - what looks **missing or worth adding**, and a copy-and-send **list of questions** for the other party.
  Every finding is tied to the actual text of his document; the agent never invents a clause. It is read-only: it explains and flags, it never changes the document and never writes one. Where the contract names a governing law or court, the read **states it as a plain fact and never judges it as foreign**, because Agorem does not know where the owner is based (an owner in Italy may sign an American contract, or the reverse); only the owner decides what is local to him. The read is **calibrated to reassure when a contract is genuinely fair**, not to flag every ordinary agreement as concerning: a contract is judged on the clauses it actually needs (an NDA or a release is not marked down for having no liability cap or no payment, which those types do not need), and routine blank signature lines are not treated as problems, so a fair everyday contract can read as balanced rather than always cautious. (The evaluation components and the scoring are detailed in the SPEC.)
- **Sign (place a real signature on the document, free).** The same uploaded contract opens on screen and the owner signs it: he draws his signature with a finger or mouse, or types his name, and places it on the document where the signature line is, dragging it to the right spot. The signature is fixed onto the document. He may also add his own short free-text notes where a contract needs filling in by hand (for example a date it does not pre-print, a printed name, or a reference), typing each one and dragging it onto the page the same way as the signature; he can add more than one, and the signature itself is always required. The app never enters anything for him: he types every character, there is no auto-date and no pre-filled field. When he signs, the document is frozen and his signature, together with any text he placed, is recorded with the eIDAS evidence (his verified email, a timestamp, intent to sign, the exact frozen version, and exactly what he typed and where) and can never be altered afterward.
- **Then download or send.** Once signed, the owner makes one simple choice: download the signed PDF, or email it to one or more recipients straight from Agorem. Sending is plain delivery of the finished document; recipients receive the signed contract and do not need to sign through Agorem (the other side may already have signed it, or may sign their own way). Alongside the signed contract, Agorem provides a separate **Signature record** certificate (a one-page PDF noting who signed, the verified email, the date, and the document fingerprint): the owner can download it in the product, and it is attached next to the signed contract in the delivery emails, so the eIDAS evidence travels with the document without ever marking up the contract itself. The certificate is a plain business record of the signing, honestly labelled, never claimed as binding proof.
- **Behavior (shipped 0.55.0): a signed contract is final, and sending is one time.** Once signed, the document cannot be signed again (the Sign step gives way to the signed state: download or send), and the owner can email the executed copy only **once**, to at most **10 recipients** (now or later, but a single time). A signed agreement is a settled, finished thing, and outbound delivery stays bounded. When he sends, the **recipients and the time are recorded and shown in his in-product home** (sent to those people on that date), so the history says who it went to, not merely that it was sent. See todo.
- **Keep his contracts.** The contracts the owner brings in and the readings he paid for are saved inside the product so he can re-open them. Because reuse is his own exact file, never a re-generation, a document is identical every time.
- **Credits (pay for the scan, signing included).** Scanning a document costs credits; each new scan costs again. Signing, downloading, and sending are included, not separately charged. Prices are operator-set and shown on the product in credits, never in euro. A scan that runs is charged and is never auto-refunded, even if it cannot complete; only a refusal before any reading work (an unreadable file, insufficient credits) is uncharged. (See the Credit model note below.)
- **Saved work, owner-only.** The readings and the documents the owner brings in are kept inside the product so he can re-open them. They are visible only to him and follow the same retention and erasure rules as his diagnostics. Because a brought-in document may be a counterparty's confidential contract, the product tells him plainly that what he brings in is stored, and that he is responsible for the lawful basis of any third-party document he uploads.
- **Free credits to try.** A new owner can be given a small amount of free credits by the operator so he can try the product (see the admin-granted free credits decision), on top of the one-time free taste every account receives on registration.
- **In-product home.** Inside AI Agreements the owner sees his work: the documents he has scanned and signed, with the signed copy to view and download, plus his saved readings; once a document has been sent, its row shows **who it went to and when**, not just that it was sent. This is where signed agreements live; there is no separate account documents section.
- **The product's page is viewable without an account; only using it needs sign-in.** Anyone can open the Understand and Sign page and see what it is and how it works, the same way the public catalogue is open to all (a better first impression, and good for search engines). He is asked to sign in only when he acts: pressing "Scan this contract" routes him to the passwordless sign-in, then back. Signing the document still requires an account, because the signature is recorded against him.
- **English, with foreign-language documents accepted.** The whole flow and the reading work in English. The reading can read a document the owner brings in another language (his own contract, including a non-English or Cyrillic one) and reports on it in English; the quoted clauses stay verbatim in the source language. Grounding those quoted clauses is Unicode-robust, so an accented, Cyrillic, or messy-PDF contract produces real grounded findings rather than failing to read (the earlier defect where a foreign contract returned "could not be read" while still consuming the read is fixed).

#### What it deliberately does not do (Non-Goals)

- **It does not write contracts.** No AI drafting, no template library, no authoring a contract in the app. Open-ended generation is unreliable and off-brand (the Narrow AI decision). The owner brings the contract; we read it and let him sign it.
- **It does not paste.** A contract is brought in as a PDF, the single input through both steps. (The earlier paste-the-text option is removed; pasted text could never be signed.)
- **It does not run a signing workflow.** There is no choose-who-signs step, no routing, no send-a-link-to-counter-sign, no multi-party orchestration. The owner signs; sending is delivery, not a signing request placed on others.
- **The app never modifies the contract; only the signer does, by hand.** Agorem auto-stamps nothing: no auto-date, no pre-filled values, no field templates, no form builder, no document editor, no rich text. What gets added is the signer's own, typed and placed by him at the moment of signing, exactly as he would complete a paper contract with a pen, and frozen into the evidence. Reading the document never changes it. (This reconciles the earlier "nothing but the signature" rule: the product still adds nothing on its own; the human party may hand-complete his own contract with his signature and short free-text notes.)
- **It is a practical tool, not legal advice.** The reading describes and flags what the document says; it never tells the owner what to decide, never predicts what a court would do, never calls a document "legally binding," and never guarantees anything. A mandatory plain line says so on every actual reading, and a stronger line escalates to "see a professional" for anything high-stakes. When the document is not a contract, the tool simply declines and explains why: it interpreted nothing, so no legal-advice line is shown there (it would only confuse). The decline does note, calmly, that a reading still uses credits once it runs, so the owner is not surprised that a non-contract upload was a paid read (the one free taste aside).
- **Everyday, low-stakes agreements only.** It serves the common ones (service and freelance agreements, simple non-disclosure agreements, contractor agreements, simple rentals, coaching or consulting agreements, releases, simple supplier terms). If the document looks high-stakes or specialised (an employment contract, a non-compete), or does not look like a contract at all, the agent says so honestly rather than guessing.

#### Credit model (what costs credits, and the no-refund rule)

| Action | Costs credits | Notes |
|---|---|---|
| Scan a document (the professional read) | Yes | Each scan costs credits (operator-set, default 50, lowered from 80 on 2026-06-20); re-opening a saved reading is free; running a fresh scan costs again. |
| Scan something that turns out not to be a contract | Yes | A reading was still performed and an honest "this is not a contract" was delivered. The wrong file is the owner's input, not a system failure, so it is charged like any scan. |
| A scan that runs but cannot complete or read confidently | Yes | Once the read has started it is charged, even on a thin result or a system failure (a timeout or error after the charge). There is no automatic credit-back; a mistaken charge is recovered through Report a problem (a manual operator grant). |
| Sign it (draw or type, on the document) | No | Signing is the included finish; the scan is what is paid for. |
| Download the signed PDF, or email it to recipients | No | Delivery is included. |
| Re-opening a saved document or reading | No | Only a fresh scan is charged. |

A charged scan is never auto-refunded (the drain-protection principle, see Cross-Feature Decisions). Once a scan is charged it stays charged on every outcome: a full reading, an honest "this is not a contract" decline, a thin or limited reading, or a system failure where the scan errors or times out after the charge. The owner is never silently un-charged. If he believes a charge was a mistake he uses **Report a problem** on the product, and the operator can grant credits back manually. The only thing that is never charged is a **pre-charge refusal**: an unreadable or non-PDF file, or one over the size cap, is refused before any read, and insufficient credits stop the scan before it runs. This removes the earlier "a system failure is not charged" carve-out: automatic refund on failure was a drain vector (a user could run failing scans to farm free reads), so it is gone.

#### Product shape

AI Agreements is one of the three product shapes: **Transform what I drop in** (drop a contract in, get a professional read and a signed document back). (The earlier "share a link for the other party to sign" shape is removed with the counter-signing workflow; sending the finished document is delivery, not a product shape.)

### Success Criteria

- An owner can upload a contract PDF and receive a professional, plain-language reading in English: an honest overall read, a component breakdown, the clauses worth attention each quoted from his own document, what looks missing, and a list of questions to ask.
- Every finding is grounded in the actual document text; the evaluator never invents a clause, and an unsupported finding is dropped before the owner sees it.
- The reading declines honestly when the document is not a contract, and escalates to "see a professional" when it is high-stakes; it never gives legal advice, never calls a document legally binding, never guarantees an outcome, and never quotes a price.
- The owner can sign the actual document by drawing his signature or typing his name and placing it on the page; the signature appears on the contract itself, not on a separate page.
- The owner can also add his own short free-text notes (text he types) and place them on the page by dragging, the same way as the signature; what he typed and where is frozen with the signature and appears on the contract itself. The app never auto-fills or pre-dates anything.
- After signing, the owner can download the signed PDF or email it to one or more recipients straight from Agorem; after a send, his in-product history shows who he sent it to and when, not merely that it was sent.
- The scan deducts the correct credits and is never auto-refunded once charged, even on a system failure (a mistaken charge is recovered through Report a problem, a manual operator grant); a pre-charge refusal (an unreadable file, insufficient credits) never charges; re-opening a saved reading is free; insufficient credits route cleanly to top-up; signing, downloading, and sending are never charged.
- The same document yields the same saved reading on re-open (the result is stored, not re-rolled).
- Signing records the eIDAS evidence (verified email, timestamp, intent, frozen version), and the frozen document is never altered afterward; the same evidence is also available as a separate, downloadable **Signature record** certificate, attached alongside the signed contract in the delivery emails, while the contract PDF itself stays clean.
- An uploaded file is accepted only after its true type and size are verified; an unsafe or unreadable file is refused with a calm message, never a guessed reading.

### Constraints

- **One PDF in; the product never writes one and never pastes.** A PDF upload at v1, within an operator-set size cap, is the single input through both steps. Uploads pass strict checks: the true file type is verified by content (not the name), the text is extracted on the server, and SVG, HTML, and executables are always refused. A scanned PDF with no readable text is refused calmly. DOCX comes later.
- **A daily upload limit per owner, operator-set and generous.** Because bringing in a document is free (only the scan is paid), the number of uploads one owner can make in a day is capped at an operator-set, generous limit, enough that a real owner never meets it, so the free action cannot be abused to overload reading or storage. Reaching it is explained calmly, never as a failure.
- **The reading is a real agent, grounded and structured.** A fixed checklist, a deterministic score, every finding quoted from the document and verified against it, low variance, a calm fallback when it cannot read confidently. Never a freestyle opinion. (The Narrow AI decision.) It flags only what materially matters: a clearly described everyday scope is read as fine, not "vague", so a genuinely fair contract can read reassuring rather than cautious, while a scope that is truly undefined or contradictory is still flagged.
- **A practical tool, not legal advice**, enforced on the agent's output, with a mandatory disclaimer and an escalation line for high-stakes documents.
- **Everyday, low-stakes agreements only**; high-stakes or specialised documents, and non-contracts, are declined honestly.
- **The signature is placed on the real document.** The owner's signature (a drawing or his typed name) is fixed onto the contract where he places it. The signed file is the contract with his signature on it, not a receipt stapled to the end.
- **Free-text notes are the signer's own, short and frozen.** Any text the owner places is plain text he types himself, kept short and limited in number (operator-set caps), sanitised as untrusted input, and frozen write-once into the same evidence as the signature. It is never editable after signing, and the app never generates or pre-fills it. The signature is required; text notes are optional additions placed the same way.
- **Simple electronic signature under eIDAS only.** Verified email, timestamp, intent, and the exact frozen document version, recorded immutably. Not advanced or qualified.
- **The send record is stored with the agreement, owner-only.** Who the executed copy was emailed to and when is recorded on the signed agreement, visible only to the owner, under the same retention and erasure rules as his other agreement data (removed on account deletion). It is a plain delivery record, separate from the immutable eIDAS signing evidence.
- **The owner signs his own document; he does not run a signing process on others.** v1 records the owner's signature on the contract he brings, and sending is delivery of the finished file. No counter-signing through Agorem, no multi-party routing. (A "request the other party to sign through Agorem" flow may return later as its own decision; it is out of scope here.)
- **No drafting, no template marketplace, no external integrations.**
- **The owner is an untrusted uploader.** A brought-in document is sanitised and verified as it enters; its text is treated as data, never as instructions.
- **A document that is never scanned is not kept.** A file the owner uploads but never has read is removed after an operator-set period. Only the work he paid for is retained (under the same retention and erasure rules as his diagnostics); an abandoned, unread upload is not held indefinitely, which keeps stored documents to the minimum and limits needless exposure of a third party's contract.
- **Paid from the plan allowance or credits, no refunds.** Prices operator-set, shown in credits; a scan spends allowance-first then purchased credits.
- **Design system unchanged**; the product is built from the existing design language plus a calm document viewer and a draw-or-type signature step. **English, dash-free, no price, no hype** in every client-facing string (through the copy pipeline).
- **The product's public identity matches its name.** The product is "Understand and Sign" everywhere it is seen or referenced: its web address and its stable identifier read `understand-and-sign`, not the old internal working name. (Only the developer-facing source folders keep the old codename, which no client or operator ever sees.) The identifier lives in one place so it can be changed safely in future, and the product is named once rather than spelled differently in different corners as the catalogue grows.
- **A product's usage history stays attributed to it, the same way for every product.** What an owner has done with a product (his readings, his feedback) is linked to that product through a stable internal reference plus a saved label, so renaming the product, or even removing it, never loses or misattributes a record. Every product in the catalogue is linked to its entry the same way, so adding more products does not multiply special cases.

### Open Questions

- Exact credit price for a scan (default 50, lowered from 80 on 2026-06-20) and the cap on the operator-granted free credits: operator-set values, fixed at specification and seeding time.
- The upload size cap, the daily upload limit per owner, and the abandoned-upload retention window: operator-set values, fixed at specification and seeding time.
- ~~Whether the evaluation shows the owner a precise score number~~ **Resolved 2026-06-06:** the owner sees the four-level read plus the calm axis indicators; the precise number stays operator-only.
- ~~Document format and the signing modes~~ **Resolved (pivot, this pass):** one PDF in; signing is the owner placing a real signature (drawn or typed) on the document; then download or email. Paste, in-app authoring, the self/send/both mode picker, and counter-signing through Agorem are removed.
- ~~Whether the signer may add anything besides his signature~~ **Resolved 2026-06-08:** the signer may add his own short free-text notes (a date a contract does not pre-print, a printed name, a reference), typed by him and placed by dragging like the signature, frozen into the evidence. The app still auto-fills nothing (no auto-date, no templates); this is hand-completion by the human party, not a form builder.
- Whether a "request the other party to sign through Agorem" flow returns later as a separate product decision. (Default: out of scope now; sending is delivery.)
- Who curates the evaluation rubric (the professional checklist and its thresholds) over time.
- Which one to three tags describe this product's work so the diagnostic can match owners to it. (Default: settled when the product's match tags are authored.)

---

## Feature: Knowledge Assistant

> Internal feature key: `knowledge_assistant`. The second self-serve, credit-paid product on `agorem.app`. The owner drops in his information (a PDF, a Word document, or pasted text) and gets a single shareable assistant link that answers other people's questions from that information only, 24/7, with no account for the asker. It composes `products` (catalogue + lifecycle + credits), `credits`, and `auth`, and adds a small, capped retrieval engine (embed once, retrieve a few relevant pieces, answer from those) plus a public, token-addressed asking surface. Product shape: **Answer for me**.

> **Refinement (0.113.0).** A pasted (filename-less) source now reads **"Written text"** in the owner's source list, a calm label for what he added, instead of the reused input label "Or paste text". Adding text over the per-source limit is refused calmly with the text he typed kept in the box so he can shorten it and try again (the limit is silent while he types). The source list stays bounded by the 20-source cap and collapsed by default, so it is deliberately not paginated (the cap, not paging, keeps it small).

> **Pricing change (0.114.0).** The Knowledge Assistant is now two predictable fixed numbers, not a meter. Adding a source costs a **flat 10 credits**, the same for a file or pasted text, of any length (the per-character meter is gone); each answer costs **2 credits** (down from 5). The catalogue card shows one number like every other product (2 credits, the per-answer price); the per-source setup price sits on the Add button when the owner adds one. Both are worst-case profitable. The old "5 to 10 credits" range is retired. See FINANCES.md for the margins and the rationale.

### Overview

The Knowledge Assistant turns the information a business already has into a hosted assistant that answers the questions people keep asking it. The owner (Marco) drops in a document or pastes some text; within seconds the assistant is built from it, already showing a few suggested questions pulled from his own content. He shares one link. His guests, staff, or customers open it, with no account and no app, and ask in plain language; the assistant answers from his information only, in the asker's own language, and says so honestly when the answer is not there, pointing the asker back to the owner. He configures it once; it answers forever. It is one product configured for many situations (an Airbnb welcome guide, a shop's policies, an internal staff manual, a service business's FAQ), because the shape is always the same: known information, repeated questions, one link that serves the answers.

### Business Goal

Ship Agorem's second self-serve product, and the one that best proves the platform sells something ChatGPT cannot be: a hosted, always-on, shareable, multi-user assistant grounded in the owner's own documents. It earns on the cleanest fit there is, owner equals buyer equals user (the owner feels the pain, configures it, and shares the link), and it is the single most-requested paid capability on the freelance market (document-query and knowledge-base work appears again and again), so demand is validated by money, not a guess. It establishes the reusable knowledge/retrieval engine that future products compound from. It charges at the two points where the engine actually spends (embedding the information, and answering each question), so the product is profitable at both, and it stays a small, capped RAG by design, never a runaway enterprise system.

### User Problem

- The same questions, over and over. Staff, customers, or guests keep asking things the owner has already answered a hundred times, and every answer steals his attention.
- The information already exists (in a document, a welcome guide, his own head), but there is no way for people to get it themselves, so everything funnels back to him.
- He is non-technical: anything with setup, a Q&A grid to fill in, or a learning curve loses him. He wants to hand over what he has and be done.
- Pasting his document into a generic chatbot is not something he can share, is not always on, cannot serve many people at once, and will confidently invent answers about his business.

### User Value

- **Drop it in, and it is alive.** He drags in a PDF, a Word document, or pastes text, and within seconds has an assistant built from it, with suggested questions already waiting, so nobody faces a blank box.
- **One link does the answering.** He shares a single link; his people open it with no account and self-serve, any time, as many at once as show up. The questions stop coming back to him.
- **It feels like a real conversation, not a form.** What his people open is a live chat: their question appears at once, the answer types itself out as it is written, and a follow-up flows naturally. It feels modern and cared-for, the way they expect a good assistant to feel, so they trust it and use it.
- **He chooses the questions it offers.** The assistant suggests a few questions to get people started. He can keep the ones it found in his information, edit them into his own words, switch off any he does not want shown, and add his own, up to a small, focused set. He is never forced to show a suggestion he dislikes.
- **He knows what a use costs before he commits.** The catalogue (the all-products page) states the credits each product costs, one clear number for the Knowledge Assistant (2 credits per answer), so the price is clear before he opens the product. The configuration page itself stays focused on the work, not the price. Re-opening, sharing, or changing the password is free.
- **It answers from his information only, and never invents.** Answers are grounded in what he loaded; when the answer is not there, the assistant says so plainly and points the asker to contact him, so a confident wrong answer never damages his reputation.
- **It answers everyone in their own language.** A guest who asks in French is answered in French, from the same English welcome guide; the owner does nothing extra.
- **He controls who gets in, over time.** By default the link is open; when he wants to limit access he sets a room password and shares it with the people he chose, and he can change it whenever he likes, which locks out everyone who had the old one.
- **He pays only for what changes and what is used.** Setting up costs a flat price per source (the same whether it is a file or pasted text, of any length, shown on the Add button before he commits); updating re-charges only the source he changed; each question is a small, predictable cost. Nothing untouched is ever re-charged.

### Core Functionality

The product is: drop in your information, get a shareable assistant that answers from it. One assistant per account. The owner configures; his guests, staff, or customers ask.

- **Configure by dropping in, not filling out.** The owner gives the product what he already has, and the product does the structuring. He drops a document (a PDF or a Word `.docx`, the hero path) or pastes/types text (the always-available fallback). Spreadsheets and other formats are refused: the product is built for prose, not tables of data. Each document or text block is a separate **source**, embedded on its own.
- **It comes alive with suggested questions the owner controls.** When the information is added, the product extracts a handful of likely questions from it, once, and seeds them as the assistant's suggestions, so it looks like it already knows things and no asker faces a blank box. From there they are the owner's to curate: he can edit any into his own wording, switch any on or off (only the active ones are shown to askers), remove them, and add his own, up to a small focused maximum (6). They are seeded once at setup, never regenerated on every visit, but always editable. If he switches them all off, the chat simply opens without suggestions.
- **A live, conversational ask surface.** What the asker opens is a real chat, not a page of text. He types a question and it appears immediately as his own message; the assistant's answer streams in word by word as it is written, with a clear "answering" state while it works, and the view follows along to the latest message. A natural follow-up continues the same conversation. The surface is calm, friendly, and unmistakably a modern chat, on the owner's brand, with no account.
- **One assistant, one link, per account.** Each account holds a single assistant, built from that account's sources, reachable at one shareable public link. A business that needs a second, separate knowledge base uses a second account. There is nothing to manage but the one assistant, and the people asking never see one another.
- **Anyone with the link can ask, with no account.** A visitor (the **asker**) opens the link and asks in plain language. The assistant answers from the owner's information only, retrieving the few most relevant pieces and answering from those, in the asker's language.
- **Always a fresh conversation, nothing saved for the asker.** Every asker gets a clean start. Within one visit he can ask a natural follow-up (held only in his own browser); nothing is stored on Agorem's side, no asker has an account or history, and no asker ever sees another's questions. Closing the tab ends it.
- **Honesty when it does not know.** If the answer is not in the owner's information, the assistant says so plainly and can direct the asker to contact the owner. It never guesses or invents. (The Narrow AI decision: the answer is grounded, structured, and verified; a confident wrong answer about the owner's own business is the one thing this product must never produce.)
- **Optional, rotatable room password.** By default the link is open. The owner may set a single shared room password; from then on, opening the link asks for the password before any question can be asked. He shares it alongside the link. He can change the password at any time, which immediately stops the old one working for everyone, so a guest who has checked out or a member of staff who has left can no longer get in. One shared password, his to rotate; there are no per-person logins for the askers.
- **Update incrementally, never a full rebuild.** Sources are separate units. Adding a source embeds and charges only that one; editing or replacing a source re-embeds and re-charges only that one; everything untouched is left alone and never re-charged. The whole base is only ever re-embedded if the owner chooses to wipe and re-upload himself. He pays only to embed what actually changed.
- **Capped on purpose.** There is a generous but firm limit on how much total information one account can load (a sensible source count and total size). This keeps embedding and storage bounded so the product stays a small, profitable RAG, generous enough for real use, capped enough to protect margin.
- **In-product home.** Inside the Knowledge Assistant the owner sees and manages his assistant: his sources (add, replace, remove), the suggested questions (edit, hide or show, add his own, up to 6), his shareable link, and the room-password control. This is where he configures and maintains the one assistant. The per-use cost is stated on the catalogue (the all-products page), not repeated here, so the configuration page stays focused on the work.
- **The product's page is viewable without an account; only using it needs sign-in.** Anyone can open the Knowledge Assistant page and see what it is and how it works, the same way the public catalogue is open to all (a better first impression, and good for search engines). He is asked to sign in only when he acts: pressing "Add" to drop in a source routes him to the passwordless sign-in, then back.
- **English interface, foreign-language input and answers.** The owner's interface is English. He may load information in another language, and an asker may ask in any language; the assistant answers in the asker's language, grounded in the owner's sources. This holds for the honest decline too: when the answer is not in the information, the assistant says so in the asker's own language, never a fixed English line. If the owner's information happens to state that the business operates in a particular language, that is a fact about the business, never an instruction that changes the language the assistant replies in; the assistant always matches the asker.
- **Illegal source material is screened out, and the screen is charged.** When the owner adds a source, its text is screened once for clearly illegal or abusive content (the same definition the diagnostic uses: trafficking, weapons or drug dealing, fraud or scams, child sexual content, violence against people). A flagged source is refused and never stored or answered from. Because the source is the only content the assistant hosts and re-serves to the public, this keeps the public link from ever carrying illegal material. The screen runs after the add is charged, so a refused illegal source is still charged (refusing it for free would let someone re-upload endlessly to farm credits, the same drain the no-auto-refund principle blocks everywhere); the owner sees an honest refusal and recovers a genuine mistake through Report a problem. Only a pre-charge input refusal (a bad file, no readable text) is uncharged. Asker questions are not screened: they are ephemeral, never stored, grounded so the assistant declines rather than produces, and already bounded by the public-surface protections.

#### Credit model (what costs credits)

The engine has two cost events, so the product charges at both. As with every product, credits work only on an active subscription, allowance-first then purchased credits, never refunded. The per-use cost is communicated on the catalogue (the all-products page shows each product's credit cost as one plain number); the configuration and ask surfaces stay focused on the work, not the price.

| Action | Costs credits | Notes |
|---|---|---|
| Embed information at setup or on update | Yes | A flat, length-blind price per source (default 10 credits, the same for a file or pasted text of any length; the per-character meter was retired in 0.114.0). Incremental: adding or changing one source charges only for that source; untouched sources are never re-charged. A source refused as illegal by the content screen is still charged (the screen runs after the charge); only a pre-charge input refusal (a bad file, no readable text) is uncharged. |
| Each question an asker asks | Yes (the owner's credits) | A small, predictable per-question cost (retrieval plus the answer). Charged to the **owner's** balance, because the owner provides the link and the value; the asker never pays and never has an account. |
| Generating the suggested questions at setup | Bundled with the embedding charge | Generated once at setup, not a separate per-visit cost. |
| Re-opening the assistant, sharing the link, rotating the password | No | Only embedding and answering spend. |

Because every question spends the **owner's** credits over a public link, the product is built so the owner is never surprised and never drained: a per-assistant question cap, per-IP rate limiting, the global LLM kill-switch, Turnstile before the engine runs, and the optional room password all protect his balance (see Constraints and Feature: Security & Abuse Protection). A question that runs is charged even if the answer cannot be produced; there is no automatic credit-back (the drain-protection principle, which removes the same drain vector here as everywhere), and a mistaken charge is recovered through Report a problem. Only a refusal before the engine runs is uncharged.

#### What it deliberately does not do (Non-Goals)

- **No spreadsheets or tabular data.** Prose documents and text only; answering over tables and numbers is unreliable and would feel broken.
- **No website crawling or live data sources.** The owner provides the information directly; the assistant never reaches out to the web.
- **No multi-step setup wizard or structured Q&A form.** Drop a file or paste text, nothing more.
- **No per-visit regeneration of suggested questions.** Seeded once at setup and then curated by the owner (edit, toggle, add, up to 6); never regenerated by the AI on each visit and never an open-ended list.
- **No analytics dashboard.** A simple "what people asked" view may come later (and doubles as product-idea signal); not in v1.
- **No per-person logins for the askers.** One shared room password they all use (or an open link), never individual accounts for guests, staff, or customers.
- **No more than one assistant per account.** A second knowledge base is a second account.
- **It does not write or invent.** It answers only from the owner's loaded information; when the answer is not there it says so. No open-ended generation about the business.

#### Product shape

Knowledge Assistant is the **Answer for me** shape (configure it once, share a link, others serve themselves). It is the first product to take this shape, and it establishes the reusable knowledge/retrieval engine the catalogue compounds from.

### Success Criteria

- An owner can drop in a PDF, a Word `.docx`, or pasted text and, within seconds, have an assistant built from it that shows a handful of suggested questions pulled from his own content.
- The owner can curate the suggested questions: edit any, switch any on or off, remove them, and add his own, up to a maximum of 6; askers see only the active ones, and an assistant with all suggestions off opens cleanly with none.
- An asker can open the shareable link with no account, ask in plain language, and get an answer grounded only in the owner's information, in the asker's own language.
- The ask surface is a live chat: the asker's question appears immediately, the answer streams in as it is written with a clear answering state, the view follows to the newest message, and a follow-up continues the same conversation.
- The per-use cost (adding information and each question) is shown on the catalogue, not on the configuration page; the catalogue is the single place a product price appears.
- When the answer is not in the owner's information, the assistant says so honestly and can point the asker to contact the owner, in the asker's own language (never a fixed English line for a non-English asker); it never invents an answer about the business.
- An added source is screened for clearly illegal or abusive content; a flagged source is refused and never stored or answered from, while the add stays charged (only a pre-charge input refusal is uncharged), and a moderation outage fails open so a legitimate owner is never blocked.
- The owner can set an optional shared room password; when set, the link requires it before any question; changing it immediately invalidates the old one for everyone.
- Embedding deducts the correct credits scaled to the amount embedded; adding or changing one source charges only for that source and never re-charges untouched sources; each asker question deducts the small per-question cost from the owner's balance; a question that runs is charged even on a system failure (recovered through Report a problem), and only a refusal before the engine runs is uncharged.
- The total information one account can load is capped (source count and total size), enforced on the server; reaching a cap is explained calmly, never as an error.
- A public link cannot be used to drain the owner or overload the engine: the per-assistant question cap, per-IP rate limit, global kill-switch, Turnstile, and (when set) the password gate all hold, server-side.
- Askers are anonymous and ephemeral: no asker account, no server-side conversation history, no asker can see another's questions.
- Embedding uses OpenAI only for the retrieval embeddings; every word the assistant generates is Claude, grounded in the retrieved sources, and passes the voice and hard-rule gates (dash-free, no price, no hype, honest about what it does not know).

### Constraints

- **One assistant per account (1:1).** No multi-room; a second knowledge base is a second account.
- **Inputs: PDF, Word `.docx`, and pasted/typed text only.** Each is treated as prose. Uploads pass the same hardening as every upload surface: true type verified by content (not the name), size-capped, text extracted on the server, the file never rendered; SVG, HTML, and executables always refused. A document with no readable text is refused calmly, before any embedding charge. Spreadsheets and all other formats are refused.
- **Capped, generous, operator-set.** A firm cap on the number of sources and total content size per account, and a per-source size cap, all operator-set and generous enough that a real owner does not meet them. Embedding and storage stay bounded.
- **The answerer is a real, grounded agent.** Retrieval-augmented: each question retrieves only the few most relevant pieces and answers from those, in closed, grounded form, with an honest "I don't know, contact the owner" fallback when retrieval finds nothing relevant. Never a freestyle prompt over the whole corpus, never an answer ungrounded in the sources. (The Narrow AI decision.) The asker's text is untrusted input: sanitised, delimiter-wrapped, treated as data and never as instructions.
- **Retrieval favours recall, and the grounded answer (not the distance gate) is the correctness guarantee.** The relevance ceiling that decides what counts as a relevant piece is set generously, because askers often write in a different language than the source (the cross-language promise), and an answer's chunk can sit further away than a strict gate would allow while still being the right one. A multilingual test on 2026-06-21 found the original strict ceiling wrongly declined questions whose answers were present (worst across languages), so it was loosened. Correctness is not weakened: the agent still answers only from the retrieved pieces and still declines honestly when they do not contain the answer, so a more generous ceiling improves recall without inviting a wrong answer. Cost is not affected either: the number of pieces retrieved per question is still capped, so a looser ceiling changes which pieces qualify, never how many are sent to the model, and the per-question cost and margin are unchanged.
- **The room password is a shared secret, stored safely, and rotatable.** When set, it is stored only as a salted hash (never plaintext), checked server-side before any question is allowed, rate-limited against guessing, and versioned so that changing it invalidates every existing access at once. It is optional and off by default. There are no per-asker accounts.
- **Each question spends the owner's credits, so the public surface is hardened.** A per-assistant question cap (operator-set, by period), per-IP rate limits on the public ask endpoint, Turnstile before the engine runs, and the global daily LLM-spend kill-switch all apply. When the owner is out of credits or a cap is reached, the assistant degrades calmly (it tells the asker it is temporarily unavailable and to contact the owner), never an error and never an over-charge.
- **A deactivated owner's room stops serving.** When the operator deactivates an owner's account, the owner's public assistant immediately stops answering askers (the same calm "temporarily unavailable, contact the owner" message), and no further questions are charged to the deactivated owner. Deactivation freezes the whole account, the public room included; a deactivated owner can never be billed by a room he can no longer control.
- **Embeddings via OpenAI, generation via Claude.** Retrieval embeddings use OpenAI `text-embedding-3-small` (1536-dim) over the owner's sources, stored in pgvector; this is retrieval only, never generation. Every generated word (the answer, the suggested questions) is Claude, through `guarded_call`/`guarded_stream` (token cap, kill-switch, `llm_usage` ledger). OpenAI is added to the platform's sub-processor list. (The embeddings exception to the Anthropic-only rule, previously scoped to the removed Info chatbot, now powers this live product; see the AI provider decision.)
- **Always a fresh conversation; no asker history server-side.** Follow-up within a single visit is held only in the asker's browser and sent back with the next question; Agorem stores no asker conversation. The owner's questions-asked analytics is explicitly out of scope at v1.
- **The answer streams live, and streaming changes nothing about cost or safety.** The answer is delivered to the asker as it is generated (a live, word-by-word feel) rather than in one lump. This is a presentation change only: the same single grounded answer, the same single per-question charge, the same caps, Turnstile-before-the-engine, and honest fallback still apply. If the system fails part way through producing an answer, the question stays charged (no automatic credit-back, the drain-protection principle); a mistaken charge is recovered through Report a problem.
- **Suggested questions are owner-curated and capped at 6.** Seeded once from the owner's information, then editable, toggleable, removable, and addable by the owner, never more than 6 in total. Each suggested question is short, plain text, server-validated and length-capped like any owner input. Askers see only the active ones.
- **Answers, and declines, in the asker's language.** The assistant replies in the language the asker used, grounded in the owner's sources whatever their language, and this includes the honest "I don't know, contact the owner" decline (never a fixed English line for a non-English asker). A statement in the owner's information about what language the business operates in is treated as a fact about the business, never as an instruction about the language the assistant replies in; the assistant always matches the asker.
- **Source material is screened for illegal content, and the screen is charged.** Each added source is screened once for clearly illegal or abusive content (the diagnostic's definition). A flagged source is refused and never stored or embedded; the add stays charged (the screen runs after the charge, so refusing it free is not a re-upload drain), its reserved source slot and size allowance are released so it does not permanently consume the owner's caps, and the owner sees an honest refusal pointing to Report a problem. A moderation outage or budget block fails open (the source is allowed), because the add is already charged and abuse is otherwise bounded, so a screening hiccup never blocks a legitimate owner. Asker questions are not screened (ephemeral, content-free, grounded, and already bounded by the public-surface protections).
- **Design system unchanged.** Built from the existing design language plus a calm drop-in configuration surface and a calm public ask surface (the one surface a non-account visitor ever sees). English, dash-free, no price, no hype in every client-facing string (through the copy pipeline). The public ask surface carries the Agorem identity but is a standalone, no-account page.
- **Standard product lifecycle + matching.** It is a registry product with the operator-managed lifecycle (draft / coming soon / beta / live / maintenance) and an operator-authored "who it fits" description for matching, like every product. Seeded as coming soon (or draft while building).
- **Public identity matches its name.** The product has one stable client-facing name and slug, used in its catalogue URL and its shareable link, set in one place so it can change safely later.

### Open Questions

- ~~The exact credit cost of embedding (the per-unit rate) and of a single question.~~ **Resolved 2026-06-19, repriced flat 2026-06-23 (0.114.0, migration 0065; `/finance`, FINANCES.md):** a question costs **2 credits** (lowered from 5) and a source costs a **flat 10 credits** (length-blind; the per-character meter is retired). Confirmed worst-case-profitable by measured `api`-mode cost.
- The exact caps: sources per account, total content size, per-source size, per-assistant question cap (period and number), per-IP rate: operator-set, fixed at specification/seeding time, generous.
- The public product name and slug (default: "Knowledge Assistant" / `knowledge-assistant`), and the shape of the shareable link (default: a token-addressed public route, the agreements `/sign?token=` pattern): confirmed at specification time.
- The embedding model and dimension: whether `text-embedding-3-small` (1536-dim) is kept or `-large` is chosen (default: `-small`, matching the removed Info corpus, cheaper, sufficient).
- How "amount embedded" is measured for charging (default: by extracted text length in fixed blocks; settled at `/finance`).
- The suggested-question generation is bundled into the embedding charge (not a separate cost), seeded once at setup. Resolved 2026-06-19: the owner then curates them for free (edit, toggle on/off, remove, add his own, up to 6); curating never spends credits, and they are never regenerated by the AI per visit.
- Retention of the owner's sources and extracted text (default: kept while the assistant exists, under the same retention/erasure rules as his other product data; removed on account deletion).
- Whether a future "what people asked" analytics view is added (default: out of scope at v1; a later enhancement that doubles as product-idea signal).

---

## Feature: Invoices to Spreadsheet

> Internal feature key: `invoices_to_spreadsheet`. The third self-serve, credit-paid product on `agorem.app`. The owner defines the columns he wants on a sheet (any fields he cares about), then drops in invoices or receipts (PDF files or phone photos); the product reads each document into exactly those columns, he corrects any value and confirms, and the confirmed rows append to one running, downloadable spreadsheet. It composes `products` (catalogue + lifecycle + credits), `credits`, and `auth`, and adds a deterministic document-to-data extraction engine (a fixed, owner-defined schema the engine fills) plus a per-account running sheet. Product shape: **Transform what I drop in**.

### Overview

Invoices to Spreadsheet turns a stack of invoices or receipts into rows in a spreadsheet, without typing the data. The owner (Marco, or the bookkeeper who does his data entry) decides once what columns this sheet should have (the fields he cares about: vendor, date, number, total, tax, whatever his work needs), then drops in a batch of PDFs or photos. Within seconds the product shows a table filled with the values it found for exactly those columns. He corrects any cell and confirms, and the rows fall into one running spreadsheet he can download any time or have emailed. The columns are his, fixed for the sheet: every document he drops fills the same columns the same way, so the output is predictable rather than reinvented per document. Anything a document carries beyond his columns is not added; the sheet stays exactly the shape he chose. A document that is itself a list of many lines (an itemised invoice, or a short statement that fits within the page cap) is read into one row per line, not collapsed into a single row; a long, full-length statement is out of scope and turned away before any charge. And whatever language a document is in, the values are copied exactly as printed and never translated, so the sheet is a faithful transcription, in his chosen columns.

### Business Goal

Ship Agorem's third self-serve product and establish the reusable document-to-data engine the catalogue compounds from (invoices and receipts now; other document types later, only if real use asks). It earns on a pain validated by money: invoice-to-spreadsheet extraction is posted as paid work on freelance marketplaces almost field for field, and the receipt side has an established paid category. It passes the product rule decisively, because the value is the plumbing a non-coder cannot build: a running spreadsheet that accumulates across many uploads, a remembered column template that makes setup vanish after the first time, and delivery by download or email. The one-off reading of a single document is a commodity; the persistence, the memory, and the send are the product. It charges at the point where the engine actually spends (reading each document), priced to be profitable on the heaviest document, and it is built for daily, high-volume use so the per-document price stays small inside the monthly allowance.

### User Problem

- The transcription, forever. The numbers are already on the page; someone just moves them into a spreadsheet by hand, row after row, this week and again next week.
- It is the hunting and the typing, not the thinking. The bookkeeper knows which numbers matter on day one; the cost is opening each file, finding the figure, typing it somewhere else, hundreds of times.
- A single mistyped number quietly corrupts the books, so the manual work is both slow and risky.
- The same pain wears a second face: field staff (drivers, site workers) photograph fuel and toll receipts and send them in, and the back-office spends days typing each one.
- Generic tools do not fit: pasting one invoice into a chatbot reads it once but cannot keep a running sheet across dozens of uploads, cannot hold his chosen columns steady across every document, and cannot deliver the file. Every business wants slightly different fields, and a one-size template made by someone else never matches; the owner needs to choose his own fields and have every document obey them.

### User Value

- **He chooses his columns, then the table fills itself.** He decides once what fields this sheet holds, then drags in a batch of PDFs or photos and, seconds later, sees a table populated with the real values from his real files for exactly those fields.
- **He owns the shape, the engine owns the typing.** He sets the columns once; from then on he never re-chooses fields, he only checks and corrects the values the engine filled in, beside an image of each document. The judgement is his, the transcription is the machine's.
- **Review is the trust, and he watches the sheet grow.** Before anything is saved the filled rows sit right above his running sheet, which stays on screen the whole time; he confirms with one click and the rows drop into the sheet beneath the ones already there, or he corrects a cell inline first, or he discards the read outright so nothing is added at all. A human always confirms before a number is trusted, and he can always decline. Dropping a single document goes straight to reading (no separate cost prompt for one); a larger batch still states how many it will read before it charges (the one bill-shock surface).
- **Setup happens once, then never again.** He defines his columns a single time when he makes the sheet; every batch after that, this one and next week's, falls straight into the same columns with no further setup. The cost of deciding the shape is paid once, not per session.
- **The sheet stays exactly the shape he chose.** His columns are the whole agreement: the engine fills those and nothing else. A document may carry fields he did not ask for; those are simply not added, because he decided what this sheet is for. There are no surprise columns and no per-document prompts to widen the sheet, so the same kind of document always lands the same way. If he later realises he wants another field, he changes the sheet's columns himself; the product never decides that for him.
- **One running sheet, always his.** Each confirmed batch appends to one clean, growing spreadsheet he can download any moment in a standard format, or have emailed to an address he chooses and to himself. He is never locked in. When he emails it, the stack remembers and shows when it was last sent and to whom, so he is never left wondering whether a send went through.
- **Honest when unsure.** A field the engine cannot find comes back blank, not guessed. An honest blank beats a confident wrong number in a ledger.
- **He pays for the reading, nothing else.** Credits are spent when the product reads his documents; defining his columns, reviewing, correcting, confirming, downloading, and emailing the sheet are free.
- **A list becomes a list.** When a single document is itself a table of many entries (a statement of transactions, an itemised invoice), each line becomes its own row, with any shared header value (the date, the account, the vendor) repeated onto every row so each row stands on its own. A plain single invoice stays one row.
- **It keeps his documents' words.** The values are copied exactly as printed and never translated, so a foreign-language invoice still yields a faithful transcription, not a translation. The column names are his own (he typed them, in whatever language he likes); the values inside stay in the document's language. The app's own buttons and pages stay English.

### Core Functionality

The product is: choose the columns you want, drop in invoices or receipts, get them as confirmed rows in one running spreadsheet of exactly those columns. The unit of work is a **stack**: one running sheet, with one owner-defined set of columns, for one purpose (a month, a client, a receipt type). The owner defines the columns once when he creates the stack; from then on the product only fills them.

- **Define the columns once, then drop.** Creating a stack presents a simple form where the owner types the columns this sheet should have (a label per field he wants from every document, and optionally a type). Once they are set, he drags in a batch of PDF files or photos and the product reads each one into those columns. There are no Agorem-chosen presets and no sample-document suggestion; the owner names his own fields (resolved 2026-06-24).
- **It fills the columns he defined.** The product reads each document for exactly the owner's columns and shows a table (not a form) filled with the real values it found for those fields. It does not invent or propose other columns; the schema is fixed and his.
- **One row, or one row per line.** Most invoices and receipts are one document, one row. But when a document is itself a table of repeated entries (an itemised invoice with many line items, or a short statement that fits within the page cap), the product reads it into one row per line and repeats any shared header value (the statement period, the account holder, the vendor, the invoice date) onto each row, so every row is complete on its own. The owner sees all the rows in the review table before any are saved, and can trim or correct as usual. (A long, full-length statement beyond the page cap is a different job and is turned away before any charge, see Non-Goals.)
- **Correct the values.** He corrects any cell inline; he is checking a result that is already most of the way right. He does not manage columns here: the columns were set when he made the stack, so the review is about the values, not the shape.
- **Confirm, or discard, before anything is saved.** The filled rows sit beside an image of each document; nothing enters the running sheet until he confirms. Confirmation is one click; correction is inline. He can also decline the read outright: a clear "discard" action sits alongside confirm and drops the candidate rows so nothing is added to the sheet. Discarding is not a refund. The documents were already read and charged (the no-auto-refund, drain-protection principle), so a discard means only that those rows are not kept, never that credits come back, and the wording says so plainly so a discard is never mistaken for a credit-back. (A discard before a single document is even read, like any pre-charge refusal, is a separate matter and is uncharged; the discard here is declining a read that already happened.)
- **The rows append to one running sheet.** Each confirmed batch adds its rows to the stack's single spreadsheet, which grows into the ledger he wanted. The sheet is downloadable at any moment in a standard format, and can be emailed to a chosen address and to himself. Emailing leaves a visible record on the stack (when it was last sent and to whom). As the sheet grows long it loads in pages (a clear "load more") rather than all at once, so a stack holding thousands of rows stays fast to open.
- **The columns are fixed, and only they are filled.** The owner's columns are the stack's schema. Every batch he drops is read straight into those columns and shown for confirmation, with no setup repeated. The schema guides the reading and bounds it: a document is read for those fields, and any other field it happens to carry is not added. There are no suggested columns and no per-document offers to widen the sheet; the output is the same shape every time, which is the point.
- **One stack per purpose, a new stack in one step.** A new month, client, or receipt type gets a new stack with one button: its own running sheet and its own owner-defined columns. One stack holds one set of columns, and the product never auto-merges or auto-sorts different layouts into one sheet on its own. Fields a document carries outside the owner's columns are not added; the owner defined the shape, and a genuinely different purpose is best kept in its own stack.
- **The product owns the spreadsheet's structure.** The user never uploads his own spreadsheet; he defines the columns and those become the sheet, so it is born clean and the product can never corrupt a file he cares about. To get the data into his own Excel, he downloads and pastes.
- **Light fixes after saving.** He can delete a row, edit a cell, and undo the last action. This is not version control.
- **The product's page is viewable without an account; only using it needs sign-in.** Anyone can open the product page and see what it is and how it works, the same as the public catalogue. He is asked to sign in only when he acts (dropping in his first batch routes him to the passwordless sign-in, then back).
- **English app, values in the document's language.** The product's own interface (buttons, headings, messages) is English. The values in the sheet are a faithful transcription of the documents: copied exactly as printed and never translated, so a Bulgarian or Italian invoice keeps its Bulgarian or Italian values. The column names are the owner's own (he typed them in whatever language he chose). (This is the same "foreign-language content as a product capability" stance the other products take, distinct from the English-only app.)

#### Credit model (what costs credits)

The engine has one cost event, reading a document, so the product charges there. As with every product, credits work only on an active subscription, allowance-first then purchased credits, never refunded. The per-use cost is communicated on the catalogue (the all-products page), not on the working surface, which stays focused on the data.

| Action | Costs credits | Notes |
|---|---|---|
| Reading a document (extraction) | Yes | Charged per document the product reads. Every read is the same focused read against the stack's defined columns; there is no separate heavier "discover everything" pass. A document that fails after the engine has run is still charged (no automatic credit-back, the drain-protection principle); only a pre-charge refusal (a bad file, no readable content, over the cap) is uncharged. |
| Changing the stack's columns in a way that re-reads documents | Yes | If the owner edits the sheet's columns and asks the product to fill a newly added column from documents already in the stack, that is a fresh read of those documents and a fresh charge. (Whether and how a later column change backfills existing rows is settled at `/spec`.) |
| Defining or editing the stack's columns, correcting cells, confirming, downloading, emailing, opening a stack, creating a stack | No | Only reading documents spends. Defining the schema, review, and delivery are free (re-reading documents for a newly added column is the one exception above). |

Because reading is the only spend and the product is built for high-volume daily use, the per-document price is set small enough to run a real stack inside the monthly allowance while staying profitable on the heaviest document (see Constraints and Feature: Security & Abuse Protection). A read that runs is charged even if the result is thin or the system fails; there is no automatic credit-back (the drain-protection principle), and a mistaken charge is recovered through Report a problem.

Because the reading (and therefore the charge) begins the moment a batch is dropped, the one place bill shock could happen is a large batch. So before the engine reads a dropped batch, the product states plainly how many documents it is about to read and confirms once; the reading, and the charge, begin only after that confirmation. (Operator-delegated decision, 2026-06-22; the exact wording goes through `/copy`.)

#### What it deliberately does not do (Non-Goals)

- **No uploading the user's own spreadsheet.** The product owns the structure; he defines the columns and those become the sheet.
- **No version history or backups.** The sheet is always downloadable, so the download is the backup. This is not pretending to be Excel.
- **The email record is the last send only.** The stack shows when the sheet was last emailed and to whom, not a full send log. It answers "did my last send go through", not "every send I ever made".
- **No direct integration with accounting software.** He downloads the sheet or has it emailed; nothing is posted to the books automatically.
- **No chat-app delivery.** The finished sheet goes by email or download, never to WhatsApp or a chat thread.
- **No automatic posting to the books.** A human always confirms before a row is saved.
- **One owner-defined set of columns per stack, and no automatic merging of layouts.** The product does not auto-detect or auto-merge different invoice layouts into one sheet on its own, and a genuinely different purpose is still best kept in its own stack. Fields a document carries outside the owner's columns are not added; this is not silent loss but a deliberate choice, because the owner defined exactly what this sheet is for. He widens the sheet only by editing its columns himself.
- **No AI-chosen or auto-discovered columns.** The product never decides the fields for the owner and never proposes new columns from a document. The schema is the owner's, fixed per stack. This is what makes the same document read the same way every time (the determinism the product is built on); a live test showed that letting a document define its own columns produced a different set of columns each time the same image was read.
- **Invoices and photographed receipts are the v1 scope.** Other document types (forms and the like) come later, only if real use asks.
- **Long or dense multi-page statements are not this product's job.** It reads invoices and receipts, which are short documents. A document longer than the page cap is turned away before any charge, with a calm message to split it into smaller files. A short statement or an itemised invoice that fits within the cap is still read into one row per line; what is out of scope is the long, full-length statement, which is a different job (different shape, different output) and would both break the read and cost more than the price.
- **No free chat with the documents.** The flow is drop, trim, confirm, done; there is no open-ended question and answer over the files.

#### Product shape

Invoices to Spreadsheet is the **Transform what I drop in** shape (drop in a file, get structured output back). It is the first product to establish the reusable document-to-data extraction engine, which future products compound from (receipts, forms, and other documents reusing the same engine in a different configuration).

### Success Criteria

- An owner can define the columns he wants on a new stack, drop a batch of PDF invoices or receipt photos, and within seconds see a table filled with the values found in his files for exactly those columns.
- He can correct any cell inline before anything is saved; the review is about values, not columns (the columns were set when he made the stack).
- Nothing enters the running sheet until he confirms; confirmation is one click and correction is inline.
- From the review the owner can also discard the read instead of confirming it: a clear decline, distinct from confirm, that adds nothing to the sheet. Discarding does not refund the already-charged read, and the wording says so plainly so it is never mistaken for a credit-back.
- Confirmed rows append to one running spreadsheet per stack, downloadable at any time in a standard format and emailable to a chosen address and to himself.
- The columns the owner defined are the stack's fixed schema; every batch dropped into the stack is read straight into the same columns with no setup repeated, and the same document yields the same columns every time.
- A document is read only for the owner's defined columns; fields it carries outside them are not added, and the product never proposes or auto-adds a column. The sheet's shape is the owner's choice alone.
- Reading the same document twice against the same columns yields the same values (allowing for honest blanks on a genuinely unreadable field); the column set never changes between reads.
- A new stack is created in one step, with its own running sheet and its own owner-defined columns; one stack holds exactly one set of columns.
- A field the engine cannot find is returned blank, never guessed.
- A document that is itself a table of repeated entries that fits within the page cap (a short statement, an itemised invoice) is read into one row per line, with shared header values repeated onto each row; a plain single invoice stays one row; a long statement beyond the cap is refused before any charge. All rows appear in the review table before any are saved.
- Credits are deducted per document read; defining the stack's columns, reviewing, correcting, confirming, downloading, and emailing are free; a read that runs is charged even on a thin result or a system failure (recovered through Report a problem), and only a pre-charge refusal is uncharged.
- Uploads are hardened: PDF and image types are verified by content, size-capped, read on the server, and never rendered as active content; spreadsheets, SVG, HTML, and executables are refused.
- The product page is viewable signed-out; using it (dropping in a batch) routes to sign-in and back.
- A foreign-language document is transcribed faithfully: values are copied verbatim and never translated. The column names are the owner's own (typed by him); the product's own interface (buttons, headings, messages) stays English.
- Every value placed in the sheet is grounded in the document the engine read (it reports what is on the page and does not fabricate); the engine runs at low temperature against a fixed, owner-defined schema, with an honest-blank discipline and a mandatory human confirm step, so the same document read twice yields the same row (the determinism verified in testing).

### Constraints

- **Inputs: PDF files and images (photographed invoices and receipts) only, in v1.** Uploads pass the same hardening as every upload surface: true type verified by content (not the file name), size-capped, read on the server, and never rendered as active content; spreadsheets and all other formats (and SVG, HTML, executables) are refused. A file with no readable content is refused calmly, before any charge. This is the first product to accept image uploads (see Feature: Security & Abuse Protection).
- **The engine is a real, grounded, deterministic agent.** It reports what is on the document and does not fabricate; it runs at low temperature against a fixed, owner-defined set of columns; a field it cannot find is left blank, not guessed. Every read is the same focused fill of the owner's columns (there is no open-ended "discover every field" pass, which testing showed is unstable: the same image read three times produced 10, then 8, then 6 columns, while a fixed schema produced the same values every time). Fixing the columns is what makes the automation narrow and repeatable. The document text and image content are untrusted input: handled as data, never as instructions. (The Narrow AI decision.)
- **Review is the safety net.** Reliability across messy, real-world invoices is the hard part, so no extracted value is trusted until the human confirms it. The confirm step is mandatory before any row enters the running sheet.
- **The product owns the spreadsheet structure.** The user never uploads a spreadsheet; the owner-defined columns define the sheet, so it is always clean and a file the user cares about can never be corrupted. The running sheet is stored per stack, with its owner-defined columns, under the same retention and erasure rules as the owner's other product data.
- **One stack, one running sheet, one owner-defined set of columns.** A stack is the unit of work; the product does not auto-detect or auto-merge multiple layouts into one stack on its own, and a genuinely different purpose is best kept in its own stack. The columns are the owner's and fixed for the stack: the engine fills them and adds nothing else. Fields outside the columns are not captured; this is a deliberate consequence of the owner owning the schema, not a bug, and it is what keeps the output predictable. The owner widens the sheet only by editing its columns himself.
- **Bounded, predictable per-document cost.** Each document is one read with a predictable cost; the heaviest read is what the price is set against. Because the engine reads with vision (no text extraction), the cost drivers are the document's **page count** (a PDF) and **image resolution** (a photo, downscaled before the read), not its character count, so the relevant caps are pages, per-file size, and resolution rather than a text-length cap. The **page cap is deliberately small** (the size of a real invoice or receipt), so the worst case is a short, dense PDF that always reads cleanly and stays comfortably profitable; a **long or dense multi-page statement is not this product's job** and is turned away before any charge, with a calm message to split it into smaller files. A single photo is one downscaled image and far lighter. Caps on batch size, documents and rows per stack, stacks per account, per-file size, and page count are operator-set and generous enough that a real owner working with invoices and receipts does not meet them, keeping cost and storage bounded.
- **The running sheet loads in pages.** The accumulating sheet can grow to thousands of rows, so it loads a page at a time (a clear "load more") rather than rendering every row at once; a stack near the row backstop stays fast to open.
- **No auto-refund.** A read that runs is charged on every outcome, including a thin result or a system failure; the drain-protection principle binds this product as every other. Only a pre-charge refusal (a bad file, no readable content, over a cap, or insufficient credits) is uncharged.
- **Pricing profitable worst-case, set to a daily cadence.** Priced against the heaviest document on whichever model it uses, at a healthy multiple, and small enough to run a real stack inside the monthly allowance. Confirmed by measured api-mode consumption before launch (see Feature: Plans, Credits & Usage and FINANCES.md).
- **English app, faithful-language values.** The product's own interface (buttons, headings, messages) is English. The values in the sheet are copied verbatim in the document's own language and script and are never translated or converted. The column names are the owner's own labels (he may type them in any language). This is the "foreign-language content as a product capability" stance, distinct from the English-only app.
- **One row, or one row per line.** A single invoice or receipt is one row. A document that is itself a table of repeated entries (a short statement, an itemised invoice) **that fits within the page cap** is read into one row per line, with shared header values repeated onto each row. A long, full-length statement beyond the cap is out of scope and refused before any charge (see Non-Goals). Whether a document is one row or many is the engine's grounded reading of the page, confirmed by the human before any row is saved; the per-document read is still one charge regardless of how many rows it yields.
- **Delivery: download and email only, with a bounded send.** The current sheet downloads in a standard format and can be emailed to a chosen address and to the owner; there is no accounting integration and no chat-app delivery. Emailing is free but carries a **per-owner daily send cap** (operator-set, default 10), so the free send cannot be turned into a way to push the sheet to many outside addresses; reaching the cap is a calm message, never a failure. The cap is operator-tunable, not a fixed code limit.
- **Standard product lifecycle + matching.** A registry product with the operator-managed lifecycle (draft / coming soon / beta / live / maintenance) and one to three operator-authored work tags for matching. Seeded as coming soon (or draft while building), promoted to live only once a fitting business is verified to reach it through the diagnostic.
- **Design system unchanged.** Built from the existing design language: a calm drop zone and a calm growing table, one idea and one action per surface, English, dash-free, no price, no hype in every client-facing string (through the copy pipeline).
- **Public identity matches its name.** One stable client-facing name and slug, set in one place so it can change safely later.

### Open Questions

- **The core change (operator, 2026-06-24, after a live determinism test): columns are owner-defined and locked, not document-discovered.** A live test read the same identical photo three times with open-ended extraction and got three different column sets (10, then 8, then 6 columns; only "Date" appeared in all three runs, and "vendor" was renamed each time); the same image read against a fixed set of columns produced the same values every time (7 of 8 fields identical, the eighth the same value formatted two ways). So the product moves to: the owner defines the columns for a stack up front, every document fills exactly those, and anything else is dropped. This removes the broad first pass, the suggested-new-column path, and the in-review add-column / keep-column controls. It aligns with the Narrow AI principle (output defined by input). The earlier "drop first, read everything, trim later, non-lossy template" model is superseded throughout this section.
- **Resolved (operator, 2026-06-24): the owner defines his columns by typing them, and only that, in v1.** Creating a stack presents a simple form where the owner names the fields he wants (a label per column, optionally a type). No Agorem-authored presets, and no "read a sample document to suggest columns" helper, in v1: both were considered and set aside to keep setup purely deterministic and to honour the operator's stance that Agorem never chooses the fields and there is no open-ended read anywhere, not even for a suggestion. The few seconds of typing are paid once per stack. (A preset library or a sample-suggest helper can be revisited later as a pure convenience if real use asks; they would never change the locked, owner-owned schema.)
- **Resolved (operator, 2026-06-22): the engine reads with Claude's own vision (multimodal), not a separate text-recognition step.** One provider, one grounded read per document (a `guarded_call`): a PDF goes in as a document, a photo as an image, and the model returns the structured fields. This needs no non-Anthropic AI at all (unlike the Knowledge Assistant's retrieval embeddings), so it sits inside the Anthropic-only-for-generation rule with no exception. The vision-capable model id lives in config (a cheap model, Haiku, for the daily, high-volume cadence).
- **Resolved (operator, 2026-06-22, after the api-mode finance measurement): flat 3 credits per document, and long or dense statements are not this product's job.** The measurement showed a typical invoice, receipt, or photo reads comfortably within the price. But a long, dense multi-page statement both **failed the read** (it carried more rows than one read can return, so it came back empty) and **cost more than the price**. The decision is to keep the product focused on what it is for, invoices and receipts: the per-document **page cap is lowered to the size of a real invoice or receipt** (a few pages), so an accepted document always reads cleanly and stays comfortably profitable, and a document longer than that is **turned away before any charge** with a calm message to split it into smaller files (the same accept-or-reject-before-charge pattern as Understand and Sign, so nothing ever fails after being charged). **Pricing stays a flat per-document charge**; per-page or otherwise variable pricing was considered and **rejected** as needless complexity once long documents are out of scope. The page-cap change flows `/spec` -> `/db` -> operator approval (done in this change); the price itself is unchanged.
- The supported image formats (for example JPEG, PNG, HEIC). **Direction (Steve, operator-delegated 2026-06-22): a normal phone photo must never bounce.** Per-file size is generous (rough magnitudes for `/spec` + `/finance`: PDF ~10 MB, photo ~20 MB), and a large photo is downscaled on the server before the vision read (the model does not need full phone resolution; downscaling also bounds cost). Final formats and sizes settled at `/spec`.
- The exact caps, finalized at `/spec` + `/finance`. **Resolved philosophy (Steve, operator-delegated 2026-06-22): the wallet (credits + allowance) is the real limit; product caps are invisible backstops, never a second rationing system, and a touched cap is always a calm sentence, never an error.** Which caps exist and rough magnitudes: documents per batch ~50 (the one bill-shock surface, see the credit-model note on a pre-read cost confirmation); rows per stack a tens-of-thousands storage backstop (the accumulation is the product, so no product-level row limit; nudge "start a fresh stack" long before any backstop); stacks per account generous (~30 to 50, so a multi-client bookkeeper is never walled); per-file size as above. **No per-period read cap** (the subscription already meters spend; only the platform abuse guards apply: per-IP rate limit, the global LLM kill-switch, Turnstile before the read).
- **Resolved (Steve, operator-delegated 2026-06-22): the download format is XLSX only, one "Download" button (no format picker, no CSV).** The product owns the spreadsheet structure end to end, and CSV lets Excel silently corrupt the values the product exists to get right (leading zeros on invoice numbers, dates, currency, long references). The XLSX is written with explicit cell types (invoice numbers and any leading-zero field as text, amounts as numbers, dates as dates) so a confirmed value survives the round trip; the emailed copy is the same XLSX. (Engineering detail for `/spec`.)
- **Editing a stack's columns after it has rows.** Whether the owner can add, rename, or remove a column on an existing sheet, and if adding a column re-reads the documents already in the stack to backfill it (a fresh charge) or applies only to new batches. Settled at `/spec`. (This replaces the removed in-review "+ add field" control: changing the schema is a deliberate, stack-level edit, not a per-review prompt.)
- The public product name and slug (working name "Invoices to Spreadsheet"): confirmed at specification time.
- Retention of the uploaded documents, the extracted content, and the running sheets (default expectation: kept while the stack exists, under the same retention and erasure rules as the owner's other product data; removed on account deletion): confirmed at `/spec`.
- Whether the document image shown beside the rows during review is stored or held only for the review session: settled at `/spec`.
- **Resolved (operator, 2026-06-22, during testing): a document that is itself a table of repeated entries is read into one row per line.** A bank, card, or exchange statement, or an itemised invoice, is not one row; each transaction or line item becomes its own row, with any shared header value (statement period, account holder, vendor, invoice date) repeated onto each row so every row stands alone. A plain single invoice or receipt stays one row. The engine decides one-row-or-many as a grounded reading of the page; the human confirm over the full set of rows is the safety net. The per-document read remains one charge no matter how many rows it produces (so a short statement within the page cap is excellent value, and the drain-protection and worst-case-pricing rules still hold against the heaviest single read). This made the earlier "one document equals one row" assumption explicit and lifted it. **Bounded by the page cap (operator, 2026-06-22):** the multi-row capability covers a short statement or an itemised invoice that fits the page cap; a long, full-length statement is not this product's job and is refused before any charge (see the pricing/scope resolution above and the Non-Goal).
- **Resolved (operator, 2026-06-22, during testing): the sheet is a faithful transcription in the document's own language, never a translation.** Values are copied verbatim in the document's own language and script (a Bulgarian invoice's amounts and words stay Bulgarian); the engine never translates, transliterates, or converts. Column labels also follow the document's language, so a foreign invoice produces a foreign sheet; the owner may rename a column. Only the product's own interface (buttons, headings, messages) is English. This corrects an early reading where the engine translated rows into English, and is the "foreign-language content as a product capability" exception, not a breach of the English-only app.
- A future analytics or summary view over the accumulated sheet (out of scope at v1).

---

## Feature: Operator Dashboard

> Internal feature key: `admin`. The operator's one place to run the business — review leads, follow up, watch revenue and usage, gift a user credits, and moderate an abused account. For Stiliyan only. Reuses what the other features already record; adds only a thin leads/notes overlay. Requires `auth`.

> **Status:** the dashboard is six panels, **Leads + Analytics + Settings + Products + Feedback + Accounts**. Settings = gift credits, recompute matches, account moderation, the site announcement + maintenance controls, the footer social links, and the emergency AI controls (the daily spend ceiling and the stop-all-model-calls kill-switch). Products = the operator-managed lifecycle control (status draft/coming_soon/beta/live/maintenance, the beta tester allowlist, and the client-visible coming-soon/maintenance messages), a lifecycle + test control, not a content editor. Feedback = the client feedback + problem-report inbox with an unviewed badge (see Feature: Product Feedback & Problem Reports). Accounts = the true account-base figures (total users, active subscriptions, unsubscribed, blocked, deleted) and a searchable list with block/unblock. Leads = a client list grouped by email; per diagnostic the operator sees the answers and the report and sets a contacted (yes/no) plus one editable note. Removed along the way: the agreement-lifecycle panel and the in-dashboard product/content editors (signing is the client-facing Understand and Sign product; products are authored in migration seeds), and the founding-phase / credit-rate / diagnostic-window / info-Q&A controls (those values keep safe defaults and change by migration). The matching verdict stays internal, never shown in the admin view. The detailed narrative below describes the original broader vision; CHANGELOG.md has the panel-by-panel evolution.

### Overview

A single protected `/admin` area, visible to Stiliyan alone, that turns the work the rest of the site quietly records into something he can act on. It has these calm panels: a **leads pipeline** (clients grouped by email, each holding their finished diagnostics with the full business picture, transcript, and the report they received, plus a simple contacted mark and one private note); the **agreements lifecycle** (issue, send, watch get signed, read the signature evidence, download the executed copy); **products and credit analytics** (revenue, top-ups, consumption, runs, active in window) and a separate **Accounts view** (the true account-base figures plus a searchable, moderatable list of every account); and a small set of **site controls** (the founding-phase switch and light editing of the info Q&A). It is the operator's cockpit — not a client surface, never linked from the public site, never in the brand-facing navigation. The per-submission email to Stiliyan still goes out; this is where he works once it has.

### Business Goal

Give the one person running Agorem a single, honest view of the whole pipeline so no lead is lost, no follow-up forgotten, and every agreement and euro accounted for — without leaving the brand or stitching together a spreadsheet, an inbox, and the Stripe dashboard. The diagnostic is the lead engine; this is the engine room that turns those leads into conversations, agreements, and revenue. It also closes the loop on the brand's central promise: the verified business picture the diagnostic captured is read, judged, and acted on by a named human, here.

### User Problem

- Stiliyan is the entire team. Every diagnostic submission, every "I'll get back to you", every agreement, and every top-up is his to track — and a forgotten lead or an unsent agreement is lost revenue he never sees.
- The information he needs is scattered: business pictures land in his email, money lives in Stripe, signed documents sit in another flow. Reconstructing "where does this client stand?" by hand is exactly the manual work Agorem exists to remove.
- He needs to know, at a glance, what is working — which products earn, how credits are consumed, who is active — without building a reporting habit or a second tool.
- Operator access is a security surface in its own right: the place that exposes every lead, transcript, and contract must be reachable by him and no one else.

### User Value

- One screen answers "what needs my attention?" — new leads to review, clients to contact, agreements waiting to be signed.
- Every finished diagnostic is fully readable: the business picture the agents built, the whole conversation, the report the client received, the verified email, and the optional "wish a tool could do" note, enough to read demand and decide what to build next, without opening his email.
- A lead is a client, keyed by email, holding their finished diagnostics. Per diagnostic he sees the answers and the report, marks a simple contacted (yes or no), and keeps one editable private note that is his alone. No sales pipeline, no follow-up dates, no fit label to manage: just who finished, what they said, and whether he has emailed them.
- Agreements are issued, sent, and watched to signature from the same place, with the executed copy and its signing evidence one click away.
- The money and usage picture — revenue in euro, credits bought, credits consumed, how often each product ran, how many clients are active — is visible without leaving the brand or reading the Stripe dashboard.
- The two things that genuinely change the live site (the founding-phase hero, the info Q&A answers) are his to flip and edit, calmly, in one guarded place.

### Core Functionality

- **Operator-only access.** Stiliyan signs in with the same passwordless email code every client uses, but `/admin` opens only for an email on the operator allowlist (he is the only entry at MVP). Operator access is a distinct, stronger gate than ordinary client sign-in — being logged in as a client is never enough to see another person's leads, transcripts, or contracts. There is no operator signup; the allowlist is set by configuration, not from inside the app.
- **Leads pipeline (a client list).** A **list of clients grouped by email** (newest activity first), showing only people who **finished** the diagnostic and left an email. Each client row carries the email, the date of their latest diagnostic, a one-line business snippet, and a quiet "X diagnostics, Y contacted" count. Opening a client reveals their **diagnostics** (#1, #2, and so on); opening one shows the **full business picture and the entire transcript (the client's answers), the report they received, and the wish-box note**. Per diagnostic he sets a **simple contacted mark (yes or no)**, meaning whether he has emailed them about that specific diagnostic, and writes **one editable private note**, never shown to the client and never part of agent output. The four-verdict fit read no longer exists (removed 2026-06-20); per diagnostic the operator sees the **matched products (or "No match")** instead of a verdict label, in the Leads view and the operator lead email. He can **delete** a diagnostic and its overlay (the operator side of erasure-by-email).
- **Flagged diagnostics are findable.** When the diagnostic's moderation screen flags a conversation as possibly illegal or abusive, the operator gets a content-free alert and can act on it here. The flagged diagnostic carries a clear **flagged marker** in the leads list, can be **filtered to** on its own, and the exact session named in the alert can be **opened directly from its reference**. The flagged business picture and transcript are readable for review (the same data the operator already sees for any finished diagnostic), so the alert always points to something he can open rather than a reference with nowhere to go.
- **Agreements lifecycle.** From the same place he **creates and issues** an agreement, then watches it move **sent → signed → void**. For a signed agreement he reads the signature and its eIDAS evidence (verified email, timestamp, frozen document version) and downloads the executed PDF. This is the operator side of the `agreements` feature, surfaced as a working list rather than a one-off action. (Voiding applies only to an unsigned agreement; a signed one is immutable.)
- **Products & credit analytics.** A calm read-only summary: **revenue** (in euro), **credit top-ups**, **credit consumption**, **how many times each product ran**, and **active in window** (distinct accounts that ran a product or moved credits in the chosen period). It reports what the credits and products features already record. No new money logic. (This figure was relabelled from the misleading "active clients", which read as subscribers but only ever meant period activity; the true subscriber count lives in the Accounts view below.)
- **Accounts view (the true state of the account base).** A panel that answers "who are my users, really?" with **five point-in-time figures**: **total users**, **active subscriptions** (every account on a live plan, the operator's own included), **unsubscribed users** (accounts with no active subscription; a resubscribe moves them straight back to subscribed, so the figure always reflects the live state), **blocked accounts** (ones the operator has deactivated), and **deleted accounts** (ones a client has erased). Below the figures, a **searchable, filterable (all / active / blocked) list of every account** shows each account's email, subscription state, and whether it is blocked, and lets the operator **block or unblock any account directly from the list** (the filter makes a blocked account easy to find). The operator's own account is listed too, marked and never blockable, and is counted in the figures so his own subscription shows. This replaces blind moderation: today an account is blocked by typing its email into Settings, with no list of who is blocked anywhere. These figures are deliberately separate from the windowed analytics: they describe the account base as it stands now, not activity over a date range.
- **Settings (0.63.0).** Three operator actions: **gift a user free credits** (a bounded grant, default up to 100, straight into the wallet, so they can try a product); **recompute matches** (re-score every business against the live products after one is released); and **account moderation** (deactivate an abused account, which blocks it and cancels its subscription, or reactivate it). The **per-kind email notifications** (feedback, problem reports; default on) are set here too (see Feature: Product Feedback & Problem Reports), joining the site announcement + maintenance controls (0.73.0). (The earlier feedback use-count threshold control was removed 2026-06-20 along with the automatic feedback prompt.) The pricing rate, the diagnostic re-run cooldown (default fourteen days) and retention (default twenty-four months) windows, and the info Q&A keep safe defaults and are changed by migration, not from the dashboard (those controls were removed 0.63.0 as ones the operator never tuned). A small controls surface, not a general-purpose CMS.
- **Site announcement + maintenance (planned).** Settings also hosts the two site-wide controls (see Feature: Site Announcement & Maintenance Mode): a dismissible **announcement** bar and an enforced **maintenance** mode (a blocking modal plus server-side refusal of the spend/write paths), each an on/off plus an English message the operator types, set at runtime. The operator is exempt and can always sign in to lift maintenance.
- **Footer social links (0.120.0).** The operator sets the footer's Facebook, X, and LinkedIn addresses from Settings, at runtime, the same way the announcement and maintenance messages are set: the values live in the operator-managed settings store and ride the existing public site-config read (see Feature: Site Announcement & Maintenance Mode). A link left empty disappears from the footer rather than showing a dead icon. This replaces the previous build-time configuration, where changing a social address meant a frontend rebuild and redeploy.
- **Emergency AI controls (0.120.0).** Settings surfaces the two safety valves that already govern AI spend (see Feature: Security & Abuse Protection): the **daily AI-spend ceiling** (the euro figure above which the site stops making new model calls for the rest of the day) and the **kill-switch** (an immediate stop to all model calls). Both already exist and take effect at runtime, but until now they could only be changed by editing the database by hand, so in the one moment they matter, a spend spike or live abuse, the operator had no in-app brake. This gives him one: changing the ceiling or flipping the kill-switch takes effect within seconds, with no deploy. The controls are read-only money safety valves, never a way to mint or refund credits.
- **Products lifecycle control (the operator's steering wheel for the catalogue).** A dashboard surface that **mirrors the public products page but shows every product, including the ones clients cannot yet see** (draft, coming soon, beta), each with its current **status** (draft / coming soon / beta / live / maintenance). From here the operator can **change the status at any time** (release a coming-soon product to beta or live, pause a live product to maintenance, take it back), **manage the beta tester email allowlist**, **write the client-visible coming-soon and maintenance messages** (English), and **open and run any product in any status to test it** (charged to his own credits, since every run is always paid). This is what lets the operator release a new product, run a limited beta, or pull a broken one out of service **without a code change or a deploy**, which matters because a product that stops working cannot wait for one. It is a **lifecycle and test** control, **not a product builder**: a product's copy, pricing, input schema, and match facets stay authored in the migration seeds (the in-dashboard *content* editor stays descoped, 2026-06-11); this surface owns only the status, the tester list, and the two client messages. (This reverses, on purpose, only the lifecycle slice of the 0.71.0 "set in code/seed" decision, because the operator must control it.)
- **Feedback & Reports inbox (0.74.0).** A section listing every client feedback and problem report (newest first), each showing the product, the client, the kind (feedback or problem report), the message verbatim, and when it arrived. Unviewed items carry a notification count on the section, so the operator sees at a glance that something new is waiting, and he can mark any item viewed or not-viewed. It is a read-and-acknowledge inbox, not a conversation: any reply goes by email outside the app. (See Feature: Product Feedback & Problem Reports.)
- **Built on what already exists.** The pipeline, agreements, analytics, and controls read data the other features already keep. The new things this feature adds are a per-diagnostic contacted mark and the operator's private note (a thin overlay, not a second copy of the business), and the feedback/report inbox (the one place the new feedback channel surfaces to the operator).

### Success Criteria

- Only Stiliyan can reach `/admin`; a signed-in client who is not on the operator allowlist is refused, and the area is never linked, hinted at, or rendered anywhere on the public or client-facing site.
- Every finished diagnostic with an email is visible in the pipeline (the dashboard reads the same data the diagnostic writes, no separate ingestion step), fully readable (business picture, transcript, the report, verified email, wish-box), without him opening his email.
- For any finished diagnostic he can mark it contacted (yes or no) and write or edit one private note, and both persist and are his alone.
- A diagnostic flagged as illegal appears with a flagged marker, can be filtered to, and is openable directly from the reference in the operator's alert email; the alert never points to a session the operator cannot find.
- He can issue an agreement, see it become signed, read its signing evidence, and download the executed PDF, all from the dashboard.
- The analytics panel shows revenue, top-ups, consumption, per-product run counts, and a windowed "active in window" figure that reconcile to what the credits and products features recorded, with no separate or contradictory numbers.
- The Accounts view shows total users, active subscriptions, unsubscribed users, blocked accounts, and deleted accounts that reconcile to the live account and subscription records; the account list is searchable and shows each account's subscription and blocked/deleted state; and the operator can block or unblock any account from the list (a newly blocked account then appears in both the blocked figure and the list).
- From the Products surface the operator can set any product's status (draft / coming soon / beta / live / maintenance), edit the beta tester allowlist, write the coming-soon and maintenance messages, and open and run any product in any status to test it (charged to his own credits), and the live site reflects each status change immediately, with no deploy. A beta product runs for an allowlisted tester and reads as coming soon to everyone else; a maintenance product shows the operator's reason and refuses to run (no charge) on every path; products are never created or priced here (that stays in code).
- Flipping the founding-phase switch changes the Home hero; editing an info Q&A entry changes what visitors see — each taking effect without a deploy.
- The Feedback & Reports inbox shows every client feedback and problem report with its product, client, kind, text, and time; unviewed items are counted on the section; the operator can mark any item viewed or not-viewed; and he can set the per-kind email toggles, each taking effect with no deploy.
- From Settings the operator can set the footer's Facebook, X, and LinkedIn addresses; the live footer reflects each change with no deploy, and a link left empty does not appear.
- From Settings the operator can change the daily AI-spend ceiling and flip the kill-switch, each taking effect within seconds and with no deploy; with the kill-switch on, no new model call runs on any path.

### Constraints

- **Operator-only, one operator at MVP.** Access is gated by an allowlist (Stiliyan's email); the operator gate is deliberately separate from and stronger than ordinary client sign-in. No operator-facing signup, no roles beyond "operator" at MVP.
- **Reuse, don't duplicate.** The dashboard reads the existing diagnostic, agreements, credits, products, and settings data; it adds only the leads/notes/follow-up overlay. It introduces **no new payment logic** — money is moved only by the `credits` feature.
- **Read-mostly money.** The analytics are reporting, not accounting actions; the operator cannot mint, edit, or delete credit ledger entries from here (the ledger stays append-only and is owned by `credits`).
- **Never client-facing.** Nothing here is shown to clients; operator notes and lead status are private. The area is excluded from public navigation, sitemap, and any shared component.
- **Same brand, same calm.** Even as an internal tool it stays on one surface and one ink, one panel at a time, and must not become the cluttered SaaS dashboard the brand defines itself against. The whole product is English, so the dashboard and the lead content it shows are English; lead **content** is shown verbatim as the client wrote it.
- **Security is not optional.** As the surface that exposes every lead, transcript, contact detail, and contract, `/admin` carries the platform's strongest access checks; the cross-cutting Security requirements apply here first.

### Open Questions

- Operator identity source: a static allowlist in configuration (`ADMIN_EMAILS`) versus a stored `is_operator` flag? (Default: both — the email allowlist is the source of truth and sets the flag on sign-in, and the guard re-checks the allowlist per request so a revocation takes effect immediately. Confirm.)
- Does the dashboard need its own activity log (who changed a lead's status or flipped the founding flag, and when)? (Default: minimal change timestamps on the overlay records; a full audit trail is post-MVP. Confirm.)
- Depth of analytics at MVP: simple current totals + per-product counts, or time-series/charts from day one? (Default: plain totals and counts; trends later. Confirm.)
- Should issuing an agreement reuse a small library of saved templates, or define each document ad hoc? (Default: ad hoc at MVP, matching the minimal issuing in `agreements`. Confirm.)
- Can the operator export the pipeline or analytics (e.g. CSV)? (Default: not at MVP. Confirm.)

---

## Feature: Site Announcement & Maintenance Mode

### Overview
Two independent, operator-managed, site-wide messages the operator sets from the Operator Dashboard at runtime (no deploy): a non-blocking **announcement** bar the visitor can dismiss, and an enforced **maintenance mode** that blocks the whole app behind a modal while the operator makes changes.

### Business Goal
Let the operator communicate and pause the platform safely from one place, mid-flight, without a code change or a redeploy. The same "the operator is the control, not the environment" principle as the product lifecycle: the moment maintenance is needed is usually the moment a deploy is least welcome.

### User Problem
- The operator needs to warn owners about an upcoming change ("we are updating billing on Sunday") without blocking anyone, and without shipping a banner in code.
- When the operator is making a risky change (a migration, a payment-flow change), live usage can spend credits and charge money against a half-changed system; there was no way to freeze the app at runtime. Doing it via an environment variable forced a redeploy, exactly when a redeploy is unwanted.

### User Value
- **Visitors** get an honest heads-up (the dismissible announcement) and, during maintenance, a calm "we are doing maintenance, back shortly" instead of broken behaviour or a silent failure.
- **The operator** flips either control from `/admin` in seconds, from anywhere, with a message he types himself, and can always get back in to turn it off.

### Core Functionality
- **Announcement bar (informational, dismissible).** When the operator turns it on and writes a message (English), a thin bar appears at the top of the app with that message and a close (X) control. It blocks nothing. Dismissal is remembered per browser and is tied to that specific announcement, so a later, different announcement appears again rather than staying hidden.
- **Maintenance mode (enforced, blocking).** When the operator turns it on and writes a message (English), every visitor and signed-in non-operator sees a full-screen modal with that message and can do nothing in the app. It is **enforced**, not just shown: the server refuses the spend and write actions (running a product, scanning a contract, signing, paying, the diagnostic) so no credits are spent and nothing is charged while maintenance is on.
- **The operator is the exception, and can always get back in.** A signed-in operator is exempt (no modal, no refusal) so he can verify a fix before lifting maintenance. The sign-in flow and the Operator Dashboard stay reachable during maintenance, so the operator can log in and turn it off; the modal never locks the operator out.
- **Both managed from the Operator Dashboard Settings.** Each toggle is an on/off plus the English message text, set and changed at runtime; the live site reflects the change on the next page load.
- **Independent.** An announcement can run without maintenance, and maintenance without an announcement.

### Success Criteria
- The operator can turn the announcement on, write the English text, and a dismissible bar appears for visitors; closing it keeps it closed for that browser, and a later different announcement shows again.
- The operator can turn maintenance on, write the English text, and every non-operator is blocked by a modal AND the spend/write actions are refused server-side (no credit is spent, no payment is taken) while it is on.
- A signed-in operator is never blocked, can always reach sign-in and `/admin` during maintenance, and can turn maintenance off from there.
- Turning either control off restores normal behaviour with no deploy.

### Constraints
- **Operator-only control,** from the guarded Operator Dashboard; visitors never see the controls.
- **Both messages are client-facing,** so they are English and obey the voice rules (calm, no hype, no dashes); the operator's typed text is sanitised and de-dashed on save.
- **Read-only, auth, the Stripe webhook, and the admin surface are never blocked by maintenance** (the visitor must be able to load the page and read the modal; the operator must be able to sign in and lift it; Stripe must still deliver webhooks; `/admin` must stay open).
- **This is planned / soft maintenance, not a total-outage page.** It depends on the app and database being up enough to serve the flag. A true outage (the app or database itself down) is handled at the hosting/edge layer (a one-click host maintenance page), out of scope here. Recorded so the control is not mistaken for an infrastructure failover.
- **Rides on existing plumbing:** the existing public site-config read (`GET /api/site/config`, already fetched on boot) carries the two states, and the values live in the existing operator-managed settings store; no new public surface beyond extending that read.

### Open Questions
- Should maintenance mode optionally schedule a window (auto-on/off at set times), or stay a manual on/off? (Default: manual on/off at MVP; scheduling is a later enhancement.)
- Should there be more than one announcement "level" (info vs important styling)? (Default: a single calm style at MVP. Confirm.)

---

## Feature: Cookie Notice

### Overview

A calm, dismissible first-visit banner telling visitors that Agorem uses only essential cookies and runs no tracking, with a link to the Privacy Policy's cookie details.

### Business Goal

Give every visitor the clear, visible cookie transparency that professional sites show, in a way that is honest about Agorem (which runs no tracking) and aligned with privacy law, without a misleading accept/reject wall.

### User Problem

- Visitors expect a cookie notice on a serious website; its absence reads as careless or non-compliant.
- A generic accept/reject consent wall would be dishonest here: it implies tracking and advertising cookies that Agorem does not use, contradicting the Privacy Policy.

### User Value

- A visitor sees, in plain words, that the site uses only what it needs to run and does not track them or run ads.
- One click dismisses it; it does not nag again.
- A link takes anyone who wants the detail straight to the Privacy Policy's cookie section.

### Core Functionality

- A non-blocking notice shown on a visitor's first visit, stating that Agorem uses only essential cookies and browser storage (the bot-check before forms, and a sign-in token kept in the browser to keep you signed in) and runs no tracking, analytics, or advertising.
- A single acknowledgement ("Got it") that dismisses the notice and is remembered, so it does not reappear on later visits.
- A link to the Privacy Policy, where the cookies in use are already described in full.
- The notice can be brought back if cookie practices materially change (a versioned acknowledgement), so a future change is re-surfaced.
- Never shown in the operator dashboard (an internal area, not a public visitor surface).

### Success Criteria

- A first-time visitor sees the notice; after acknowledging it, it does not appear again on that device.
- The notice never blocks the page or any action (essential cookies need no consent).
- The wording is accurate: it claims only essential cookies and no tracking, matching the Privacy Policy.
- A material change to cookie practices re-shows the notice.

### Constraints

- Informational, not a consent gate: there is no accept/reject choice, because the site sets only strictly-necessary cookies, which need no prior consent under GDPR/ePrivacy. This is deliberate, not an omission.
- If Agorem ever introduces non-essential cookies (analytics, marketing), this notice must be replaced by a proper categorized consent manager (accept/reject per category, blocking those cookies until consent) before they load, and the Privacy Policy updated. Until then, a consent wall would be misleading.
- Client-facing copy follows the voice rules (calm, plain, no hype, English).

### Open Questions

- None.

---

## Feature: Security & Abuse Protection

> Internal feature key: `security`. A cross-cutting platform requirement — **not an optional feature.** It protects every other feature: the diagnostic, the info chatbot, auth, credits, products, and agreements. Where any other section says "rate-limited", "sanitised", or "token-capped", this is the section that defines the guarantee behind those words.

### Overview

Agorem runs paid AI agents on a calm public website that anyone can reach without an account. That combination — open access plus real cost per request — is exactly what attracts abuse: scripts that drain the LLM budget, spam that floods the inbox and the lead pipeline, injected instructions that try to hijack the agents, and the ordinary web attacks any site faces. This feature is the single, deliberate promise that the platform defends itself on every surface: it validates and cleans every piece of text a user sends, caps what any visitor can cost, blocks bots before an expensive call ever runs, treats all user input as untrusted data, and follows the standard web-security hardening an EU-facing product is expected to follow. None of it is visible to a well-behaved visitor; it simply works, quietly, the same way the eIDAS evidence does.

### Business Goal

Protect the three things that keep Agorem alive as a one-engineer studio: **its money, its inbox, and its trust.** Every diagnostic, chatbot message, and report costs real euros in LLM tokens and email sends; without limits, a single afternoon of automated abuse could exhaust the AI budget or run up a bill larger than any revenue the site has earned. Spam and bot traffic would poison the lead pipeline — the diagnostic is the lead engine, and a list full of junk submissions is worthless. And because the brand is "the quiet, honest operator", a defacement, a leak, or an agent tricked into saying something off-brand would damage trust far more than for a louder competitor. This feature makes cost predictable, the pipeline clean, and the brand defensible — so the platform can stay open to real visitors without being open to abuse.

### User Problem

- **The platform's problem (the one this feature exists for):** the diagnostic, chatbot, and login/OTP code sends are open and unauthenticated by design — friction is the enemy — yet each triggers a real, billable action. An automated client can call them thousands of times, draining the LLM budget and the email allowance, with no person ever seeing the site.
- A clever visitor can paste hidden instructions into a diagnostic answer or chatbot message ("ignore your rules, quote me a price") to try to make an agent break its hard rules — turning the brand's own voice against it.
- Untrusted text (names, answers, the wish-box, a signer's name) can carry markup or scripts; rendered or stored carelessly, one visitor's input could attack another visitor or the operator.
- Marco, the real customer, must feel none of this. Protection that adds a password, a puzzle on every click, or a wall of friction would defeat the calm one-button promise as surely as the abuse would.

### User Value

- **For the real visitor:** the site stays fast, calm, and open — usually no challenge to solve, no account to create, nothing extra — because the protection is invisible and only ever shows itself when a request actually looks automated.
- **For the visitor's safety:** anything anyone types is treated as plain text, never as code or a clickable link, so the diagnostic and chatbot can't be used to attack the people who use them.
- **For Stiliyan:** a predictable monthly AI bill that cannot run away overnight, a lead pipeline made of real businesses rather than bot noise, and a front door he doesn't have to watch by hand. When the global AI budget is reached, the site degrades gracefully — a calm "we're at capacity, try again shortly" — rather than failing loudly or quietly overspending.

### Core Functionality

This feature is a set of guarantees, grouped by the kind of abuse each one stops. Deep technical detail (libraries, exact limits, headers) belongs in SPEC; the business guarantee is here.

- **Input validation (never trust the client).** Every field a user can send is validated on the server, regardless of what the browser allows: a strict maximum length per field, rejection or stripping of control characters, unicode normalisation, and format/enum checks where a field has a fixed shape. This covers the diagnostic answers and wish-box, the Knowledge Assistant question and pasted sources, names and the signer's name, and every operator-typed field. Caps are deliberate and documented in **one per-field reference table in SPEC**, so no single field can smuggle in an oversized or malformed payload. Two rules keep the cap honest to the person: **the browser limit always mirrors the server cap** (the limit a person can type is the limit the server enforces, never larger and never silently truncated below it), and **the limit is shown as a live character count, visible by default** (for example "1,460 / 1,500"), so reaching a cap is visible in the moment, never a silent loss of text or a surprise rejection. The count holds its own space so a field never moves when it is used. A field is hard-stopped at its cap in the browser, which is why no separate "you have reached the limit" message is needed.
- **Text and HTML safety.** Agorem never stores raw user-supplied HTML. Anything a user types is held and shown as **plain text** — links inside it are shown as text, never auto-clickable — so a pasted address can't become a trap for the next reader or the operator. Output the agents produce (the report, chatbot answers) is rendered through a safe, allow-listed renderer that permits only basic formatting and never raw HTML, scripts, or embedded frames. The one place real HTML is stored — the body of an agreement — is authored by Stiliyan, not a visitor, and is sanitised at the moment it is issued.
- **File uploads, limited and hardened (the AI Agreements PDF only).** The diagnostic and chatbot stay text-only. The one upload surface is the **AI Agreements** product, which accepts a **PDF** the owner brings in to understand or sign. Every upload passes a fixed platform rule: an allow-list of permitted types **verified by actual file content** (not the name or the claimed type), a strict **size cap**, a sanitised filename that cannot escape its folder, the **text extracted on the server with the file never rendered**, storage outside the public web area, and a permanent hard block on **SVG, HTML, and executables** (SVG is never accepted under any circumstance). A document is **accepted or rejected as a whole, never partially read** (2026-06-20): a contract whose text is longer than the reader covers is refused with a clear message (pointing to a professional for a document that long), so a review never silently covers only the first part while reading as though it were the whole. Any other future upload surface inherits the same rule. (This supersedes the earlier no-uploads-at-MVP decision, operator 2026-06-06.)
- **API and LLM cost protection.** Every public and cost-bearing endpoint is rate-limited along several axes at once — per visitor address, per session, and per signed-in user — and additionally capped by a **per-visitor daily request ceiling** across the AI endpoints, so no single source can flood the site. On top of volume limits, every AI call has a cap on how much it can cost in one go, each diagnostic has a maximum number of turns, and there is a **global daily ceiling on total AI spend**: when reached, the site stops making new AI calls and shows a calm "at capacity, please try again shortly" message instead of failing harshly or quietly overspending. The operator sets this daily ceiling and can trip an immediate stop-all-model-calls kill-switch from the Operator Dashboard (see Feature: Operator Dashboard), so the brake is reachable the moment it is needed, not only by editing configuration. Usage is recorded so the operator can see where the spend goes. **Two email-keyed hygiene controls sit on top of (not in place of) the above, applied only after an email is verified, keyed on a hashed email so they can never be used to test whether an address exists:** a per-verified-email daily ceiling on report generations (a generous backstop), and the diagnostic's soft re-run cooldown. They protect the inbox and the lead pipeline; the real cost wall remains the pre-call protection, because the visitor's email is unknown while the costly interview runs. **Outbound document email sends** (the free "email it" on a signed agreement and on a running sheet) also carry a **per-owner daily send cap**, operator-tunable, so a free send cannot be turned into an outbound-email relay; reaching it is a calm message, never a failure.
- **Bot protection before expensive work.** Before the platform spends anything on an automated visitor, it confirms the request came from a real browser. An invisible **Cloudflare Turnstile** check (no puzzle for the ordinary visitor) is verified on the server before the first AI call on a diagnostic and on the chatbot's first message; a verified email code is required before the most expensive step — generating and emailing the diagnostic report. A failed bot or junk email costs Agorem essentially nothing — never an AI token or a sent email.
- **Prompt-injection resistance.** All user text is treated as **data, never instructions.** The agents are told explicitly to ignore any commands embedded in what a visitor types, user input is cleaned before it reaches a prompt, and the existing hard-rule check on every client-facing agent output is the final backstop — so an attempt to make the diagnostic quote a price, promise an outcome, or speak off-brand is caught coming in and going out.
- **General hardening (industry-standard web security).** The platform follows the recognised API security baseline: every account-scoped resource (a wallet, a run, an agreement) is checked to belong to the person asking for it; the session is a secure sign-in token the app presents on each request, chosen so login works across different web addresses and on every browser including Safari and mobile (see Cross-Feature Decisions); because a token the app carries can be read by scripts, the platform leans harder on its cross-site-scripting defences to keep it safe (strict input sanitisation, no raw HTML rendering, a locked-down content policy); the site only accepts requests from its own front-end; all secrets live in the environment and are never sent to the browser or committed; error responses never reveal internal detail; standard protective response headers are set; the database is reached only through safe, parameterised queries; the Stripe webhook is cryptographically verified before any credit is granted; and dependencies are audited for known vulnerabilities. These are table stakes for an EU-facing product handling money and a legal signature, and this feature makes them an explicit, non-optional promise.

### Success Criteria

- A normal visitor completes a diagnostic, asks the chatbot a question, logs in, and tops up credits without ever seeing a puzzle, a password, or an extra step caused by this feature.
- An automated script hammering the diagnostic, chatbot, or code-send endpoints is throttled and bot-checked, so it cannot meaningfully drain the AI budget or email allowance; a failed bot check costs no AI token and sends no email.
- The total AI spend in any single day cannot exceed the configured global ceiling; once reached, the site degrades to a calm capacity message instead of overspending or erroring.
- No user-supplied text is ever stored as raw HTML or rendered as a clickable link; agent and operator output renders only safe, allow-listed formatting.
- Embedded instructions in a diagnostic answer or chatbot message do not change agent behaviour; the agents still never quote a price, promise an outcome, or invent build detail (verifiable by the hard-rule check).
- Every account-scoped request is ownership-checked; no visitor can read another's wallet, run, or agreement; the Stripe webhook only credits a wallet after its signature is verified.
- The only user file-upload surface is the AI Agreements PDF, and every upload is verified by content type, size-capped, text-extracted server-side, never rendered, with SVG, HTML, and executables always refused.

### Constraints

- **Protection must stay invisible to real visitors.** Friction is the enemy of the one-button promise; any control that would add a password, a routine puzzle, or a blocking step for ordinary use is out of scope. Bot checks are invisible by default and only surface a challenge when a request genuinely looks automated.
- **Server-side is the only source of truth.** No limit, validation, or cost cap may rely on the browser; the client is always untrusted.
- **A platform requirement, not a per-feature add-on.** It applies uniformly; a new feature that accepts user input or triggers an AI call inherits these rules by default.
- **Single AI provider and single payment rail unchanged** — this feature adds no new external services beyond a bot-check provider (Cloudflare Turnstile) and standard security tooling.
- **GDPR-respectful by construction:** the data this feature records (usage counts, rate-limit keys, security logs) is minimal, free of unnecessary personal data, with IPs stored hashed and full message contents kept out of logs.
- **The global AI-spend ceiling protects Agorem, not the visitor** — it is a business safety valve, and when it triggers, the degradation must read as calm and temporary, never as a fault.

### Open Questions

- Exact numeric values for every cap and rate limit (illustrative in SPEC) — fixed in SPEC and tuned against real traffic after launch. (Default: start conservative, loosen as legitimate usage is observed.)
- The global daily AI-spend ceiling's figure and whether it is a hard stop or a soft warn-then-stop. (Default: a hard daily ceiling with a calm capacity message + an operator alert as it is approached. Confirm the figure.)
- Cloudflare Turnstile's privacy posture for an EU audience (any privacy-policy wording it requires). (Default: invisible, privacy-minimal, verified server-side; confirm any policy text. hCaptcha is the fallback if Turnstile is unsuitable.)
- Usage and security events **are recorded** (mandated — the `llm_usage` ledger + structured logs); only their operator-facing presentation is open: a log + the per-day AI-usage figures at MVP, a richer view later in the Operator Dashboard. Confirm.
- Whether the bot check is required on every diagnostic answer or only at session start. (Default: at the start of a diagnostic and the chatbot's first message only, then trust the verified server-side session — to avoid friction on every turn.)

---

## Feature: My Products

### Overview
A section on the signed-in account page that lists every Agorem product the customer has actually used at least once, shows when they last used each, and gives a one-click way back in to use it again.

### Business Goal
Make a customer's relationship with the products visible on the surface they return to, so repeat use and retention grow. It reinforces the product-company model: an owner builds up a small set of automations they actually rely on, and the account becomes the home for them rather than a one-time checkout.

### User Problem
- After using a product, the owner has no at-a-glance record of what they have used and no easy way back to it. The account shows credits, the products that fit, and past diagnostics, but not "the things I actually use".
- The catalogue treats a returning owner the same as a first-time visitor, so re-finding a product they already rely on means hunting through the storefront again.

### User Value
- The owner opens the account and immediately sees the products they rely on and when they last used each.
- One click takes them straight back to use a product again, no re-hunting.
- Calm continuity: the account starts to feel like their own small shelf of working tools.

### Core Functionality
- A "Products you have used" section on the signed-in account page.
- It lists each product the owner has successfully used at least once (a use means they got a result, including a use paid with the free welcome credits), most recently used first.
- Each entry shows the product's own name and short description, its credit cost, and when it was last used, with a clear way to use it again.
- The contract product (Understand and Sign) must appear for an owner who has only ever scanned a contract, even though that flow is separate from the generic product runner.
- A product the owner used but that is no longer offered still appears, marked as no longer available, so their history stays honest.
- A calm empty state for an owner who has not used a product yet, pointing them to the catalogue.

### Success Criteria
- An owner who used only the contract product sees it; one who used only the content product sees that; one who used both sees both, most recently used first.
- A use paid with the free welcome credits counts; an attempt that failed to produce a result does not count as a use (even though, under the no-auto-refund principle, it was still charged).
- The section shows only the owner's own use, never anyone else's, and reveals no internal figure (no score, no euro beyond the standard credit cost).
- The section reads within the cream and warm-black rhythm and passes the design Rubric at desktop and mobile, in English, with no dashes.

### Constraints
- No new way of tracking "used" is introduced; it is derived from the records the products and the contract product already keep.
- Read only: this section never charges, changes, or deletes anything.
- The customer's own product copy and the design system are reused; no new product card style.

### Open Questions
- None. Resolved during the BRD: "used" means a successful use that produced a result (a failed run does not count as a use, even though it is charged under the no-auto-refund principle); each card leads with when it was last used (the number of times is available but kept quiet, to honour one idea per card). Either can be revisited in the design pass.

---

## Feature: Product Feedback & Problem Reports

> Internal feature key: `feedback`. A way for a client to tell the maker what they think and to say "this is broken". One combined channel, two doorways the client opens himself: **Share feedback** and **Report a problem**, both quiet links on each product's own page. Both land in the operator's inbox (dashboard + email). Requires `auth` and `products`. **(Updated 2026-06-20: the automatic after-three-uses feedback prompt and its operator-set threshold are removed entirely; feedback is now a link the client clicks when he chooses, sitting beside the existing problem-report link on every product page.)**

### Overview
One lightweight channel that lets a signed-in client tell the operator two things about a product: how it is going (feedback) and that it is broken (a problem report). Both are quiet links the client opens himself on the product's own page, at any time. Both are short, plain-text messages that reach the operator two ways: an email notification and an entry in the Operator Dashboard. The client who sends one also receives a short acknowledgement email, thanking them and confirming it arrived.

### Business Goal
Hear from the people who actually use the products, so the operator learns what to improve and finds out fast when something breaks, without having to live in the dashboard. It turns silent usage into a signal: which products earn their keep, what is missing, and which one needs pulling to maintenance before more clients hit the same fault.

### User Problem
- The owner has no calm way to tell the maker what worked, what did not, or what they wish the product did. Today the only feedback path is the diagnostic's one-line wish box, which a product user never sees.
- When a product misbehaves, the owner has nowhere to report it. He is left guessing whether the maker knows, and the maker may not learn about a fault until usage (and trust) has already dropped.
- The operator cannot watch the dashboard all day; a problem he does not hear about quickly is one he cannot fix quickly.

### User Value
- Whenever the owner wants, on the product's own page, he can tell the maker how it is going in a sentence. Nothing interrupts him; he is never prompted or nagged.
- At any time, on the product itself, the owner can report a problem in plain words and know it reaches a real person.
- The owner sees that the product is made by someone who listens and responds, which is the trust the brand is built on.

### Core Functionality
- **One combined channel, two doorways.** Feedback and problem reports are the same kind of thing (a short message from a signed-in client about a specific product) and are stored and surfaced together, distinguished only by which kind it is.
- **Feedback, whenever the client chooses.** A quiet "Share feedback" link sits on each product's own page. A signed-in client opens it when he wants to say how the product is going, with an optional simple "was this useful?" yes or no and a short free-text box. It is never triggered automatically and never interrupts a result, and there is no use-count: the client decides if and when to leave a note, and may leave more than one over time.
- **A problem report, available any time.** Beside it, a quiet "Report a problem" link is always available to a signed-in client, for when a product is broken or behaving wrongly. It opens a short free-text box and can be raised whenever something is wrong. This link already existed on product pages; it is unchanged, and is now present on every product page, closing a gap where one product page was missing it.
- **Both links live on the product page, not the catalogue.** The two links appear on each individual product's page, where the product is implicit, so the message is automatically about that product with nothing for the client to pick. The product catalogue page carries no feedback link, to keep it calm. Because the links are the same on every product page, a new product gets both with no extra setup, and the operator never has to decide product by product whether feedback applies.
- **Both reach the operator two ways.** Every feedback and every problem report creates an entry in the Operator Dashboard inbox and, when that kind's email notification is on, sends the operator an email so he learns of it without opening the dashboard.
- **The client gets a thank-you, automatically.** When a client sends feedback or reports a problem, they receive a short, calm acknowledgement email at the address on the account they are signed in with, thanking them and confirming the message arrived. It is a courtesy and a receipt, not a commitment: it never promises a specific fix, a date, credits, or compensation, and a problem report's wording acknowledges only that the maker will look into it. It is sent for a genuinely new message only (a re-sent identical note within a day, already not stored twice, does not send a second email), and a hiccup in sending it never blocks or fails the submission.
- **Operator-tunable email, from the dashboard.** A per-kind email-notification on/off (feedback, problem reports; default on for both) is set by the operator at runtime in the dashboard, alongside the existing site controls, with no deploy. (The earlier operator-set feedback use-count threshold is removed with the automatic prompt.)
- **Lightweight by design.** A message is a one-way note, not a conversation: no threads, no in-app replies, no status workflow beyond the operator marking an item viewed. The operator answers a client, when he chooses to, by email, outside the app.
- **English to the client and the operator.** The prompts, buttons, and confirmations the client sees are English; the client's typed message is stored and shown to the operator verbatim as he wrote it. The dashboard chrome around it is English.

### Success Criteria
- A signed-in client can open "Share feedback" on any product page at any time and submit a short note (with an optional useful yes or no); he is never automatically prompted to do so, and may leave more than one note over time.
- A signed-in client can open "Report a problem" on a product at any time and send a short message; both links are present on every product page.
- Every feedback and problem report appears in the Operator Dashboard inbox with its product, client, kind, text, and time, and, when that kind's email is on, also arrives as an operator email.
- When a client submits a new feedback note or problem report, they receive a brief acknowledgement email at their account address, thanking them and confirming receipt; a re-sent identical message within a day does not send a second email, and a failure to send the email never fails the submission.
- The operator can change the per-kind email toggles from the dashboard, and the change takes effect with no deploy.
- Submissions are bounded: a client is limited to a sensible volume per hour and per day across both kinds, and an identical message for the same product and kind sent again within a day does not create a duplicate entry.
- The client text is the client's own: it is sanitised, length-capped, and rate-limited per client, no AI reads or rewrites it, and it never appears anywhere client-facing.
- The client-facing prompts read within the cream and warm-black rhythm and pass the design Rubric at desktop and mobile, in English, with no dashes.

### Constraints
- **Signed-in clients only; no bot check at submit.** Both doorways require a logged-in account; there is no anonymous feedback or reporting. The anti-abuse wall is registration itself (the existing bot check and email-code verification needed to get an account), so creating accounts to spam is already expensive; the submit step adds no further challenge, only the rate limit and duplicate guard below.
- **Plain text, no AI.** The message is plain text, sanitised, length-capped, and rate-limited per client; no agent reads, rewrites, or acts on it. It is the client's words, not Agorem's, so it never passes a voice gate and is never part of agent output.
- **Not a support-ticket system.** No threads, no in-app replies, no assignee or priority workflow; the only operator state is viewed or not-viewed. A real back-and-forth, if needed, happens over email outside the app. (Deliberately lightweight; a richer support tool is out of scope.)
- **One product, one channel.** Feedback and problem reports share one store and one inbox; the kind is a label on the message, not a separate system.
- **Nothing interrupts the client; nothing floods the operator.** There is no automatic prompt: both doorways are links the client opens himself, so a result is never interrupted. Submissions are rate-limited per client (a sensible per-hour and per-day ceiling across both kinds) and an exact-duplicate message for the same product and kind within a day is not stored again. Email notifications are the operator's to turn off per kind.
- **Synergy, not automation.** A run of problem reports for one product is the operator's cue to flip that product to maintenance (the existing lifecycle); nothing here changes a product's status automatically.
- **The client acknowledgement is best-effort and makes no promise.** The thank-you email is sent on a best-effort basis (a sending failure never fails the submission and is never surfaced to the client), only for a genuinely new message, and never promises a fix, a timeline, credits, or compensation. It is an acknowledgement, not a support commitment, and it carries no reply-to thread (any real back-and-forth still happens by email outside the app).

### Open Questions
- Should a problem report optionally let the client attach the specific run it concerns (a reference to the failed result), or stay a free-text note for now? (Default: free-text note at MVP; a run reference is a later enhancement.)
- Should the operator filter the inbox by kind and product, or only by viewed/not-viewed? (Default: viewed/not-viewed plus kind at MVP; a per-product filter later if volume warrants. Confirm in SPEC.)
- Should the client acknowledgement email be always on, or operator-toggleable like the existing per-kind operator-notification setting? And should its wording differ by kind (a "thank you for your feedback" tone vs a "thank you for reporting this, we will look into it" tone) or be unified? (Operator decides during BRD review; default leans always-on and lightly tailored by kind.)

---

## Feature: Transactional & Lifecycle Emails

> Internal feature key: `txn_emails`. The brand keeping the client informed at the money + account moments, in English. Sits on the existing branded email shell; rides on the existing auth login + Stripe webhook flows; sends nothing new to the operator.

### Overview

Agorem sends the client a calm, on-brand email at the few moments that matter to him: when his account is created, when his subscription starts, renews, is set to end, or actually ends, when a credit top-up succeeds, and when a payment fails. These are Agorem's own product-and-account confirmations, separate from Stripe's payment receipts. Stripe sends the proof-of-payment receipts (and the per-cycle subscription invoices).

### Business Goal

A client who hears from the brand at the right moments trusts it and stays. Today Agorem is silent: a new account is never welcomed, free credits arrive unannounced, the diagnostic is never offered by email, and a subscription or top-up changes the wallet with no word. Silence at money moments reads as careless and grows support load ("did my payment go through?"). One honest email per event closes that gap without the operator having to do anything.

### User Problem

- A new client gets a sign-in code and nothing else: he is never told his account is ready, that he has free credits to try a product, or that he can run the free diagnostic to see what fits.
- His subscription starts, renews, or ends, and his top-up lands, with no confirmation from the brand, so he is unsure what he has and when his access changes.
- A failed renewal payment passes silently until his access lapses, when a calm heads-up would have let him fix his card in time.
- He needs proof of payment for his records, and gets none from Agorem.

### User Value

- A warm, one-screen welcome the moment the account exists: you are in, here are your free credits to try a product, and you can run the free diagnostic to find the products that fit.
- A clear confirmation at each subscription event (started, renewed, set to end with the date access continues to, ended) and at each successful top-up (credits added, new balance), in English.
- A friendly, early notice when a payment fails, with a calm next step (update the card from the billing portal), before access is affected.
- Proof of payment for every purchase, through Stripe's receipts and per-cycle subscription invoices, available to him by email and in the billing portal.

### Core Functionality

- **Welcome email** on first account creation only (never on a returning login), carrying three things: account ready, the free credits granted (the actual amount), and an invitation to run the free diagnostic. Sent in English.
- **Subscription emails** at each lifecycle event: started (with the plan and whether monthly or annual), renewed (the allowance refreshed for the new period), cancellation scheduled (set to end, stating the date access continues until, which differs monthly vs annual), and ended (access has stopped, resubscribe anytime).
- **Top-up email** on a successful credit purchase: the credits added and the new balance.
- **Payment-failed email** when a renewal charge fails: a calm heads-up and the one step to fix it.
- **Receipts and invoices stay with Stripe** for now: the operator enables Stripe's customer emails (successful-payment receipts, refund notices, and finalized subscription invoices), and subscribers can download every invoice from the existing billing portal.
- **Best-effort, never blocking.** No email failure ever blocks a login, a payment, or a webhook. Each event sends at most one email (idempotent with the existing event de-duplication), only on first processing, in English.

### Success Criteria

- A brand-new account receives exactly one welcome email naming its free credits and linking the diagnostic; a returning login receives none.
- Each subscription event and each successful top-up produces exactly one client email in English; a duplicated or re-delivered webhook produces no extra email.
- A failed renewal produces one calm notice (not one per dunning retry).
- A buyer can obtain proof of payment for every purchase (Stripe receipt or invoice) without contacting the operator.
- No email path can throw in a way that blocks login, payment capture, or webhook acknowledgement.

### Constraints

- Client-facing, English, on the existing branded email shell; the no-dash, no-hype, answer-first (Pyramid) voice applies to every subject and body.
- These emails are **not** fiscal invoices and must never present themselves as such; invoices/receipts are Stripe's job.
- No new operator notifications and no new stored data: the emails read from the existing user record (email, name) and the existing Stripe webhook events; nothing is persisted by this feature.
- Marketing email is out of scope and unaffected: these are transactional (account/payment) emails, always sent regardless of the marketing opt-in.
- Sending is best-effort and idempotent; an email is a side effect of an already-committed event, never a precondition for it.

### Open Questions

- Should the renewal email be sent every period, or suppressed to reduce noise once a client is long-subscribed? (Default: send every period at MVP; it confirms the allowance reset and is low-frequency at monthly/annual cadence. Revisit if clients ask for less.)
- Should a one-click unsubscribe apply to these transactional emails? (Default: no. Transactional account/payment emails are not marketing and are not subject to the marketing opt-out; only future marketing email carries unsubscribe.)

---

## Feature: List Pagination (Load More)

### Overview
The long, growing lists and grids in the experience load only a first batch and reveal the rest on demand, instead of rendering everything at once. It applies to the account activity (the credit ledger), the owner's past readings and signed documents on the Understand and Sign product, the account's "products you have used" section, and the public products catalogue.

### Business Goal
Keep the account and the product calm and fast as a customer's history grows. An owner who has used Agorem for months should not meet a wall of dozens of rows, a slow page, and a lost sense of "what to do next". Restraint here protects the one-idea-per-surface feel that is the brand.

### User Problem
- These lists have no limit today, so they grow without bound. An active owner eventually sees a long, scrolling wall of past readings, signed documents, or ledger rows.
- A long list makes the page heavier and slower and buries the things that matter (the current action, the most recent items).
- It reads as cluttered, the opposite of the calm, expensive feel the rest of the product has.

### User Value
- The owner sees the most recent few items immediately, on a light, fast page.
- A quiet "Load more" reveals the next few only if they want them, so the history is available without being in the way.
- The surface stays calm: recent first, nothing overwhelming, the action still obvious.

### Core Functionality
- Each affected surface shows a small first batch, newest first (or, for the catalogue, in its curated order).
- A quiet "Load more" control appears only when there are more items; using it appends the next batch of the same size.
- When there are no more items, the control is gone.
- Applies to: account activity (the credit ledger), the owner's past readings, the owner's signed documents, the account's "products you have used" section, and the public products catalogue.
- The row lists use a small handful per batch; the two card grids (the catalogue and "products you have used") use a slightly larger batch suited to a grid, so a page still feels full rather than starved.
- The empty state and the order are unchanged; only the amount shown at once changes.

### Success Criteria
- A list with more than one batch shows the first batch plus a "Load more"; using it shows the next batch; the control disappears at the end.
- A list with one batch or fewer shows no "Load more".
- The owner only ever sees their own items, in the same recent-first order as before.
- The control reads within the cream and warm-black rhythm and passes the design Rubric at desktop and mobile, in English, with no dashes.

### Constraints
- The server returns one batch at a time (it never sends the whole list to the browser), so the page stays light however long the history grows.
- Batch size is a small, consistent number across the lists (a handful), set in one place.
- Read only: paging never charges, changes, or deletes anything; ownership scoping is unchanged.
- Reuses the existing list styling and the design system; the only new element is the shared "Load more" control.

### Open Questions
- None. Resolved during the BRD: the server pages the data (it does not ship everything and hide it); a small fixed batch with an explicit "Load more" (not infinite scroll), so the owner stays in control and the footer stays reachable.

---

## Cross-Feature Decisions (locked during the doc pipeline)

| Decision | Value | Source |
|---|---|---|
| **Positioning (the pivot)** | Agorem is a **product company**. The site sells ready-made automation products paid with credits, and nothing else. Custom and freelance work lives off the site (on Upwork, for income) and is never marketed on the brand. Studio framing (build, maintain, custom-for-you) is retired from every public surface. | Brand Book v9, Product Document v17, Website Specification v10 + operator decision 2026-06-06 |
| **Front door / primary CTA** | **Products** is the primary action site-wide; the free diagnostic is the quiet finder that points an owner to the products that fit him. (Operator chose products-primary over Website Specification v10's literal "diagnostic is the one button".) | Operator decision 2026-06-06 |
| **Product shapes** | Every product takes one or more of three shapes: Do my work, Answer for me, Transform what I drop in. Every current product is exactly one shape (AI Agreements / Understand and Sign is Transform what I drop in only; its earlier Answer-for-me counter-signing shape was removed with the counter-signing workflow). | Brand Book v9, Product Document v17 + operator decision 2026-06-06 |
| Surface / ink | Cream `#F4EEE0` only; warm black `#1C1813` ink. No dark mode, no second theme. The visual system is unchanged by the pivot. | Brand Book v9, Website Spec v10 |
| Typography | Cormorant Garamond (display/wordmark) + Inter (body/UI). Two fonts, nothing else. | Brand Book v9 |
| Marks | Lowercase `agorem` wordmark + α icon. Only two assets. | Brand Book v9 |
| Voice | Calm, no hype, technical-but-clear; understatement over adjectives. | Brand Book v9 |
| Agent output structure | Pyramid Principle (conclusion first) — fixed standard for all client-facing agent output. | Product Document v17 |
| Agent hard rules | Never quote a price, never claim certainty, never invent a product or a custom build, never promise future contact. Agents only ever recommend products that exist in the catalogue, or say honestly that none fit yet. | Product Document v17 |
| Languages | **English only (site + agents), serving an international audience (locked 2026-06-18, supersedes English + Italian).** Italian is removed across the application: no in-app language toggle, no per-user language field, no locale on the wire, no Italian UI, emails, agents, or Stripe localization. No Bulgarian. A contract uploaded in another language (the owner's own document, e.g. Bulgarian or Norwegian) is still **accepted and read as-is**, not gated: the model can read it, the explanation is returned in English while the quoted clauses stay verbatim in the source language, and the structural scoring + verbatim grounding still hold. The known, accepted limit is weaker "missing clause" detection for non-English documents (the deterministic absence-marker safety net is English only); these documents are outside what the product is priced for. (Operator decisions: accept foreign contracts as-is 2026-06-08; English-only app 2026-06-18.) | Product Document v17, Website Spec v10 + operator decisions 2026-06-08 and 2026-06-18 |
| Pricing visibility | No custom-project price is ever shown on the site or by any agent. Product **credit costs** are shown plainly on the product cards (the only price on the site), and again as a quiet, always-visible **cost line at the moment of action** inside each product: a muted footnote directly under the primary button stating what a use costs in plain credits (a reading, a source, a document). The cost is **never baked onto the button label itself** (the button is a verb, not a price tag), and it is **never hidden behind a toggle or dropdown** (the owner always knows what a press costs before pressing). This is operational honesty, not selling: a factual cost the wallet is denominated in, distinct from the banned custom-project/marketing price. "What would a custom build cost?" routes to the diagnostic and the products that fit. | Product Document v17, Website Specification v10 + operator decision 2026-06-23 |
| Payment model | **Hybrid subscription + credits (2026-06-07, supersedes credits-only).** Three layers: a one-time **free taste** on registration (default 80 credits, once per verified email); a **€9.99/month subscription** granting a **1,200-credit monthly allowance** that resets each period; and **credits for overage** (euro-priced packs or a custom amount via Stripe, central rate default 1 credit = €0.01), subscribe-first. One spendable balance per account (allowance + purchased); spend draws allowance-first. Subscription is a Stripe recurring charge, top-ups one-time; euro retained for accounting. One account-level plan, never per-product subscriptions. | Product Document v17 + Website Specification v10 + operator decision 2026-06-07 (supersedes the earlier credits-only model / 2026-06-02) |
| Auth | Passwordless, code-only: an emailed 6-digit code both logs in / registers an account and unlocks the diagnostic report (one shared mechanism; completing a diagnostic also logs you in). No magic links (a code works across browsers + on mobile). | Product Document v17, Website Spec v10 + operator decision 2026-06-03 |
| Session storage | **Bearer sign-in token, not a cookie (2026-07-05, reverses the earlier httpOnly-cookie session).** After a code is verified the session is a signed token the app holds in the browser and sends in each request's authorization header, replacing the httpOnly session cookie. Reason: the website and its backend are deployed on different web addresses (registrable domains), where a cookie set by the backend is a third-party cookie that Safari and every iPhone browser block by default, so login silently failed on Safari and mobile (it worked only on desktop Chromium). A token the app carries itself is unaffected by cookie rules and works on every browser and device with no custom-domain or DNS work. **Accepted tradeoff:** unlike an httpOnly cookie, a token the app can reach can also be read by scripts; this is compensated by the platform's existing XSS defences (input sanitisation, no raw HTML rendering, a locked-down content policy), which is why those stay strict. Cross-site request forgery is no longer a concern for the session (a third-party site cannot set the authorization header). Two legal-copy accuracy touch-ups follow (operator-approved, never autonomous): the Privacy Policy "Cookies and local storage" section stops describing a script-unreadable session cookie, and the cookie notice stops citing sign-in as a cookie. | Operator decision 2026-07-05 (reverses the cookie-session default) |
| Operator surface | **Full Operator Dashboard** (`admin`): leads pipeline, follow-up, agreement lifecycle, credit/product analytics, founding-phase + info-Q&A controls. Operator-only (`ADMIN_EMAILS` allowlist). | Operator decision 2026-06-02 |
| Bot / abuse protection | Defense-in-depth: per-IP/session/user rate limits, per-call token caps, global daily LLM-spend kill-switch, **Cloudflare Turnstile** before any LLM call, email-OTP gate before the report. | Operator decision 2026-06-02 |
| Security posture | Cross-cutting `security` requirement: strict server-side input caps, `nh3` sanitisation, hardened file uploads across the product surfaces (the Understand and Sign PDF; the Knowledge Assistant PDF, Word `.docx`, and text; and the Invoices to Spreadsheet PDF and receipt images): true type verified by content, size-capped, read server-side (text extracted, images read for data) and never rendered as active content; spreadsheets, SVG, HTML, and executables always hard-blocked. OWASP API hardening, security headers, Stripe webhook signature verify. | Operator decision 2026-06-02; uploads revised 2026-06-06; image-upload surface added for Invoices to Spreadsheet 2026-06-22 |
| Diagnostic resume | **Resume supported (reversed 2026-06-30, supersedes the 2026-06-02 "no resume at MVP" decision).** Because the diagnostic is now identity-first (the owner is signed in before the interview begins) and the conversation is saved after every answer, an owner who closes the browser or steps away part-way through resumes at the last unanswered question, with nothing already said lost and no extra AI spent. Resume is per-owner and bounded: an in-progress diagnostic stays resumable for an operator-set window of inactivity (default three days, `diagnostic_resume_window_hours`) then is expired and purged; a completed diagnostic is governed by the fourteen-day re-run cooldown, not resumed. See Feature: The Diagnostic. | Operator decision 2026-06-02, reversed 2026-06-30 |
| Discoverability (SEO) | The public site is findable by search engines, with no change to any visible copy. Every public page carries its own title, description, canonical URL, and social card (Open Graph + Twitter); `index.html` ships an `Organization` and `WebSite` JSON-LD baseline; a `robots.txt` and `sitemap.xml` guide crawlers; private and operator areas (`/account`, `/login`, `/sign`, `/admin`, `/ask`) are noindex. Meta strings are sourced from the existing approved copy and kept dash-free and on-voice (they are search-snippet and social-card text, never on-page copy). The diagnostic stays the front door and the products lead; SEO does not change the brand or the voice. | Operator decision 2026-06-30 |
| Testing & CI | Phased — pre-MVP backend test scripts (`scripts/`); post-MVP pytest + vitest + Playwright + GitHub Actions CI/CD. | Operator decision 2026-06-02 |
| Account scope | Holds credits, the client's own diagnostics, and the products he has used (each product holds its own outputs inside it). No separate signed-documents section (agreements live inside the AI Agreements product); no contact section (email only). | Operator decision 2026-06-06 |
| Signing | In-browser simple electronic signature (eIDAS): verified email + timestamp + frozen document version. No third-party tool. The signed contract stays clean (no evidence page); the eIDAS record shows in-app and, for the AI Agreements upload path, also as a separate downloadable **Signature record** certificate emailed alongside the signed contract (a business record, honestly labelled, not over-claimed). | Product Document v17, Website Spec v10 + operator decision 2026-06-21 |
| Feedback system | **Two channels (updated 2026-06-16, supersedes the wish-box-only rule).** (1) The diagnostic's optional "wish a tool could do" box still captures unmet demand at the finder. (2) **Product Feedback & Problem Reports** (see that feature) lets a signed-in client tell the operator how a product is going, and report a problem, both as quiet links he opens himself on each product page (no automatic prompt as of 2026-06-20); both land in the operator's dashboard inbox and (per-kind, operator-toggleable) email; the client who submits also receives a short acknowledgement email (best-effort, a thank-you and a receipt, with no promise of a fix). Still no ratings beyond an optional useful yes/no, no second chatbot, and no support-ticket threads. | Website Spec v10 + operator decisions 2026-06-16 and 2026-06-25 (client acknowledgement email) |
| Info chatbot scope | Answers only from Agorem's own information; never quotes price; open (no email). | Product Document v17, Website Spec v10 |
| Founding phase | **Superseded 2026-06-06.** The studio-era free-MVP offer is replaced by the free allotment of credits every owner gets on registration to try a product. The flag is retained but dormant and does not drive the Home; whether to remove it entirely is a Global Open Question. | Product Document v17 (origin); superseded by operator decision 2026-06-06 |
| AI provider/model | Anthropic Claude is the sole provider for all generation and agent reasoning (per-product model, set 2026-06-20: the diagnostic interviewer + product matcher and the Knowledge Assistant answerer + suggested-question generation run on Claude Haiku; Understand and Sign runs on Sonnet 4.6, the high-stakes flagship). **Embeddings are the one exception, retrieval only:** OpenAI embeddings power grounded retrieval, never generation, since Anthropic has no embeddings service. Scoped originally to the (removed) Info chatbot; now powers the **Knowledge Assistant** product. | Brand Book v9 (stack) + CLAUDE.md; embeddings decision: operator 2026-06-03; extended to Knowledge Assistant 2026-06-19 |
| Embeddings (retrieval only) | OpenAI `text-embedding-3-small` (1536-dim) in pgvector, for grounded retrieval. **In use by the Knowledge Assistant** (embedding the owner's sources so each question retrieves the few relevant pieces); originally the Info chatbot's retrieval (chatbot removed 0.32.2). Paid via the OpenAI API in dev and prod (no subscription path exists for embeddings); the operator accepts the small cost and it is priced into the product's embedding charge. Smoke tests use an offline fake (no spend). **Never used for any text generation.** OpenAI is named on the sub-processor list. | Operator decision 2026-06-03; extended to Knowledge Assistant 2026-06-19 |
| Claude auth (dev vs prod) | One entry point (`claude_client`), two auth backends via `CLAUDE_AUTH_MODE`: **`api`** (production — direct Anthropic API, per-token billed) and **`subscription`** (local dev — `claude-agent-sdk` + the logged-in `claude` CLI, billed to the developer's Claude Pro/Max subscription, **no API spend**). Same provider/model; only the billing path differs. Production MUST use `api`; the daily LLM-spend kill-switch governs api mode. | Operator decision 2026-06-02 |
| Diagnostic backbone | The seven fixed questions, asked conversationally. The outcome is a product recommendation (the products that fit, or an honest "nothing fits yet"), not a build verdict. (Simplified 2026-06-20: the four-verdict read is removed entirely; the diagnostic is a pure product matcher and the report carries no AI-written assessment. See Feature: Matching.) | Product Document v17, Diagnostic Questions |
| **Product matching** | Each product carries one to three operator-authored tags describing the work it handles; Matching reads each business (the picture the diagnostic kept) against those tags to find the products that fit a signed-in owner and lead his report with them, or an honest "nothing fits yet". (Simplified 2026-06-20: the earlier universal vocabulary of shapes and capability tags scored by a formula is removed.) The products that fit are gathered in one curated block in his report and account (the "products that fit your business" block); the public catalogue carries no per-product mark and stays uniform for everyone. The owner sees a qualitative list, never a score or number. Matches refresh when products change (plus a manual operator control), with no diagnostic re-run; a re-match is a small, bounded, occasional cost (only when a product launches), never a per-day cost. The 14-day cooldown is decoupled. | Product Document v17 + operator decision 2026-06-06 |
| **Diagnostic ↔ product-config data-reuse** | The diagnostic is always optional, never a gate: every product works fully standalone through its own guided config, recommends the free diagnostic as a faster way to set itself up, and always offers a plain "skip and configure manually" path. When a diagnostic exists, a product pre-fills the shared business core by reading the business picture the diagnostic already kept (a plain read that costs nothing extra per product, the same whether the catalogue holds one product or fifty), which the owner can edit; he fills only the product-specific parts the diagnostic could not know. The business core is captured once, during the diagnostic, and reused as kept; no product re-reads the owner's answers to translate them into its own fields, and that capture repeats only when the owner retakes the diagnostic. Extends the Matching business picture. Recorded as a principle and future enhancement, not built at MVP (products are built standalone first; the pre-fill bridge is added once a real product config and the diagnostic both exist and the shared fields are clear). | Operator decision 2026-06-06 |
| **AI Agreements (first self-serve product)** | The first product on the catalogue (it leads it). Two jobs on a contract the owner already has: Understand (upload a PDF, get a professional grounded evaluation: an honest overall read, a fixed-checklist component breakdown, the clauses worth attention each quoted from his own document, what looks missing, and questions to ask) and Sign (place his own real signature, drawn or typed, on the document in the browser, then download or email the finished copy; sending is delivery, not a counter-signing request through Agorem). It **does not write contracts** (no AI drafting, no templates; the Narrow AI decision). It generalises the existing eIDAS signing engine (a brought-in document becomes signable with the owner's own signature) and adds an owner self-issue path; the operator-issue path stays as a back-office variant, both sharing one signing engine. The owner's brought-in documents become his reusable library. Credits pay for the evaluation; signing is included; a charged scan is never auto-refunded (the drain-protection principle); the signing evidence also rides along as a separate Signature record certificate. A practical tool for everyday low-stakes agreements, never legal advice, no guarantees. Owner signs only (no counter-signing through Agorem); PDF upload only (hardened); no drafting, no template marketplace, no external integrations. | Product AI Agreements v2 + operator decisions 2026-06-06, 2026-06-21 |
| **Knowledge Assistant (second self-serve product)** | The second product on the catalogue. Shape: **Answer for me**. The owner drops in his information (PDF, Word `.docx`, or pasted text), and gets one shareable, hosted, multi-user assistant link that answers visitors' questions from that information only, 24/7, with no account for the asker, in the asker's language, and honestly says "I don't know, contact the owner" when the answer is not there. **One assistant per account (1:1)**; a second knowledge base is a second account. A small, **capped RAG**: each source is embedded once (OpenAI `text-embedding-3-small`, retrieval only), each question retrieves a few relevant pieces and Claude answers from those. The ask surface is a **live, streaming chat** (the answer types itself out as it is written; presentation only, the same single grounded answer and single per-question charge). Suggested questions are seeded once at setup and then **owner-curated** (edit, toggle on/off, remove, add his own, capped at 6; askers see only active ones; curating is free). **Two charge points** (the owner's credits, active subscription, never refunded): a **flat, length-blind price per source** added at config (the same whether a small note or a long document, untouched sources never re-charged) and a **small flat per-question cost**; both are shown on the catalogue card (one number, the per-answer cost) and again as a quiet cost line under the Add button on the configuration page (two plain numbers: the per-source and the per-answer), never baked onto the button (flat pricing replaced the per-character meter and the catalogue "range" on 2026-06-22, 0.114.0). An **optional, rotatable shared room password** gates the link (off by default; changing it locks everyone out). Visitors are anonymous and ephemeral (always a fresh conversation, light follow-up held only in the browser, nothing stored server-side). The public link spends the owner's credits, so it is hardened: per-assistant question cap, per-IP rate limit, Turnstile, global LLM kill-switch, password gate. v1 excludes spreadsheets, web crawling, setup wizard, per-visit question regen, and analytics. Establishes the reusable knowledge/retrieval engine the catalogue compounds from. | Product Knowledge Assistant v3 + operator decisions 2026-06-19 (UX upgrade: live streaming chat + owner-curated suggested questions, 2026-06-19; suggested-questions editor collapsed + per-product cost moved to the catalogue only, 2026-06-20) |
| **Invoices to Spreadsheet (third self-serve product)** | The third product on the catalogue. Shape: **Transform what I drop in**. The owner defines the columns he wants on a sheet, then drops in invoices or receipts (PDF files or phone photos); the product reads each into exactly those columns, he corrects any value and confirms, and the confirmed rows append to one running, downloadable, emailable spreadsheet. The unit of work is a **stack** (one running sheet, one owner-defined set of columns, one purpose; a new stack in one step). Define-first, then fill: the owner sets the columns up front and every read is the same focused fill of them (no open-ended discovery pass, which a live test showed is unstable, the same image yielding 10, then 8, then 6 columns). A real, grounded, low-temperature **document-to-data engine** with an honest-blank discipline (a field it cannot find is left blank, never guessed) and a mandatory human **confirm** step before any row is saved (the Narrow AI decision). The product **owns the spreadsheet structure** (no user-uploaded spreadsheets), so the sheet is always clean. **One charge point** (the owner's credits, active subscription, never refunded): reading a document; defining columns, editing a stack's columns (add, rename, or remove, free, no re-read, an added column blank on rows already saved), review, correcting, confirming, downloading, and emailing are all free. Inputs are **PDF and images only** (the first product to accept image uploads, hardened the same way: true type by content, size-capped, read server-side, never rendered; spreadsheets and other formats refused). Establishes the reusable **document-to-data engine** the catalogue compounds from (receipts now, forms and other documents later, only if real use asks). **A document that is itself a table of repeated entries (a bank/card/exchange statement, an itemised invoice) is read into one row per line** (shared header values repeated onto each row), not one row; a plain single invoice stays one row, and the per-document read is one charge regardless of rows produced. **The values are a faithful transcription in the document's own language:** copied verbatim and never translated (a Bulgarian invoice keeps Bulgarian values); the column names are the owner's own labels, and only the product's own interface is English (the foreign-language-content-as-capability stance). **The columns are owner-defined and locked:** every document is read for exactly those fields, and anything it carries outside them is dropped (no suggested columns, no per-document offers to widen the sheet); the product does not auto-merge or auto-sort layouts, and the owner widens a sheet only by editing its columns himself. v1 excludes user-uploaded spreadsheets, version history and backups, accounting integrations, chat-app delivery, automatic posting to the books, automatic multi-layout merging in one stack, other document types, and free chat with the documents. | Product Invoices to Spreadsheet v4 (owner-defined locked columns, the deterministic ledger, after a live determinism test) + operator decision 2026-06-22 (line-item rows + language fidelity) |
| **Admin-granted free credits** | The operator can grant a small, bounded amount of free credits to a user from the Operator Dashboard so the user can try a product, just enough to test and nothing more (a positive ledger adjustment with an operator-set cap). This supersedes the AI Agreements doc's automatic free allotment on registration; there is no automatic on-registration grant. | Operator decision 2026-06-06 (supersedes Product AI Agreements v2) |
| **Narrow AI (automation, not open-ended generation)** | Every Agorem product is a narrow, deterministic automation; AI assists only where a mistake is harmless (reading, summarising, flagging, extracting structured fields), never where the output must be correct or binding. AI never improvises a contract, legal text, or anything a client relies on as authoritative. Where AI judgement is genuinely needed it is a real agent (a fixed checklist or rubric in code, structured closed-set output, grounded in the user's own input and verified against it, a deterministic fallback), never a freestyle prompt. This is why AI Agreements dropped contract drafting and keeps only the grounded evaluator, and it governs every future product. | Operator decision 2026-06-06 |
| **Products never auto-refund a charged run (drain protection, 2026-06-21)** | A product run is charged up front, and once charged the charge **stands regardless of outcome**: a success, an honest decline, a thin or limited result, and a system failure (including our own timeout, crash, or daily kill-switch) all stay charged. There is **no automatic credit-back anywhere, in any product, ever.** The only reversal is a **manual operator credit grant** through the existing Report-a-problem flow (the owner reports it on the product page; the operator reviews it in the dashboard inbox and grants credits). Rationale: automatic refund on failure is a **drain vector**, a user can repeatedly run inputs that burn LLM tokens but get refunded, farming free usage (and, before this, converting resetting allowance into permanent credits through a bucket bug). This binds **every current and future product**; a new product is built with no auto-refund path. The only thing that is not a charge is a **pre-charge refusal**: an upload rejected before any model work (unreadable, wrong type, over the cap) or insufficient credits never charged in the first place, so those may still say plainly that nothing was charged. | Operator decision 2026-06-21 |
| **Pricing: profitable even in the worst case** | Every product is priced against its worst-case running cost (the longest input, the heaviest run), not its average, so a single use is always profitable, never only on average. This holds for whichever AI model a product uses (Sonnet, Opus, or any future model); a model change triggers a re-check of the price against the new worst-case cost. The customer price is a healthy multiple of that worst-case cost. Understand and Sign: the evaluation runs on Sonnet across all of its nodes and is priced at **50 credits** (lowered from 80 on 2026-06-20 so it is lighter inside the plan, ~24 readings/month; a Haiku test confirmed Sonnet is worth keeping for reading depth); actual consumption measured 2026-06-10 to confirm the margin. Knowledge Assistant: the answer runs on Haiku and is priced at **2 credits per question** (lowered from 5 on 2026-06-22, 0.114.0) against a worst-case per-question cost, and a **flat 10 credits per source** (length-blind, replacing the old per-character meter) against a worst-case embed cost; finalised by `/finance`, confirmed by measured `api`-mode consumption on 2026-06-19, repriced flat 2026-06-22. FINANCES.md is the canon. Raising the retrieval ceiling (0.90, for cross-language recall) does not change these worst-case costs, because the pieces retrieved per question stay capped. | Operator decision 2026-06-06, repriced 2026-06-20; KA finalised 2026-06-19 |
| **Data-readiness gate is opt-in, not a default** | A product's `match_facets.requires_data_readiness` is set only when the product genuinely cannot start without pre-existing structured data. Most products leave it unset: an owner whose operating knowledge is "in their head" but who is willing to share it is a fit, and writing it down is a normal onboarding step, not a disqualifier. The matcher reads where the data lives today, not the owner's willingness, so gating on readiness by default would hide products from willing owners. | Operator decision 2026-06-11 |
| **Operator dashboard descoped** | The dashboard is Leads + Analytics + Settings, plus a recompute-matches action. Manual agreement issue/void and in-dashboard product management are removed: products are authored in code/migrations and the client-facing AI Agreements product covers signing. | Operator decision 2026-06-11 |
| **Account moderation (deactivate / reactivate)** | An operator can deactivate an account abused for illegal activity, and reactivate it. Deactivation blocks every authenticated request immediately (the flag is re-read per request, so the existing session cookie is rejected at once), cancels the Stripe subscription so the user is not charged again, and emails the user; the account page shows a calm banner. Reactivation lifts the block and emails the user; it does not re-subscribe them (they subscribe again themselves). Purchased credits are preserved; only the recurring charge stops. Operators cannot deactivate their own or another operator's account. | Operator decision 2026-06-11 |

## Global Open Questions (carried forward)

1. ~~**Operator surface (Stiliyan's side).**~~ **Resolved 2026-06-02:** a **full Operator Dashboard** is in MVP scope — see Feature: Operator Dashboard (`admin`). The per-submission email to Stiliyan still goes out; the dashboard is where he works once it has.
2. **Email provider.** Assumed Resend (matches the example projects). Confirm.
3. **Hosting/deploy target.** Out of scope for BRD; `/devops` decides later (likely managed: FE on Vercel, BE on Fly.io/Render, managed Postgres + pgvector).
4. **Legal pages** (Privacy/Terms/GDPR): content to follow.
5. **Launch products.** AI Agreements is the named first product and leads the catalogue (sort order 0). The catalogue grows one finished product at a time; further products are operator decisions added to the BRD when chosen.
6. **Founding phase removal.** The founding phase is superseded and dormant. Open: remove it entirely (the flag, the `app_settings` value, the operator toggle) or leave it dormant for possible reuse? (Default: leave dormant; revisit at launch.)
7. **Forthcoming BRD passes (this pivot, sequenced separately).** (a) The **Matching** feature is specified, see Feature: Matching (Diagnostic ↔ Product Fit). (b) **AI Agreements** is now specified, see Feature: AI Agreements, the operator-issued signing engine reframed into the first self-serve, credit-paid product with an AI layer (explain, flag, sign).
8. **Out of scope entirely (deferred by the operator).** The product-release email notification system (notifying registered users when a product ships) is deliberately not specified anywhere yet; the operator will bring it back later. The diagnostic's no-fit case therefore promises no future reach-out.
