# Skill: payment-service

## Purpose
Collects the first annual premium for APPROVED policies through a PSP (mock here). Rules BR-PAY1..4.
Spec: `specs/payment-service/`

## Stack
- Language: Python 3.12 · Framework: FastAPI + Pydantic v2 · SQLAlchemy 2.0 · httpx · Shared lib: `insurance_common`

## Conventions
- **PCI scope minimisation**: never accept, log or store card numbers/CVV. Only PSP tokens; the token is never persisted.
- The amount is always read from policy-service; request models forbid an `amount` field.
- `Idempotency-Key` header is mandatory. Replays return the original payment with 200.
- PSP access goes through the `PaymentProvider` interface (`app/provider.py`). `MockProvider` declines tokens starting `tok_fail`. A real PSP adapter must verify webhook signatures.
- Money as decimal strings with 2 dp.

## Folder structure
```
services/payment-service/
  app/{main.py, api.py, service.py, provider.py, clients.py, models.py, schemas.py}
  tests/{conftest.py, test_api.py, test_contract.py}
  Dockerfile  requirements.txt  pyproject.toml  skill.md
```

## Commands
```bash
pip install -e libs/py-common -r services/payment-service/requirements.txt -r requirements-dev.txt
cd services/payment-service
ruff check . && ruff format --check .
bandit -q -r app
pytest
pytest -m contract
uvicorn --factory app.main:create_app --port 8005 --reload
docker build -f services/payment-service/Dockerfile -t insurance/payment-service .
```

## Environment
`DATABASE_URL`, `JWT_SECRET`, `REDIS_URL`, `POLICY_SERVICE_URL`, `PAYMENT_PROVIDER` (`mock`).
