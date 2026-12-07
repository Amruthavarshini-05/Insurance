# auth-service — data model (`auth_db`)

## users
| Column | Type | Notes |
|--------|------|-------|
| id | varchar(32) PK | uuid hex |
| email | varchar(254) unique, lower-cased | login identity |
| full_name | varchar(120) | |
| role | varchar(16) | CUSTOMER / UNDERWRITER / ADMIN |
| password_hash | varchar(255) | `scrypt$n$r$p$salt$hash`; never returned by any API |
| failed_attempts | int | reset on success |
| locked_until | timestamptz null | lockout after 5 failures for 15 min |
| created_at | timestamptz | |

## JWT claims
`sub` (user id), `role`, `email`, `iss=insurance-auth`, `iat`, `exp` (default 60 min), `jti`.

## Events
Publishes `user.registered`.
