# 02 — Domain and tenant context (load before generating anything)

This is the single source of truth for insurance terms, premium formulas and business
rules. Agents must use these definitions and the rule IDs (`BR-*`) and must **not invent
rules**. Anything not covered here is listed in §6 and must be asked, not guessed.

## 1. Tenant context

| Key | Value |
|-----|-------|
| Tenant | `acme-insurance` (fictional insurer used for this build) |
| Jurisdiction | India (IRDAI-regulated individual retail products) |
| Currency | INR, 2 decimals, `ROUND_HALF_UP` |
| Timezone | Asia/Kolkata for business dates; all timestamps stored in UTC |
| Channel | Direct-to-customer web (no agents/brokers) |
| Tenancy model | Single tenant per deployment; `TENANT_ID` env var stamped on documents |

## 2. Glossary

| Term | Meaning in this system |
|------|------------------------|
| Customer | A person with a `CUSTOMER` account and a completed profile (DOB required) |
| Product | A sellable insurance plan: `TERM_LIFE`, `HEALTH`, `MOTOR` |
| Sum insured (SI) | Maximum payout amount. For MOTOR it is the IDV (Insured Declared Value) |
| Term | Policy duration in whole years |
| Quote | A priced, non-binding offer, frozen against a premium rule version, valid 30 days |
| Premium | Annual amount payable. **Net premium** excludes tax; **total premium** includes GST |
| Loading | Percentage added to the premium for higher risk (smoker, occupation class) |
| Age factor | Multiplier from the product's age band table |
| Occupation class | `LOW`, `MEDIUM`, `HIGH` risk, declared by the customer |
| Underwriting | Manual review of an application by an `UNDERWRITER` or `ADMIN` |
| Policy schedule | The policy document listing insured, cover, premium and dates |
| Policy number | `POL-<YYYY>-<8 uppercase hex>` assigned at application |

## 3. Premium formula (premium-service)

```
age_factor      = age_bands[product] lookup for customer's age on quote date
risk_multiplier = 1 + (smoker ? smoker_loading : 0) + occupation_loadings[occupation_class]
base_premium    = (sum_insured / 1000) × base_rate_per_thousand
net_premium     = max(base_premium × age_factor × risk_multiplier, min_premium)
gst             = net_premium × gst_rate
total_premium   = net_premium + gst              (annual, payable upfront for year 1)
```
Every intermediate value is rounded to 2 decimals, `ROUND_HALF_UP`.

### Seed rules (rule version 1 — **assumptions, please confirm**)

| Product | base rate /1000 SI | SI range (INR) | Term (yrs) | Age bands → factor | Smoker | Occupation L/M/H | Min premium | GST |
|---|---|---|---|---|---|---|---|---|
| TERM_LIFE | 1.20 | 5,00,000 – 2,00,00,000 | 5 – 40 | 18-30:1.00, 31-40:1.30, 41-50:1.90, 51-60:2.80, 61-65:4.00 | +50% | 0 / +10% / +25% | 2,000 | 0% |
| HEALTH | 18.00 | 3,00,000 – 1,00,00,000 | 1 – 3 | 18-35:1.00, 36-45:1.25, 46-55:1.60, 56-65:2.10, 66-75:2.80 | +20% | 0 / +5% / +15% | 5,000 | 0% |
| MOTOR | 25.00 | 50,000 – 50,00,000 | 1 – 3 | 18-25:1.30, 26-60:1.00, 61-75:1.15 | 0 | 0 / 0 / +5% | 2,500 | 18% |

GST: individual life and health insurance premiums have been GST-exempt in India since
22 Sep 2025, so `gst_rate = 0` for TERM_LIFE and HEALTH. MOTOR uses 18%. Rates are
admin-configurable per product, so a tax change is a configuration update, not a code change.

Worked example (TERM_LIFE, SI 10,00,000, age 35, non-smoker, MEDIUM):
base = 1000 × 1.20 = 1,200.00 · age 1.30 · risk 1.10 → 1,716.00 → min premium applies → **net 2,000.00, GST 0.00, total 2,000.00**.

## 4. Business rules

| ID | Rule | Owner |
|----|------|-------|
| BR-C1 | Customer must be 18–75 years old when the profile is created | customer |
| BR-C2 | One profile per user account; email comes from the login identity | customer |
| BR-C3 | Phone is E.164 (`+` and 10–15 digits); Indian postal code is 6 digits | customer |
| BR-Q1 | A quote is valid for 30 days (`QUOTE_VALIDITY_DAYS`) | policy |
| BR-Q2 | SI, term and age must be inside the product's configured bounds, else 422 | premium |
| BR-Q3 | A quote freezes the premium and rule version; later rule changes do not change it | policy |
| BR-Q4 | A customer needs a profile before quoting (age, smoker, occupation come from it) | policy |
| BR-P1 | An application needs an own, unexpired, unconverted quote and `declarations_accepted = true` | policy |
| BR-P2 | Every application starts as `PENDING_REVIEW` (manual underwriting) | policy |
| BR-P3 | Only `PENDING_REVIEW` policies can be decided; reject needs a reason of at least 10 characters | policy/admin |
| BR-P4 | Policy becomes `ACTIVE` only after the first annual premium is paid in full. start = payment date, end = start + term − 1 day | policy |
| BR-PAY1 | Amount charged = policy `annual_premium`, read server-side; the client never sends an amount | payment |
| BR-PAY2 | `Idempotency-Key` header is required; a replay returns the original payment | payment |
| BR-PAY3 | Only `APPROVED` policies can be paid; at most one successful first-premium payment per policy | payment |
| BR-PAY4 | No card numbers or CVV are accepted or stored; only PSP tokens | payment |
| BR-R1 | Premium rule changes create a new version and history entry and require `ADMIN` | premium |
| BR-N1 | The customer is notified (in-app + email) on: registration, quote, submission, approval, rejection, payment success/failure, activation | notification |
| BR-N2 | Admin broadcasts go to `ALL_CUSTOMERS` or a single user | notification |
| BR-D1 | Documents are generated for: QUOTE, APPROVAL_NOTICE, REJECTION_NOTICE, PAYMENT_RECEIPT, POLICY_SCHEDULE, plus public PRODUCT_TERMS | document |
| BR-D2 | Every document has YAML front matter with required metadata and fixed section headings per type (see `specs/document-service/data-model.md`) | document |
| BR-D3 | RAG search only returns chunks the caller may see: own documents + public PRODUCT_TERMS; staff see all | document |

## 4b. RAG assistant rules

| ID | Rule | Owner |
|----|------|-------|
| BR-RAG1 | The assistant answers only from passages retrieved for this question; no outside knowledge | assistant |
| BR-RAG2 | Every factual sentence cites a retrieved passage `[n]`; an answer with no valid citation is not shown | assistant |
| BR-RAG3 | When no passage is relevant (no keyword match and vector similarity below the threshold), reply with the fixed not-found text and do not call the model | assistant |
| BR-RAG4 | No financial, medical, legal or tax advice and no promises about claims; point to Acme support | assistant |
| BR-RAG5 | Retrieval runs with the caller's own token: a customer only gets their own documents and PUBLIC ones | assistant, document |
| BR-RAG6 | Admin-uploaded files (policy wordings, brochures) are PUBLIC, versioned per product + title, max 10 MB, PDF/Markdown/text | document |
| BR-RAG7 | Logs and audit records of assistant use hold ids, model, tokens and latency, never question or answer text | assistant |

## 4c. Claims rules (assumptions marked *, please confirm)

### Claim types and required documents*
| Product | Claim type | Required documents | Optional |
|---------|-----------|--------------------|----------|
| HEALTH | HOSPITALISATION (reimbursement) | Discharge summary, Final hospital bill, Payment receipt | Prescriptions / test reports |
| MOTOR | ACCIDENT_DAMAGE | Repair estimate or invoice, Driving licence, Vehicle registration certificate (RC) | Photos of the damage |
| MOTOR | THEFT | FIR (police complaint), Vehicle RC, Police final (non-traceable) report | — |
| TERM_LIFE | DEATH | Death certificate, Nominee ID proof, Nominee bank proof (cancelled cheque / statement) | Medical cause-of-death certificate |

### Rules
| ID | Rule | Owner |
|----|------|-------|
| BR-CL1 | A claim is filed by the policyholder on their own ACTIVE policy; the incident date must be inside the policy period and not in the future | claims |
| BR-CL2 | Claimed amount > 0 and ≤ the policy's sum insured | claims |
| BR-CL3 | One open claim per policy at a time (open = not APPROVED or REJECTED)* | claims |
| BR-CL4 | Every required document for the claim type must be uploaded before submission. Files: PDF, JPG, PNG or TXT, max 10 MB. A new upload of the same document type replaces the previous one | claims |
| BR-CL5 | AI validates every document: readable, the expected type, names / dates / amounts consistent with the policy and the claim. AI may send a claim back to the customer (ACTION_REQUIRED) for document problems only. **AI never approves or rejects a claim** | claims |
| BR-CL6 | Only an UNDERWRITER or ADMIN decides. Approved amount ≤ min(claimed amount, sum insured). A rejection or a request for documents needs a reason of at least 10 characters. The AI recommendation shown at decision time is stored with the decision | claims |
| BR-CL7 | AI risk flags and recommendations are visible to staff only, never to the customer | claims |
| BR-CL8 | Claim documents are private (owner + staff) and stored in their own Azure Blob container `insurance-claims` | claims |
| BR-CL9 | Life (DEATH) claims are filed from the policyholder's account by the family; nominee self-service is out of scope* | claims |
| BR-CL10 | Settlement payment after approval is handled outside the platform (out of scope)* | claims |

### Claim state machine
```
DRAFT ──submit──▶ AI_REVIEW ──▶ PENDING_APPROVAL ──approve──▶ APPROVED
   ▲                  │                 │──reject────▶ REJECTED
   │                  ▼                 │
   └── re-upload ◀ ACTION_REQUIRED ◀────┘ (officer requests documents)
```

## 4d. KYC (know your customer) rules

A customer must complete KYC before applying for a policy. KYC = **one PAN card** + **one identity/address proof**
(Aadhaar, passport, driving licence or voter ID).

| ID | Rule |
|----|------|
| BR-K1 | `POST /policies` returns 409 unless the customer's `kyc_status` is `VERIFIED` |
| BR-K2 | Uploads: PDF/JPG/PNG/TXT, ≤ 10 MB, content must match the extension (same checks as claims). Photos and scans are read with OCR |
| BR-K3 | **Pattern matching** of the ID number: PAN `[A-Z]{3}P[A-Z][0-9]{4}[A-Z]` (4th letter `P` = individual; 5th letter = first letter of the surname); Aadhaar 12 digits not starting with 0/1 **and a valid Verhoeff checksum** (masked `XXXX XXXX 1234` accepted, sent for review); passport `[A-PR-WY][1-9][0-9]{5}[1-9]`; driving licence `[A-Z]{2}[0-9]{2}` + 11 digits; voter ID `[A-Z]{3}[0-9]{7}`. No valid number → REJECTED |
| BR-K4 | **Keyword matching**: the text must contain at least one issuer keyword for the chosen type (e.g. PAN: "Income Tax Department", "Permanent Account Number"; Aadhaar: "Aadhaar", "UIDAI", "Unique Identification Authority"). Keywords of a *different* ID type → "this looks like a …". **Blocked keywords** ("specimen", "sample", "dummy", "void", "not valid") → REJECTED |
| BR-K5 | The AI extracts name, date of birth and ID number as JSON. Its output is validated (schema, formats) and **must agree with the pattern match**: if the AI's number differs from the number found by the pattern, the AI result is discarded and the document goes to review |
| BR-K6 | Name on the document must match the profile name (title/order-insensitive); date of birth must equal the profile DOB. Mismatch → REJECTED with the reason |
| BR-K7 | The same ID number on another customer's KYC → REJECTED (`DUPLICATE_ID`), staff alerted. Numbers are stored only **masked** (`XXXXXX234F`) plus a keyed hash (HMAC) for duplicate checks; the full number and the OCR text are never stored |
| BR-K8 | Unreadable file, AI unavailable, masked Aadhaar or any uncertain check → `NEEDS_REVIEW`; an ADMIN or UNDERWRITER approves or rejects with a reason (≥ 10 chars) |
| BR-K9 | `kyc_status`: `NOT_STARTED` → `PENDING` (something uploaded, not complete) → `VERIFIED` (PAN + one proof VERIFIED) or `REJECTED` (latest upload of a required slot rejected; the customer can upload again). Changing `full_name` resets KYC (status `NOT_STARTED`, message asks for new uploads) |

## 4e. Guardrails for AI and user input

| ID | Rule |
|----|------|
| BR-G1 | **Prompt validation** (assistant questions): control characters removed; 3–1000 chars; questions with prompt-injection patterns (ignore previous instructions, reveal the system prompt, role-play as …, "developer mode", jailbreak, base64/encoded blobs) are **blocked** before retrieval or the model — the customer gets a fixed refusal and the attempt is audited |
| BR-G2 | Personal identifiers in questions (Aadhaar, PAN, card numbers, bank account numbers) are **redacted** before the text reaches the model or is stored |
| BR-G3 | **LLM response validation** (assistant): only citations to given sources; ID numbers/card numbers in an answer are redacted; external links removed; promises about outcomes ("your claim will be approved", "guaranteed payout") or a leaked system prompt → the answer is replaced by a safe fallback |
| BR-G4 | **LLM JSON validation** (claims and KYC extraction): JSON object only, allowed keys only, strings ≤ 200 chars, dates must parse, amounts must be non-negative numbers; anything else is dropped. Unusable output = AI unavailable → human review |
| BR-G5 | Document text that contains prompt-injection patterns is still processed as data, but flagged to staff (`PROMPT_INJECTION`) |
| BR-G6 | Every AI call and every guardrail hit is audited (`guardrail.*` events) without the personal data itself |

## 4f. Record access by role

| Record | CUSTOMER | UNDERWRITER | ADMIN |
|--------|----------|-------------|-------|
| Customer profile | own: read, update | read | read |
| KYC case and files | own: read, upload | read, decide | read, decide |
| ID numbers | masked | masked | masked (nobody sees full numbers) |
| Claim | own: file, read, upload, submit | read, decide up to ₹2,00,000 | read, decide any amount |
| Claim AI findings | never | read | read |
| Premium rules, staff users | – | read rules | full |

Another customer's record returns **404** (no hint that it exists); a role without the action returns **403**.
Approving a claim above the underwriter limit (`UNDERWRITER_CLAIM_LIMIT`, default ₹2,00,000) needs an ADMIN (BR-CL12).

## 4g. Cover limits for claims

| ID | Rule |
|----|------|
| BR-CL11 | **Available cover** = sum insured − amounts already approved on this policy. A claim for more than the available cover is refused with the numbers (e.g. cover ₹5,00,000, claimed ₹6,00,000 → "You can claim up to ₹5,00,000"). An officer can never approve more than min(claimed, available cover) |
| BR-CL12 | UNDERWRITER may approve up to `UNDERWRITER_CLAIM_LIMIT`; larger approvals need ADMIN |
| BR-CL13 | A bill or estimate larger than the available cover is not rejected (the customer may have paid more), but the check says how much can be paid at most and staff see `EXCEEDS_COVER` |
| BR-CL14 | Quotes outside the product's sum-insured range are refused by premium-service with the allowed range (existing rule BR-Q2) |

## 5. Policy state machine

```
            submit              approve                pay (payment.succeeded)
 (quote) ─────────▶ PENDING_REVIEW ─────────▶ APPROVED ─────────────────────▶ ACTIVE
                          │ reject
                          ▼
                       REJECTED
```
Quote states: `ACTIVE` → `CONVERTED` (applied) | `EXPIRED` (computed when `valid_until` has passed).

## 6. Open questions (answer these before production — currently resolved by the assumptions above)

1. Real premium rates, age bands and loadings per product (the table in §3 is illustrative).
2. Should low-risk applications be auto-approved (straight-through processing) instead of BR-P2?
3. Payment frequency: annual only (current) or monthly/quarterly with modal loadings?
4. Payment service provider (Razorpay, PayU, Stripe India …) — currently a mock PSP.
5. Cancellation, free-look period (IRDAI 30 days), refunds, renewals and claims are **out of scope**. Confirm.
6. KYC (PAN/Aadhaar/CKYC) requirements before issuance.
7. Data retention period for PII and documents.
8. Multi-tenant (several insurers on one deployment) or single tenant per deployment (current)?
