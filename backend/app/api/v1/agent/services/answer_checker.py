"""
File:    app/api/v1/agent/services/answer_checker.py
Feature: AI agent (6)
Purpose: Every claim must point to a record the agent has read, and every number must be in it.
Moved:   from app/agent/checks/claims.py. Only the imports changed.
"""
import json
import re

from app.api.v1.agent.services.masking import references_in

NUMBER = re.compile(r"\d{1,2}:\d{2}|\d[\d,]*(?:\.\d+)?\s?(?:million|[MmKk]\b)?")
FIELD_NAME = re.compile(r"\b[a-z]+(?:_[a-z]+)+\b")
SCALE = {"m": 1_000_000, "million": 1_000_000, "k": 1_000}


def numbers_in(text: str) -> set[str]:
    found = set()
    for token in NUMBER.findall(text):
        if ":" in token:
            hour, minute = token.split(":")
            found.add(f"{int(hour)}:{minute}")
            continue
        plain = re.match(r"[\d,]*(?:\.\d+)?", token).group().replace(",", "")
        unit = token[len(re.match(r"[\d,]*(?:\.\d+)?", token).group()):].strip().lower()
        found.add(f"{float(plain) * SCALE.get(unit, 1):.4f}")
    return found


def unknown_numbers(text: str, records: list[dict]) -> set[str]:
    known: set[str] = set()
    for record in records:
        known |= numbers_in(json.dumps(record, ensure_ascii=False))
    return numbers_in(text) - known


def unknown_references(text: str, records: list[dict]) -> set[str]:
    """Codes such as REF-B that are in the text and not in the hidden records."""
    return references_in(text) - references_in(json.dumps(records, ensure_ascii=False))


def check_claims(claims: list[dict], seen: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """Splits claims into the ones we can show and the ones we must drop, with the reason."""
    good, bad = [], []
    for claim in claims:
        text = str(claim.get("text", "")).strip()[:600]
        ids = [str(i) for i in claim.get("records", [])]
        if not text:
            continue
        problem = None
        if not ids:
            problem = "It has no record."
        elif any(i not in seen for i in ids):
            problem = "It points to a record the agent did not read."
        elif unknown_numbers(text, [seen[i] for i in ids]):
            problem = "It has a number that is not in the record."
        elif unknown_references(text, [seen[i] for i in ids]):
            problem = "It names a reference that is not in the record."
        if problem:
            bad.append({"text": text, "records": ids, "problem": problem})
        else:
            # A field name such as "still_missing" is made readable.
            plain = FIELD_NAME.sub(lambda name: name.group().replace("_", " "), text)
            good.append({"text": plain, "records": ids})
    return good, bad
