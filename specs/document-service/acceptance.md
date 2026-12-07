# document-service — acceptance criteria

| ID | Given / When / Then | Role |
|----|--------------------|------|
| AC-DOC-01 | When `quote.created` is consumed, then one QUOTE document exists with valid front matter, all 5 sections, and chunks per section | system |
| AC-DOC-02 | When `policy.approved`, `policy.rejected`, `payment.succeeded`, `policy.activated` are consumed, then APPROVAL_NOTICE, REJECTION_NOTICE, PAYMENT_RECEIPT, POLICY_SCHEDULE are generated respectively; `claim.approved` / `claim.rejected` generate a CLAIM_DECISION letter | system |
| AC-DOC-03 | The same event delivered twice creates only one document (idempotent on `source_event_id`) | system |
| AC-DOC-04 | Output guard: a rendered document missing a required section, with invalid metadata, or containing unrendered template markers is rejected and not stored | system |
| AC-DOC-05 | PRODUCT_TERMS are generated for every product as PUBLIC documents; regeneration bumps `version` and replaces the old chunks | system |
| AC-DOC-06 | A CUSTOMER lists/reads only own + PUBLIC documents; another customer's document → 404; staff see all | CUSTOMER, ADMIN |
| AC-DOC-07 | `/rag/search` for a customer never returns another customer's chunks (BR-D3); results carry metadata and score, ordered by score | CUSTOMER |
| AC-DOC-08 | `/rag/search` honours filters (doc_type, policy_number, product_code) and `top_k` | any |
| AC-DOC-09 | `/rag/chunks` is ADMIN/SERVICE only | ADMIN, SERVICE |
