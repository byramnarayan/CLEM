"""
File:    app/api/v1/agent/services/template.py
Feature: AI agent (6)
Purpose: A fixed explanation and message, used when the language model is off, slow or wrong.
Moved:   from app/agent/template.py. Only the imports changed.
"""
from app.api.v1.agent.services.reason_checker import late_with_same_agent
from app.api.v1.agent.services.tools.readonly_tools import TOOLS
from app.api.v1.agent.services.tools.snapshot import Snapshot, flow_record
from app.core.clock import show_time

AGENT_IS_SHARED_WHEN = 2


def explain(shot: Snapshot) -> tuple[str, list[dict]]:
    case, flow = shot.case, shot.flow
    if case.type == "late_receipt" and flow:
        record = flow_record(shot, flow)
        claims = [{"text": f"{record['reference']} was due at {record['due']}. {record['still_missing']} is still "
                           "missing.", "records": [record["id"]]}]
        cause = f"The money from {record['bank']} has not arrived, and the reason is not known yet."
        if flow.settled_amount:
            cause = (f"Only part of the money from {record['bank']} has arrived. {record['still_missing']} is still "
                     "missing, and the reason is not known yet.")
        for message in TOOLS["get_bank_messages"].run(shot)[:1]:
            topic = (message["topic"] or "not read yet").replace("_", " ")
            claims.append({"text": f"{message['bank']} sent a message. Topic: {topic}.", "records": [message["id"]]})
            if message["topic"]:
                cause = f"{record['bank']} answered. The likely reason is: {topic}."
        shared = late_with_same_agent(shot)
        if len(shared) >= AGENT_IS_SHARED_WHEN:
            cause = f"{len(shared)} late receipts today use {record['clearing_agent']}. This may be one shared problem."
            claims.append({"text": f"These receipts are late and all use {record['clearing_agent']}.",
                           "records": [r["id"] for r in shared]})
        for past in TOOLS["get_past_delays"].run(shot):
            claims.append({"text": f"{past['more_than_90_minutes']} of {past['receipts_on_earlier_days']} past "
                                   f"receipts from {past['bank']} came more than 90 minutes late.",
                           "records": [past["id"]]})
        silent = [f for f in TOOLS["get_feed_status"].run(shot) if f["state"] == "silent"]
        if silent and not shot.day.feed_ok(case.account_id):
            cause = "The bank feed is silent, so the money may have arrived without CLEM seeing it."
            claims.append({"text": f"{silent[0]['feed']} has been silent since {silent[0]['last_signal']}.",
                           "records": [silent[0]["id"]]})
        return cause, claims
    if case.type == "wrong_amount" and shot.card:
        card = TOOLS["get_decision_card"].run(shot)[0]
        text = (f"The payment says {card['payment_says']}. The schedule says {card['schedule_says']}."
                if card.get("schedule_says") else "No expected payment was found.")
        return "The amount may have been typed wrongly.", [{"text": text, "records": [card["id"]]}]
    if case.type == "duplicate":
        moves = [m for m in TOOLS["get_account_movements"].run(shot)]
        this = next((m for m in moves if m["id"] == f"MV-{case.movement_id}"), None)
        same = [m for m in moves if this and m["reference"] == this["reference"]]
        return "The bank may have sent the same credit twice.", [
            {"text": f"{this['reference']} was booked {len(same)} times." if this else "One movement came twice.",
             "records": [m["id"] for m in same]}]
    if case.type == "overpayment":
        this = next((m for m in TOOLS["get_account_movements"].run(shot) if m["id"] == f"MV-{case.movement_id}"), None)
        return "The bank sent more than was planned. The extra money may belong to someone else.", [
            {"text": f"{this['reference']} came with more money than the plan says.", "records": [this["id"]]}
        ] if this else []
    return "The reason is not known yet. A person should check.", []


def draft(shot: Snapshot) -> str:
    flow = shot.flow
    if shot.case.type == "late_receipt" and flow:
        amount = shot.money(flow.remaining, flow.account_id)
        return (f"Subject: Status of {flow.reference}\n\nHello,\n\nWe expected {amount} from you at "
                f"{show_time(flow.due_at)} today under reference {flow.reference}. We cannot see it on our account.\n\n"
                "Please tell us whether it was sent, the time it was sent, and the tracking number (UETR). "
                "If it is on hold, please tell us the reason and the expected release time.\n\nThank you.")
    if shot.case.type == "wrong_amount" and flow:
        planned = shot.money(flow.remaining, flow.account_id)
        return (f"Subject: Please check payment {flow.reference}\n\nHello,\n\nThe amount on payment {flow.reference} "
                f"does not match its schedule, which says {planned}. Please check the amount and send a corrected "
                "payment if it is wrong. The payment stays on hold until then.\n\nThank you.")
    if shot.case.type == "duplicate":
        return ("Subject: Possible duplicate credit\n\nHello,\n\nThe same reference and amount were booked on our "
                "account two times today. Please confirm whether the second booking is correct. If it is not, "
                "please send us the reversal details.\n\nThank you.")
    if shot.case.type == "overpayment":
        return ("Subject: You may have sent too much\n\nHello,\n\nA credit on our account today is larger than the "
                "amount that we expected. Please tell us what the extra money is for, or ask for it back. We do not "
                "use it until then.\n\nThank you.")
    return ("Subject: Question about a movement on our account\n\nHello,\n\nWe see a movement on our account today "
            "that we did not expect. Please tell us what it is for.\n\nThank you.")
