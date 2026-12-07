"""Test helpers shared by all Python services."""

from __future__ import annotations

import os
from pathlib import Path

TEST_SECRET = "test-only-secret-not-for-production-0123456789"


def set_test_env() -> None:
    os.environ.setdefault("JWT_SECRET", TEST_SECRET)
    os.environ.pop("REDIS_URL", None)


def auth_header(role: str = "CUSTOMER", sub: str = "user-1", email: str | None = "asha@example.com") -> dict:
    from .auth import issue_token

    return {"Authorization": f"Bearer {issue_token(sub, role, email)}"}


def spec_path(service: str) -> str:
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "specs" / service / "openapi.yaml"
        if candidate.exists():
            return str(candidate)
    # fall back to repo-relative path from the current working directory
    for parent in Path.cwd().resolve().parents:
        candidate = parent / "specs" / service / "openapi.yaml"
        if candidate.exists():
            return str(candidate)
    raise FileNotFoundError(f"spec for {service} not found")
