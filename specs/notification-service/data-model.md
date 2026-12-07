# notification-service — data model (`notification_db`)

## recipients (directory built from `user.registered`)
user_id PK, email, full_name, role, created_at. Used to resolve emails and the ALL_CUSTOMERS audience.

## notifications (one row per recipient)
id PK, batch_id, recipient_user_id, recipient_email (never returned by the API), subject, body,
source (SYSTEM | ADMIN), event_type (null for admin), in_app (bool), email_status
(SENT | FAILED | SKIPPED (no address) | NOT_REQUESTED), source_event_id (unique per recipient → idempotent),
created_at, read_at.

A broadcast fans out to every known CUSTOMER at send time; customers registering later do not receive it.

## Templates (event → notification), channels IN_APP + EMAIL
| Event | Subject |
|-------|---------|
| user.registered (CUSTOMER only) | Welcome to Acme Insurance |
| quote.created | Your {product} quote is ready |
| policy.submitted | Application {policy_number} received |
| policy.approved | Application {policy_number} approved – payment due |
| policy.rejected | Update on application {policy_number} |
| payment.succeeded | Payment received for {policy_number} |
| payment.failed | Payment failed for {policy_number} |
| policy.activated | Policy {policy_number} is now active |
| claim.submitted | Claim {claim_number} received |
| claim.action_required | Action needed on claim {claim_number} |
| claim.approved | Claim {claim_number} approved |
| claim.rejected | Update on claim {claim_number} |
| kyc.verified | KYC complete |
| kyc.rejected | KYC document not accepted |
| kyc.needs_review | KYC document received |
