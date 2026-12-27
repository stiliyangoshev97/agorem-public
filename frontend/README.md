# Agorem frontend

React 19, Vite, TypeScript, and Tailwind, organised by feature to mirror the backend. The patterns are described in [../ARCHITECTURE.md](../ARCHITECTURE.md) and the design system in [../DESIGN.md](../DESIGN.md).

## Setup

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, with /api proxied to http://localhost:8000
```

No `.env` is needed for local development. [.env.example](.env.example) lists the variables a deployment would set. Every `VITE_` variable ends up in the public bundle, so none of them may hold a secret.

| Command | What it does |
|---|---|
| `npm run build` | Type check, then production build |
| `npm run typecheck` | Type check only |
| `npm run design:shots -- /products` | Screenshot a route at desktop and phone width (needs the dev server running and `npx playwright install chromium`) |
| `npm run verify:sentry` | Check that error reports carry no tokens (see the notes in the script) |

## Structure

```
src/
  main.tsx, App.tsx    entry point and providers
  router/              routes and the site layout (the guards are in features/auth and features/admin)
  shared/              API client, UI components, motion, brand marks, copy strings
  features/{name}/     api, hooks, schemas, pages, and components for one feature
```

## Conventions

- Zod schemas are the source of truth. Types are inferred from them, and API responses are parsed at the boundary.
- TanStack Query owns server state, Zustand holds the little client state there is, and React Hook Form handles forms.
- UI components use variants (CVA) and the design tokens in `tailwind.config.js`.
- All motion respects `prefers-reduced-motion`.
