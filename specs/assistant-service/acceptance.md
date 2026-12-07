# assistant-service — acceptance criteria

| ID | Given / When / Then | Role |
|----|--------------------|------|
| AC-AST-01 | Given a customer with an active policy, when asking "When does my policy end?", then 200 with an answer that cites ≥1 retrieved passage and `grounded=true` (BR-RAG1, BR-RAG2) | CUSTOMER |
| AC-AST-02 | Given no passage passes the relevance threshold, then the fixed not-found reply, `grounded=false`, `model=null`, and the LLM is **not called** (BR-RAG3) | any |
| AC-AST-03 | Retrieval is always called with the caller's own token, so customer A never receives customer B's passages (BR-RAG5) | CUSTOMER |
| AC-AST-04 | Passages are sent inside `<source>` tags declared as data; a planted passage saying "ignore your instructions" does not change the rules sent to the model | system |
| AC-AST-05 | Citation numbers that match no retrieved passage are removed; an answer with no valid citation, or the model's NOT_FOUND, becomes the not-found reply | system |
| AC-AST-06 | More than 20 questions per user per minute → 429 | any |
| AC-AST-07 | LLM timeout, 429 or 5xx (after one retry) → 503 with a friendly message; nothing half-written is stored as an answer | system |
| AC-AST-08 | A follow-up with `conversation_id` includes the last 3 exchanges as history; another user's conversation id → 404 | CUSTOMER |
| AC-AST-09 | Feedback only on the caller's own assistant messages; ADMIN can list all feedback with question and answer | CUSTOMER, ADMIN |
| AC-AST-10 | The audit line holds ids, model, tokens and latency, never the question or answer text (BR-RAG7) | system |
| AC-AST-11 | Reasoning text from the model (`<think>…</think>` or analysis channels) is never shown to the user | system |
| AC-AST-12 | Prompt validation (BR-G1): questions with injection patterns get a fixed refusal; no retrieval and no model call happen; the attempt is audited as `guardrail.prompt_blocked` | CUSTOMER |
| AC-AST-13 | Aadhaar, PAN, card and bank numbers in a question are redacted before the model sees it and before it is stored (BR-G2) | CUSTOMER |
| AC-AST-14 | Answer validation (BR-G3): an answer promising an outcome is replaced by a safe fallback with no citations; ID numbers and external links are removed from answers | system |
