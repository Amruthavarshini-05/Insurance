# Spec approval checkpoint

Code generation for a service starts only after its spec is approved here (CLAUDE.md, hard rule 2).
Production deploys fail while any row is not `APPROVED` (`harness/check_spec_approval.py`, CI job `deploy-production`).

**Current state:** you asked for the complete project in one pass, so code was generated against `DRAFT`
specs (explicit human override). Review the specs and the open questions in `docs/02-domain-context.md` §6,
then change each row to `APPROVED` with your name and the date.

| Service | Spec files | Status | Approved by | Date |
|---------|-----------|--------|-------------|------|
| api-gateway | specs/api-gateway/routing.md | DRAFT | | |
| auth-service | specs/auth-service/* | DRAFT | | |
| customer-service | specs/customer-service/* | DRAFT | | |
| policy-service | specs/policy-service/* | DRAFT | | |
| premium-service | specs/premium-service/* | DRAFT | | |
| payment-service | specs/payment-service/* | DRAFT | | |
| notification-service | specs/notification-service/* | DRAFT | | |
| document-service | specs/document-service/* | DRAFT | | |
| admin-service | specs/admin-service/* | DRAFT | | |
| assistant-service | specs/assistant-service/* | DRAFT | | |
| claims-service | specs/claims-service/* | DRAFT | | |
| web | specs/web/ui-spec.md | DRAFT | | |
| domain context | docs/02-domain-context.md | DRAFT | | |

Allowed values: `DRAFT`, `CHANGES_REQUESTED`, `APPROVED`.
