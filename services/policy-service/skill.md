# Skill: policy-service

## Purpose
Owns quotes and the policy lifecycle state machine (`docs/02-domain-context.md` §5).
Spec: `specs/policy-service/` · Rules: BR-Q1..Q4, BR-P1..P4

## Stack
- Language: Python 3.12 · Framework: FastAPI + Pydantic v2 · SQLAlchemy 2.0 · httpx for upstream calls · Shared lib: `insurance_common`

## Conventions
- All state transitions go through `service.transition()`, which validates the allowed transition, writes `policy_status_history`, audits, and publishes the event. Never set `policy.status` anywhere else.
- Upstream calls use `insurance_common.http.ServiceClient` (SERVICE token, 5 s timeout). Clients are injected into `create_app` so tests can use fakes.
- Quotes freeze the premium breakdown and rule version (BR-Q3). Never re-price an existing quote.
- Ownership checks: a CUSTOMER can only see rows where `customer_user_id == principal.sub`; others get 404 (not 403, to avoid leaking existence).
- Event handlers are idempotent (check current status before acting).

## Folder structure
```
services/policy-service/
  app/{main.py, api.py, service.py, clients.py, events.py, models.py, schemas.py}
  tests/{conftest.py, fakes.py, test_quotes.py, test_policies.py, test_contract.py}
  Dockerfile  requirements.txt  pyproject.toml  skill.md
```

## Commands
```bash
pip install -e libs/py-common -r services/policy-service/requirements.txt -r requirements-dev.txt
cd services/policy-service
ruff check . && ruff format --check .
bandit -q -r app
pytest
pytest -m contract
uvicorn --factory app.main:create_app --port 8003 --reload
docker build -f services/policy-service/Dockerfile -t insurance/policy-service .
```

## Environment
`DATABASE_URL`, `JWT_SECRET`, `REDIS_URL`, `CUSTOMER_SERVICE_URL`, `PREMIUM_SERVICE_URL`, `QUOTE_VALIDITY_DAYS` (30), `BUSINESS_TZ`.
