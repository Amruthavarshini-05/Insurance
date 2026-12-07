# admin-service — data model (`admin_db`)

## policy_reviews
id, policy_id, policy_number, decision (APPROVE/REJECT), reason, reviewer_user_id, resulting_status, created_at.

## campaigns
id, audience (ALL_CUSTOMERS/USER), recipient_user_id, subject, body, channels (JSON), sent_by,
notification_id (from notification-service), delivered_count, created_at.

## event_log (read model for reporting and governance)
event_id PK (idempotent insert), type, producer, occurred_at, data JSON, received_at.
Built by consuming every domain event in `docs/04-events.md`.

## Upstream
- policy-service: `GET /policies?status=PENDING_REVIEW`, `POST /internal/policies/{id}/decision` (SERVICE token)
- notification-service: `POST /notifications` (SERVICE token)
