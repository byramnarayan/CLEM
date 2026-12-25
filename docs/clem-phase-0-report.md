# CLEM Phase 0 report: the system as it is today

Date: 2026-12-25. Code checked: `main` at `ee6068b`. No code was changed.
Trials ran on temporary local databases, with the AI agent and Chronos off. The Neon database was not used.

## 1. Where each feature lives

Backend paths start at `backend/app/api/v1/`. Screens are in `frontend/src/app/(screens)/`.

| Feature (spec section 2) | Main files | Tables | Endpoints | Screen |
|---|---|---|---|---|
| Bank data loading | `facts/services/readers/` (`camt.py`, `mt940.py`, `event_store.py`, `file_upload.py`, `upload/`) | event, movement, expected_flow, payment_instruction, bank_message | `/uploads/samples`, `/uploads/check`, `/uploads/load`, `/bank-files` | feeds |
| Matching | `facts/services/matching/matcher.py`, `worker/pipeline.py` (`_match`, `receive`), `cases/services/review.py` (`answer_match`) | match, movement, expected_flow | `/cases/{id}/matches/{id}/answer` | cases/[id] |
| Feed watching | `facts/services/matching/feed_monitor.py`, `worker/pipeline.py` (`_feeds`) | feed | `/feeds` | feeds |
| Cash position | `worker/day.py` (`balance`), `estimates/services/position_view.py`, `balance_projector.py` | account, movement, forecast, unscheduled_day | `/position` | position |
| Arrival chance | `estimates/services/arrival_chance.py`, `arrival_stress.py` | receipt_history | inside the card | cases/[id] |
| Decision card | `decision/services/` (`inputs.py`, `advice_rules.py`, `cost_calculator.py`, `funding_plan.py`, `cards.py`) | decision_card | `/cases/{id}`, `/cases/{id}/cards/{v}/check`, `/cases/{id}/what-if` | cases/[id] |
| Approval, two-person rule | `cases/services/approval.py`, `funding.py`, `roles.py` | proposal, expected_flow (kind "funding") | `/cases/{id}/propose`, `/cases/{id}/proposals/{id}/answer` | cases/[id] |
| Clocks, history | `cases/services/deadline_clock.py`, `history.py`, `outcomes.py`, `lifecycle.py` | case, case_event, outcome | `/cases` | home, cases/[id] |
| AI explanation | `agent/services/` (`investigator.py`, `masking.py`, `replies.py`) | investigation | `/cases/{id}/investigate` | cases/[id] |
| Learning | `estimates/learning/` | feedback, feedback_result, model_version, limit_suggestion | routes in `estimates/learning/routes.py` | learning |
| Stress | `stress/` | stress_scenario, stress_run | routes in `stress/routes.py` | stress |
| Value, Checks, Report | `value/`, `checks/`, `report/` | read other tables | `/value`, `/checks`, case report | value, checks, cases/[id] |

One change at a time: `backend/app/worker/engine.py`, `changing()`. The lock is inside one backend process only.

## 2. Test results

| Check | Result |
|---|---|
| Backend tests | 295 passed, 0 failed |
| Frontend tests | 30 passed, 0 failed |
| Backend style (ruff) | passed |
| Frontend types (tsc) | passed |
| Frontend build | not run |

## 3. The two bugs. Both are still there

**Bug 1, second payment blocked.** Plan: EXT-1001 $5M in at 12:45 (late), EXT-2001 $14M out at 14:00, EXT-2002 $3M out at 15:00.
Borrowing $2M was approved and EXT-2001 settled. The card then said "Borrow $3M", but proposing gave 409
`already_decided`, and EXT-2002 failed. Cause: `cases/services/approval.py`, `propose()`, checks `approved_proposal(case)` for the whole case.
An approved "Wait and accept the risk" blocks the case in the same way, even for the same payment.

**Bug 2, old bank dates.** A camt.054 and an MT940 credit dated yesterday were accepted. EXT-1001 became settled with $5M,
but the balance stayed at $12M. The same row by CSV was refused. Cause: `event_store.py` saves the date without a check,
and `worker/day.py` later reads only movements from today.
It also saves a false past delay of -1,435 minutes for Marlow Savings, which the arrival chance then uses.

## 4. The spec's new tests on today's code

| Test | Today | Spec |
|---|---|---|
| 21 pending, then booked | $17M already while pending, then a duplicate case | $12M, then $17M |
| 22 reversal | $12M is right, but the receipt stays settled and an unusual cash case opens | Receipt and case reopened |
| 23 camt.054 and camt.053 | $17M is right, but a false duplicate case opens | $17M |
| 26 two $2.5M credits, by CSV | $17M, no duplicate | Same. Passes today |
| 27 $4,999,975 | $16,999,975, but a "$25 is short" case opens | $25 charge, no case |
| 28 $50M credit | $62M usable, and no case | $17M usable, $45M held |
| 30 one credit fits two receipts | Only the first receipt is suggested. $12M usable | Both shown, none selected |
| 31 NOTPROVIDED | Matched by reference | Never matched by reference |
| 32 two late receipts | Two cases with separate cards, each says "Borrow $2M" | One plan, two linked cases |

Tests 24, 25, 29 and 33 to 41 were not judged here. Test 33 was tried, but the other demo payments of the day changed the card.

## 5. Differences between the spec and the code

1. **Tests 1 to 20 are not in the spec file or the repo.** Phases 1 and 2 cannot pass their gates without them.
2. **Minimum balance "$0, as today" is only half right.** The paying account may go to $0. An account that lends cash keeps $500,000 (`cash_buffer`).
3. **Checker limit.** Today it is $10M for each proposal, not for each day.
4. **Arrival chance.** Today the advice uses the plain average. A range is only shown. It is a 90% range by another method:
   10 clean cases give 23.8%, not 25.9%.
5. **Exact decimals.** The database, balance and approval use decimals. The card, costs and planner use floating point, rounded to cents.
6. **"Never delete history".** The database blocks changes to event, decision_card, case_event, forecast and feedback.
   It does not protect approved proposals. **Start the day again** empties the day's tables, history included.
7. **Bank entry status.** `movement.status` is edited in place. The original `event` row is never changed.
8. **Message identity** is the source name plus the message id and line number. The source name is typed by the person.
   The same file with another source name counted as new. The servicer's reference and UETR are not read.
9. **camt** ignores the status (BOOK or PDNG), value date, reversal mark and balances. A time without an offset is read as UTC.
10. **MT** reads the value date as the booking date and skips the entry date. RC and RD change the direction but are not linked.
    An MT credit of today counts as 05:30 India time, so it saves a false early arrival (-435 minutes in the trial).
11. **409 answers** hold a message and a code, not the current plan.
12. **One card for each case** already looks at the whole account, but picks one payment. So two cases show the same shortfall.
13. **Some matches with the spec already:** 10 + 10 + 10 = 30 minutes to decide, combined funding, two-person rule in the database,
    cards that can be rebuilt, and no bulk updates of approvals.
14. **AI masking** hides bank names, not references. This was read in the code, not in a live request.

## 6. Existing tests that later phases will probably change

This is a forecast from reading the tests. Each change will be shown with old and new results first.

| Phase | Tests | Why |
|---|---|---|
| 1 | `test_api.py::test_bank_file_is_counted_once` (may stay the same) | Its MT940 file is dated 5 January 2026, so its entries will be held |
| 2 | None expected | |
| 3 | `test_checks.py` balance and counted-once tests (may stay the same) | They read the balance rules that change |
| 4 | None expected. `test_more_exceptions.py` match tests must still pass | |
| 5 | `test_estimates.py::test_worked_example`, `test_exact_and_simulated_risk_agree`; `test_late_receipt.py::test_shortfall_amount_cause_and_chance`, `test_wait_first_then_borrow` | Cautious limit instead of average |
| 5 | `test_approval.py`, `test_combined_plan.py`, `test_late_receipt.py::test_a_second_payment_hit_by_the_same_receipt_gets_its_own_case` | One plan for each account, approval for each action |
| 6 | `test_upload.py::test_one_bad_row_stops_the_whole_file` and the unknown-bank row | Good rows load, bad rows go to quarantine |
| 7 | `test_learning.py`, `test_feedback.py::test_train_approve_and_roll_back` | New training stops |
| 7 | `test_stress.py`, `test_value.py`, `test_explain_and_report.py` | They read the new plan |

## 7. Not checked

- The Neon database: old wrong matches there are not counted yet. Phase 1 lists them as a dry run.
- The bank rules in spec section 3 (Fedwire, SEPA, BNY, NatWest). They were not checked against the sources.
- The screens were not clicked. The AI agent and Chronos were off.
