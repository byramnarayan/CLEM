"""
File:    app/api/v1/agent/services/masking.py
Feature: AI agent (6)
Purpose: Hides names and references before text leaves CLEM, and puts them back in the answer. The AI service only ever
         sees codes such as "Bank A" and "REF-B".
"""
import re
from string import ascii_uppercase

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ExpectedFlow, Movement, PaymentInstruction
from app.reference_cache import Reference

CODE = re.compile(r"\b(?:Bank |REF-|ACCOUNT-|PERSON-)[A-Z]{1,3}\b")
REFERENCE_CODE = re.compile(r"\bREF-[A-Z]{1,3}\b")
# Things that look like a reference, also when CLEM does not know them: a tracking number (UETR), a long number, or
# capital letters with digits, such as an IBAN. CLEM's own record ids stay, because the answer must name them.
LOOKS_LIKE_ONE = re.compile(
    r"(?<![\w-])(?!(?:FL|EV|MV|FD|CARD|HIST)-\d)(?:"
    r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}|\d{8,}"
    r"|(?=[A-Z0-9/-]*\d)(?=[A-Z0-9/-]*[A-Z])[A-Z0-9][A-Z0-9/-]{5,})(?![\w-])")
COMMON = {"our", "the", "bank", "lender", "first", "national", "united"}  # a first word that names nobody


class NameMask:
    def __init__(self, names: list[str], references: list[str] = (), accounts: list[str] = (),
                 people: list[str] = ()) -> None:
        self._codes: dict[str, str] = {}  # the real text in small letters: its code
        self._names: dict[str, str] = {}  # the code: the real text
        self._count: dict[str, int] = {}
        for prefix, values in (("Bank ", names), ("ACCOUNT-", accounts), ("PERSON-", people), ("REF-", references)):
            # Longest first, so "Oak Bank Trust" is not half replaced by "Oak Bank".
            for value in sorted({v.strip() for v in values if v and v.strip()}, key=lambda v: (-len(v), v)):
                self._add(prefix, value)
        ordered = sorted(self._codes, key=lambda v: (-len(v), v))
        # Not inside a longer word, and not inside a number such as 13:00 or 1,250.50.
        self._find = re.compile(r"(?<![\w$])(?<!\d[.,:])(?:" + "|".join(re.escape(v) for v in ordered)
                                + r")(?!\w)(?![.,:]\d)", re.IGNORECASE) if ordered else None
        # People often write only "Kestrel". With a capital letter that is a name too.
        self._short: dict[str, str] = {}
        for name in sorted({n for n in names if n}, key=lambda n: (-len(n), n)):
            word = name.split()[0]
            if len(word) > 3 and word.lower() not in COMMON:
                self._short.setdefault(word, self._codes[name.strip().lower()])
        words = "|".join(map(re.escape, self._short))
        self._find_short = re.compile(rf"\b(?:{words})\b") if words else None

    def _add(self, prefix: str, value: str) -> str:
        if value.lower() not in self._codes:
            number = self._count.get(prefix, 0)
            self._count[prefix] = number + 1
            code = prefix + _letters(number)
            self._codes[value.lower()], self._names[code] = code, value
        return self._codes[value.lower()]

    def hide(self, text: str) -> str:
        if self._find:
            text = self._find.sub(lambda m: self._codes[m.group().lower()], text)
        if self._find_short:
            text = self._find_short.sub(lambda m: self._short[m.group()], text)
        return LOOKS_LIKE_ONE.sub(lambda m: m.group() if CODE.fullmatch(m.group()) else self._add("REF-", m.group()),
                                  text)

    def hide_all(self, value):
        """The same for every text inside a record. The names of the fields stay."""
        if isinstance(value, str):
            return self.hide(value)
        if isinstance(value, dict):
            return {k: self.hide_all(v) for k, v in value.items()}
        return [self.hide_all(v) for v in value] if isinstance(value, list | tuple) else value

    def show(self, text: str) -> str:
        return CODE.sub(lambda m: self._names.get(m.group(), m.group()), text)


def references_in(text: str) -> set[str]:
    return set(REFERENCE_CODE.findall(text))


def full_mask(reference: Reference, references: list[str]) -> NameMask:
    """Hides everything that names a bank, an account, a person or a payment."""
    parties, accounts = reference.parties.values(), reference.accounts.values()
    return NameMask([*(p.name for p in parties), *(p.clearing_agent for p in parties),
                     *(text for _, text in reference.aliases.values()),
                     *(a.correspondent for a in accounts)], references,
                    [*(a.code for a in accounts), *(a.name for a in accounts)],
                    [text for u in reference.users.values() for text in (u.name, u.email) if text])


def known_references(session: Session) -> list[str]:
    """Every reference and number that a bank or a plan gave us today."""
    found: set[str] = set()
    for columns in ((ExpectedFlow.reference, ExpectedFlow.uetr), (PaymentInstruction.reference,),
                    (Movement.reference, Movement.servicer_ref, Movement.uetr, Movement.end_to_end_id)):
        for row in session.execute(select(*columns)):
            found |= {value for value in row if value}
    return sorted(found)


def _letters(number: int) -> str:
    """A to Z, then AA, AB and so on."""
    text = ""
    number += 1
    while number:
        number, rest = divmod(number - 1, 26)
        text = ascii_uppercase[rest] + text
    return text
