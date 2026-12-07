# policy-service — acceptance criteria

| ID | Given / When / Then | Role |
|----|--------------------|------|
| AC-POL-01 | Given a CUSTOMER with a profile, when POST /quotes, then age/smoker/occupation come from the profile, premium from premium-service, `valid_until` = +30 days, status ACTIVE, `quote.created` published | CUSTOMER |
| AC-POL-02 | Given no customer profile, when POST /quotes, then 422 (BR-Q4) | CUSTOMER |
| AC-POL-03 | Given premium-service returns 422 (out of bounds), then 422 is returned with its message | CUSTOMER |
| AC-POL-04 | Given an own ACTIVE quote and declarations accepted, when POST /policies, then 201, PENDING_REVIEW, policy number format, quote becomes CONVERTED, `policy.submitted` published (BR-P1, BR-P2) | CUSTOMER |
| AC-POL-05 | Given another customer's quote, then 404; an expired or converted quote → 409; `declarations_accepted=false` → 422 | CUSTOMER |
| AC-POL-06 | A CUSTOMER lists only their own quotes/policies; ADMIN sees all and can filter by status | CUSTOMER, ADMIN |
| AC-POL-07 | When an approve decision is posted for a PENDING_REVIEW policy, then APPROVED, `policy.approved` published; deciding again → 409 (BR-P3) | SERVICE/ADMIN |
| AC-POL-08 | REJECT without a reason of ≥10 characters → 422; with reason → REJECTED, `policy.rejected` | SERVICE/ADMIN |
| AC-POL-09 | Given an APPROVED policy, when `payment.succeeded` arrives, then ACTIVE with start = today, end = start + term − 1 day, `policy.activated` published; a duplicate event changes nothing (BR-P4) | system |
| AC-POL-10 | CUSTOMER calling the decision endpoint → 403 | CUSTOMER |
| AC-POL-11 | Every status change is recorded in history with actor and reason | owner, staff |
