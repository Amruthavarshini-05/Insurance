# Skill: auth-service

## Purpose
Authentication and identity: registration, login, JWT issuing, roles, staff accounts.
Spec: `specs/auth-service/` · Rules: `docs/02-domain-context.md` · Guardrails: `docs/03-harness.md`

## Stack
- Language: Python 3.12
- Framework: FastAPI + Pydantic v2, SQLAlchemy 2.0, PyJWT
- Shared lib: `libs/py-common` (`insurance_common`) for auth, audit, events, contract checks
- Password hashing: stdlib `hashlib.scrypt` (no custom crypto)

## Conventions
- App factory `create_app(database_url=None, bus=None)`; run with `uvicorn --factory app.main:create_app`.
- Layers: `api.py` (HTTP only) → `service.py` (business rules) → `models.py` (SQLAlchemy). `schemas.py` holds request/response models.
- Write models use `extra="forbid"`. Every route has `response_model` and declared roles.
- Never log or return passwords or hashes. Login errors are generic.
- Audit every register/login/create-user via `insurance_common.audit.audit`.
- Names: snake_case; endpoints exactly as in the OpenAPI spec.

## Folder structure
```
services/auth-service/
  app/{main.py, api.py, service.py, models.py, schemas.py, security.py}
  tests/{conftest.py, test_api.py, test_security.py, test_contract.py}
  Dockerfile  requirements.txt  pyproject.toml  skill.md
```

## Commands (run from repo root)
```bash
pip install -e libs/py-common -r services/auth-service/requirements.txt -r requirements-dev.txt
cd services/auth-service
ruff check . && ruff format --check .      # lint
bandit -q -r app                            # security lint
pytest                                      # unit + integration + contract
pytest -m contract                          # contract tests only
uvicorn --factory app.main:create_app --port 8001 --reload   # run locally (needs JWT_SECRET)
docker build -f services/auth-service/Dockerfile -t insurance/auth-service .   # from repo root
```

## Environment
`DATABASE_URL`, `JWT_SECRET` (≥32 chars), `REDIS_URL`, `TOKEN_TTL_SECONDS` (default 3600), `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`.
