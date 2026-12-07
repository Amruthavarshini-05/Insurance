"""Premium formula (docs/02-domain-context.md §3). Pure functions, no I/O."""

from __future__ import annotations

from decimal import Decimal

from insurance_common.timeutil import money

THOUSAND = Decimal("1000")


class PricingError(ValueError):
    """Input outside the product's configured bounds (BR-Q2)."""


def age_factor(rule: dict, age: int) -> Decimal:
    for band in rule["age_bands"]:
        if band["min_age"] <= age <= band["max_age"]:
            return Decimal(str(band["factor"]))
    bands = rule["age_bands"]
    raise PricingError(f"age {age} is outside the insurable range {bands[0]['min_age']}-{bands[-1]['max_age']}")


def check_bounds(rule: dict, sum_insured: Decimal, term_years: int) -> None:
    lo, hi = Decimal(rule["min_sum_insured"]), Decimal(rule["max_sum_insured"])
    if not lo <= sum_insured <= hi:
        raise PricingError(f"sum_insured must be between {lo} and {hi}")
    if not rule["min_term_years"] <= term_years <= rule["max_term_years"]:
        raise PricingError(f"term_years must be between {rule['min_term_years']} and {rule['max_term_years']}")


def calculate(
    rule: dict, *, sum_insured: Decimal, term_years: int, age: int, smoker: bool, occupation_class: str
) -> dict:
    sum_insured = Decimal(str(sum_insured))
    check_bounds(rule, sum_insured, term_years)
    factor = age_factor(rule, age)
    risk = Decimal("1")
    if smoker:
        risk += Decimal(rule["smoker_loading"])
    risk += Decimal(rule["occupation_loadings"][occupation_class])

    base = money(sum_insured / THOUSAND * Decimal(rule["base_rate_per_thousand"]))
    loaded = money(base * factor * risk)
    minimum = money(rule["min_premium"])
    net = max(loaded, minimum)
    gst_rate = Decimal(rule["gst_rate"])
    gst = money(net * gst_rate)
    total = money(net + gst)
    return {
        "base_premium": str(base),
        "age_factor": str(factor),
        "risk_multiplier": str(risk),
        "loaded_premium": str(loaded),
        "min_premium_applied": loaded < minimum,
        "net_premium": str(net),
        "gst_rate": str(gst_rate),
        "gst": str(gst),
        "total_premium": str(total),
    }
