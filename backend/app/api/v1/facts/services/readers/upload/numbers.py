"""
File:    app/api/v1/facts/services/readers/upload/numbers.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Reads an amount. The person chooses the format, because 1.234 means different things in
         different countries.
Moved:   from app/facts/upload/numbers.py. Only the imports changed.
"""
import re
from decimal import Decimal

FORMATS = {
    "1,234.56": (re.compile(r"\d{1,3}(,\d{3})+(\.\d{1,2})?|\d+(\.\d{1,2})?"), ",", "."),
    "1.234,56": (re.compile(r"\d{1,3}(\.\d{3})+(,\d{1,2})?|\d+(,\d{1,2})?"), ".", ","),
    "12,34,567.89": (re.compile(r"\d{1,2}(,\d{2})*,\d{3}(\.\d{1,2})?|\d+(\.\d{1,2})?"), ",", "."),
}
LARGEST = Decimal(10) ** 15


def read_signed(value: object, number_format: str) -> Decimal | None:
    """The same, for an amount that can be below zero."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        found = read_amount(abs(value), number_format)
        return -found if found is not None and value < 0 else found
    text = str(value).strip()
    found = read_amount(text.removeprefix("-"), number_format)
    return -found if found is not None and text.startswith("-") else found


def write_number(value: object, number_format: str) -> str:
    """A number of Excel as text that `read_signed` reads back."""
    return str(value).replace(".", FORMATS[number_format][2])


def read_amount(value: object, number_format: str) -> Decimal | None:
    """Returns None when the value does not fit the format. It never guesses."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):  # a real number in Excel has no commas or points to misread
        exact = Decimal(str(value))
        return exact if exact.is_finite() and exact == round(exact, 2) and 0 <= exact < LARGEST else None
    pattern, thousands, point = FORMATS[number_format]
    text = str(value).strip()
    if not text.isascii() or not pattern.fullmatch(text):
        return None
    amount = Decimal(text.replace(thousands, "").replace(point, "."))
    return amount if amount < LARGEST else None
