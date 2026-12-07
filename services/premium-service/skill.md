# Skill: premium-service

## Purpose
Pricing engine: product catalog, admin-configurable and versioned premium rules, explainable calculations.
Spec: `specs/premium-service/` · Formula: `docs/02-domain-context.md` §3 (do not change it without a spec change)

## Stack
- Language: Python 3.12 · Framework: FastAPI + Pydantic v2 · SQLAlchemy 2.0 · Shared lib: `insurance_common`

## Conventions
- **Money is `Decimal`**, never float. Round every intermediate value with `insurance_common.timeutil.money` (2 dp, ROUND_HALF_UP). JSON output = strings.
- The formula lives only in `app/pricing.py` as a pure function with no I/O; it is unit-tested against the worked examples in the acceptance criteria.
- Rule documents are validated in `schemas.PremiumRuleInput` (bands contiguous, non-overlapping, bounds sane).
- Every rule update: new version + history row + audit record + `premium.rules.updated` event.
- Seed data in `app/seed.py` mirrors the domain context table exactly.

## Folder structure
```
services/premium-service/
  app/{main.py, api.py, pricing.py, schemas.py, models.py, seed.py}
  tests/{conftest.py, test_pricing.py, test_api.py, test_contract.py}
  Dockerfile  requirements.txt  pyproject.toml  skill.md
```

## Commands
```bash
pip install -e libs/py-common -r services/premium-service/requirements.txt -r requirements-dev.txt
cd services/premium-service
ruff check . && ruff format --check .
bandit -q -r app
pytest                 # pricing unit tests + API integration + contract
pytest tests/test_pricing.py -q
uvicorn --factory app.main:create_app --port 8004 --reload
docker build -f services/premium-service/Dockerfile -t insurance/premium-service .
```

## Environment
`DATABASE_URL`, `JWT_SECRET`, `REDIS_URL`.
