# Agent context (read first)

You are working on a **microservices** insurance platform. Follow spec-driven development.

## Context loading order (always, before generating anything)
1. `docs/02-domain-context.md` — insurance terms, premium formula, business rules (`BR-*`).
2. `docs/01-architecture.md` and `docs/04-events.md` — service boundaries, data ownership, events.
3. `docs/03-harness.md` — guardrails every change must satisfy.
4. The target service's `skill.md` (e.g. `services/policy-service/skill.md`).
5. The target service's spec: `specs/<service>/openapi.yaml`, `data-model.md`, `acceptance.md`.

## Hard rules
- Specs first. Change `specs/<service>/openapi.yaml` before code; code must match it (contract tests enforce this).
- No code generation for a service whose spec is not `APPROVED` in `docs/approvals/SPEC_APPROVAL.md`, unless the human explicitly overrides.
- **Do not guess.** If a rule, formula, field or behaviour is not in the domain context or spec, stop and ask the human. Add the question to `docs/02-domain-context.md` §6.
- A service never reads another service's database. Use its API or events.
- Never put secrets, keys or real customer data in code, tests, fixtures or logs.
- Every endpoint declares its roles; every state change writes an audit record.
- Use the model routing in `docs/05-model-routing.md` (subagents in `.claude/agents/`).

## Repo map
```
docs/            architecture, domain context, harness, events, model routing, approvals
specs/<svc>/     openapi.yaml, data-model.md, acceptance.md   (source of truth)
services/<svc>/  skill.md + code + tests + Dockerfile
gateway/         API gateway (Node)        web/  React UI (TypeScript)
libs/py-common/  shared Python guardrails (auth, audit, events, contract tests)
harness/         guardrails.yaml + check scripts
deploy/          docker compose, k8s (kustomize), env configs, db init
```
