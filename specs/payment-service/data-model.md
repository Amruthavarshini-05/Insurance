# payment-service — data model (`payment_db`)

## payments
| Column | Type | Notes |
|--------|------|-------|
| id | varchar(32) PK | |
| idempotency_key | varchar(64) | unique together with customer_user_id (BR-PAY2) |
| customer_user_id | varchar(64) | |
| policy_id, policy_number | varchar | |
| amount | varchar decimal string | taken from the policy's `annual_premium` (BR-PAY1) |
| currency | `INR` | |
| method | CARD / UPI / NETBANKING | |
| status | SUCCEEDED / FAILED | |
| provider_ref | varchar null | PSP transaction id |
| failure_reason | text null | |
| created_at | timestamptz | |

No PAN, CVV, expiry or raw token is stored (BR-PAY4); the token is passed to the PSP and discarded.

## Upstream
policy-service `GET /policies/{policy_id}` (SERVICE token).

## Events
Publishes `payment.succeeded`, `payment.failed`.
