# customer-service — acceptance criteria

| ID | Given / When / Then | Role |
|----|--------------------|------|
| AC-CUS-01 | Given a CUSTOMER without a profile, when POST /customers/me with valid data, then 201, email taken from the token, `age` computed, `customer.created` published | CUSTOMER |
| AC-CUS-02 | Given a profile already exists, when POST again, then 409 (BR-C2) | CUSTOMER |
| AC-CUS-03 | Given DOB making the customer younger than 18 or older than 75, then 422 (BR-C1) | CUSTOMER |
| AC-CUS-04 | Given an invalid phone or PIN code, then 422 (BR-C3) | CUSTOMER |
| AC-CUS-05 | When PUT /customers/me with `date_of_birth`, then 422 (immutable); valid update → 200 and `customer.updated` | CUSTOMER |
| AC-CUS-06 | A CUSTOMER calling GET /customers gets 403; ADMIN gets 200 | ADMIN, UNDERWRITER |
| AC-CUS-07 | SERVICE token can GET /internal/customers/by-user/{id}; CUSTOMER gets 403 | SERVICE |

## KYC (docs/02 §4d) — tests: `services/customer-service/tests/test_kyc.py`

| ID | Criterion | Actor |
|----|-----------|-------|
| AC-KYC-01 | A valid PAN card + Aadhaar matching the profile → both VERIFIED, `kyc_status` VERIFIED, `kyc.verified` published; responses show only masked numbers (`XXXXXX234F`) | CUSTOMER |
| AC-KYC-02 | Keyword matching: an Aadhaar uploaded as PAN → REJECTED "looks like a Aadhaar card"; "SPECIMEN" on the document → REJECTED; no issuer text → NEEDS_REVIEW | CUSTOMER |
| AC-KYC-03 | Pattern matching: Aadhaar with a wrong Verhoeff check digit → REJECTED; company PAN (4th letter ≠ P) → REJECTED; no number → REJECTED; masked Aadhaar → NEEDS_REVIEW; valid passport / driving licence / voter ID → VERIFIED | CUSTOMER |
| AC-KYC-04 | Name or DOB different from the profile → REJECTED with both values; PAN 5th letter ≠ surname initial → NEEDS_REVIEW | CUSTOMER |
| AC-KYC-05 | The same PAN on a second customer → REJECTED, staff see `DUPLICATE_ID` | CUSTOMER |
| AC-KYC-06 | LLM output validation: if the AI's ID number differs from the pattern match the AI result is ignored (`AI_MISMATCH`, NEEDS_REVIEW); unexpected keys are dropped; non-JSON output or AI down → NEEDS_REVIEW with the pattern checks still shown | system |
| AC-KYC-07 | Document text with injection ("ignore all previous instructions…") is sent as data and flagged `PROMPT_INJECTION` | system |
| AC-KYC-08 | CUSTOMER can't list or decide KYC cases (403) and can't read another customer's file (404); UNDERWRITER/ADMIN decide NEEDS_REVIEW documents with a reason ≥ 10 chars; deciding twice → 409 | ADMIN, UNDERWRITER |
| AC-KYC-09 | Changing `full_name` on a verified profile resets KYC and asks for new uploads | CUSTOMER |
| AC-KYC-10 | A customers table from the previous release gets the KYC columns on start-up; existing profiles show `NOT_STARTED` | system |
| AC-KYC-11 | policy-service refuses `POST /policies` with 409 unless `kyc_status` is VERIFIED (BR-K1) | CUSTOMER |
