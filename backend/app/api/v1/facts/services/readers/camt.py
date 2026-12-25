"""
File:    app/api/v1/facts/services/readers/camt.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Reads ISO 20022 cash messages: camt.052 (intraday), camt.053 (statement), camt.054
         (notice).
Moved:   from app/facts/adapters/camt.py. Only the imports changed.
"""
import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from app.api.v1.facts.services.entry_check import EntryDates
from app.api.v1.facts.services.readers.base import BadMessage, NormalEvent

CONTAINERS = ("Rpt", "Stmt", "Ntfctn")
DAY_ZONE = re.compile(r"(Z|[+-]\d{2}:\d{2})$")  # XML allows a zone after a date


def _name(node: Element) -> str:
    return node.tag.rsplit("}", 1)[-1]


def _find(node: Element | None, *path: str) -> Element | None:
    for step in path:
        if node is None:
            return None
        node = next((child for child in node if _name(child) == step), None)
    return node


def _text(node: Element | None, *path: str) -> str | None:
    found = _find(node, *path)
    return found.text.strip() if found is not None and found.text else None


def _when(node: Element | None, name: str) -> tuple[datetime | None, date | None, list[str]]:
    """A date with a time, or a date without one. A missing time is never made up."""
    moment, day = _text(node, "DtTm"), _text(node, "Dt")
    try:
        if moment:
            found = datetime.fromisoformat(moment)
            return (found, None, []) if found.tzinfo else (
                found.replace(tzinfo=UTC), None, ["UTC was assumed" if name == "booking" else
                                                  f"UTC was assumed for the {name} time"])
        if day:
            return None, date.fromisoformat(DAY_ZONE.sub("", day)), []
    except ValueError as error:
        raise BadMessage(f"Bad date: {moment or day}") from error
    return None, None, []


def parse_camt(xml: str, source: str) -> list[NormalEvent]:
    try:
        root = fromstring(xml)
    except (ParseError, DefusedXmlException, ValueError) as error:
        raise BadMessage("This is not valid XML.") from error

    events: list[NormalEvent] = []
    for body in root.iter():
        if _name(body) not in CONTAINERS:
            continue
        account = _text(body, "Acct", "Id", "Othr", "Id") or _text(body, "Acct", "Id", "IBAN")
        container_id = _text(body, "Id")
        if not account or not container_id:
            raise BadMessage("The account or the message id is missing.")
        entries = [child for child in body if _name(child) == "Ntry"]
        for position, entry in enumerate(entries, start=1):
            events.append(_entry(entry, source, container_id, position, account, xml))
    if not events:
        raise BadMessage("No cash entries were found.")
    return events


def _entry(entry: Element, source: str, container_id: str, position: int, account: str,
           xml: str) -> NormalEvent:
    amount_node = _find(entry, "Amt")
    currency = amount_node.get("Ccy") if amount_node is not None else None
    booked_at, booked_on, notes = _when(_find(entry, "BookgDt"), "booking")
    value_at, value_on, more = _when(_find(entry, "ValDt"), "value")
    side = _text(entry, "CdtDbtInd")
    if amount_node is None or not currency or side not in ("CRDT", "DBIT"):
        raise BadMessage("An entry is missing its amount, currency or direction.")
    try:
        amount = Decimal((amount_node.text or "").strip())
    except InvalidOperation as error:
        raise BadMessage("The amount is not a number.") from error
    if amount <= 0 or not amount.is_finite():
        raise BadMessage("The amount must be more than zero.")

    details = _find(entry, "NtryDtls", "TxDtls")
    party = "Dbtr" if side == "CRDT" else "Cdtr"
    name = _text(details, "RltdPties", party, "Pty", "Nm") or _text(details, "RltdPties", party, "Nm")
    reference = (
        _text(details, "Refs", "EndToEndId") or _text(entry, "NtryRef") or f"{container_id}-{position}"
    )
    return NormalEvent(
        source=source,
        message_id=f"{container_id}/{position}",
        type="cash_movement",
        happened_at=booked_at,
        payload={
            "account": account,
            "currency": currency,
            "direction": "in" if side == "CRDT" else "out",
            "amount": str(amount),
            "reference": reference,
            "counterparty": name,
            "unscheduled": (_text(entry, "AddtlNtryInf") or "").lower() == "unscheduled",
            "booking_date": booked_on and booked_on.isoformat(),
            "bank_dates": [t.isoformat() if t else None for t in (booked_at or booked_on, value_at or value_on)],
        },
        raw=xml,
        dates=EntryDates(booked_at, booked_on, value_at, value_on, (*notes, *more)),
    )
