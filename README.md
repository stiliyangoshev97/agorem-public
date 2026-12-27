# Agorem

A full-stack web app that sells small AI automations on prepaid credits. A free conversational diagnostic interviews a business owner about their work, then points them to the products that fit, or says honestly that none do.

**Live at [agorem.vercel.app](https://agorem.vercel.app)**, deployed with separate staging and production environments. The first load can take up to a minute while the server wakes up, and the AI features are switched on for demos.

Built solo, from an empty repo to production in six weeks, by directing AI agents through a strict, spec-first pipeline.

## How it was built: BRD → SPEC → TODO → code

The development loop is strict, and every change flows through it. Don't skip to code.

```
RAW IDEA  →  BRD.md  →  SPEC.md  →  todo.md  →  CODE  →  project_context.md
             what       how         tasks       build     current state
             and why
```

**Core rules**

- **No coding without a SPEC.** Every feature is specified in SPEC.md before any code is written.
- **No SPEC without a BRD.** Every feature has business requirements in BRD.md before it is specified.
- **No editing todo.md before the SPEC.** Tasks come from the specification, not the other way around.
- **The BRD is always the entry point.** All changes start there, and SPEC.md and todo.md are updated to match.

| File | Purpose | Who updates it |
|---|---|---|
| [BRD.md](BRD.md) | Business intent (WHAT + WHY) | Human + AI assist |
| [SPEC.md](SPEC.md) | Behavior + technical design (HOW) | AI + engineers |
| [todo.md](todo.md) | Execution plan (tasks) | AI + engineers |
| project_context.md (not in this copy) | Current state (version, status) | AI after code changes |

**How a change moves**

- **Small change:** edit the BRD, update the SPEC, update todo.md, then code.
- **New feature:** raw idea → `/brd` → `/spec` → `/todo` → `/backend` and `/frontend` → tests → review.

Each step has its own agent skill, a written set of rules the AI agent loads before it starts:

| Step | Skill | What it does |
|---|---|---|
| Plan | [brd](.claude/skills/brd/SKILL.md) | Turns a raw idea into business requirements. No technical details, no invented features |
| | [spec](.claude/skills/spec/SKILL.md) | Turns the BRD section into exact behavior, edge cases, API, and data model |
| | [todo](.claude/skills/todo/SKILL.md) | Breaks the SPEC into small tasks, grouped by layer |
| Build | [backend](.claude/skills/backend/SKILL.md), [frontend](.claude/skills/frontend/SKILL.md), [db](.claude/skills/db/SKILL.md), [design](.claude/skills/design/SKILL.md) | Write the code to the project's own architecture and design rules |
| Check | [qa](.claude/skills/qa/SKILL.md), [reviewer](.claude/skills/reviewer/SKILL.md), [security](.claude/skills/security/SKILL.md) | Test, review, and audit every change |
| Ship | [devops](.claude/skills/devops/SKILL.md) | CI, environments, and deployment |

**Follow one feature from idea to code: the Knowledge Assistant**

1. [BRD](BRD.md#feature-knowledge-assistant): the problem, who it is for, and what success looks like.
2. [SPEC](SPEC.md#feature-knowledge-assistant): the exact behavior, limits, edge cases, API, and tables.
3. [TODO](todo.md#feature-knowledge-assistant-0870--branch-featureknowledge-assistant): the work, broken into tasks and ticked off.
4. Code: the [backend feature](backend/app/features/knowledge_assistant), its [agent](backend/app/agents/knowledge_answer), and the [frontend](frontend/src/features/knowledge-assistant).

Nothing merges without my approval. A change goes to staging through a pull request with every test passing, gets checked there by hand, and only then is promoted to production.

## The products

- **Understand and Sign** reads a contract PDF, explains what deserves a second look (quoting the exact clause), and lets the owner sign the document in the browser.
- **Knowledge Assistant** answers questions from the owner's own documents, through a link they can share. It replies in the language of the question, and says so when the answer is not in the sources.
- **Invoices to Spreadsheet** reads invoices and receipts, as PDFs or phone photos, into one running sheet that exports to Excel.

## Where to look first

| If you want to see | Start here |
|---|---|
| Agents whose claims are checked by code (LangGraph) | [backend/app/agents/contract_review](backend/app/agents/contract_review) |
| The conversational interviewer and the closed-set product matcher | [backend/app/agents/diagnostic](backend/app/agents/diagnostic), [backend/app/agents/matching](backend/app/agents/matching) |
| One guarded entry point for every Claude call: token cap, daily spend limit, usage ledger | [backend/app/core/claude_client.py](backend/app/core/claude_client.py), [backend/app/core/llm_budget.py](backend/app/core/llm_budget.py) |
| Retrieval with pgvector and a streamed answer | [backend/app/features/knowledge_assistant](backend/app/features/knowledge_assistant) |
| A credit ledger with row locks and idempotent Stripe webhooks | [backend/app/features/credits](backend/app/features/credits) |
| Upload checks that go by file content, not file name | [backend/app/core/uploads.py](backend/app/core/uploads.py) |
| The React app, organised by feature | [frontend/src/features](frontend/src/features) |

## Tech stack

- **Backend:** Python 3.13, FastAPI, SQLAlchemy 2.0 (async), Alembic, LangGraph, Anthropic Claude, Stripe, Resend, Cloudflare Turnstile, Redis (optional)
- **Frontend:** React 19, Vite, TypeScript, Tailwind CSS, TanStack Query, Zustand, Zod, React Hook Form, React Router 7, Framer Motion
- **Database:** PostgreSQL 17 with pgvector

## Run it locally

You need Python 3.13, Node 22 or newer, and PostgreSQL 17 with pgvector.

```bash
# Backend, on http://localhost:8000
cd backend
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then fill in the keys you need
createdb agorem
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Frontend, in a second terminal, on http://localhost:5173
cd frontend
npm install
npm run dev
```

You can browse the site without any API keys. Logging in needs a `RESEND_API_KEY` and an `EMAIL_FROM` address on a domain you have verified in Resend, because the login code arrives by email. The AI features need an `ANTHROPIC_API_KEY`, and the Knowledge Assistant also needs an `OPENAI_API_KEY` for embeddings. On a fresh database the Knowledge Assistant and Invoices to Spreadsheet are marked as coming soon, so log in with an address listed in `ADMIN_EMAILS` to use them.

More detail is in [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md).

## Design and architecture notes

- [ARCHITECTURE.md](ARCHITECTURE.md) covers the backend layers, async patterns, agents, and frontend structure.
- [DESIGN.md](DESIGN.md) is the design system: palette, type, spacing, components, and the checklist each screen was graded against.

## About this copy

This is a cleaned snapshot of a private repository, which is why it starts from a single commit. `BRD.md`, `SPEC.md`, and `todo.md` are the real working files, with cost figures and a few private notes removed. Pricing work and sample files were left out, and server addresses were replaced with placeholders.

## License

Copyright 2026 Stiliyan Goshev. All rights reserved.

You are welcome to read this code. It is not open source: no permission is given to copy, modify, or reuse it, and the Agorem name and logo are not licensed. Third-party packages and the bundled DejaVu Sans font keep their own licenses.
