"""
File:    app/api/v1/report/services/excel_report.py
Feature: Checks and report (11)
Purpose: One case as an Excel file: the decision, the evidence, the approvals and the history.
Moved:   from app/report/case_report.py. Only the imports changed.
"""
from datetime import datetime

from app.api.v1.report.services.workbook import Report
from app.core.clock import zone

STATUS = {"pending": "Waiting for approval", "approved": "Approved", "rejected": "Rejected", "stale": "Out of date",
          "failed": "Funding did not arrive", "not_confirmed": "Approved, but the funding is not confirmed",
          "replaced": "Replaced by a newer decision"}
RESULT = {"settled": "Paid", "failed": "Missed its deadline", "safe": "No longer at risk", "waiting": "Not known yet"}


def case_report(case: dict) -> bytes:
    """`case` is the same data as the case screen, so the two always agree."""
    report = Report()
    report.sheet("Decision", [44, 40, 24, 24], _decision(case))
    report.sheet("Evidence", [34, 60, 24, 24], _evidence(case))
    report.sheet("Approvals", [40, 18, 40, 22, 24, 22, 46], _approvals(case))
    report.sheet("History", [22, 20, 18, 80, 40], [(
        "Everything that happened", ["Time", "Step", "By", "What", "Records"],
        [[_time(e["at"]), e["move"].replace("_", " "), e["by"], e["text"], ", ".join(e["evidence"])]
         for e in case["timeline"]])])
    return report.as_bytes()


ORIGIN = {"made-up": "Made-up demo data", "real": "Your own data", "mixed": "Your own data and made-up demo data"}


def _decision(case: dict) -> list:
    decided, newest, outcome = case["decided_card"], case["card"], case["outcome"]
    facts = [["Case", f"{case['id']}: {case['title']}"], ["Type", case["type_name"]], ["Step", case["step"]],
             ["Critical", "Yes" if case["critical"] else "No"], ["Why it has this mark", case["why_marked"]],
             ["Owner", case["owner"]["name"]], ["Account", case["account"] or "None"], ["Currency", case["currency"]],
             ["Opened", _time(case["opened_at"])], ["Closed", _time(case["closed_at"]) or "Still open"],
             ["Report made at (demo clock)", _time(case["now"])],
             ["Data", ORIGIN.get(case["data_origin"], ORIGIN["made-up"])]]
    blocks = [("Case", [], facts)]
    if case["figures"]:
        f = case["figures"]
        blocks.append(("Cash on the account now", [], [
            ["Bank balance", f["bank_balance"]], ["Usable cash", f["usable"]], ["Under review", f["under_review"]],
            ["Held debits", f["held_debits"]], ["Committed funding", f["committed"]]]))
    if case["plan_version"]:
        linked = ", ".join(f"{c['id']}: {c['title']}" for c in case["linked_cases"]) or "None"
        blocks.append(("Plan for the account", [], [["Plan version", case["plan_version"]],
                                                    ["Other cases that this plan covers", linked]]))
    if decided:
        blocks += _card("The card that people decided on", decided)
    if newest and (decided is None or newest["version"] != decided["version"]):
        blocks += _card("The newest card", newest)
    if outcome:
        blocks.append(("What really happened", [], [
            ["Result", outcome["note"]], ["Real cost", float(outcome["actual_cost"])]]))
    return blocks


def _card(name: str, card: dict) -> list:
    payment = card["payment"]
    blocks = []
    blocks.append((f"{name}: card {card['version']}", [], [
        ["Advice", card["headline"]], ["Made at", _time(card["made_at"])],
        ["Shortfall or amount at risk", float(card["shortfall"])],
        ["Payment at risk", f"{payment['reference']} to {payment['party']}" if payment else "None"],
        ["Payment amount", float(payment["amount"]) if payment else "None"],
        ["Chance of a shortfall", _percent(card["chance"], 0)],
        *([["Careful limit, used for the advice", _percent(card["chance_used"], 1)]] if "chance_used" in card else []),
        ["Acting is worth it above", _percent(card["break_even"], 1)],
        ["Decide by", _time(card["decide_by"]) or "No time limit"], *[["Note", n] for n in card["notes"]]]))
    blocks.append(("Choices", ["Choice", "Can it be used?", "Cost if needed", "Cost if not needed"], [
        [o["label"], "Yes" if o["available"] else f"No. {o['why_not']}", float(o["cost_if_needed"]),
         float(o["cost_if_not_needed"])] for o in card["options"]]))
    for item in card["explain"]:
        blocks.append((f"How is this calculated? {item['title']}", [], [
            ["Rule", item["formula"]], *[[f["name"], f["value"]] for f in item["figures"]],
            ["What it does not know", item["limit"]]]))
    return blocks


def _evidence(case: dict) -> list:
    expected, work = case["expected"], case["investigation"]
    blocks = []
    if expected:
        blocks.append(("Expected cash", [], [
            ["Reference", expected["reference"]], ["From", expected["party"]],
            ["Clearing agent", expected["clearing_agent"]], ["Amount", float(expected["amount"])],
            ["Arrived so far", float(expected["settled"])], ["Due", _time(expected["due_at"])],
            ["Status", expected["status"]]]))
    if work:
        who = "The AI agent, checked by CLEM" if work["mode"] == "agent" else "CLEM's fixed text, without AI"
        blocks.append(("Explanation", [], [["Written by", who], ["Likely cause", work["cause"]]]))
        blocks.append(("Claims and their records", ["Records", "Claim"],
                       [[", ".join(c["records"]), c["text"]] for c in work["claims"]]))
    blocks.append(("Messages from banks", ["Time", "Message", "Read as"],
                   [[_time(m["received_at"]), m["text"], m["category"]] for m in case["messages"]]))
    blocks.append(("Every version of the advice", ["Made at", "Advice", "Shortfall", "Chance"],
                   [[_time(v["made_at"]), f"Card {v['version']}: {v['headline']}", float(v["shortfall"]),
                     "" if v["chance"] is None else f"{v['chance'] * 100:.0f}%"] for v in case["versions"]]))
    return blocks


def _approvals(case: dict) -> list:
    columns = ["What", "Amount", "Proposed by", "Proposed at", "Answered by", "Answered at", "Status and reasons"]
    rows = []
    for p in case["proposals"]:
        by = p["decided_by"]
        said = " ".join(filter(None, [f"{STATUS[p['status']]}.", p["reason"], p["decision_reason"]]))
        rows.append([p["label"], float(p["amount"]), p["proposed_by"]["name"], _time(p["proposed_at"]),
                     by["name"] if by else "", _time(p["decided_at"]), said])
        rows += [[f"   Part: {part['label']}", float(part["amount"]), "", "", "", "", part["state"].capitalize()]
                 for part in p["parts"] or []]
    payments = [[p["reference"], float(p["amount"]), _decision_words(p), p["proposed_by"] or "",
                 p["approved_by"] or "", RESULT[p["result"]]] for p in case["payments"]]
    names = ["Payment", "Amount", "Decision", "Proposed by", "Approved by", "Result"]
    return [("Payments in this case", names, payments),
            ("Who proposed and who approved", columns, rows)]


def _decision_words(payment: dict) -> str:
    if not payment["decision"]:
        return "No decision yet"
    return f"{payment['decision']}. {STATUS[payment['status']]}."


def _percent(share: float | None, digits: int) -> str:
    return "Not used" if share is None else f"{share * 100:.{digits}f}%"


def _time(moment: datetime | str | None) -> str:
    if not moment:
        return ""
    if isinstance(moment, str):
        moment = datetime.fromisoformat(moment)
    return moment.astimezone(zone()).strftime("%d %b %Y %H:%M")
