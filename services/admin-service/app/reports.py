"""KPIs derived from the event log read model."""

from collections import defaultdict
from decimal import Decimal

from insurance_common.timeutil import money, utcnow


def summarize(events: list) -> dict:
    counts: dict[str, int] = defaultdict(int)
    premium = Decimal("0")
    claims_filed: set[str] = set()
    claim_state: dict[str, str] = {}
    paid_out = Decimal("0")
    by_product: dict[str, dict] = defaultdict(
        lambda: {"quotes": 0, "policies_submitted": 0, "policies_active": 0, "premium_collected": Decimal("0")}
    )
    for e in events:
        counts[e.type] += 1
        product = e.data.get("product_code")
        if e.type == "quote.created" and product:
            by_product[product]["quotes"] += 1
        elif e.type == "policy.submitted" and product:
            by_product[product]["policies_submitted"] += 1
        elif e.type == "policy.activated" and product:
            by_product[product]["policies_active"] += 1
        elif e.type.startswith("claim.") and e.data.get("claim_id"):
            claim_id = e.data["claim_id"]
            if e.type == "claim.submitted":
                claims_filed.add(claim_id)
            claim_state[claim_id] = e.type  # events arrive in order per claim
            if e.type == "claim.approved":
                paid_out += Decimal(e.data.get("approved_amount") or "0")
        elif e.type == "payment.succeeded":
            amount = Decimal(e.data.get("amount", "0"))
            premium += amount
            if product:
                by_product[product]["premium_collected"] += amount
    states = list(claim_state.values())
    claims = {
        "submitted": len(claims_filed),
        "awaiting_officer": states.count("claim.ready_for_review"),
        "awaiting_customer": states.count("claim.action_required"),
        "approved": states.count("claim.approved"),
        "rejected": states.count("claim.rejected"),
        "amount_approved": str(money(paid_out)),
    }
    approved, rejected = counts["policy.approved"], counts["policy.rejected"]
    decided = approved + rejected
    return {
        "generated_at": utcnow(),
        "users_registered": counts["user.registered"],
        "quotes_created": counts["quote.created"],
        "policies_submitted": counts["policy.submitted"],
        "policies_approved": approved,
        "policies_rejected": rejected,
        "policies_active": counts["policy.activated"],
        "payments_succeeded": counts["payment.succeeded"],
        "payments_failed": counts["payment.failed"],
        "premium_collected": str(money(premium)),
        "approval_rate": round(approved / decided, 4) if decided else None,
        "claims": claims,
        "by_product": {
            k: {**v, "premium_collected": str(money(v["premium_collected"]))} for k, v in sorted(by_product.items())
        },
    }
