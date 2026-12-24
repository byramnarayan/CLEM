"""
File:    app/api/v1/facts/services/readers/message_reader.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Chooses the right reader for a message. Add a new message type here.
Moved:   from app/facts/adapters/registry.py. Only the imports changed.
"""
from collections.abc import Callable

from app.api.v1.facts.services.readers.base import BadMessage, NormalEvent
from app.api.v1.facts.services.readers.camt import parse_camt
from app.api.v1.facts.services.readers.mt940 import parse_mt

READERS: dict[str, Callable[[str, str], list[NormalEvent]]] = {
    "camt.052": parse_camt,
    "camt.053": parse_camt,
    "camt.054": parse_camt,
    "mt940": parse_mt,
    "mt950": parse_mt,
}


def read_message(format_name: str, text: str, source: str) -> list[NormalEvent]:
    reader = READERS.get(format_name.lower())
    if reader is None:
        raise BadMessage(f"CLEM cannot read {format_name}. It reads: {', '.join(READERS)}.")
    return reader(text, source)
