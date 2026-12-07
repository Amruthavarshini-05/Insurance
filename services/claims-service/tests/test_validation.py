from datetime import date
from decimal import Decimal

import pytest

from app.validation import names_match, norm_vehicle, parse_amount, parse_date, parse_json_object


@pytest.mark.parametrize(
    "a,b,expected",
    [
        ("Asha Test", "Mrs. Asha Test", True),
        ("ASHA KUMARI TEST", "Asha Test", True),
        ("Test, Asha", "Asha Test", True),
        ("A. Test", "Asha Test", True),
        ("Late Shri Asha Test", "Asha Test", True),
        ("Asha Sharma", "Asha Test", False),
        ("Kiran Rao", "Asha Test", False),
        ("B. Test", "Asha Test", False),
        ("", "Asha Test", False),
        (None, "Asha Test", False),
    ],
)
def test_names_match(a, b, expected):
    assert names_match(a, b) is expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Rs. 45,000.00", Decimal("45000.00")),
        ("₹ 4,50,000/-", Decimal("450000.00")),
        ("INR 1200.5", Decimal("1200.50")),
        (45000, Decimal("45000.00")),
        ("abc", None),
        (None, None),
        ("-5", None),
    ],
)
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize("raw", ["2026-03-04", "04/03/2026", "04-03-2026", "4 Mar 2026", "March 4, 2026"])
def test_parse_date(raw):
    assert parse_date(raw) == date(2026, 3, 4)


def test_parse_date_garbage():
    assert parse_date("sometime last week") is None


def test_parse_json_object_tolerates_wrapping():
    assert parse_json_object('Here you go:\n```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(ValueError):
        parse_json_object("no json here")


def test_norm_vehicle():
    assert norm_vehicle("ka-01 ab 1234") == norm_vehicle("KA01AB1234")
