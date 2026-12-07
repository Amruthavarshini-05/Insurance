# admin-service — acceptance criteria

| ID | Given / When / Then | Role |
|----|--------------------|------|
| AC-ADM-01 | ADMIN/UNDERWRITER GET /admin/policies/pending returns PENDING_REVIEW policies from policy-service; CUSTOMER → 403 | ADMIN, UNDERWRITER |
| AC-ADM-02 | When reviewing APPROVE, then policy-service decision is called with `decided_by` = reviewer, a review record is stored with the resulting status and an audit line is written | ADMIN, UNDERWRITER |
| AC-ADM-03 | REJECT with a reason under 10 chars → 422 without calling policy-service (BR-P3) | ADMIN |
| AC-ADM-04 | policy-service 409/404 are passed through and no review is stored | ADMIN |
| AC-ADM-05 | ADMIN sends a notification to ALL_CUSTOMERS or a USER → notification-service called, campaign stored; USER without recipient → 422; UNDERWRITER → 403 | ADMIN |
| AC-ADM-06 | Every consumed domain event is stored once (idempotent); the summary report counts quotes, submissions, approvals, rejections, activations, payments, premium collected and per-product stats | system, ADMIN |
| AC-ADM-07 | GET /admin/events is ADMIN-only and filterable by type | ADMIN |
