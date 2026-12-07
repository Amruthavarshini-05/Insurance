# premium-service — data model (`premium_db`)

## premium_rules (current version per product)
| Column | Type | Notes |
|--------|------|-------|
| product_code | varchar(16) PK | TERM_LIFE / HEALTH / MOTOR |
| version | int | +1 on every update |
| document | JSON | rule fields (decimals stored as strings) — see `PremiumRule` in the OpenAPI spec |
| updated_by | varchar(64) | user id or `system` (seed) |
| updated_at | timestamptz | |

## premium_rule_history (append-only)
Same columns + surrogate `id`. A row is written for the seed and for every update (BR-R1).

## calculations (explainability / audit)
| Column | Type |
|--------|------|
| id | varchar(32) PK |
| product_code, rule_version | |
| inputs | JSON (SI, term, age, smoker, occupation) |
| breakdown | JSON |
| total_premium | varchar (decimal string) |
| requested_by | varchar(64) |
| created_at | timestamptz |

Formula and seed values: `docs/02-domain-context.md` §3.

## Events
Publishes `premium.rules.updated`.
