# Skill: api-gateway

## Purpose
Single entry point: routing, JWT check, rate limiting, `/internal` blocking, request IDs, security headers.
Spec: `specs/api-gateway/routing.md` (routing table + edge rules + AC-GW-*)

## Stack
- Language: JavaScript (Node.js 22, ES modules)
- Framework: Express 4 + http-proxy-middleware 3 · helmet · cors · express-rate-limit · jsonwebtoken
- Tests: `node:test` + supertest against a local fake upstream

## Conventions
- The routing table lives only in `src/routes.js`; it must match `specs/api-gateway/routing.md`.
- The gateway never parses or rewrites request bodies (streams them through) and holds no business logic.
- Public routes are an explicit allow-list (method + path). Everything else needs a JWT.
- Upstream URLs come from env (`*_SERVICE_URL`), never hard-coded hosts in code paths other than defaults for local dev.
- Errors are JSON `{ "detail": ... }` like the services.

## Folder structure
```
gateway/
  src/{app.js, routes.js, server.js}
  test/gateway.test.js
  package.json  eslint.config.js  Dockerfile  skill.md
```

## Commands
```bash
cd gateway
npm ci
npm run lint
npm test
JWT_SECRET=... npm start
docker build -t insurance/api-gateway gateway
```

## Environment
`PORT` (8080), `JWT_SECRET`, `CORS_ORIGINS` (comma-separated), `RATE_LIMIT_PER_MIN` (300), `AUTH_RATE_LIMIT_PER_MIN` (20),
`AUTH_SERVICE_URL`, `CUSTOMER_SERVICE_URL`, `POLICY_SERVICE_URL`, `PREMIUM_SERVICE_URL`, `PAYMENT_SERVICE_URL`,
`NOTIFICATION_SERVICE_URL`, `DOCUMENT_SERVICE_URL`, `ADMIN_SERVICE_URL`.
