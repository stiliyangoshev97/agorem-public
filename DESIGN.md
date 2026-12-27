# DESIGN.md — The Agorem Design Constitution

This is the canonical design reference for Agorem, the same role [ARCHITECTURE.md](ARCHITECTURE.md) plays for engineering.

**How this document behaves.** It is a foundation canon. It is written once and evolves only when the design *system itself* genuinely grows: a new primitive is canonised, a new layout pattern earns its place, or the brand changes. It does **not** regenerate per feature. Every screen *consumes* this document; no feature *forks* it. Each screen is designed against this file and graded against the Rubric below before it is considered done.

It turns the brand book, which is not part of this repository, into working rules.

---

## 0. The one sentence

**The discipline is the brand: a cream and warm-black rhythm, one idea per screen, one obvious action. It looks expensive because it is restrained.**

If a change makes the page busier, louder, or cleverer, it is wrong. The work of design here is subtraction.

---

## 1. First principles (the laws that override taste)

These are not preferences. A screen that breaks one of them is not done, regardless of how good it looks.

1. **Say no to a thousand things.** Every element must justify its existence. The default answer to "should we add this" is no. Ship the fewest elements that make the purpose unmistakable.
2. **One idea per surface.** Each screen, and each band within a scrolling page, carries exactly one idea. If you cannot name the single idea of a band in one short phrase, it is doing too much.
3. **One primary action.** Every screen has exactly one obvious next step, rendered as the one primary button. Everything else is quieter (a text link, a ghost control). Two primary buttons competing is a failure.
4. **Restraint is the brand.** No effect stacked on effect. No gradient, no glow, no shadow-on-shadow, no decorative motion. Whitespace is the design, not a gap waiting to be filled.
5. **Never repeat the point.** A message is made once, strongly, in its rightful place. The same claim appearing in three bands is the loudest "amateur" tell on a page. Each section earns its place by saying something the others do not.
6. **The details nobody asked about are the brand.** Optical alignment, the exact hairline weight, the rhythm between bands, the way a line of type sits in its column. This is where expensive lives.
7. **Honesty over persuasion.** The page explains; it does not sell. Confidence is shown through understatement. No hype, no vanity stats, no manufactured urgency, never a price.
8. **Two surfaces in rhythm: cream and warm-black.** The page alternates cream bands and warm-black bands down the scroll, with cream type on the black bands (the footer treatment). This is the brand's signature rhythm, composed band by band (see section 5a), not a user-toggled dark mode. There is no third surface and no inverted lockups of components: never flip a card, the header, or the wordmark (there is no dark-mode wordmark). Cream and black are the whole system.

---

## 2. Palette (the entire colour system, nothing else)

Defined in [frontend/tailwind.config.js](frontend/tailwind.config.js). Use the token names, never raw hex in components.

| Token | Hex | Role | Hard rule |
|---|---|---|---|
| `cream` | `#F4EEE0` | A surface, and the type colour on black bands. The light half of the rhythm. | Never pure white. Alternates with ink band by band. |
| `ink` | `#1C1813` | The ink (type, marks, hairlines) **and** the dark surface, cream type on it (see 5a). The dark half of the rhythm. | A full surface on alternating bands. Never pure black `#000`. |
| `sand` | `#EAE2D0` | A slightly deeper warm cream, for **small accent chips only** (icon and avatar tiles). | Never a section surface (it reads as flat grey at band scale). Chips only. |
| `muted` | `#8A8275` | Secondary type (labels, body-muted, metadata). | Type only. |
| `success` | `#5A6B4E` | Validation success. | Warm, derived from ink. Sparingly. |
| `warning` | `#9A6A3A` | Validation warning. | Sparingly. |
| `error` | `#7A3B30` | Validation error. | Warm, never raw red. Sparingly. |

Hairlines and borders are the ink at low opacity (`border-ink/10`, `bg-ink/20` for a rule). The status colours appear **only** for genuine validation state, never as decoration or accent.

---

## 3. Typography (two fonts, a fixed scale)

Two typefaces, both free and web-ready. **Cormorant Garamond** (serif) carries the brand: headlines, the wordmark, display. **Inter** (sans) carries the work: body, interface, forms, the diagnostic.

Use the `Heading` and `Text` primitives. Do not hand-set font sizes except for the hero display override.

**Headings** (`Heading`, serif, `tracking-tight`):

| Level | Classes | Use |
|---|---|---|
| 1 | `text-4xl sm:text-5xl leading-tight` | Page title (one per page). Hero overrides up to `text-7xl`. |
| 2 | `text-3xl sm:text-4xl leading-tight` | Band title. |
| 3 | `text-2xl leading-snug` | Sub-section, founder name. |
| 4 | `text-xl leading-snug` | Card title. |

**Body** (`Text`, sans):

| Prop | Values |
|---|---|
| `variant` | `default` (ink), `muted` (`#8A8275`), `error`, `success` |
| `size` | `sm` (`text-sm`), `md` (`text-base`), `lg` (`text-lg`) |

Body copy uses `leading-relaxed`. Measure (line length) is capped: body never wider than `max-w-2xl`, card body fills its card. A wall of full-width text is a defect.

**One display moment per page.** The hero headline may scale to `text-5xl sm:text-6xl lg:text-7xl`. Nothing else competes with it. A page with two giant serif statements has no hero.

---

## 4. Space, rhythm, layout

Generous whitespace is the single most important brand signal. Crowding is the enemy.

- **Container:** `max-w-6xl px-5 sm:px-6`, centred (a 20px gutter on phones, 24px from `sm` up). The reading column inside a band is narrower (`max-w-2xl` for prose, `max-w-4xl` / `max-w-5xl` for grids).
- **Band rhythm:** full-bleed `Section` bands, `py-16 sm:py-32` (64px on phones, 128px from `sm` up), alternating **`cream` and `ink` (warm-black)** surfaces down the scroll, cream type on the black bands. No two adjacent bands share a surface. The closing band may breathe more (`py-28 sm:py-36`) and the footer continues the final black.
- **Grounding (no floating type).** Text must start somewhere. A band's heading is anchored by the `BandHeader` pattern: a short hairline eyebrow (`h-px w-8 bg-ink/20`) plus a `Kicker` label, left-aligned by default. Centred bands are reserved for the few true statement moments (a single sentence, a closing call). When in doubt, left-align and anchor.
- **Hairlines do the dividing.** Sections, card grids, and steps are separated by hairline rules and left rails, not boxes: `border-ink/10` on cream bands, `border-cream/10` on black bands. One hairline, never a stack.
- **One device per band.** A band may use at most one structural device (a card grid, or a left rail, or a divided rack), never two competing layouts in the same band.

### 4a. Mobile density (the phone is not a narrow desktop)

Mobile is **one responsive design, not a second one**: the same brand, type, and components, reflowed. What changes on a phone is **density and arrangement**, never the look. There is no separate mobile design and no mobile-only visual language.

The failure to avoid is pouring the desktop layout, unchanged, into a 390px screen: its generous padding and big display type, which read as *expensive* on a wide screen, read as *squashed* on a phone. So a phone gets **less** padding (more of the narrow screen goes to content), tighter bands, and full-width primary actions.

- **Breakpoint model.** Tailwind defaults, and only two steps matter: **base (unprefixed) is the phone** (below `sm` = 640px), **`sm:` is the mobile→desktop step.** `md`/`lg` are used sparingly and never as the *only* place a value is set. A phone at 390px sees base classes; every `sm:` is off.
- **Desktop is frozen during a mobile pass.** Express every mobile change as a base (phone) value with `sm:` restoring the current desktop value, so `≥640px` (and 1440, the reference) stays byte-identical. Verify with the visual loop below plus a pixel diff of the desktop shots. **Never** put a bare `lg:` on a shared primitive whose consumers override only base+`sm:` — it leaks past their override (a `Section` default `lg:py-32` reappears on every product page). Set the primitive's own value with `sm:` and let overrides win cleanly.
- **Gutter + bands.** The page gutter is `px-5 sm:px-6`; bands are `py-16 sm:py-32`. Phones get 20px gutters and 64px bands; desktop is unchanged at 24px and 128px.
- **No card-in-a-card on a phone.** When a card would span almost the whole screen, the frame is dead weight: a bordered box inside a screen-wide gutter reads as cramped, not composed. The **product action surface bleeds to the band on mobile** (no border, background, or padding below `sm`), framed only from `sm` up. Use `Card` with the `bleed` prop; this is the Understand and Sign look (its action already sits bare on the band), now shared by every product (see 6a). The dashed `FileField` or the field is the only box on a phone.
- **Card padding** is `p-6 sm:p-8` at `lg` (24px on phones, 32px on desktop). A flat `p-8` on a 390px card leaves a cramped ribbon; the phone reclaims the width.
- **One action, full width.** A screen's single primary action goes full-width on a phone (`w-full sm:w-auto`); it is the obvious thumb target. **A row of actions stacks vertically full-width on a phone, primary on top, and only goes inline from `sm`** (`flex-col … sm:flex-row`, or `flex-col-reverse` when the primary is the last child). Never let 2 or 3 buttons wrap unevenly and right-align into a staggered mess.
- **Touch + input.** Interactive controls aim for a ~44px hit area. Form inputs are **≥16px on phones** (`text-base sm:text-sm` where a smaller desktop size is wanted) so iOS never auto-zooms on focus. A wide block (a table, a spreadsheet) scrolls inside its own `overflow-x-auto` card, never the page.
- **Header.** The nav is two items (account + the one Products CTA), so it is **inline at every width, no hamburger.** The CTA uses a shorter label on phones (`Products`) so it never wraps next to the wordmark; the desktop label (`Browse products`) is unchanged.
- **A fixed element never permanently covers the one action.** A floating launcher, a cookie strip, or any fixed overlay must leave the screen's primary action reachable on a phone. Reserve space for it (the footer does this for the Info launcher with `pb-28 lg:pb-12`); never let a fixed control sit on top of the one button with no way past it.

---

## 5. Shape, elevation, motion

- **Radius:** soft and restrained. `rounded-md` (6px) for controls and chips, `rounded-2xl` (16px) for cards and tiles. Never sharp, never brutalist, never fully pill unless it is a true tag.
- **Elevation:** one shadow exists, `shadow-soft` (a warm, ink-tinted, low shadow). It lifts a card a little off cream. Never stack shadows, never a hard drop shadow.
- **Motion:** minimal, slow, calm. `ease-calm` timing. `FadeIn` for scroll reveals, `PageTransition` for route changes. The only ambient animation is `pulse-soft` (a 6s opacity breath), used almost never. No bounce, no parallax, no spring. A card may lift a hair on hover (`hover:-translate-y-0.5`) and a link arrow may nudge (`group-hover:translate-x-0.5`); nothing more. **Every motion respects `prefers-reduced-motion`** (the motion primitives already do; new motion must too).
- **Scrollbars:** one calm scrollbar everywhere (defined globally in `index.css`): thin, a warm-muted ink thumb (rounded, ~4px visible over a transparent track), never the chunky OS default. Textareas, scroll panels, and the page itself all read the same quiet way. **Long unbroken text never breaks a layout:** dynamic content (names, messages, pasted text, filenames, notes) wraps via `break-words` (the shared `Text`/`Heading`/`Markdown` already apply it; raw elements and flex children must add `break-words`, and `min-w-0` on a flex child so it can shrink).

### 5a. The cream/black rhythm (the brand signature)

The page alternates cream and warm-black bands down the scroll, cream type on the black bands (the footer treatment). This deliberate rhythm is the brand's signature: the restraint reads as expensive *because* the page resolves between light and dark with intent, never as flat sameness.

- **Alternate, never repeat a surface back to back.** A cream band is followed by a black band and vice versa; the close and the footer share the final black. Decide the sequence per page so the black bands land on the statements that deserve weight.
- A **black band keeps the same grid, spine, and type scale** as a cream band (use `BandHeader onDark`). Only the colours flip: `text-cream` for display, `text-cream/80` for body, `text-cream/70` for muted body, `text-cream/30` for quiet numerals, `border-cream/10` to `border-cream/15` for hairlines.
- **Buttons on black** use the `inverse` (cream fill, ink text) and `inverse-outline` variants.
- **Never invert a card, the header, or the wordmark** (there is no dark-mode wordmark), and never tint a band any colour but cream or ink. This is a composed rhythm, not a user-toggled dark mode.

---

## 6. Component inventory (use these, do not reinvent)

Primitives live in `frontend/src/shared/components/`. Check here before building anything.

**UI** (`components/ui/`):
- `Button` / `buttonVariants` — `variant`: primary (ink on cream), secondary (outline, soft-shadowed), ghost, plus `inverse` (cream on ink) + `inverse-outline` for the dark moment only; `size`: sm / md / lg. The one primary per screen.
- `Card` — `padding`: none / sm / md / lg. `rounded-2xl border-ink/10 bg-cream`. Add `shadow-soft` for a lifted card.
- `Container` — the page width.
- `Section` — the band primitive: `surface` cream / sand / **ink** (ink = the dark moment, cream type), `containerClassName`, optional `container={false}` for full-bleed.
- `Heading` — serif, `level` 1 to 4, `as` override.
- `Text` — body, `variant` + `size`.
- `Input`, `Textarea` — form controls.
- `FileField` — a calm, on-brand file picker (used by Understand and Sign and the Knowledge Assistant; Invoices to Spreadsheet has its own multi-file drop zone). A dashed cream drop zone (click or drag), composed from the existing tokens with no new colours; shows the chosen filename. A real labelled `<input type="file">` drives it (keyboard + screen readers work). The file is sent to the server, and its type is checked by content.
- `Select` — a brand listbox that replaces the native `<select>` (whose open menu cannot be styled consistently across browsers and platforms). The trigger matches the field tokens; the menu is a calm cream popover (one soft shadow, hairline border, the selected row checked). Accessible (button + listbox roles, arrow/Home/End/Enter/Escape keys), closes on outside click, reduced-motion aware. Controlled `value` + `onChange`.
- `Markdown` — agent output. Renders **without `rehype-raw`**, links never auto-clickable. `variant="document"` for the report/agreement prose.
- `Spinner`, `PageLoader` — loading.
- `PageHeader` — the non-Home grounded title (eyebrow + serif title + optional lede, `onDark`). The page-top replacement for a floating Heading; consumed by the diagnostic, products, about, sign.
- `DocumentSheet` — a designed document container (a rounded cream sheet with an optional ink header over a measure-capped body; `bare` to embed). Used by the contract reading and the signing page, so both read as real documents, not text on a field.
- `FormSection` — a titled working-form group (head + field stack + one primary footer), so every form shares one rhythm.
- `ChoiceToggle` — a small segmented control (the on-system replacement for hand-rolled radio-as-pills).
- `ConfirmModal` — a calm, branded confirmation dialog (replaces the native `confirm()`). A cream panel in a portal over a dim ink scrim, one soft shadow, a serif title and muted body, a ghost `Cancel` (focused by default for a destructive action) and a primary `Confirm`; `tone="danger"` tints the confirm with the warm `error` token (the one sanctioned use of a status colour as a button). Accessible (role=dialog, aria-modal, Escape, backdrop click), reduced-motion aware. Use it for every destructive confirmation; never `window.confirm`.
- `Disclosure` — a calm collapsible section: a heading-level toggle (the serif title, an optional muted count, and a thin chevron that rotates on open) over an animated height/opacity panel, collapsed by default and reduced-motion aware. The visible title is the accessible name (`aria-expanded` + `aria-controls`); the consumer styles the wrapper (a divided rack row, or a `Card`) and the panel content. **Use it for secondary history that should not crowd a surface** (the Understand and Sign documents, the account activity ledger, the products an owner has used), never for a surface's primary content. The governing rule: **collapse history; cap-and-show the content that is the point of the page.** A product grid (the catalogue) stays visible and is merely shortened with `LoadMore`, never hidden behind a toggle, because browsing it is the page's purpose.

**Motion** (`components/motion/`): `FadeIn`, `PageTransition`, `WorkingState`.

**Brand** (`components/brand/`):
- `Wordmark` — the lowercase `agorem` logotype (real SVG, `/agorem.svg`). Warm black on cream, top-left, always links home. This is the brand's face on the site.
- `AlphaIcon` — the Greek alpha. **App icon, favicon, avatar tile only. It does not appear as decoration on a page.** (Operator decision, standing.)

**Home bands** (`features/pages/components/home/`): `BandHeader` (the numbered grounding spine: a section index, a hairline, the kicker, then the title, always left-anchored so every band shares one grid), `Kicker`, `Section` compositions per band.

Also in the code: `Checkbox`, `ErrorBoundary`, and `LoadMore`. If a screen needs a new primitive, that is a deliberate addition to the system (and to this file), not an inline one-off.

---

## 6a. The product page skeleton (every product page shares these bones)

Every product page (Understand and Sign, Knowledge Assistant, Invoices to Spreadsheet, and every product after) is built on one fixed skeleton. The content differs per product; the bones never do, so a new product drops into this and is consistent by construction. Top to bottom:

1. **Back-link:** the shared `products.back` ("All products"). One wording on every product, never a per-product variant.
2. **Hero, on an `ink` `Section`:** the product's real **name** (not a possessive or a label) in the serif `PageHeader`, with one line of *what it does* as the lede. The name, because the visitor arrived from the "Products" shelf and must know which product this is. **The name and the line are the catalogue fields `product.title` and `product.what`, fetched with `useProduct(slug)`, the same two fields the products-grid card renders.** They are never hardcoded as page-local i18n strings. One source of truth means the grid card and the detail hero always say the same thing; they cannot drift. A bespoke product page therefore fetches its catalogue entry, guards `isLoading`/`isError` like Understand and Sign, then renders `p.title` and `p.what`. To change a product's name or one-liner, edit its `content.en` in a migration seed; both surfaces follow.
3. **`ProductHowItWorks`, directly under the hero (the shared collapsed `Disclosure`):** one "How it works" per product, in the **one spot that is identical on every product**. The hero is the only fixed-height band, so directly beneath it is the only place that is both consistent (same on all three) and visible (a first-timer sees it the moment they land, before they commit a contract or their data). Collapsed by default, so it is one thin quiet row and the action sits immediately beneath it, never buried. **Collapsed by default is law:** open-by-default would turn a whisper above the action into a wall in front of it. It holds the numbered steps (three, maybe four) and a few quiet notes (what it needs, the honest limit, how a charge works), and **adds to the hero, never restates it** (the hero says *what it does*; this says *how*). When a reader taps it open the action slides down; that is correct, they asked to read. No second sales pitch, no second button.
4. **The action surface, on a `cream` `Section`:** the one primary input (a `FileField` drop zone, a field) and the one primary `Button`. One decision, one press. It stays the loud, dominant element; the How it works above it is subordinate and quiet.
5. **`RunCostLine` directly under the button:** the cost of a use, quiet and **always visible, never behind a toggle** (operational honesty: the owner knows what a press costs before pressing). A multi-charge product states it in one quiet line, not a receipt. A product whose landing has no charge yet (Invoices, where creating a stack is free) carries the cost inside the How it works panel instead, and shows `RunCostLine` at the real charge point.
6. **Owner-only secondary, below:** history, saved stacks, the share link, the room password. Secondary content collapses (`Disclosure`) or sits quietly; it never competes with the action.

The price is never hidden to tidy a layout. If a cost line feels ugly, make it quiet and beautiful; do not bury it, because a visible price is the most honest UI there is (material honesty). The pieces: `PageHeader` (hero), `FileField`/field + `Button` (action), `RunCostLine` (`features/credits/components/`), `ProductHowItWorks` (`features/products/components/`, wrapping `Disclosure`). Build every new product page from these, in this order.

---

## 7. The marks

- **Wordmark** is the identity on the site: top-left in the header, present and confident, links home.
- **α** is the favicon and app icon. It is never placed on a page as a graphic, a hero motif, a watermark, or a footer mark. Where a human avatar is needed (the founder), use initials in a bounded tile, never the α.
- There are **no other marks.** No monogram, no dark-mode lockup, no statement variant. The app is English only, so there is no language toggle and no country-flag glyphs anywhere.

---

## 8. Voice in the interface

Copy is part of the design. Every visible string obeys the brand voice, and specifically:

- **Pyramid Principle.** The answer first, then the support. A band leads with its conclusion, never a build-up.
- **No dashes, ever.** The characters `—`, `–`, `―`, and `--` are banned from every user-facing string. Write the way a careful person types: short sentences, commas, periods, colons, parentheses. A range is "10 to 20".
- **No price, no hype, no vanity stats.** Never a number we cannot stand behind. No "revolutionary", no exclamation marks, no buzzword stacks.
- **Say it once.** A claim lives in exactly one band. If two strings make the same point, one of them is deleted.
- **English only.** Every client-facing string is English, dash-free and on-voice (the app is one language for an international audience; Italian was removed in 0.83.0). There is no language toggle and no per-account locale.

---

## 9. The Rubric (a screen is not done until every box is true)

Grade every screen against this before it is shown. A single failed box means it is not finished.

**Purpose**
- [ ] I can name the one idea of this screen (or band) in a single short phrase.
- [ ] There is exactly one primary action, and it is the most prominent interactive element.
- [ ] Nothing on the screen repeats a point already made elsewhere on it.

**Brand**
- [ ] Only cream and warm-black (ink) surfaces, alternating in rhythm (cream type on black; ink and muted type on cream). No other colour except true validation state.
- [ ] Only Cormorant (display) and Inter (body). One display moment, not two.
- [ ] The wordmark is present and correct; the α appears nowhere on the page.
- [ ] Radius, shadow, and motion are within the canon (one soft shadow at most, calm motion, reduced-motion respected).

**Craft**
- [ ] No element floats: every heading is anchored, every block sits in a column with a sensible measure.
- [ ] Whitespace is generous; nothing is crowded; one structural device per band.
- [ ] Hairlines (not boxes) do the dividing; one hairline, never stacked.
- [ ] Optical alignment is correct (icons, numerals, and rules line up to the eye, not just the box).

**Copy**
- [ ] Every string is pyramid-first, dash-free, hype-free, price-free, and English (the app is one language).
- [ ] No claim is repeated across bands; each section says something new.

**Responsive** (the full laws live in 4a)
- [ ] At 390px the screen reads as calmly as desktop: bands keep their rhythm, type is not oversized, and the one action stays obvious and full-width.
- [ ] No card-in-a-card on a phone: the product action surface bleeds to the band (the Understand and Sign look), not a boxed panel.
- [ ] Action rows stack full-width (primary on top) on a phone, never wrap into a staggered right-aligned mess.
- [ ] Nothing overflows horizontally (a non-overflowing 390px page shot is exactly 780px wide at 2x); form inputs are ≥16px so iOS never zooms.
- [ ] Desktop (≥`sm`, and 1440) is unchanged by a mobile pass: a pixel diff of the desktop shots is identical.

---

## 10. The visual loop (how we actually verify)

We do not ship design from imagination. The real page is rendered with Playwright, screenshotted at desktop (1440 wide) and mobile (390 wide), and graded against the Rubric above. A finding becomes the next edit. This is the difference between arguing taste and improving the actual pixels.

The screenshot script is `frontend/scripts/shoot.mjs` (`npm run design:shots`).

---

## 11. Anti-references (never look like)

Generic SaaS dashboards. Neon, or a generic dark-mode theme toggle (our cream/black is a composed rhythm, not a switch). Hype landing pages. Crypto or AI-buzzword aesthetics. Cluttered marketing sites with a dozen sections all shouting. Stock-photo hero collages. Anything that looks generated rather than made.

The North Star is the opposite: a quiet, confident, expensive object that a careful person made on purpose.
