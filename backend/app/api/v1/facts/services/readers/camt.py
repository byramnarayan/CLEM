"""
File:    app/api/v1/facts/services/readers/camt.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Reads ISO 20022 cash messages: camt.052 (intraday), camt.053 (statement), camt.054
         (notice).
Moved:   from app/facts/adapters/camt.py. Only the imports changed.
"""
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from app.api.v1.facts.services.readers.base import BadMessage, NormalEvent

CONTAINERS = ("Rpt", "Stmt", "Ntfctn")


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


def _moment(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as error:
        raise BadMessage(f"Bad date: {text}") from error
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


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
    booked = _moment(_text(entry, "BookgDt", "DtTm") or _text(entry, "BookgDt", "Dt"))
    side = _text(entry, "CdtDbtInd")
    if amount_node is None or not currency or booked is None or side not in ("CRDT", "DBIT"):
        raise BadMessage("An entry is missing its amount, currency, time or direction.")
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
        happened_at=booked,
        payload={
            "account": account,
            "currency": currency,
            "direction": "in" if side == "CRDT" else "out",
            "amount": str(amount),
            "reference": reference,
            "counterparty": name,
            "unscheduled": (_text(entry, "AddtlNtryInf") or "").lower() == "unscheduled",
        },
        raw=xml,
    )
