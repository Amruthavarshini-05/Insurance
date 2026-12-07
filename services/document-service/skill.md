# Skill: document-service (Document / RAG)

## Purpose
Generates all customer-facing documents in one structured, retrievable format and serves access-controlled RAG retrieval.
Spec: `specs/document-service/` (the data-model file defines the document format — treat it as a contract) · Rules BR-D1..D3

## Stack
- Language: Python 3.12 · Framework: FastAPI + Pydantic v2 · SQLAlchemy 2.0
- Templates: Jinja2 (`app/templates/*.md.j2`, `StrictUndefined`) · Validation: jsonschema · Retrieval: BM25 (pure Python) behind a `Retriever` interface

## Conventions
- One template per `doc_type`. Section headings in templates must match `REQUIRED_SECTIONS` in `app/doctypes.py` exactly and in order.
- Every document passes `guard.validate_document()` (metadata JSON schema, sections, no `{{`/`}}` left) before it is stored. Failing documents raise, so the event goes to the DLQ.
- Front matter is produced with `yaml.safe_dump`, never by string concatenation.
- Chunk = one `##` section, prefixed with a context header (title, doc type, policy/quote number, section) so chunks stand alone in a vector store.
- Access filter is applied **before** ranking. Never rank then filter.
- Templates are short and factual: only data from the event. No invented coverage terms or exclusions (ask instead — see domain context §6).
- Template wording is lightweight text work → `docs-writer` subagent (Haiku); retrieval/guard logic → `service-coder` (Sonnet).

## Folder structure
```
services/document-service/
  app/{main.py, api.py, generator.py, guard.py, doctypes.py, chunking.py, retrieval.py, formatting.py,
       clients.py, models.py, schemas.py}
  app/templates/{quote,approval_notice,rejection_notice,payment_receipt,policy_schedule,product_terms}.md.j2
  tests/{conftest.py, test_generation.py, test_guard.py, test_rag.py, test_contract.py}
  Dockerfile  requirements.txt  pyproject.toml  skill.md
```

## Commands
```bash
pip install -e libs/py-common -r services/document-service/requirements.txt -r requirements-dev.txt
cd services/document-service
ruff check . && ruff format --check .
bandit -q -r app
pytest
pytest -m contract
uvicorn --factory app.main:create_app --port 8007 --reload
docker build -f services/document-service/Dockerfile -t insurance/document-service .
```

## Environment
`DATABASE_URL`, `JWT_SECRET`, `REDIS_URL`, `PREMIUM_SERVICE_URL` (product catalog for PRODUCT_TERMS), `TENANT_ID` (acme-insurance).
