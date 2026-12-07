# 06 — RAG implementation: what changed and where

| Area | Files |
|------|-------|
| Specs (spec first) | `specs/assistant-service/*` (new), `specs/document-service/openapi.yaml` (v2: upload, file download, hybrid search, POLICY_WORDING), `specs/api-gateway/routing.md` |
| Business rules | `docs/02-domain-context.md` §4b BR-RAG1..7 |
| Azure Blob Storage | `services/document-service/app/storage.py` (Azure + in-memory), `app/generator.py` (every document written to Blob), `app/migrate.py` (v1 rows moved into Blob) |
| Uploads | `services/document-service/app/ingest.py`, `POST /documents/upload`, `GET /documents/{id}/file` in `app/api.py` |
| Embeddings | `services/document-service/app/embeddings.py` (local fastembed, Azure, hash), `reindex_stale()` in `app/generator.py` |
| Hybrid retrieval | `services/document-service/app/retrieval.py` (BM25 + stemming, vector cosine, Reciprocal Rank Fusion) |
| Generation | `services/assistant-service/` (new): `app/llm.py` (Azure AI Foundry gpt-oss-20b client), `app/prompt.py`, `app/guards.py`, `app/service.py` |
| Gateway | `gateway/src/routes.js` (`/api/assistant`), `gateway/src/app.js` (assistant rate limit, 11 MB uploads) |
| Web | `web/src/pages/AssistantPanel.tsx` (Ask Acme), `web/src/pages/KnowledgePanel.tsx` (uploads + feedback), `web/src/styles.css` (redesign), IBM Plex fonts |
| Deployment | `docker-compose.yml` (db-init, Azurite, assistant-service), `docker-compose.ci.yml` + `scripts/mock_llm.py`, `deploy/postgres/ensure-databases.sh`, `deploy/k8s/*` (assistant + secrets), `scripts/generate_env.py` (adds settings to an existing .env) |
| Harness | `harness/rag_eval/` (quality gate), `harness/guardrails.yaml`, CI jobs `rag-eval` and mock-LLM e2e, `docs/03-harness.md` RAG guardians |
