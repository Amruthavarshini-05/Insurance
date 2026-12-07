# Skill: notification-service

## Purpose
In-app and email notifications: lifecycle notifications from domain events (BR-N1) and admin broadcasts (BR-N2).
Spec: `specs/notification-service/`

## Stack
- Language: JavaScript (Node.js 22, ES modules) — intentionally not Python: I/O-bound fan-out service
- Framework: Express 4 · Validation: zod · Auth: jsonwebtoken (HS256, `iss=insurance-auth`)
- Storage: PostgreSQL via `pg` (in-memory repository for tests) · Events: Redis Streams via `redis` v4 · Email: nodemailer (SMTP / Mailpit in dev)
- Tests: built-in `node:test` + supertest + ajv (contract)

## Conventions
- `createApp({ repo, mailer })` factory; `src/server.js` wires real dependencies. No module-level side effects.
- Repositories implement the same interface (`src/repository/memory.js`, `src/repository/postgres.js`).
- Routes are declared once in `ROUTES` (`src/app.js`); the contract test compares them with the OpenAPI spec.
- Event handlers are idempotent (unique `source_event_id` per recipient).
- Templates (`src/templates.js`) use only fields listed in `docs/04-events.md`. Template wording → `docs-writer` subagent (Haiku).
- Never return or log email addresses; audit lines carry user ids only.
- ESLint (flat config) must pass with zero warnings.

## Folder structure
```
services/notification-service/
  src/{app.js, server.js, config.js, auth.js, audit.js, events.js, mailer.js, templates.js, schemas.js, handlers.js}
  src/repository/{memory.js, postgres.js}
  test/{api.test.js, handlers.test.js, contract.test.js, helpers.js}
  package.json  eslint.config.js  Dockerfile  skill.md
```

## Commands
```bash
cd services/notification-service
npm ci
npm run lint
npm test                 # unit + integration + contract
npm run test:contract    # contract only
JWT_SECRET=... npm start # needs DATABASE_URL (or STORAGE=memory) and optionally REDIS_URL
docker build -t insurance/notification-service services/notification-service
```

## Environment
`PORT` (8006), `JWT_SECRET`, `DATABASE_URL`, `STORAGE` (`postgres`|`memory`), `REDIS_URL`, `EMAIL_MODE` (`smtp`|`log`), `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`.
