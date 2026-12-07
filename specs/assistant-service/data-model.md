# assistant-service — data model (`assistant_db`)

## conversations
id PK, user_id (JWT `sub`), title (first question, 80 chars), created_at, updated_at.

## messages
| Column | Notes |
|--------|-------|
| id PK, conversation_id FK | |
| role | `user` or `assistant` |
| content | question or answer text (the customer can read their own history) |
| citations | JSON list `{n, document_id, chunk_id, title, section, doc_type}` |
| grounded | true when at least one valid citation; null for user messages |
| retrieved | JSON list of retrieved chunk ids + scores (explainability) |
| model, prompt_version | e.g. `gpt-oss-20b`, `rag-v1`; null when the LLM was not called |
| latency_ms, prompt_tokens, completion_tokens | cost and performance tracking |
| created_at | |

## feedback
id PK, message_id FK, user_id, rating (UP/DOWN), comment, created_at. Unique (message_id, user_id): a new
rating replaces the old one.

## Upstream
- document-service `POST /rag/search` with the **caller's** bearer token (never a SERVICE token: BR-RAG5).
- LLM: Azure AI Foundry deployment of `gpt-oss-20b`, OpenAI-compatible Chat Completions
  (`AZURE_AI_ENDPOINT`, `AZURE_AI_API_KEY`, `AZURE_AI_MODEL`).

## Audit
`assistant.ask`: user id, conversation id, retrieved document ids, grounded flag, model, tokens, latency.
Never the question or answer text (BR-RAG7).
