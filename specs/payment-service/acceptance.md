# payment-service — acceptance criteria

| ID | Given / When / Then | Role |
|----|--------------------|------|
| AC-PAY-01 | Given an own APPROVED policy and a valid token, when POST /payments, then 201 SUCCEEDED, amount = policy annual premium, `payment.succeeded` published (BR-PAY1) | CUSTOMER |
| AC-PAY-02 | Given a token starting `tok_fail`, then 201 FAILED with a reason and `payment.failed` published; a new attempt with a new key is allowed | CUSTOMER |
| AC-PAY-03 | Given the same Idempotency-Key and body again, then 200 with the same payment id and no new event (BR-PAY2) | CUSTOMER |
| AC-PAY-04 | Missing Idempotency-Key → 422; same key with a different policy → 409 | CUSTOMER |
| AC-PAY-05 | Policy not owned or unknown → 404; policy not APPROVED or already paid → 409 (BR-PAY3) | CUSTOMER |
| AC-PAY-06 | Body containing `amount` or card fields → 422 (BR-PAY1, BR-PAY4) | CUSTOMER |
| AC-PAY-07 | CUSTOMER lists only own payments; ADMIN sees all | CUSTOMER, ADMIN |
