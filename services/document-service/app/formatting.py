import re
from decimal import Decimal

from insurance_common.timeutil import money

_UNSAFE = re.compile(r"[\r\n{}]+")


def inr(value) -> str:
    """Indian digit grouping: 1000000 -> ₹10,00,000.00"""
    amount = money(value)
    sign = "-" if amount < 0 else ""
    integer, frac = f"{abs(amount):.2f}".split(".")
    if len(integer) > 3:
        head, tail = integer[:-3], integer[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        integer = ",".join(groups) + "," + tail
    return f"{sign}₹{integer}.{frac}"


def pct(rate) -> str:
    value = (Decimal(str(rate)) * 100).normalize()
    return f"{value:f}%"


def sanitize(value):
    """Input guardian for templates: free text can never start a heading or inject template markers."""
    if isinstance(value, str):
        return _UNSAFE.sub(" ", value).strip()
    if isinstance(value, dict):
        return {k: sanitize(v) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize(v) for v in value]
    return value
