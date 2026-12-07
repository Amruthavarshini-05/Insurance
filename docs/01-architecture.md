# 01 — Service breakdown and architecture

Status: **DRAFT, pending approval** (see `docs/approvals/SPEC_APPROVAL.md`)

## 1. Final service list (10 services + gateway + web app)

| # | Service | Language / framework | Port | Owns (database) | Why it is separate |
|---|---------|---------------------|------|-----------------|--------------------|
| 0 | **api-gateway** | Node.js 22 / Express | 8080 | none | Single entry point: JWT check, rate limiting, blocks `/internal/*`, request IDs, CORS |
| 1 | **auth-service** | Python 3.12 / FastAPI | 8001 | `auth_db`: users, credentials, lockout | Credentials and token issuing are the highest-risk data; isolated blast radius |
| 2 | **customer-service** | Python / FastAPI | 8002 | `customer_db`: customer profiles (PII) | PII has its own retention and access rules |
| 3 | **policy-service** | Python / FastAPI | 8003 | `policy_db`: quotes, policies, status history | Owns the policy lifecycle state machine |
| 4 | **premium-service** | Python / FastAPI | 8004 | `premium_db`: premium rules (versioned), calculation log | Pricing changes often and must be explainable and versioned |
| 5 | **payment-service** | Python / FastAPI | 8005 | `payment_db`: payments, idempotency keys | Added to your list: payments need PCI isolation, idempotency and their own audit trail. Keeping them in policy-service would put money movement in the same blast radius as policy data |
| 6 | **notification-service** | Node.js 22 / Express | 8006 | `notification_db`: notifications | I/O-bound fan-out (email, in-app); different scaling profile |
| 7 | **admin-service** | Python / FastAPI | 8008 | `admin_db`: reviews, event log (reporting read model) | Back-office workflow (underwriting review, campaigns, reports) without owning policy or pricing data |
| 8 | **document-service** (Document/RAG index) | Python / FastAPI | 8007 | `document_db`: document metadata, chunks + embeddings; files in **Azure Blob Storage** | Generates every customer-facing document, accepts admin uploads, stores files in Blob Storage, embeds chunks and serves hybrid (keyword + vector) search |
| 9 | **assistant-service** (RAG generation) | Python / FastAPI | 8009 | `assistant_db`: conversations, messages, feedback | Answers questions with **gpt-oss-20b on Azure AI Foundry**, only from retrieved passages, with validated citations. Separate service so only it holds the model key and it scales on its own |
| 10 | **claims-service** | Python / FastAPI | 8010 | `claims_db`: claims, claim documents + AI results, history; files in **Azure Blob** container `insurance-claims` | Claims hold medical and identity documents, run their own AI validation (OCR + gpt-oss-20b) and have a separate human-approval workflow; isolating them keeps that data and the model key for document checks out of the policy and RAG services |
| – | **web** | TypeScript / React 18 / Vite | 3000 | none | Customer and admin UI (different language from backend, as required) |

Infrastructure: PostgreSQL 16 (one database and one DB user per service, created idempotently by `db-init`), Redis 7 Streams (event bus), Azure Blob Storage (Azurite locally), Azure AI Foundry (gpt-oss-20b), Mailpit (dev SMTP sink).

## 2. Architecture diagram

```mermaid
flowchart LR
  subgraph Clients
    WEB[Web app<br/>React + TS]
    RAGC[RAG consumers<br/>LLM agents / chatbots]
  end

  WEB --> GW
  RAGC --> GW
  GW[API Gateway<br/>Node/Express<br/>JWT · rate limit · /internal block]

  GW --> AUTH[auth-service]
  GW --> CUST[customer-service]
  GW --> POL[policy-service]
  GW --> PREM[premium-service]
  GW --> PAY[payment-service]
  GW --> NOTIF[notification-service<br/>Node]
  GW --> ADM[admin-service]
  GW --> DOC[document-service<br/>Document/RAG index]
  GW --> AST[assistant-service<br/>RAG generation]
  GW --> CLM[claims-service<br/>AI document checks]
  CLM -- "GET /policies/{id}" --> POL
  CLM -- "extract fields (JSON)" --> LLM
  CLM --- CBLOB[(Azure Blob<br/>insurance-claims)]
  CLM --- DBCL[(claims_db)]
  CLM -. claim.* .-> BUS
  BUS -. claim.approved / rejected .-> DOC
  AST -- "POST /rag/search (user's token)" --> DOC
  AST -- "chat completions" --> LLM[(Azure AI Foundry<br/>gpt-oss-20b)]
  DOC --- BLOB[(Azure Blob Storage<br/>documents + uploads)]
  AST --- DBS[(assistant_db)]

  POL -- "GET /internal/customers/by-user" --> CUST
  POL -- "POST /premium/calculate" --> PREM
  PAY -- "GET /policies/{id}" --> POL
  ADM -- "POST /internal/policies/{id}/decision" --> POL
  ADM -- "POST /notifications" --> NOTIF

  AUTH --- DBA[(auth_db)]
  CUST --- DBC[(customer_db)]
  POL --- DBP[(policy_db)]
  PREM --- DBR[(premium_db)]
  PAY --- DBY[(payment_db)]
  NOTIF --- DBN[(notification_db)]
  ADM --- DBM[(admin_db)]
  DOC --- DBD[(document_db)]

  BUS{{Redis Streams<br/>insurance.events}}
  AUTH -. user.registered .-> BUS
  CUST -. customer.* .-> BUS
  POL -. quote.created / policy.* .-> BUS
  PREM -. premium.rules.updated .-> BUS
  PAY -. payment.* .-> BUS
  BUS -. payment.succeeded .-> POL
  BUS -. all lifecycle events .-> NOTIF
  BUS -. all events .-> ADM
  BUS -. quote/policy/payment events .-> DOC
  NOTIF --> SMTP[(SMTP / Mailpit)]
```

## 3. Main flow (buy a policy)

```mermaid
sequenceDiagram
  actor C as Customer
  actor A as Admin/Underwriter
  participant GW as Gateway
  participant P as policy-service
  participant PR as premium-service
  participant AD as admin-service
  participant PY as payment-service
  participant D as document-service
  participant N as notification-service
  C->>GW: POST /api/auth/register, /login (JWT)
  C->>GW: POST /api/customers/me (profile, DOB)
  C->>GW: POST /api/quotes
  GW->>P: forward
  P->>PR: POST /premium/calculate (age, smoker, occupation)
  P-->>D: quote.created → QUOTE document
  C->>GW: POST /api/policies {quote_id}
  P-->>N: policy.submitted → notification
  A->>GW: POST /api/admin/policies/{id}/review APPROVE
  AD->>P: POST /internal/policies/{id}/decision
  P-->>D: policy.approved → APPROVAL notice
  C->>GW: POST /api/payments (Idempotency-Key)
  PY->>P: GET /policies/{id} (amount taken server-side)
  PY-->>P: payment.succeeded
  P-->>D: policy.activated → POLICY_SCHEDULE
  P-->>N: policy.activated → email + in-app
```

## 4. Security architecture

| Layer | Control |
|-------|---------|
| Edge | Gateway verifies JWT (HS256, `iss=insurance-auth`) on all routes except register/login/product catalog. Rate limit 300 req/min/IP (20/min on `/api/auth/*`). `helmet` security headers. Any path containing `/internal` → 404 |
| Service | Every service **re-verifies** the JWT (zero trust) and enforces roles per endpoint (`require_roles`) |
| Roles | `CUSTOMER` (own data only), `UNDERWRITER` (review policies), `ADMIN` (everything back-office), `SERVICE` (service-to-service, 5-minute tokens) |
| Ownership | Customers can only read their own quotes, policies, payments, documents and RAG chunks; checked in the owning service, not only in the UI |
| Credentials | scrypt password hashing (n=2^14), password policy (≥10 chars, letter + digit), 5 failed logins → 15-minute lockout |
| Secrets | Only via environment / secret manager (`JWT_SECRET`, DB passwords). Services refuse to start if `JWT_SECRET` < 32 chars. gitleaks in pre-commit and CI |
| Payments | No card data is stored or accepted: only a tokenised `payment_token` from the PSP. Amount is always read from the policy server-side |
| Data | Database per service with its own DB user (no cross-service SQL). PII is redacted from logs |
| Audit | JSON audit line for every request and business action (actor, role, resource, outcome, request_id) |
| Network (k8s) | NetworkPolicy: only the gateway accepts ingress; databases only reachable from the owning service |

Production hardening (documented, not in the demo): RS256/JWKS keys per environment, mTLS between services (service mesh), transactional outbox for events, Alembic migrations, WAF in front of the gateway.

## 5. Service-to-service communication

- **Synchronous (HTTP + SERVICE JWT)** only where the caller needs an answer now: quote pricing, customer age lookup, payment amount lookup, underwriting decision.
- **Asynchronous (events)** for everything else: documents, notifications, reporting, policy activation.
- Event envelope and catalog: `docs/04-events.md`.

## 6. RAG architecture

```mermaid
flowchart LR
  subgraph Indexing [document-service]
    EV[domain events] --> R[render + output guard]
    UP[admin upload PDF/MD/TXT] --> X[extract + input guard]
    R --> C[chunk by section<br/>300-word windows, 50 overlap]
    X --> C
    C --> E[embed<br/>fastembed bge-small or Azure]
    R --> B[(Azure Blob Storage)]
    X --> B
    E --> V[(document_db<br/>chunks + vectors)]
  end
  subgraph Answering [assistant-service]
    Q[question] --> G1[input guard + rate limit]
    G1 --> S[hybrid search<br/>BM25 + vector, RRF<br/>own + public only]
    S --> T{relevant?}
    T -- no --> NF[not-found reply<br/>no model call]
    T -- yes --> P[prompt: rules + numbered sources]
    P --> M[gpt-oss-20b<br/>Azure AI Foundry]
    M --> G2[output guard<br/>strip reasoning, validate citations]
    G2 --> A[answer + sources]
  end
  V --> S
```

| Decision | Choice | Why |
|----------|--------|-----|
| Generation model | gpt-oss-20b on Azure AI Foundry, OpenAI-compatible Chat Completions over httpx | Your Azure deployment; plain HTTP keeps the client portable across Foundry, Azure OpenAI and Azure ML endpoint shapes |
| Embeddings | `fastembed` BAAI/bge-small-en-v1.5 baked into the image (default); Azure embeddings deployment optional | gpt-oss-20b cannot embed; a local model is free and keeps text inside your network |
| Vector storage | Normalised vectors as JSON on each chunk, cosine computed in the service over access-filtered candidates | Works on PostgreSQL and SQLite, any vector size, no extension; move to pgvector + HNSW beyond ~100k chunks |
| Search | Hybrid: BM25 (with light stemming) + vector, fused with Reciprocal Rank Fusion | Keywords catch policy numbers and exact terms; vectors catch meaning |
| File storage | Azure Blob Storage container `insurance-documents` (private); `generated/…` and `uploads/…` prefixes | Database keeps metadata and chunks only; files are durable, cheap and directly auditable |
| Access control | Retrieval with the caller's own JWT; filter in SQL before ranking | The data owner enforces BR-D3 even if the assistant has a bug |
| Upgrade path | `db-init` creates new databases on existing volumes; document-service migrates v1 rows into Blob Storage at start-up and re-embeds old chunks | No data loss for an already-running installation |


## 7. Claims with AI document validation and human approval

```mermaid
sequenceDiagram
  actor C as Customer
  participant W as Web (Claims)
  participant CL as claims-service
  participant B as Azure Blob (insurance-claims)
  participant AI as gpt-oss-20b (Azure AI Foundry)
  actor O as Claims officer
  C->>W: File a claim (policy, what happened, date, amount)
  W->>CL: POST /claims  (BR-CL1..3: own ACTIVE policy, date in period, amount ≤ sum insured, one open claim)
  CL-->>W: DRAFT + checklist of required documents
  loop each document
    C->>W: Upload file
    W->>CL: POST /claims/{id}/documents
    CL->>B: store original
    CL->>CL: read text (TXT / PDF text / OCR for photos and scans)
    CL->>AI: extract fields as JSON (document text passed as data)
    CL->>CL: rule checks: type, names, dates, amounts, licence validity
    CL-->>W: VALID / INVALID (what to fix) / UNVERIFIED (officer checks)
  end
  C->>W: Submit
  W->>CL: POST /claims/{id}/submit → AI_REVIEW
  CL->>CL: cross-checks + risk flags + suggested amount (background)
  alt document problems
    CL-->>C: ACTION_REQUIRED + message (notification)
  else ready
    CL-->>O: PENDING_APPROVAL (AI recommends APPROVE or REVIEW_CAREFULLY, never rejects)
    O->>CL: POST /claims/{id}/decision  APPROVE amount | REJECT reason | REQUEST_DOCUMENTS reason
    CL-->>C: claim.approved / claim.rejected → notification + CLAIM_DECISION letter (document-service)
  end
```

Guardrails: the model only extracts; deterministic Python rules check; only ADMIN/UNDERWRITER decide (BR-CL5, BR-CL6).
AI findings are staff-only (BR-CL7). If the model is down or a file is unreadable, documents become UNVERIFIED and
the claim still reaches an officer with an `UNVERIFIED_DOCUMENTS` flag; the officer can re-run the AI check later.
