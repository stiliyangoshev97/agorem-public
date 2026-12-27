# Agorem

A full-stack web app that sells small AI automations on prepaid credits. A free conversational diagnostic interviews a business owner about their work, then points them to the products that fit, or says honestly that none do.

> **Status: finished.** Built in 2026 and no longer maintained. It is published to be read, not deployed. Dependencies are pinned to mid-2026 versions, so update them before running this anywhere public.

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

This is a cleaned snapshot of a private repository, which is why it starts from a single commit. Planning documents, pricing work, and sample files were left out, and server addresses were replaced with placeholders. Some code comments still mention documents that are not here, such as `SPEC.md`, `BRD.md`, and `CLAUDE.md`.

## License

Copyright 2026 Stiliyan Goshev. All rights reserved.

You are welcome to read this code. It is not open source: no permission is given to copy, modify, or reuse it, and the Agorem name and logo are not licensed. Third-party packages and the bundled DejaVu Sans font keep their own licenses.
