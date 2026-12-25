"""
File:    app/api/v1/checks/services/record_checks.py
Feature: Checks and report (11)
Purpose: The six checks. Each one returns the records that are wrong, and the records that it could
         not look at. Add a check here, and it appears on the page.
Moved:   from app/checks/rules.py. Only the imports changed.
"""
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

from app.api.v1.checks.services.check_facts import CheckFacts, bank_balances
from app.api.v1.decision.services.planner.account_plan import main_row
from app.api.v1.decision.services.planner.saved_plans import funding_cases, rebuilt
from app.core.clock import show_time
from app.core.money import show_money


@dataclass
class Found:
    looked_at: str  # what was checked, in words
    wrong: list[str] = field(default_factory=list)
    not_seen: list[str] = field(default_factory=list)  # parts that could not be checked, and why


def balances(facts: CheckFacts) -> Found:
    day, found, counted = facts.day, Found(""), 0
    for account_id, expected in bank_balances(facts).items():
        account, shown = day.reference.accounts[account_id], day.balance(account_id)
        if shown != expected:
            found.wrong.append(f"{account.name}: CLEM shows {show_money(shown, account.currency)}, but the bank's "
                               f"messages give {show_money(expected, account.currency)}")
        elif not day.feed_ok(account_id):
            found.not_seen.append(f"{account.name}: its bank feed is silent, so new movements cannot be seen")
        elif rows := day.missing_rows(account_id).movements:
            found.not_seen.append(f"{account.name}: bank movements that wait in quarantine: {rows}")
        elif old := day.old_opening(account_id):
            found.not_seen.append(f"{account.name}: its opening balance is of {old}")
        else:
            counted += 1
    found.looked_at = f"{counted} of {len(day.reference.accounts)} accounts agree with the bank's messages"
    return found


def owners(facts: CheckFacts) -> Found:
    cases, found = list(facts.day.open_cases()), Found("")
    for case in cases:
        gone = ["no owner"] if case.owner_id not in facts.day.reference.users else []
        gone += ["no deadline"] if case.clock_ends_at is None else []
        if gone:
            found.wrong.append(f"Case {case.id} has {' and '.join(gone)}: {case.title}")
    found.looked_at = f"open cases: {len(cases)}"
    return found


def two_people(facts: CheckFacts) -> Found:
    decided = [p for p in facts.proposals if p.decided_by_id is not None]
    users = facts.day.reference.users
    return Found(f"answered proposals: {len(decided)}", [
        f"Proposal {p.id} on case {p.case_id}: {users[p.decided_by_id].name} proposed it and also answered it"
        for p in decided if p.decided_by_id == p.proposed_by_id])


def counted_once(facts: CheckFacts) -> Found:
    """The same bank message, or the same money, must not add to a balance twice."""
    used = [m for m in facts.day.movements if facts.day.counts(m)]
    found, by_message, matched = Found(f"movements that count in a balance: {len(used)}"), defaultdict(list), \
        defaultdict(Decimal)
    for m in used:
        by_message[m.event_id].append(m)
    for event_id, rows in by_message.items():
        if len(rows) > 1:
            found.wrong.append(f"Bank message EV-{event_id} was counted {len(rows)} times, as "
                               + ", ".join(f"MV-{m.id}" for m in rows))
    for link in facts.matches:
        matched[link.movement_id] += link.amount
    for m in used:
        if matched[m.id] and matched[m.id] > (counts := m.amount - m.excess_amount):
            found.wrong.append(f"MV-{m.id} ({m.reference}) counts for {show_money(counts)}, but "
                               f"{show_money(matched[m.id])} of expected cash was matched to it")
    return found


def feeds(facts: CheckFacts) -> Found:
    day, heard = facts.day, [f for f in facts.day.feeds.values() if not f.by_file]
    found = Found(f"bank feeds: {len(heard)}")
    for feed in heard:
        if day.now - feed.last_heartbeat > timedelta(minutes=feed.limit_minutes):
            found.wrong.append(f"{feed.name}: last signal at {show_time(feed.last_heartbeat)}, and its limit is "
                               f"{feed.limit_minutes} minutes")
    return found


def plans(facts: CheckFacts) -> Found:
    """Each case must show the same payment and the same gap as the plan of its account. A plan can be built again."""
    day, found, compared = facts.day, Found(""), 0
    if not day.planner_on:
        return Found("The plan for each account does not decide today, so there is nothing to compare")
    for account_id, plan in day.plans.items():
        name, main = day.reference.accounts[account_id].name, main_row(plan.result)
        if rebuilt(plan) != plan.result:
            found.wrong.append(f"{name}: plan {plan.version} gives another answer when it is built again")
        for case in funding_cases(day, account_id):
            card = day.cards.get(case.id)
            if card is None or main is None or "joint" not in card.inputs:
                continue
            compared += 1
            shown = [(r["inputs"]["payment"] or {}).get("reference") for r in ({"inputs": card.inputs}, main)]
            gaps = [r["shortfall"] for r in (card.result, main["result"])]
            if shown[0] != shown[1] or gaps[0] != gaps[1]:
                found.wrong.append(f"Case {case.id} shows a gap of {show_money(gaps[0])} for {shown[0]}, but the plan "
                                   f"of {name} shows {show_money(gaps[1])} for {shown[1]}")
    found.looked_at = f"cases compared with the plan of their account: {compared}"
    return found


@dataclass(frozen=True)
class Check:
    key: str
    name: str
    why: str
    run: Callable[[CheckFacts], Found]


CHECKS = (
    Check("balances", "Balances are right", "Each balance equals the opening balance plus the movements that the bank "
          "confirmed.", balances),
    Check("owners", "No case is forgotten", "Every open case has an owner and a deadline.", owners),
    Check("two_people", "Two people decided", "Nobody approved their own proposal.", two_people),
    Check("counted_once", "Cash is counted once", "No bank movement is counted twice.", counted_once),
    Check("plans", "Cases and plans agree", "A case shows the same gap as the plan of its account.", plans),
    Check("feeds", "Every feed is heard", "Every bank feed gave a signal within its limit.", feeds),
)
