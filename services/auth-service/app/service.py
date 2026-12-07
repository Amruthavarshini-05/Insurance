import os
from datetime import timedelta

from fastapi import HTTPException
from insurance_common.audit import audit
from insurance_common.auth import issue_token
from insurance_common.timeutil import as_utc, utcnow
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import User
from .security import DUMMY_HASH, hash_password, verify_password

SERVICE = "auth-service"
MAX_FAILED_ATTEMPTS = 5
LOCKOUT = timedelta(minutes=15)


def token_ttl() -> int:
    return int(os.getenv("TOKEN_TTL_SECONDS", "3600"))


def create_user(db: Session, bus, *, email: str, password: str, full_name: str, role: str, actor=None, rid=None):
    email = email.lower()
    if db.scalar(select(User).where(User.email == email)):
        audit(
            "user.create",
            service=SERVICE,
            actor=actor,
            resource=email,
            outcome="FAILURE",
            request_id=rid,
            reason="duplicate",
        )
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=email, full_name=full_name, role=role, password_hash=hash_password(password))
    db.add(user)
    db.commit()
    audit(
        "user.create",
        service=SERVICE,
        actor=actor or user.id,
        resource=f"user:{user.id}",
        request_id=rid,
        role_granted=role,
    )
    bus.publish(
        "user.registered",
        {"user_id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
        correlation_id=rid,
    )
    return user


def login(db: Session, *, email: str, password: str, rid=None) -> tuple[str, User]:
    email = email.lower()
    user = db.scalar(select(User).where(User.email == email))
    now = utcnow()
    if user is None:
        verify_password(password, DUMMY_HASH)  # constant-ish timing, no user enumeration
        audit("auth.login", service=SERVICE, resource=email, outcome="FAILURE", request_id=rid, reason="unknown")
        raise HTTPException(401, "Invalid email or password")
    locked_until = as_utc(user.locked_until)
    if locked_until and locked_until > now:
        audit("auth.login", service=SERVICE, actor=user.id, outcome="FAILURE", request_id=rid, reason="locked")
        raise HTTPException(423, "Account temporarily locked. Try again later.")
    if not verify_password(password, user.password_hash):
        user.failed_attempts += 1
        if user.failed_attempts >= MAX_FAILED_ATTEMPTS:
            user.locked_until = now + LOCKOUT
            user.failed_attempts = 0
        db.commit()
        audit("auth.login", service=SERVICE, actor=user.id, outcome="FAILURE", request_id=rid, reason="password")
        raise HTTPException(401, "Invalid email or password")
    user.failed_attempts = 0
    user.locked_until = None
    db.commit()
    audit("auth.login", service=SERVICE, actor=user.id, role=user.role, request_id=rid)
    return issue_token(user.id, user.role, user.email, ttl_seconds=token_ttl()), user


def bootstrap_admin(db: Session, bus) -> None:
    email = os.getenv("BOOTSTRAP_ADMIN_EMAIL")
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD")
    if not email or not password:
        return
    if db.scalar(select(User).where(User.role == "ADMIN")):
        return
    create_user(db, bus, email=email, password=password, full_name="Platform Admin", role="ADMIN", actor="system")
