"""Payment service provider (PSP) abstraction."""

import uuid
from dataclasses import dataclass
from typing import Protocol


@dataclass
class ChargeResult:
    success: bool
    provider_ref: str | None
    failure_reason: str | None = None


class PaymentProvider(Protocol):
    def charge(self, *, amount: str, currency: str, token: str, reference: str) -> ChargeResult: ...


class MockProvider:
    """Deterministic PSP for dev/test: tokens starting with tok_fail are declined."""

    def charge(self, *, amount: str, currency: str, token: str, reference: str) -> ChargeResult:
        if token.startswith("tok_fail"):
            return ChargeResult(False, None, "Payment declined by issuer (mock PSP)")
        return ChargeResult(True, f"psp_{uuid.uuid4().hex[:16]}")
