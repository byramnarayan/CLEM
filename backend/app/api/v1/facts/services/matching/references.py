"""
File:    app/api/v1/facts/services/matching/references.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Makes references comparable. The original is always kept and shown.
"""
import re

EMPTY = ("NOTPROVIDED", "NOTPROVIDE", "NONREF", "NOREF", "NONE", "UNKNOWN", "NA")  # words that mean "no reference"
SHORTEST = 6  # a shorter piece fits too many references


def clean(reference: str | None) -> str:
    """Capital letters and digits only. Empty when the bank wrote a word for "no reference", or only zeros."""
    text = re.sub(r"[\W_]", "", reference or "").upper()
    return "" if text in EMPTY or not text.strip("0") else text


def is_shortened(one: str, other: str) -> bool:
    """One cleaned reference is the start or the end of the other."""
    short, long = sorted((one, other), key=len)
    return SHORTEST <= len(short) < len(long) and (long.startswith(short) or long.endswith(short))
