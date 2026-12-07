# 05 — Model selection per task (Murali's suggestion)

Pick the model by task, not one model for everything:

| Task | Model | API model id | Why |
|------|-------|--------------|-----|
| Architecture, service boundaries, OpenAPI specs, data models, acceptance criteria, security review | Claude Opus 5.5 | `claude-opus-5-5` | Deepest reasoning; mistakes here are the most expensive to fix later |
| Code generation from approved specs, tests, refactors, CI fixes | Claude Sonnet 5.5 | `claude-sonnet-5-5` | Strong coding at lower cost/latency, works from a precise spec |
| Notification templates, document templates, README/changelog text, commit messages, log summarisation | Claude Haiku 5.5 | `claude-haiku-5-5` | Lightweight, high-volume text work |

These are wired up as Claude Code subagents in `.claude/agents/`:

- `spec-architect.md` → `model: opus`
- `service-coder.md` → `model: sonnet`
- `docs-writer.md` → `model: haiku`

Escalation rule: if Sonnet or Haiku hits an ambiguity in a spec, it stops and hands back to
the spec-architect (Opus) or asks the human. It never fills the gap itself.

## Runtime models (inside the product)

| Job | Model | Where it runs | Config |
|-----|-------|---------------|--------|
| RAG answers | **gpt-oss-20b** | Azure AI Foundry deployment (`azureml://registries/azureml-openai-oss/models/gpt-oss-20b/versions/11`) | `AZURE_AI_ENDPOINT`, `AZURE_AI_API_KEY`, `AZURE_AI_MODEL`, `AZURE_AI_REASONING_EFFORT=low` |
| Embeddings | BAAI/bge-small-en-v1.5 (384 dims) | inside document-service (baked into the image) | `EMBEDDINGS=local` |
| Embeddings (optional) | an Azure embeddings deployment, e.g. text-embedding-3-small | Azure AI Foundry | `EMBEDDINGS=azure`, `AZURE_EMBEDDINGS_*` |

gpt-oss-20b is a reasoning model: the client strips any reasoning text before the answer reaches the user, and
`reasoning_effort=low` keeps latency and token cost down for short grounded answers.
