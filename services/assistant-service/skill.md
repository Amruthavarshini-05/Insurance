# Skill: assistant-service (RAG generation)

## Purpose
Answers questions from retrieved passages with citations, using gpt-oss-20b on Azure AI Foundry.
Spec: `specs/assistant-service/` · Rules: BR-RAG1..7 in `docs/02-domain-context.md` · Retrieval: document-service `/rag/search`

## Stack
- Language: Python 3.12 · Framework: FastAPI + Pydantic v2 · SQLAlchemy 2.0 · httpx · Shared lib: `insurance_common`
- LLM: Azure AI Foundry, OpenAI-compatible Chat Completions over plain httpx (no vendor SDK lock-in)

## Conventions
- **Retrieval always forwards the caller's own bearer token.** Never a SERVICE token: that would bypass BR-D3.
- The prompt lives only in `app/prompt.py` with a `PROMPT_VERSION`; change the version whenever the wording changes (stored on every answer).
- Retrieved text is untrusted data: it goes inside `<source n="…">` tags, never into the system message.
- `app/guards.py` owns input and output checks: question cleaning, rate limit, citation validation, reasoning-text stripping. The not-found reply is a constant.
- No relevant passages → do **not** call the LLM.
- LLM and retriever are injected into `create_app(...)`; tests use `FakeLLM` / `FakeRetriever` and never touch the network.
- Audit lines hold ids, model, tokens and latency, never question/answer text.
- Secrets (`AZURE_AI_API_KEY`) come only from the environment / secret manager.

## Folder structure
```
services/assistant-service/
  app/{main.py, api.py, service.py, llm.py, prompt.py, guards.py, retrieval.py, ratelimit.py, models.py, schemas.py}
  tests/{conftest.py, fakes.py, test_ask.py, test_llm.py, test_guards.py, test_contract.py}
  Dockerfile  requirements.txt  pyproject.toml  skill.md
```

## Commands
```bash
pip install -e libs/py-common -r services/assistant-service/requirements.txt -r requirements-dev.txt
cd services/assistant-service
ruff check . && ruff format --check .
bandit -q -r app
pytest
pytest -m contract
uvicorn --factory app.main:create_app --port 8009 --reload
docker build -f services/assistant-service/Dockerfile -t insurance/assistant-service .
```

## Environment
`DATABASE_URL`, `JWT_SECRET`, `DOCUMENT_SERVICE_URL`,
`AZURE_AI_ENDPOINT` (deployment Target URI), `AZURE_AI_API_KEY`, `AZURE_AI_MODEL` (default `gpt-oss-20b`),
`AZURE_AI_AUTH` (`auto` | `api-key` | `bearer`), `AZURE_AI_API_VERSION` (only for `*.openai.azure.com/openai/deployments/...` URIs),
`AZURE_AI_MAX_TOKENS` (1500), `AZURE_AI_REASONING_EFFORT` (optional: low/medium/high),
`RAG_TOP_K` (6), `RAG_MIN_VECTOR_SCORE` (0.55), `ASSISTANT_RATE_LIMIT_PER_MIN` (20).
