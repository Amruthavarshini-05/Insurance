PY_SERVICES := auth-service customer-service policy-service premium-service payment-service document-service admin-service assistant-service claims-service
NODE_PROJECTS := gateway services/notification-service web
VENV ?= .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

.PHONY: help env setup up down logs ps smoke test test-python test-node lint guard verify clean

help:
	@echo "make env      - generate .env with random secrets"
	@echo "make up       - build and start the whole platform with Docker Compose"
	@echo "make smoke    - run the end-to-end smoke test against the running stack"
	@echo "make setup    - local dev deps (Python venv + npm ci)"
	@echo "make verify   - guard + lint + all tests (what CI runs)"
	@echo "make down     - stop the stack (add -v to docker compose down to wipe data)"

env:
	python3 scripts/generate_env.py

up: env
	docker compose up --build -d
	@echo "Web: http://localhost:3000  Gateway: http://localhost:8080  Mail: http://localhost:8025"

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

ps:
	docker compose ps

smoke:
	python3 scripts/smoke_test.py

setup:
	python3 -m venv $(VENV)
	$(PIP) install -q -e libs/py-common -r requirements-dev.txt $(foreach s,$(PY_SERVICES),-r services/$(s)/requirements.txt)
	$(foreach p,$(NODE_PROJECTS),(cd $(p) && npm ci) &&) true

test: test-python test-node

test-python:
	$(foreach s,$(PY_SERVICES),(cd services/$(s) && ../../$(VENV)/bin/pytest -q --cov=app --cov-fail-under=80) &&) true

test-node:
	$(foreach p,$(NODE_PROJECTS),(cd $(p) && npm test) &&) true

lint:
	cd libs/py-common && ../../$(VENV)/bin/ruff check . && ../../$(VENV)/bin/ruff format --check .
	cd libs/py-common && ../../$(VENV)/bin/python -m pytest -q tests
	$(foreach s,$(PY_SERVICES),(cd services/$(s) && ../../$(VENV)/bin/ruff check . && ../../$(VENV)/bin/ruff format --check . && ../../$(VENV)/bin/bandit -q -r app) &&) true
	$(foreach p,$(NODE_PROJECTS),(cd $(p) && npm run lint) &&) true
	cd web && npm run typecheck

guard:
	python3 harness/check_secrets.py
	python3 harness/check_context.py
	python3 harness/check_spec_approval.py

verify: guard lint test

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
	find . -name "*.db" -not -path "./node_modules/*" -delete
