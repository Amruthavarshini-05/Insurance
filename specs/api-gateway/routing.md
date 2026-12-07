# api-gateway — routing and edge-security spec

The gateway exposes **no business API of its own**. Its contract is this routing table plus the edge rules.
Services' OpenAPI specs define what is behind each prefix (gateway path = `/api` + service path).

## Routing table
| Gateway prefix | Upstream | Public (no JWT) |
|----------------|----------|-----------------|
| `/api/auth` | auth-service | `POST /api/auth/register`, `POST /api/auth/login` |
| `/api/customers` | customer-service | – |
| `/api/quotes`, `/api/policies` | policy-service | – |
| `/api/premium` | premium-service | `GET /api/premium/products` |
| `/api/payments` | payment-service | – |
| `/api/notifications` | notification-service | – |
| `/api/documents`, `/api/rag` | document-service | – |
| `/api/admin` | admin-service | – |
| `/api/assistant` | assistant-service (RAG) | – (30 asks/min per IP) |
| `/api/claims` | claims-service | – |
| `/api/kyc` | customer-service (staff KYC review) | – |

## Edge rules
1. Any path containing `/internal` → 404 (internal APIs are service-to-service only).
2. Unknown prefix → 404 JSON.
3. Non-public route without a valid JWT (HS256, `iss=insurance-auth`, known role) → 401. Services re-verify.
4. Rate limits: 300 requests/min per IP overall; 20/min per IP on `/api/auth/*`.
5. Request bodies over 1 MB → 413 (11 MB for `/api/documents/upload` and `/api/claims/{id}/documents`).
   Upstream timeout 120 s (`PROXY_TIMEOUT_MS`) because AI document checks can take that long.
6. `x-request-id` is generated if absent and forwarded upstream and back to the client.
7. Security headers via helmet; CORS only for `CORS_ORIGINS`.
8. Upstream unreachable → 502 JSON (no stack traces).

## Acceptance criteria
| ID | Criterion |
|----|-----------|
| AC-GW-01 | `GET /api/premium/products` and `POST /api/auth/login` pass without a token |
| AC-GW-02 | `GET /api/policies` without a token → 401; with a valid token → proxied to policy-service as `/policies` with the Authorization header |
| AC-GW-03 | `GET /api/customers/internal/x` or `/api/internal/...` → 404, never proxied |
| AC-GW-04 | Unknown prefix → 404 |
| AC-GW-05 | `x-request-id` is present on every response and forwarded upstream |
| AC-GW-06 | More than 20 auth requests per minute from one IP → 429 |
| AC-GW-07 | Upstream down → 502 |
