# 08 — Guardrails, KYC and limits: what changed and where

| Guardrail | Where | Rule |
|-----------|-------|------|
| **KYC upload + verification** | customer-service `app/kyc.py`, `app/kyc_service.py`; web `KycPanel.tsx`, `KycDesk.tsx` | BR-K1..K9 |
| **Pattern matching** (PAN structure, Aadhaar Verhoeff checksum, passport, driving licence, voter ID) | `app/kyc.py` `find_number()` | BR-K3 |
| **Keyword matching** (issuer text, other-ID-type words, blocked words like "specimen") | `app/kyc.py` `keyword_checks()` | BR-K4 |
| **KYC before buying** | policy-service `apply()` → 409 | BR-K1 |
| **Prompt validation** (injection, jailbreak, encoded blobs, length, spam) | `libs/py-common/insurance_common/guardrails.py` `validate_prompt()`; used by assistant-service | BR-G1 |
| **PII redaction** (Aadhaar, PAN, card, bank account, IFSC) | `guardrails.py` `redact_pii()`; questions and answers | BR-G2 |
| **LLM answer validation** (promises, prompt leaks, PII, links) | `guardrails.py` `validate_answer()`; assistant-service | BR-G3 |
| **LLM JSON validation** (allowed keys, types, dates, amounts) | `guardrails.py` `validate_llm_json()`; claims + KYC extraction | BR-G4 |
| **AI cross-check** (AI's ID number must equal the pattern match) | `app/kyc.py` `verify()` | BR-K5 |
| **Injection in uploaded documents** flagged to staff | claims + KYC (`PROMPT_INJECTION`) | BR-G5 |
| **Record access by role** (own → 404 for others, forbidden action → 403) | `libs/py-common/insurance_common/access.py`; claims + KYC | docs/02 §4f |
| **Cover limits** (₹6,00,000 on a ₹5,00,000 policy refused; cover left after approvals) | claims-service `file_claim()`, `decide()`, `GET /claims/cover`; web claim + decision forms | BR-CL2, BR-CL11, BR-CL13 |
| **Underwriter approval limit** (above ₹2,00,000 needs ADMIN) | claims-service `decide()`; `UNDERWRITER_CLAIM_LIMIT` | BR-CL12 |
| **Quote range** in the form (product min/max) | web `QuotePanel`; premium-service enforces | BR-Q2 |

## Data protection
- ID numbers are stored **masked** (`XXXXXX234F`) plus a keyed hash (`KYC_HASH_KEY`) for duplicate checks.
  The full number and the OCR text are never stored. Originals are in the private Blob container `insurance-kyc`.
- Audit lines record guardrail hits (`guardrail.prompt_blocked`, `guardrail.answer`, `access.denied`, `kyc.*`)
  without the question text or ID numbers.

## Fixes found on the way
- `insurance_common/app.py`: the shared "unexpected error" handler crashed on its own log call, so unexpected
  errors were never logged. Fixed and tested.
- An existing `customers` table is upgraded in place on start-up (new KYC columns), so your Docker volume keeps its data.

## Tests
`libs/py-common/tests/test_guardrails.py` (22), `services/customer-service/tests/test_kyc.py` (13),
`services/claims-service/tests/test_limits_and_guardrails.py` (9), assistant-service guardrail tests (3),
policy-service KYC gate, gateway + notification tests, and the end-to-end smoke test.
