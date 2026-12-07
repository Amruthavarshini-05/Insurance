# 04 — Event catalog

Transport: Redis Stream `insurance.events`; one consumer group per service; failures go to
`insurance.events.dlq`. Handlers must be **idempotent** (events can be redelivered).

## Envelope

```json
{
  "event_id": "hex uuid",
  "type": "policy.approved",
  "version": 1,
  "occurred_at": "2026-12-01T09:00:00+00:00",
  "producer": "policy-service",
  "correlation_id": "request id or null",
  "data": { }
}
```

## Events

| Type | Producer | Consumers | `data` fields |
|------|----------|-----------|---------------|
| `user.registered` | auth | notification, admin | user_id, email, full_name, role |
| `customer.created` / `customer.updated` | customer | admin | customer_id, user_id |
| `premium.rules.updated` | premium | admin, document | product_code, version, updated_by |
| `quote.created` | policy | document, notification, admin | quote_id, customer_user_id, customer_email, customer_name, product_code, sum_insured, term_years, breakdown, total_premium, rule_version, valid_until |
| `policy.submitted` | policy | notification, admin | policy_id, policy_number, customer_user_id, customer_email, customer_name, product_code, sum_insured, term_years, annual_premium |
| `policy.approved` | policy | document, notification, admin | same as submitted + decided_by, reason |
| `policy.rejected` | policy | document, notification, admin | same as submitted + decided_by, reason |
| `payment.succeeded` | payment | policy, document, notification, admin | payment_id, policy_id, policy_number, customer_user_id, customer_email, amount, currency, method, provider_ref, paid_at |
| `payment.failed` | payment | notification, admin | payment_id, policy_id, policy_number, customer_user_id, customer_email, amount, failure_reason |
| `policy.activated` | policy | document, notification, admin | submitted fields + start_date, end_date, nominee_name, activated_at |
| `document.indexed` | document | admin (event log) | document_id, doc_type, product_code, version, chunks, embedding_model |
| `claim.submitted` | claims | notification, admin | claim_id, claim_number, policy_id, policy_number, product_code, claim_type, claim_type_label, customer_user_id, customer_email, customer_name, claimed_amount, approved_amount, reason, message |
| `claim.action_required` | claims | notification, admin | same as claim.submitted; `message` says what to fix (from AI checks or the officer) |
| `claim.ready_for_review` | claims | admin | same as claim.submitted (AI review finished, waiting for an officer) |
| `claim.approved` | claims | document, notification, admin | same as claim.submitted; approved_amount, reason set |
| `claim.rejected` | claims | document, notification, admin | same as claim.submitted; reason set |
| `kyc.verified` | customer | notification, admin | customer_id, user_id, customer_user_id, customer_email, customer_name, kyc_status, message |
| `kyc.rejected` | customer | notification, admin | same as kyc.verified (message says why) |
| `kyc.needs_review` | customer | notification, admin | same + doc_type, document_message |

Money values are strings with 2 decimals (`"2000.00"`).
