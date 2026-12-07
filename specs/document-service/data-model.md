# document-service — data model and document format (`document_db`)

## Document format (BR-D2) — the RAG contract

Every document is Markdown with YAML front matter:

```markdown
---
doc_id: 3f2c...
doc_type: POLICY_SCHEDULE
schema_version: '1.0'
tenant_id: acme-insurance
title: Policy Schedule POL-2026-1A2B3C4D
language: en-IN
visibility: PRIVATE            # PUBLIC only for PRODUCT_TERMS
customer_user_id: 9c1e...      # null for PUBLIC
product_code: TERM_LIFE
policy_number: POL-2026-1A2B3C4D
quote_id: null
version: 1
generated_at: '2026-12-01T09:00:00+00:00'
source_event_id: ab12...
source_event_type: policy.activated
---
# Policy Schedule POL-2026-1A2B3C4D

## Summary
...
```

### Fixed sections per type (order matters; checked by the output guard)
| doc_type | Trigger event | Sections |
|----------|---------------|----------|
| QUOTE | `quote.created` | Summary · Cover Details · Premium Breakdown · Validity · Next Steps |
| APPROVAL_NOTICE | `policy.approved` | Summary · Decision · Payment Due · Next Steps |
| REJECTION_NOTICE | `policy.rejected` | Summary · Decision · Reason · Next Steps |
| PAYMENT_RECEIPT | `payment.succeeded` | Summary · Payment Details |
| POLICY_SCHEDULE | `policy.activated` | Summary · Insured · Cover Details · Premium · Period of Insurance · Nominee · Key Terms |
| PRODUCT_TERMS | startup + `premium.rules.updated` | Overview · Eligibility · Cover Limits · Premium Basis · How to Buy |
| CLAIM_DECISION | `claim.approved`, `claim.rejected` | Summary · Decision · Amount · Next Steps (PRIVATE; the assistant can explain the decision) |

Amounts are rendered in Indian format (`₹10,00,000.00`). Dates ISO-8601.

## Tables

### documents
id PK, doc_type, subject_id (quote id / policy id / payment id / product code), customer_user_id (null = public),
visibility, title, product_code, policy_number, version, metadata JSON, content_markdown TEXT,
source_event_id UNIQUE (idempotency), created_at.

### chunks
id PK, document_id FK, seq, section, text (contextualised: `<title> | <doc_type> | <policy/quote> — <section>` + content),
customer_user_id, visibility, doc_type, product_code, policy_number.

## Retrieval
BM25 over chunks **after** the access filter (BR-D3). `Retriever` is an interface so an embedding/pgvector
retriever can replace BM25 without API changes. `/rag/chunks` exports everything for external vector stores.
