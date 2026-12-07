# 03 — Harness engineering: guardrails for every service

Machine-readable version: `harness/guardrails.yaml`. CI enforces everything marked **CI**.

## 1. Guardians (prevent bad input/output and leaked secrets)

| Guardian | How it is enforced | Where |
|----------|--------------------|-------|
| Input validation | Pydantic models with bounds/patterns (Python), zod schemas (Node). Unknown fields rejected (`extra="forbid"`) on write models | every service |
| Business validation | Rule IDs from `docs/02-domain-context.md` checked in service layer, 409/422 with clear `detail` | every service |
| Output validation | `response_model` on every FastAPI route (no field leakage, e.g. `password_hash` can never be serialised). Generic 500 handler never leaks stack traces | Python services |
| Document output guard | Generated documents are validated against a per-type JSON schema and required section list **before** they are stored | document-service |
| RAG access guard | Chunks are filtered by owner before ranking (BR-D3) | document-service |
| No secrets in code | `JWT_SECRET`, DB passwords etc. only from env. Startup fails if `JWT_SECRET` < 32 chars. gitleaks (pre-commit + **CI**), plus `harness/check_secrets.py` | repo |
| PII/secret redaction | Audit logger masks password, token, payment_token, card fields | py-common, notification |
| Edge protection | Gateway: JWT check, rate limiting, `/internal` blocked, body size 1 MB, helmet headers | gateway |

### RAG guardians
| Guardian | Where |
|----------|-------|
| Upload input guard: type allow-list (.pdf .md .txt), PDF magic bytes, 10 MB cap, control characters and template markers removed | document-service `app/ingest.py` |
| Free-form document guard: metadata schema, PUBLIC only, no empty sections | document-service `app/guard.py` |
| Retrieval with the caller's own token; access filter before ranking | assistant-service `app/retrieval.py`, document-service `/rag/search` |
| Relevance threshold: no relevant passage → no model call (BR-RAG3) | assistant-service `app/guards.py` |
| Prompt-injection containment: sources HTML-escaped inside `<source>` tags, declared as data; suspicious questions flagged in the audit | assistant-service `app/prompt.py`, `app/guards.py` |
| Output guard: reasoning text stripped, invalid citations removed, uncited answers replaced by the not-found text | assistant-service `app/llm.py`, `app/guards.py` |
| Cost guard: per-user 20 asks/min in the service, 30/min per IP at the gateway, `AZURE_AI_MAX_TOKENS` | assistant-service, gateway |

## 2. Verification

| Check | Command (per service) | CI |
|-------|----------------------|----|
| Lint (Python) | `ruff check . && ruff format --check .` | ✅ |
| Security lint (Python) | `bandit -q -r app` | ✅ |
| Lint (Node / web) | `npm run lint` | ✅ |
| Type check (web) | `npm run typecheck` | ✅ |
| Unit tests | `pytest -m "not contract"` / `npm test` | ✅ |
| Integration tests | API + real DB (SQLite in CI, Postgres in compose) + in-memory event bus, inside each service's `tests/` | ✅ |
| Contract tests | `tests/test_contract.py`: implemented routes == OpenAPI operations, and responses validate against the spec schemas | ✅ |
| Spec lint | `npx @redocly/cli lint specs/*/openapi.yaml` | ✅ |
| End-to-end smoke | `python scripts/smoke_test.py` against `docker compose up` (full buy-a-policy flow through the gateway) | ✅ |
| Coverage gate | `pytest --cov=app --cov-fail-under=80` | ✅ |
| RAG quality gate | `python harness/rag_eval/run_eval.py --min-hit-rate 0.9`: hit rate @5, off-topic refusals, access leaks (must be 0) over `harness/rag_eval/questions.yaml` | ✅ |
| RAG end-to-end | smoke test asks the assistant through the gateway (CI uses `docker-compose.ci.yml` with `scripts/mock_llm.py`, so no Azure secret is needed) | ✅ |

## 3. Governance

| Control | Implementation |
|---------|----------------|
| Audit logging | JSON audit line per request + per business action (`audit()`), shipped to an append-only store |
| Role-based access | `require_roles(...)` on every endpoint; role matrix in each `specs/<svc>/acceptance.md` |
| Spec approval checkpoint | `docs/approvals/SPEC_APPROVAL.md`; `harness/check_spec_approval.py` fails production deploys while any spec is `DRAFT` |
| Review before merge | `CODEOWNERS` (architect owns `specs/` and `docs/`), PR template checklist, branch protection: 1 approval (2 for `specs/`, `deploy/`, `libs/`), all CI checks green, no direct pushes to `main` |
| Deploy approval | GitHub Environments: `staging` auto, `production` requires manual reviewer approval |
| Change traceability | Commits reference a rule ID or acceptance criterion (`AC-POL-03`) |

## 4. Known demo shortcuts (fix before production)

- Events are published after the DB commit; a crash between the two loses the event → use a **transactional outbox**.
- `create_all` instead of versioned migrations → use **Alembic**.
- HS256 shared secret → **RS256 + JWKS**, per-service credentials, mTLS.
- Mock payment provider → real PSP with webhook signature verification.
- Vectors are scored in the service (fine to ~100k chunks) → move to pgvector + HNSW at larger scale.
- The assistant's rate limiter is per process → move counters to Redis when running several replicas.
- `run_eval.py` uses lexical hash embeddings in CI; run it with `--embeddings local` before changing the embedding model.
