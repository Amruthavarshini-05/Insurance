# Skill: customer-service

## Purpose
Owns customer profiles (PII): identity details, contact data, date of birth, smoker status, occupation class,
and **KYC**: ID-document upload and verification (pattern + keyword matching, AI extraction, staff review).
Spec: `specs/customer-service/` · Rules BR-C1..C3, BR-K1..K9 (§4d), guardrails BR-G4/G5 in `docs/02-domain-context.md`

## Stack
- Language: Python 3.12 · Framework: FastAPI + Pydantic v2 · ORM: SQLAlchemy 2.0 · Shared lib: `insurance_common`

## Conventions
- App factory `create_app(database_url=None, bus=None, blobs=None, llm=None)`.
- KYC rules live in `app/kyc.py` (pure functions, no database); the workflow in `app/kyc_service.py`.
- Never store a full ID number or the OCR text: `mask_id()` + `number_hash()` only (BR-K7).
- The model only extracts; its JSON goes through `insurance_common.guardrails.validate_llm_json` and its ID number
  must equal the pattern match, otherwise it is ignored (BR-K5). Status is decided by rules or a person.
- Record access through `insurance_common.access.authorize(p, "kyc", action, owner_id)`.
- `app/llm.py` and `app/reading.py` are copies shared with other services; `harness/check_context.py` fails if they drift.
- Customers act only on `/customers/me`; the user id always comes from the JWT `sub`, never from the body.
- Email comes from the JWT (`email` claim), not from the request.
- `age` is derived, never stored. DOB is immutable after creation.
- PII must never appear in logs (audit records carry ids only).
- `/internal/*` routes accept only SERVICE (and staff) tokens and are blocked at the gateway.

## Folder structure
```
services/customer-service/
  app/{main.py, api.py, models.py, schemas.py, kyc.py, kyc_service.py, reading.py, llm.py, storage.py}
  tests/{conftest.py, fakes.py, test_api.py, test_contract.py, test_kyc.py, test_kyc_ocr.py}
  Dockerfile  requirements.txt  pyproject.toml  skill.md
```

## Commands
```bash
pip install -e libs/py-common -r services/customer-service/requirements.txt -r requirements-dev.txt
cd services/customer-service
ruff check . && ruff format --check .
bandit -q -r app
pytest                 # all tests
pytest -m contract     # contract tests
uvicorn --factory app.main:create_app --port 8002 --reload
docker build -f services/customer-service/Dockerfile -t insurance/customer-service .
```

## Environment
`DATABASE_URL`, `JWT_SECRET`, `REDIS_URL`, `BUSINESS_TZ` (default Asia/Kolkata),
`AZURE_STORAGE_CONNECTION_STRING`, `AZURE_STORAGE_KYC_CONTAINER` (default `insurance-kyc`), `KYC_HASH_KEY`,
`AZURE_AI_ENDPOINT`, `AZURE_AI_API_KEY`, `AZURE_AI_MODEL` (empty = rules only, uncertain documents go to a person).
OCR needs `tesseract-ocr` and `poppler-utils` (installed in the Docker image).
