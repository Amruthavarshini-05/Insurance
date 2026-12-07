"""Record access by role (docs/02 §4f). One table decides who may do what to which record.

    authorize(p, "claim", "read", owner_id=claim.customer_user_id)

* a role that may never do the action        → 403
* "own" permission and someone else's record → 404 (no hint that the record exists)
Every denial is audited as `access.denied`.
"""

from __future__ import annotations

import os
from decimal import Decimal

from fastapi import HTTPException

from .audit import audit
from .auth import ADMIN, CUSTOMER, SERVICE, UNDERWRITER, Principal

OWN, ANY = "own", "any"

POLICY: dict[str, dict[str, dict[str, str]]] = {
    "customer_profile": {
        CUSTOMER: {"read": OWN, "update": OWN},
        UNDERWRITER: {"read": ANY},
        ADMIN: {"read": ANY},
        SERVICE: {"read": ANY},
    },
    "kyc": {
        CUSTOMER: {"read": OWN, "upload": OWN, "download": OWN},
        UNDERWRITER: {"read": ANY, "decide": ANY, "download": ANY},
        ADMIN: {"read": ANY, "decide": ANY, "download": ANY},
        SERVICE: {"read": ANY},
    },
    "claim": {
        CUSTOMER: {"file": OWN, "read": OWN, "upload": OWN, "submit": OWN, "download": OWN},
        UNDERWRITER: {"read": ANY, "review": ANY, "decide": ANY, "revalidate": ANY, "download": ANY},
        ADMIN: {"read": ANY, "review": ANY, "decide": ANY, "revalidate": ANY, "download": ANY},
    },
}


def underwriter_claim_limit() -> Decimal:
    return Decimal(os.getenv("UNDERWRITER_CLAIM_LIMIT", "200000"))


def allowed(p: Principal, resource: str, action: str, owner_id: str | None = None) -> bool:
    scope = POLICY.get(resource, {}).get(p.role, {}).get(action)
    if scope == ANY:
        return True
    return scope == OWN and owner_id is not None and owner_id == p.sub


def authorize(p: Principal, resource: str, action: str, owner_id: str | None = None, *, not_found: str = "Not found"):
    scope = POLICY.get(resource, {}).get(p.role, {}).get(action)
    if scope == ANY or (scope == OWN and owner_id is not None and owner_id == p.sub):
        return
    audit(
        "access.denied",
        service="access-policy",
        actor=p.sub,
        role=p.role,
        resource=resource,
        outcome="DENIED",
        attempted=action,
    )
    if scope == OWN:
        raise HTTPException(404, not_found)
    raise HTTPException(403, f"Your role ({p.role}) can't {action} this {resource.replace('_', ' ')}")


def matrix() -> list[dict]:
    """For docs and the admin UI: the table as rows."""
    return [
        {"resource": r, "role": role, "action": a, "scope": s}
        for r, roles in POLICY.items()
        for role, actions in roles.items()
        for a, s in actions.items()
    ]
