# Agorem backend

FastAPI, async SQLAlchemy 2.0, Alembic, LangGraph, and Anthropic Claude, organised by feature. The patterns are described in [../ARCHITECTURE.md](../ARCHITECTURE.md).

## Setup

```bash
cd backend
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # set DATABASE_URL, JWT_SECRET (32+ characters), ADMIN_EMAILS

createdb agorem                 # PostgreSQL 17 with the pgvector extension available
alembic upgrade head            # creates the tables, the vector extension, and the seed data

uvicorn app.main:app --reload --port 8000
```

The OpenAPI schema is at `/openapi.json`. `GET /api/health` checks the process, and `GET /api/ready` also checks the database.

Two features use system libraries: PDF rendering needs Pango (`brew install pango` on macOS) and upload checks need libmagic (`brew install libmagic`).

## Structure

```
app/
  main.py       app factory, middleware, routers, startup recovery
  config.py     settings, read from the environment
  core/         auth, rate limits, Turnstile, sanitising, uploads, email, Stripe, PDF, the guarded Claude client
  db/           session and models
  agents/       one folder per agent (four are LangGraph graphs, the Knowledge Assistant is plain async code)
  features/     one package per feature: routes, controller, service, repository, schemas, dependencies
alembic/        migrations and seed data
scripts/        small tools and older offline checks
tests/          pytest suite
```

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The suite needs a local PostgreSQL with pgvector. It creates and uses its own `agorem_test` database, and refuses to run if the connection URL does not contain "test". Claude and Stripe are faked, so it needs no API keys and costs nothing. Leave `RESEND_API_KEY` empty while testing: some emails are not faked, so a real key would send them.

The scripts in `scripts/` run on their own, for example `python -m scripts.smoke_input_caps`. Most of them write to the database in your `.env`, so point them at a throwaway one. `scripts/eval_diagnostic_match.py` makes real Claude calls and uses your quota.

## Environment

The variables you may need to set are described in [.env.example](.env.example), and `app/config.py` has the rest, with defaults. Things worth knowing:

- `CLAUDE_AUTH_MODE=api` uses `ANTHROPIC_API_KEY`. `subscription` is for local development only and goes through the logged-in `claude` CLI.
- In production the app refuses to start with the default `JWT_SECRET` or without an Anthropic key, and Turnstile checks fail closed when no secret is set.
- Without `REDIS_URL` the rate limits and the daily spend counter live in memory, which is only correct for a single worker, and both start again from zero on every restart.
