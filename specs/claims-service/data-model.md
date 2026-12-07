# claims-service — data model (`claims_db`) and AI validation design

## claims
| Column | Notes |
|--------|-------|
| id PK, claim_number | `CLM-YYYY-XXXXXXXX` |
| policy_id, policy_number, product_code, sum_insured, policy_start, policy_end, nominee_name | snapshot of the policy at filing time (from policy-service) |
| customer_user_id, customer_name, customer_email | owner |
| claim_type, incident_date, claimed_amount, description | customer input |
| status | DRAFT / AI_REVIEW / ACTION_REQUIRED / PENDING_APPROVAL / APPROVED / REJECTED |
| action_message | what the customer must fix |
| ai_recommendation, ai_summary, ai_risk_flags (JSON), ai_suggested_amount, ai_reviewed_at, ai_model | staff only (BR-CL7) |
| decision, approved_amount, decision_reason, decided_by, decided_at, ai_recommendation_at_decision | human decision (BR-CL6) |
| created_at, submitted_at, updated_at | |

## claim_documents
id, claim_id, doc_type, filename, content_type, size_bytes, sha256 (duplicate detection), blob_name,
uploaded_at, superseded (a newer upload of the same type replaces it), read_method (text / pdf-text / ocr / none),
validation_status (VALID / INVALID / UNVERIFIED), validation_message, checks (JSON), detected_type,
extracted (JSON), ai_notes (JSON), text_excerpt (first 4 000 characters, for re-validation).

## claim_history (append-only)
id, claim_id, from_status, to_status, actor, note, at.

## Files: Azure Blob Storage
Container `insurance-claims` (private, separate from `insurance-documents`):
`claims/<claim_number>/<doc_type>/<document_id>-<filename>`, blob metadata `claim_id`, `doc_type`, `sha256`.

## AI validation pipeline (per document, at upload)
1. **Read**: TXT decoded; PDF text layer via pypdf; scanned PDFs and JPG/PNG via **OCR** (tesseract; poppler for PDF pages).
   gpt-oss-20b only reads text, so OCR is what makes photos and scans checkable.
2. **Extract** (LLM, gpt-oss-20b on Azure AI Foundry): JSON with `detected_document_type`, `is_expected_type`,
   the fields for that document type (names, dates, amounts, numbers), `quality_issues`, `suspicious_signs`.
   The document text is wrapped as data; the model is told to ignore instructions inside it.
3. **Check** (deterministic rules, not the LLM): names match the policyholder / nominee, dates inside the policy
   period and after the incident, amounts consistent with the claim, licence valid on the incident date, etc.
4. **Result**: any FAIL → INVALID (customer is told what to fix); unreadable or AI unavailable → UNVERIFIED
   (a claims officer checks it); otherwise VALID.

## Claim assessment (at submit, background)
Retries AI for UNVERIFIED documents with text, then cross-document checks (claimed ≤ bill/estimate total,
claimed ≤ sum insured) and risk flags (staff only):
EARLY_CLAIM (incident within 30 days of policy start), HIGH_VALUE (claimed > 70 % of sum insured),
DUPLICATE_DOCUMENT (same file used in another claim), PREVIOUS_CLAIMS (other claims on the policy in 90 days),
UNVERIFIED_DOCUMENTS, AI_SUSPICIOUS (model reported suspicious signs).
Outcome: INVALID documents or failed cross-checks → ACTION_REQUIRED with a message; otherwise
PENDING_APPROVAL with recommendation APPROVE (no flags) or REVIEW_CAREFULLY, and a suggested amount
= min(claimed, sum insured, bill/estimate total when known).

## Events
claim.submitted, claim.action_required, claim.ready_for_review, claim.approved, claim.rejected
(data: claim_id, claim_number, policy_id, policy_number, product_code, claim_type, customer_user_id,
customer_email, customer_name, claimed_amount, approved_amount, reason, message).

## Upstream
policy-service `GET /policies/{id}` (SERVICE token) at filing time.
