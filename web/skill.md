# Skill: web (frontend)

## Purpose
Customer and admin UI for the insurance platform. Spec: `specs/web/ui-spec.md`.

## Stack
- Language: **TypeScript 5** (strict) — different from the Python/Node backends
- Framework: React 18 + Vite 5 · Tests: Vitest · Lint: ESLint 9 + typescript-eslint + react-hooks
- Served in production by nginx, which also proxies `/api` to the gateway

## Conventions
- All HTTP goes through `src/api.ts` (`api.get/post/put`). Never call `fetch` elsewhere.
- No business rules in the UI: premiums, eligibility and status transitions come from the backend. The UI only displays them.
- Money formatting via `formatINR` in `src/format.ts`; dates as ISO `YYYY-MM-DD`.
- Components are function components with hooks; one file per workspace in `src/pages/`.
- No secrets, no card fields, no PII in `console.log`.
- Types for API payloads live in `src/types.ts` and mirror the OpenAPI schemas in `specs/*/openapi.yaml`.

## Folder structure
```
web/
  index.html  vite.config.ts  tsconfig.json  eslint.config.js  nginx.conf  Dockerfile  skill.md
  src/{main.tsx, App.tsx, api.ts, format.ts, types.ts, styles.css}
  src/pages/{AuthPage.tsx, CustomerPage.tsx, AdminPage.tsx}
  src/components/{Panel.tsx, Markdown.tsx}
  src/*.test.ts
```

## Commands
```bash
cd web
npm ci
npm run lint
npm run typecheck
npm test               # vitest run
npm run dev            # http://localhost:5173, proxies /api to http://localhost:8080
npm run build          # dist/
docker build -t insurance/web web
```
