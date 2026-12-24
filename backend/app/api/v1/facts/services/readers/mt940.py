"""
File:    app/api/v1/facts/services/readers/mt940.py
Feature: Read bank data and match feeds (1, 2)
Purpose: Reads older SWIFT statements: MT940 and MT950.
Moved:   from app/facts/adapters/mt940.py. Only the imports changed.
"""
import re
from datetime import UTC, datetime
from decimal import Decimal

from app.api.v1.facts.services.readers.base import BadMessage, NormalEvent

# :61: value date, optional booking date, credit or debit, amount, type, reference
LINE_61 = re.compile(
    r"^(?P<date>\d{6})(\d{4})?(?P<side>RC|RD|C|D)[A-Z]?(?P<amount>\d+,\d{0,2})"
    r"[A-Z][A-Z0-9]{3}(?P<reference>[^/\n]{1,16})"
)


def _fields(text: str) -> list[tuple[str, str]]:
    parts = re.split(r"(?m)^:(\d{2}[A-Z]?):", text.replace("\r", ""))
    return [(parts[i], parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]


def parse_mt(text: str, source: str) -> list[NormalEvent]:
    fields = _fields(text)
    single = dict(fields)
    statement, account = single.get("20"), single.get("25")
    opening = single.get("60F") or single.get("60M") or ""
    currency = opening[7:10]
    if not statement or not account or not re.fullmatch(r"[A-Z]{3}", currency):
        raise BadMessage("The statement number, account or currency is missing.")
    page = single.get("28C", "1").replace("/", "-")

    events: list[NormalEvent] = []
    for tag, value in fields:
        if tag == "61":
            found = LINE_61.match(value)
            if not found:
                raise BadMessage(f"This line cannot be read: {value[:40]}")
            position = len(events) + 1
            # RC cancels a credit, so cash goes out. RD cancels a debit, so cash comes in.
            direction = "in" if found["side"] in ("C", "RD") else "out"
            amount = Decimal(found["amount"].replace(",", "."))
            if amount <= 0:
                raise BadMessage("The amount must be more than zero.")
            events.append(
                NormalEvent(
                    source=source,
                    message_id=f"{statement}/{page}/{position}",
                    type="cash_movement",
                    happened_at=datetime.strptime(found["date"], "%y%m%d").replace(tzinfo=UTC),
                    payload={
                        "account": account,
                        "currency": currency,
                        "direction": direction,
                        "amount": str(amount),
                        "reference": found["reference"].strip(),
                        "counterparty": None,
                        "unscheduled": False,
                    },
                    raw=text,
                )
            )
    if not events:
        raise BadMessage("No cash entries were found.")
    return events
