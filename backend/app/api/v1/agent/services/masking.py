"""
File:    app/api/v1/agent/services/masking.py
Feature: AI agent (6)
Purpose: Hides bank names before text leaves CLEM, and puts them back in the answer.
Moved:   from app/agent/llm/masking.py. Only the imports changed.
"""
import re
from string import ascii_uppercase


class NameMask:
    def __init__(self, names: list[str]) -> None:
        # Longest first, so "Oak Bank Trust" is not half replaced by "Oak Bank".
        ordered = sorted({n for n in names if n}, key=lambda n: (-len(n), n))
        self._codes = {name: f"Bank {_letters(i)}" for i, name in enumerate(ordered)}
        self._names = {code: name for name, code in self._codes.items()}
        self._find = re.compile("|".join(re.escape(n) for n in ordered), re.IGNORECASE) if ordered else None
        self._lower = {n.lower(): c for n, c in self._codes.items()}

    def hide(self, text: str) -> str:
        return self._find.sub(lambda m: self._lower[m.group().lower()], text) if self._find else text

    def show(self, text: str) -> str:
        return re.sub(r"\bBank [A-Z]{1,2}\b", lambda m: self._names.get(m.group(), m.group()), text)


def _letters(number: int) -> str:
    first = ascii_uppercase[number // 26 - 1] if number >= 26 else ""
    return first + ascii_uppercase[number % 26]
