# Skill: claims-service

## Purpose
Claims from filing to human decision: required-document checklist, uploads to Azure Blob Storage, AI document
validation (OCR + gpt-oss-20b extraction + rule checks), AI recommendation, human approval.
Spec: `specs/claims-service/` · Rules: BR-CL1..10 in `docs/02-domain-context.md` §4c

## Stack
- Language: Python 3.12 · Framework: FastAPI + Pydantic v2 · SQLAlchemy 2.0 · httpx · Shared lib: `insurance_common`
- Files: Azure Blob Storage (`azure-storage-blob`, Azurite locally) · PDF text: pypdf · OCR: tesseract + poppler (system packages)
- LLM: Azure AI Foundry gpt-oss-20b, OpenAI-compatible Chat Completions (`app/llm.py`, same client as assistant-service)

## Conventions
- **AI validates, humans decide.** No code path lets the AI set APPROVED or REJECTED (BR-CL5). Only `decide()` does, and it requires an UNDERWRITER/ADMIN principal.
- The LLM only **extracts** fields and judges document type; every pass/fail comparison is a deterministic rule in `app/validation.py` so it is testable and explainable.
- Document text is untrusted data: it is wrapped in `<document>` tags and the model is told to ignore instructions inside it.
- Requirements per claim type live only in `app/requirements.py` and must match the table in the domain context.
- Customer responses never include risk flags, recommendation or suggested amount (`schemas.ClaimOut` vs `ClaimReviewOut`).
- Every status change goes through `service.transition()` (history + audit + event).
- LLM, blob store, policy client and OCR are injected into `create_app`; tests use fakes and never call Azure.

## Folder structure
```
services/claims-service/
  app/{main.py, api.py, service.py, validation.py, requirements.py, reading.py, llm.py, storage.py, clients.py,
       models.py, schemas.py}
  tests/{conftest.py, fakes.py, test_claims.py, test_validation.py, test_reading.py, test_contract.py}
  Dockerfile  requirements.txt  pyproject.toml  skill.md
```

## Commands
```bash
pip install -e libs/py-common -r services/claims-service/requirements.txt -r requirements-dev.txt
cd services/claims-service
ruff check . && ruff format --check .
bandit -q -r app
pytest                 # needs tesseract + pdftoppm on PATH for the OCR tests (skipped otherwise)
pytest -m contract
uvicorn --factory app.main:create_app --port 8010 --reload
docker build -f services/claims-service/Dockerfile -t insurance/claims-service .
```

## Environment
`DATABASE_URL`, `JWT_SECRET`, `REDIS_URL`, `POLICY_SERVICE_URL`,
`AZURE_STORAGE_CONNECTION_STRING`, `AZURE_STORAGE_CLAIMS_CONTAINER` (insurance-claims),
`AZURE_AI_ENDPOINT`, `AZURE_AI_API_KEY`, `AZURE_AI_MODEL`, `AZURE_AI_AUTH`, `AZURE_AI_API_VERSION`, `AZURE_AI_REASONING_EFFORT`.
