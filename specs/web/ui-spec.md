# web — UI spec

Single-page app (React + TypeScript). Talks only to the gateway (`/api/*`). The token is kept in
`sessionStorage` (cleared when the tab closes). Role decides which workspace is shown.

## Screens
| Screen | Role | API calls |
|--------|------|-----------|
| Sign in / Register | public | `POST /api/auth/login`, `POST /api/auth/register` |
| Profile | CUSTOMER | `GET/POST/PUT /api/customers/me` |
| Get a quote | CUSTOMER | `GET /api/premium/products`, `POST /api/quotes` |
| My quotes → Apply | CUSTOMER | `GET /api/quotes`, `POST /api/policies` |
| My policies → Pay | CUSTOMER | `GET /api/policies`, `POST /api/payments` (Idempotency-Key = `crypto.randomUUID()`) |
| Documents + Ask (RAG) | CUSTOMER | `GET /api/documents`, `GET /api/documents/{id}`, `POST /api/rag/search` |
| Claims | CUSTOMER | `GET /api/claims/requirements`, `POST /api/claims`, `GET /api/claims`, `GET /api/claims/{id}`, `POST /api/claims/{id}/documents` (multipart), `POST /api/claims/{id}/submit` (polls while `AI_REVIEW`) |
| KYC | CUSTOMER | `GET /api/customers/me/kyc`, `POST /api/customers/me/kyc/documents` (multipart) |
| Home | CUSTOMER | `GET /api/customers/me`, `GET /api/policies`, `GET /api/claims`, `GET /api/claims/cover` |
| Plans | CUSTOMER | `GET /api/premium/products`, `POST /api/premium/calculate`, `GET /api/claims/requirements`, `POST /api/quotes`, `POST /api/policies` |
| Notifications | any | `GET /api/notifications/me`, `POST /api/notifications/{id}/read` |
| Underwriting queue | ADMIN, UNDERWRITER | `GET /api/admin/policies/pending`, `POST /api/admin/policies/{id}/review` |
| KYC reviews | ADMIN, UNDERWRITER | `GET /api/kyc?needs_review=true`, `GET /api/kyc/{customer_id}`, `POST /api/kyc/{customer_id}/documents/{id}/decision` |
| Claims desk | ADMIN, UNDERWRITER | `GET /api/claims?status=`, `GET /api/claims/{id}/review`, `POST /api/claims/{id}/decision`, `POST /api/claims/{id}/revalidate`, `GET /api/claims/{id}/documents/{doc}/file` |
| Premium rules | ADMIN (read: UNDERWRITER) | `GET /api/premium/rules`, `PUT /api/premium/rules/{code}` |
| Send notification | ADMIN | `POST /api/admin/notifications` |
| Reports + events | ADMIN (reports: UNDERWRITER) | `GET /api/admin/reports/summary`, `GET /api/admin/events` |
| Staff users | ADMIN | `POST /api/auth/users` |

## Acceptance criteria
| ID | Criterion |
|----|-----------|
| AC-WEB-01 | Money is shown in Indian format (`₹10,00,000.00`) |
| AC-WEB-02 | API errors show the `detail` message from the service (FastAPI validation arrays are flattened) |
| AC-WEB-03 | A 401 from any call signs the user out |
| AC-WEB-04 | Customers never see admin screens; admins never see customer screens (server still enforces roles) |
| AC-WEB-05 | Payment form never asks for card numbers — only a PSP token (demo: `tok_demo_success`, `tok_fail_demo`) |
| AC-WEB-06 | Filing a claim lists the documents it will need before the claim is started |
| AC-WEB-07 | Each uploaded claim document shows its AI result (checked / needs fixing / officer will check) and every check; Submit stays disabled while a required document is missing or needs fixing |
| AC-WEB-08 | The customer never sees AI risk flags, recommendation or suggested amount; the claims desk shows them next to (not inside) the decision form |
| AC-WEB-10 | KYC shows PAN + one ID proof; each upload shows its checks and the masked number; Apply is disabled with a link to KYC until it is verified |
| AC-WEB-11 | The quote form refuses a sum insured outside the product range, and the claim form refuses an amount above the cover left, before calling the server |
| AC-WEB-12 | Customer Home shows the journey (profile → KYC → plan → approval → payment) until a policy is active, then the active policies with cover left and days left; items needing action (pay, fix KYC, claim documents) are listed with a button |
| AC-WEB-13 | Plans: choosing a product card opens its details right below (who it's for, covered / not covered, good to know, limits from `/premium/products`, claim documents from `/claims/requirements`) |
| AC-WEB-14 | Plans: the premium updates live (debounced `POST /premium/calculate` with the customer's own age, smoking and occupation) as cover and term sliders move; "Get this quote" creates the quote and the apply form follows in place |
| AC-WEB-09 | The decision button names the action and amount (e.g. "Approve ₹38,000.00"); reject / ask for documents require a reason |
