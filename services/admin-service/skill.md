# Skill: admin-service

## Purpose
Back-office workflows: underwriting review, admin notifications (campaigns), reporting and a governance event view.
Owns reviews, campaigns and an event-log read model only. Policy state stays in policy-service; premium rules stay in premium-service.
Spec: `specs/admin-service/`

## Stack
- Language: Python 3.12 · Framework: FastAPI + Pydantic v2 · SQLAlchemy 2.0 · httpx · Shared lib: `insurance_common`

## Conventions
- Every endpoint requires ADMIN or UNDERWRITER (see the role column in `acceptance.md`); campaigns and the event view are ADMIN only.
- Calls to other services use SERVICE tokens via injected clients (`app/clients.py`) and pass `decided_by`/`sent_by` = the human reviewer, so the audit trail names a person, not a service.
- Validate business rules (BR-P3 reason length) locally before calling upstream.
- Upstream 404/409/422 are passed through with their message; 5xx → 503.
- The event log insert is idempotent on `event_id`. Reports are derived only from the event log (no cross-service DB access).

## Folder structure
```
services/admin-service/
  app/{main.py, api.py, clients.py, reports.py, models.py, schemas.py}
  tests/{conftest.py, test_api.py, test_reports.py, test_contract.py}
  Dockerfile  requirements.txt  pyproject.toml  skill.md
```

## Commands
```bash
pip install -e libs/py-common -r services/admin-service/requirements.txt -r requirements-dev.txt
cd services/admin-service
ruff check . && ruff format --check .
bandit -q -r app
pytest
pytest -m contract
uvicorn --factory app.main:create_app --port 8008 --reload
docker build -f services/admin-service/Dockerfile -t insurance/admin-service .
```

## Environment
`DATABASE_URL`, `JWT_SECRET`, `REDIS_URL`, `POLICY_SERVICE_URL`, `NOTIFICATION_SERVICE_URL`.
