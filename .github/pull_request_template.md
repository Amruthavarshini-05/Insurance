## What and why
<!-- Link the spec / acceptance criteria / business rule this implements, e.g. AC-POL-07, BR-P3 -->

## Review checkpoints
- [ ] Spec first: `specs/<service>/` updated (or not needed) and approved in `docs/approvals/SPEC_APPROVAL.md`
- [ ] No business rule invented: every rule maps to `docs/02-domain-context.md` (open questions added to §6)
- [ ] Guardians: inputs validated (`extra="forbid"` / zod strict), outputs through response models, no secrets or PII in code/logs
- [ ] RBAC: every new endpoint declares its roles; ownership checks for customer data
- [ ] Audit: every state change writes an audit record
- [ ] Verification: unit + integration + contract tests added/updated; `make verify` passes locally
- [ ] Data ownership: no access to another service's database; cross-service via API or events
- [ ] Events: new/changed events documented in `docs/04-events.md`; handlers idempotent
- [ ] AI-generated code reviewed line by line by a human (model used: Opus / Sonnet / Haiku)
