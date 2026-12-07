# policy-service — data model (`policy_db`)

## quotes
id, customer_user_id, customer_id, customer_name, customer_email, product_code, sum_insured (decimal string),
term_years, age_at_quote, smoker, occupation_class, breakdown (JSON, frozen — BR-Q3), total_premium,
rule_version, calculation_id, converted (bool), valid_until (created + 30 days, BR-Q1), created_at.

`status` is derived on read: `CONVERTED` if converted, `EXPIRED` if `valid_until` passed, else `ACTIVE`.

## policies
id, policy_number (`POL-YYYY-XXXXXXXX`, unique), quote_id (unique — one policy per quote), customer_user_id,
customer_id, customer_name, customer_email, product_code, sum_insured, term_years, annual_premium (= quote
total_premium), status, nominee_name, nominee_relationship, start_date, end_date, submitted_at, decided_at,
decided_by, decision_reason, activated_at, payment_id.

## policy_status_history (append-only)
id, policy_id, from_status, to_status, actor, reason, at.

## Upstream dependencies
- customer-service `GET /internal/customers/by-user/{user_id}` (age, smoker, occupation, name, email)
- premium-service `POST /premium/calculate`

## Events
Publishes `quote.created`, `policy.submitted`, `policy.approved`, `policy.rejected`, `policy.activated`.
Consumes `payment.succeeded` (idempotent: ignored unless the policy is `APPROVED`).
