"""
File:    app/api/v1/cases/services/feedback.py
Feature: Case handling (5)
Purpose: Saves what people say about CLEM's marks and advice. This is what CLEM learns from.
Moved:   from app/cases/actions/feedback.py. Only the imports changed.
"""
from sqlalchemy import select

from app.api.v1.cases.services.common import find_case, find_open_case, need_reason
from app.api.v1.cases.services.history import record
from app.api.v1.cases.services.roles import need
from app.core.clock import real_now
from app.core.errors import ClemError
from app.models import Case, Feedback, Investigation, User
from app.worker.day import Day

MARK_REASONS = {
    "agree": "The mark is right",
    "client_impact": "It affects an important client",
    "amount_matters": "The amount is too large to leave",
    "deadline_matters": "The deadline is too close",
    "usually_arrives": "This bank usually pays in time",
    "small_impact": "The effect is small",
    "known_issue": "We already know about this",
    "other": "Another reason",
}


def save_feedback(day: Day, user: User, case: Case, kind: str, old: str, new: str, code: str,
                  text: str) -> Feedback:
    flow = day.flows.get(case.expected_id) if case.expected_id else None
    row = Feedback(
        kind=kind, case_ref=case.title, case_key=case.key, old_value=old, new_value=new,
        reason_code=code, reason_text=text.strip()[:1000], user_id=user.id, user_name=user.name,
        at=real_now(), features=dict(case.features),
        context={"type": case.type, "party_id": flow.counterparty_id if flow else None,
                 "account_id": case.account_id, "rule_mark": case.rule_critical,
                 "case_id": case.id, "business_time": day.now.isoformat()},
        source="person",
    )
    day.session.add(row)
    return row


def review_mark(day: Day, user: User, case_id: int, critical: bool, code: str, text: str) -> None:
    """Agree with the critical mark, or correct it. A correction always needs a reason."""
    need(user, "review")
    case = find_open_case(day, case_id)
    if code not in MARK_REASONS:
        raise ClemError("Please pick a reason from the list.", "bad_reason")
    changed = critical != case.critical
    if changed:
        text = need_reason(text)
        if code == "agree":
            raise ClemError("Please say why the mark should change.", "bad_reason")
    words = {True: "critical", False: "not critical"}
    save_feedback(day, user, case, "critical", words[case.critical], words[critical], code, text)
    detail = f"{MARK_REASONS[code]}. {text}".strip()
    if changed:
        record(day.session, case, "corrected_mark", user.name, day.now,
               f"Changed from {words[case.critical]} to {words[critical]}. {detail}")
        case.critical, case.critical_by = critical, "person"
    else:
        record(day.session, case, "agreed_mark", user.name, day.now,
               f"Agreed that this is {words[critical]}. {text}".strip())


def review_advice(day: Day, user: User, case_id: int, useful: bool, text: str) -> None:
    need(user, "give_feedback")
    case = find_case(day, case_id)
    if not useful:
        text = need_reason(text)
    card = day.cards.get(case.id)
    advice = card.advice if card else "none"
    save_feedback(day, user, case, "advice", advice, advice if useful else "disagreed",
                  "agree" if useful else "other", text)
    record(day.session, case, "feedback", user.name, day.now,
           f"{'Agreed' if useful else 'Did not agree'} with the advice. {text}".strip(),
           [f"CARD-{case.id}.{card.version}"] if card else [])


def review_explanation(day: Day, user: User, case_id: int, useful: bool, text: str) -> None:
    """Good explanations become examples for the AI agent."""
    need(user, "give_feedback")
    case = find_case(day, case_id)
    latest = day.session.scalar(select(Investigation).where(Investigation.case_id == case.id)
                                .order_by(Investigation.id.desc()).limit(1))
    if latest is None:
        raise ClemError("There is no explanation to review yet.", "no_explanation")
    row = save_feedback(day, user, case, "explanation", latest.mode, "useful" if useful else "not useful",
                        "agree" if useful else "other", text)
    row.context = {**row.context, "explanation": {"cause": latest.cause,
                                                  "claims": [c["text"] for c in latest.claims]}}
    record(day.session, case, "feedback", user.name, day.now,
           f"Said the explanation was {'useful' if useful else 'not useful'}. {text}".strip())
