from datetime import date
from decimal import Decimal

import pytest

from ledgerline.parsing import parse_amount, parse_date


def test_parse_amount_indian_grouping():
    assert parse_amount("1,23,456.00") == 123456.0


def test_parse_amount_rupee_symbol():
    assert parse_amount("₹ 2,480.00") == 2480.0


def test_parse_amount_passes_numbers_through():
    assert parse_amount(1789.2) == Decimal("1789.2")  # exact, not the nearest binary fraction


def test_parse_amount_empty_is_none():
    assert parse_amount("") is None


def test_parse_date_iso():
    assert parse_date("2026-04-25") == date(2026, 4, 25)


def test_parse_date_with_slashes():
    # Policy §1: Indian vendors print the day first. (This test used to expect 4 March.)
    assert parse_date("03/04/2026") == date(2026, 4, 3)


def test_parse_date_day_first_when_unambiguous():
    assert parse_date("25/04/2026") == date(2026, 4, 25)


def test_parse_date_day_first_with_dashes_and_dots():
    assert parse_date("03-04-2026") == parse_date("03.04.2026") == date(2026, 4, 3)


def test_parse_date_year_first_is_never_swapped():
    assert parse_date("2026-04-03") == parse_date("2026/04/03") == date(2026, 4, 3)


@pytest.mark.parametrize("printed, value", [
    ("Rs. 25,370/-", "25370"),          # dev_010's total
    ("Rs 2,150.00", "2150.00"),
    ("Rs.500", "500"),
    ("INR 5,00,000.00", "500000.00"),
    ("₹1,23,456.78", "123456.78"),
    ("₹ 1,23,456/- only", "123456"),
    ("1.5 lakh", "150000"),
    ("Rs. 2 Lakhs", "200000"),
    ("₹1.25 crore", "12500000"),
    ("$1,298.00", "1298.00"),
    ("USD 1,298.00", "1298.00"),
    ("-0.40", "-0.40"),
    ("- ₹0.40", "-0.40"),
    ("₹ -0.40", "-0.40"),
    ("(0.40)", "-0.40"),
    ("(-) 0.40", "-0.40"),
    ("19,880.10", "19880.10"),
])
def test_parse_amount_printed_forms(printed, value):
    result = parse_amount(printed)
    assert isinstance(result, Decimal)
    assert result == Decimal(value)


@pytest.mark.parametrize("printed", [
    "1.234,56",         # European: would be 1.23 or 1,23,456 depending on the guess
    "1234,56",
    "5,000.00 Cr",      # credit or crore?
    "1 lakh 20 thousand",
    "see attached",
    True,
    float("nan"),
])
def test_parse_amount_refuses_to_guess(printed):
    with pytest.raises(ValueError):  # the document goes to review as processing_error
        parse_amount(printed)
