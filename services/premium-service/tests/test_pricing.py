from decimal import Decimal

import pytest

from app.pricing import PricingError, calculate
from app.seed import SEED_RULES


def calc(product, si, age, smoker=False, occ="LOW", term=None):
    rule = SEED_RULES[product]
    return calculate(
        rule,
        sum_insured=Decimal(si),
        term_years=term or rule["min_term_years"],
        age=age,
        smoker=smoker,
        occupation_class=occ,
    )


def test_ac_pre_02_term_life_worked_example_min_premium():
    b = calc("TERM_LIFE", "1000000", 35, occ="MEDIUM", term=20)
    assert b["base_premium"] == "1200.00"
    assert b["loaded_premium"] == "1716.00"
    assert b["min_premium_applied"] is True
    assert (b["net_premium"], b["gst"], b["total_premium"]) == ("2000.00", "0.00", "2000.00")


def test_ac_pre_03_health_smoker_high_risk():
    b = calc("HEALTH", "500000", 40, smoker=True, occ="HIGH")
    assert b["base_premium"] == "9000.00"
    assert b["risk_multiplier"] == "1.35"
    assert b["total_premium"] == "15187.50"


def test_ac_pre_04_motor_gst():
    b = calc("MOTOR", "500000", 30)
    assert (b["net_premium"], b["gst"], b["total_premium"]) == ("12500.00", "2250.00", "14750.00")


@pytest.mark.parametrize("si,age,term", [("100000", 30, 10), ("1000000", 70, 10), ("1000000", 30, 2)])
def test_ac_pre_05_bounds(si, age, term):
    with pytest.raises(PricingError):
        calc("TERM_LIFE", si, age, term=term)


def test_rounding_half_up():
    b = calc("HEALTH", "333333.33", 36)  # 333.33333 * 18 = 5999.99994 -> 6000.00 ; *1.25 = 7500.00
    assert b["base_premium"] == "6000.00"
    assert b["total_premium"] == "7500.00"
