"""Real bank formats: camt and MT940. Bad files are refused with a clear message."""
from datetime import UTC, datetime

import pytest

from app.api.v1.facts.services.readers.base import BadMessage
from app.api.v1.facts.services.readers.message_reader import read_message
from app.api.v1.simulator.services.messages import camt054

MOMENT = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)
MT940 = """:20:STMT1
:25:NOSTRO-USD-1
:28C:12/1
:60F:C260105USD1000,00
:61:2601050105C1500000,00NTRFALD-10221//X
:61:2601050105D250,5NTRFFEE-1
:62F:C260105USD1501249,50
"""


def test_camt054():
    event = read_message("camt.054", camt054("M1", "A-1", "USD", "in", "12.30", "REF & CO", "Bank <X>", MOMENT), "B")[0]
    assert event.payload["amount"] == "12.30" and event.payload["direction"] == "in"
    assert event.payload["reference"] == "REF & CO" and event.payload["counterparty"] == "Bank <X>"
    assert event.happened_at == MOMENT and event.message_id == "M1/1"


def test_mt940():
    first, second = read_message("MT940", MT940, "B")
    assert (first.payload["amount"], first.payload["direction"], first.payload["reference"]) == (
        "1500000.00", "in", "ALD-10221")
    assert (second.payload["amount"], second.payload["direction"]) == ("250.5", "out")


@pytest.mark.parametrize(("name", "text"), [
    ("camt.054", "not xml"), ("camt.054", "<a/>"), ("mt940", "hello"), ("pdf", "x"),
    ("camt.054", '<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><a>&x;</a>'),
    ("camt.054", camt054("M1", "A", "USD", "in", "0", "R", "P", MOMENT)),
])
def test_bad_files_are_refused(name, text):
    with pytest.raises(BadMessage):
        read_message(name, text, "B")
