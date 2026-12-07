# auth-service — acceptance criteria

| ID | Given / When / Then | Role |
|----|--------------------|------|
| AC-AUTH-01 | Given a new email, when registering with a valid password, then 201 with role CUSTOMER and no password field; `user.registered` is published | public |
| AC-AUTH-02 | Given an existing email (case-insensitive), when registering, then 409 | public |
| AC-AUTH-03 | Given a password without a digit or shorter than 10 chars, when registering, then 422 | public |
| AC-AUTH-04 | Given valid credentials, when logging in, then 200 with a JWT whose `role` and `sub` match the user | public |
| AC-AUTH-05 | Given wrong credentials, when logging in, then 401 with a generic message (no user enumeration) | public |
| AC-AUTH-06 | Given 5 consecutive failures, when logging in again (even with the right password), then 423 for 15 minutes | public |
| AC-AUTH-07 | Given a valid token, when calling `/auth/me`, then 200 with the user; without token 401 | any |
| AC-AUTH-08 | Given an ADMIN, when creating an UNDERWRITER, then 201; a CUSTOMER doing the same gets 403 | ADMIN |
| AC-AUTH-09 | Given `BOOTSTRAP_ADMIN_EMAIL/PASSWORD` env and no admin exists, when the service starts, then one ADMIN is created | system |
| AC-AUTH-10 | Given `JWT_SECRET` shorter than 32 chars, when issuing a token, then the service refuses (guardian) | system |
