# notification-service — acceptance criteria

| ID | Given / When / Then | Role |
|----|--------------------|------|
| AC-NOT-01 | When `user.registered` (CUSTOMER) arrives, then the recipient is stored and a welcome notification is created (in-app + email) | system |
| AC-NOT-02 | For each lifecycle event in the template table, the customer gets one notification with the right subject; the same event twice creates one (BR-N1) | system |
| AC-NOT-03 | A user sees only their own notifications in /notifications/me and can mark them read; marking another user's → 404 | any |
| AC-NOT-04 | ADMIN or SERVICE POST /notifications with ALL_CUSTOMERS fans out to all CUSTOMER recipients; USER sends to one; CUSTOMER → 403; invalid body → 422 (BR-N2) | ADMIN, SERVICE |
| AC-NOT-05 | When the mailer fails, the notification is still stored in-app with `email_status=FAILED` | system |
| AC-NOT-06 | Recipient email addresses are never returned by the API | any |
| AC-NOT-07 | GET /notifications is ADMIN only | ADMIN |
