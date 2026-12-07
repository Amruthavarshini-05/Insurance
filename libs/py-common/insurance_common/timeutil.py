from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime | None) -> datetime | None:
    """SQLite drops tzinfo; treat naive datetimes from the DB as UTC."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def age_on(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def money(value) -> Decimal:
    """Round to 2 decimals, ROUND_HALF_UP (domain rule: INR, 2 decimals)."""
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def business_today():
    """Today's business date in the tenant timezone (default Asia/Kolkata)."""
    import os
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo(os.getenv("BUSINESS_TZ", "Asia/Kolkata"))).date()


def inr(amount) -> str:
    """Indian digit grouping for messages: 600000 -> ₹6,00,000 ; 1234.5 -> ₹1,234.50"""
    value = money(amount)
    sign = "-" if value < 0 else ""
    rupees, paise = f"{abs(value):.2f}".split(".")
    head, tail = rupees[:-3], rupees[-3:]
    while len(head) > 2:
        tail = head[-2:] + "," + tail
        head = head[:-2]
    text = f"{head},{tail}" if head else tail
    return f"{sign}₹{text}" + ("" if paise == "00" else f".{paise}")
