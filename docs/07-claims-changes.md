# 07 — Claims with AI validation and human approval: what changed and where

| Area | Files |
|------|-------|
| Business rules (spec first) | `docs/02-domain-context.md` §4c: claim types and required documents, BR-CL1..10, claim state machine |
| Specs | `specs/claims-service/{openapi.yaml,data-model.md,acceptance.md}` (new), `services/claims-service/skill.md` |
| Claims service (new, port 8010) | `services/claims-service/app/`: `requirements.py` (checklists), `reading.py` (TXT / PDF text / OCR), `llm.py` (Azure AI Foundry client), `validation.py` (LLM extraction + rule checks + claim assessment), `service.py` (workflow), `api.py`, `storage.py` (Blob container `insurance-claims`) |
| Tests | `services/claims-service/tests/` (51 tests: AC-CLM-01..14, OCR on real images and scanned PDFs, name/date/amount parsing, OpenAPI contract) |
| Gateway | `/api/claims` route, 11 MB claim document uploads, 120 s upstream timeout (`gateway/src/*`, `specs/api-gateway/routing.md`) |
| Notifications | `claim.submitted`, `claim.action_required`, `claim.approved`, `claim.rejected` templates (`services/notification-service/src/templates.js`) |
| Decision letters | New `CLAIM_DECISION` document type generated from `claim.approved` / `claim.rejected` (`services/document-service/app/{doctypes.py,generator.py,templates/claim_decision.md.j2}`); the assistant can explain a decision from it |
| Reports | Claim counts and amount approved in the admin summary (`services/admin-service/app/reports.py`) |
| Web | `web/src/pages/ClaimsPanel.tsx` (customer), `web/src/pages/ClaimsDesk.tsx` (officer), claim styles in `web/src/styles.css`, nginx upload size and timeout |
| Platform | `docker-compose.yml` (claims-service), `docker-compose.ci.yml` + `scripts/mock_llm.py` (claim extraction), `deploy/postgres/ensure-databases.sh` (`claims_db`), `scripts/generate_env.py` (`CLAIMS_DB_PASSWORD`), `deploy/k8s/*` (claims manifests, secrets, ingress size/timeout), CI matrix + image + OCR tools |
| Harness | `harness/guardrails.yaml` (claims guardians), `harness/check_context.py`, `.github/CODEOWNERS`, `docs/approvals/SPEC_APPROVAL.md`, `scripts/smoke_test.py` (claims journey end to end) |
| Fixes found on the way | `libs/py-common/insurance_common/db.py`: local SQLite runs no longer share one connection across threads (event handlers could lose writes); `scripts/stop_local.sh` stops child processes (Azurite kept running before); `web/nginx.conf` allowed only 1 MB, which also blocked policy-wording uploads |

## How the AI is kept in its lane
1. **Reads only.** gpt-oss-20b gets the document text inside `<document>` tags, is told it is untrusted data, and
   must answer with JSON fields. It is never asked whether to pay.
2. **Rules check.** Python compares those fields with the policy and the claim (names, dates, amounts, licence validity,
   vehicle numbers). Every check is shown to the customer and the officer.
3. **People decide.** The AI can only send a claim back for document problems. Approve / reject is ADMIN or UNDERWRITER
   only, and the AI recommendation at decision time is stored with the decision.
4. **Fails safe.** Model down, garbage output or unreadable file → UNVERIFIED, flagged for the officer, nothing lost.
