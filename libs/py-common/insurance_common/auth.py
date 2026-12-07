"""JWT authentication and role-based access control (RBAC).

Guardrails:
- The signing secret is read from the environment only (never from code) and must be >= 32 chars.
- Tokens must carry exp/sub/iss and a known role, otherwise 401.
- Endpoints declare allowed roles with ``require_roles``; anything else gets 403.
"""

from __future__ import annotations

import os
import time
import uuid
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

ISSUER = "insurance-auth"
ALGORITHM = "HS256"

CUSTOMER = "CUSTOMER"
ADMIN = "ADMIN"
UNDERWRITER = "UNDERWRITER"
SERVICE = "SERVICE"
ROLES = {CUSTOMER, ADMIN, UNDERWRITER, SERVICE}


def jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError("JWT_SECRET must be set in the environment and be at least 32 characters")
    return secret


@dataclass(frozen=True)
class Principal:
    sub: str
    role: str
    email: str | None = None

    @property
    def is_staff(self) -> bool:
        return self.role in {ADMIN, UNDERWRITER, SERVICE}


def issue_token(sub: str, role: str, email: str | None = None, ttl_seconds: int = 3600) -> str:
    if role not in ROLES:
        raise ValueError(f"Unknown role {role}")
    now = int(time.time())
    payload = {
        "sub": sub,
        "role": role,
        "email": email,
        "iss": ISSUER,
        "iat": now,
        "exp": now + ttl_seconds,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, jwt_secret(), algorithm=ALGORITHM)


def decode_token(token: str) -> Principal:
    try:
        data = jwt.decode(
            token,
            jwt_secret(),
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            options={"require": ["exp", "sub", "iss"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from exc
    role = data.get("role")
    if role not in ROLES:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid role claim")
    return Principal(sub=data["sub"], role=role, email=data.get("email"))


_bearer = HTTPBearer(auto_error=False)


def get_principal(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Missing bearer token", headers={"WWW-Authenticate": "Bearer"}
        )
    principal = decode_token(creds.credentials)
    request.state.principal = principal  # picked up by the audit middleware
    return principal


def require_roles(*roles: str):
    allowed = set(roles)

    def dependency(principal: Principal = Depends(get_principal)) -> Principal:
        if principal.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient role")
        return principal

    return dependency


def service_token(service_name: str) -> str:
    """Short-lived token for service-to-service calls (role SERVICE)."""
    return issue_token(sub=f"service:{service_name}", role=SERVICE, ttl_seconds=300)
