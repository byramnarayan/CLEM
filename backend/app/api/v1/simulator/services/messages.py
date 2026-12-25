"""
File:    app/api/v1/simulator/services/messages.py
Feature: Demo bank (12)
Purpose: Writes the bank messages that the simulated bank sends, in the real camt.054 format.
Moved:   from app/simulator/messages.py. Only the imports changed.
"""
from datetime import datetime
from decimal import Decimal
from xml.sax.saxutils import escape

TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.054.001.08">
  <BkToCstmrDbtCdtNtfctn>
    <GrpHdr><MsgId>{message_id}</MsgId><CreDtTm>{moment}</CreDtTm></GrpHdr>
    <Ntfctn>
      <Id>{message_id}</Id>
      <Acct><Id><Othr><Id>{account}</Id></Othr></Id></Acct>
      <Ntry>
        <NtryRef>{reference}</NtryRef>
        <Amt Ccy="{currency}">{amount}</Amt>
        <CdtDbtInd>{side}</CdtDbtInd>
        <Sts><Cd>BOOK</Cd></Sts>
        <BookgDt><DtTm>{moment}</DtTm></BookgDt>
        {servicer}<NtryDtls><TxDtls>
          <Refs><EndToEndId>{reference}</EndToEndId></Refs>
          <RltdPties><{party_tag}><Pty><Nm>{party}</Nm></Pty></{party_tag}></RltdPties>
        </TxDtls></NtryDtls>
        <AddtlNtryInf>{info}</AddtlNtryInf>
      </Ntry>
    </Ntfctn>
  </BkToCstmrDbtCdtNtfctn>
</Document>"""


def camt054(message_id: str, account: str, currency: str, direction: str, amount: Decimal | str,
            reference: str, party: str, moment: datetime, unscheduled: bool = False,
            servicer_ref: str | None = None) -> str:
    credit = direction == "in"
    return TEMPLATE.format(
        message_id=escape(message_id), account=escape(account), currency=currency,
        amount=f"{Decimal(str(amount)):.2f}", reference=escape(reference), party=escape(party),
        side="CRDT" if credit else "DBIT", party_tag="Dbtr" if credit else "Cdtr",
        servicer=f"<AcctSvcrRef>{escape(servicer_ref)}</AcctSvcrRef>" if servicer_ref else "",
        moment=moment.isoformat(), info="Unscheduled" if unscheduled else "Scheduled",
    )
