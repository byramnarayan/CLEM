# Phase 5: Account planner

## 1. Purpose
Two late receipts can each be harmless alone and cause a shortage together. Today CLEM
makes a separate card for each case. This phase makes one plan for each account, ranks
problems by their effect, and shows how long people can still wait.

**Problem statement part:** detect shortfalls and predict funding issues early.
**Depends on:** Phases 3 and 4. **Migration:** 0009.
**Not included:** second currency, automatic payment, 13-week forecast.
**This is the main demo feature.**

## 2. Today and target
| Subject | Today | Target |
|---|---|---|
| Advice | One card for each case | One plan for each account |
| Two late receipts | Two cards for one gap | One plan, two linked cases |
| Chance | Simple share of past cases | Careful upper limit |
| Checker limit | $10M for each proposal | $10M for each checker and day |
| Borrowing limit | Not reduced by earlier loans | Shows what is left today |
| Order of problems | Case list | Money at risk and time left |
| Money in cards | Floating point | Exact decimals |

## 3. Pipeline stages
Order: collect facts -> timeline -> arrival limits -> scenarios -> gaps -> sources ->
choose -> decide -> save -> approve -> confirm.

### Stage 1: Collect facts
- **What it is:** one frozen picture, so the same facts give the same plan.
- **The system must:** collect usable cash, committed funding, plan lines, late receipts,
  held debits, statement state, feed state, settings and sources for each account.
- Save the inputs with the plan, so it can be built again exactly.
- **Files:** new `decision/services/planner/facts.py`.

### Stage 2: Build the timeline
- **What it is:** the balance after every planned movement until the end of the day.
- Late receipts are uncertain. Receipts that are not late yet follow the plan.
- Committed funding covers its own payment, but is shown apart from cash.
- The paying account may go to $0. A lending account keeps its $500,000 buffer.

### Stage 3: Set the arrival limit
- **What it is:** a careful estimate of the chance that a late receipt does not come.
- **The system must:** use the 95% point of Beta(misses + 1, arrivals + 1). With no misses
  this equals `1 - 0.05^(1/(n+1))`: 23.8% for 10 cases and 4.8% for 60.
- Keep the rule of at least 10 similar cases, then similar banks. No history means 100%.
- A silent feed, or many late receipts today, also means 100%.

### Stage 4: Test the scenarios
- **What it is:** checking which groups of missing receipts break a payment.
- **The system must:** test every group for up to 10 late receipts. With more than 10,
  assume that none arrive.
- For each payment, keep only the smallest groups that cause a gap.
- Chance of one group = the lowest arrival limit in the group.
- Chance for the payment = the sum of its groups, at most 100%.
- This stays careful even when banks are late for the same reason.

**Example:** $12M cash, late receipts A $3M (23.8%) and B $4M (4.8%).

| Payment | What breaks it | Chance used |
|---|---|---|
| $14M | Only A and B together | 4.8% |
| $18M | A alone, or B alone | 28.6% |

### Stage 5: Calculate the gaps
- **What it is:** the missing amount for each payment, in time order.
- Assume that no late receipt arrives. Cover the first gap, then calculate the next.
- **Example:** $12M, then payments of $14M and $3M. The gaps are $2M and $3M, not $2M
  and $5M.

### Stage 6: List the sources
| Source | Remove it when |
|---|---|
| Our other account | Not enough above its buffer, not allowed, or past cut-off |
| Borrowing | Nothing left of today's limit, or past cut-off |
| Pay a flexible payment later | It cannot leave later today |

- Reduce the borrowing limit by loans approved today, except failed loans.
- Two accounts must not use the same spare cash. The earlier deadline reserves it first.

### Stage 7: Choose the cheapest fix
- Reuse and extend `funding_plan.py`. Compare single sources and mixes for each gap.
- Same cost: choose the source that is ready first, then the one with fewer parts.
- State clearly that this is the cheapest fix for each gap, not a proven best answer for
  the whole bank.

### Stage 8: Decide
- Expected loss = chance x cost of missing the payment.
- Decide by = payment time - approval time - funding time - confirmation time. Each source
  has its own times. Today's sources still give 30 minutes.

| Situation | Advice |
|---|---|
| No gap | No action |
| Funding is not confirmed | Call the lender |
| No source or missing setting | No advice. A person decides |
| Expected loss is not above the cost of the fix | Wait and accept the risk |
| Fix is worth it, time is left | Wait. Decide by ... |
| Fix is worth it, time has come | Act |

- Do not offer "accept the risk" with a failed statement or an unclear debit.
- An optional limit for clearing-house payments exists but is off.

### Stage 9: Rank the problems
1. Decisions that are due now or overdue
2. Then the largest avoidable loss: expected loss - cost of the fix
3. Then the earliest decide-by time

A large problem that puts no payment at risk stays below a small one that does.

### Stage 10: Save the plan
- Save a new version only when something that people see has changed.
- A new version ends open proposals for changed payments only.
- Plans are add-only and can be rebuilt.

### Stage 11: Propose and approve
- One proposal belongs to one payment in one plan version. It may have several parts.
  This keeps the Phase 2 database rules.
- A proposal before the decide-by time is allowed with a reason, as today.
- Write the decision in the history of every linked case.
- Daily checker total: all funding that this checker approved today, except failed
  funding. Above $10M, only the senior may approve.
- Recalculate under the lock. An old version gives 409 with the current plan.

### Stage 12: Confirm
Keep the Phase 2 rules: only a bank record confirms funding, and failed funding returns to
the gap.

## 4. Switching safely
`PLANNER_MODE` has three values:

| Value | Effect |
|---|---|
| `card` | Old cards only. Default |
| `compare` | Old cards decide. Plans are saved and differences are listed |
| `plan` | Plans decide |

- A change takes effect only at the next start of the day.
- Do not convert old cards or approved proposals. They stay readable.
- Wrong-amount, duplicate and feed cases keep their own cards.

## 5. Data model
```
plan          id, account_id, version, mode, inputs, result, advice, decide_by,
              avoidable_loss, created_at        add-only, unique account + day + version
plan_payment  id, plan_id, payment_id, gap, chance, cost_of_missing, advice,
              option, amount, cost, decide_by, parts
plan_case     plan_id, case_id
proposal    + plan_id, plan_version
setting     + borrow_cutoff, move_cash_cutoff, checker_daily_limit
```
- One approved proposal for each payment and plan version.
- Tables `plan_action`, `proposal_item` and `approval` from the main spec are not needed.

## 6. API
| Method and path | Purpose |
|---|---|
| GET `/api/plans` | All accounts, ranked, with filters |
| GET `/api/plans/{account_id}` | Current plan, timeline, payments, linked cases |
| GET `/api/plans/{account_id}/versions` | Earlier versions |
| GET `/api/plans/{plan_id}/check` | Build it again and compare |
| POST `/api/plans/{account_id}/what-if` | Try other facts. Save nothing |
| POST `/api/plans/{account_id}/payments/{payment_id}/propose` | Version, option, reason |
| GET `/api/plans/compare` | Old card against new plan |

Approval keeps its address and also accepts `plan_version`.
Filters: `search`, `account`, `advice`, `due_before`, `at_risk`, `sort`.

## 7. Frontend
### Exceptions (home page)
- Group cases under their account plan.
- **Row:** account, advice, payment at risk, gap, decide by, avoidable loss, linked cases.
- **Search:** account, bank, receipt or payment reference.
- **Filters:** Act now, Waiting, No payment at risk, My cases, account.
- **Sort switch:** "By risk" or "By amount". This shows judges the difference.
- Count down to the decide-by time with the CLEM clock, not the browser clock.

### New screen: Plan (`/plans/[accountId]`)
| Area | Content |
|---|---|
| Top | Advice in one sentence, decide-by time, gap |
| Chart | Balance through the day, the zero line, payments and late receipts |
| Late receipts | One switch each: "arrives" or "does not arrive" |
| Payments | Gap, chance, cost of missing, best fix, state |
| Options | All sources with cost, ready time and why one is not possible |
| Linked cases | Every case that this plan covers |
| History | Versions, proposals, approvals and results |

- The switches call `what-if`. Show "Trial. Nothing is saved" while one is changed.
- Send one request 300 ms after the last switch, and ignore older answers.
- The propose button belongs to a payment row. Confirm the amount, cost and reason.
- The checker sees the daily total: "Approved today $6M of $10M".

### Case page
Show the shared plan and a link to it. Two cases never show two separate loans.

### Errors
| Answer | Display |
|---|---|
| 409 | New plan, what changed, and the typed reason is kept |
| 403 limit | "This needs the on-call senior" |
| 503 | "CLEM is busy. Try again." Never repeat an approval automatically |

## 8. Tests
Use tests 1 to 10 again, and 32 to 37. Test 35 is 23.8% and 4.8%. Add:

| No. | Test | Right answer |
|---|---|---|
| 91 | $12M, A 23.8%, B 4.8%, payment $14M | Chance 4.8%, gap $2M |
| 92 | Same receipts, payment $18M | Chance 28.6% |
| 93 | Two accounts need the same spare cash | It is used once |
| 94 | A loan was approved earlier today | The limit that is left is smaller |
| 95 | The plan changes while a proposal is open | Only changed payments lose it |
| 96 | 11 late receipts | None are assumed to arrive |
| 97 | `compare` mode for a full day | No effect on cards, cases or cash |
| 98 | A saved plan is built again | Exactly equal |
| 99 | $9M late with no payment at risk, $3M and $4M that cause a gap | The gap comes first |
| 100 | One receipt arrives after approval | The gap is recalculated. The approval stays |

## 9. Build order
1. Tests, migration 0009 and exact decimals
2. Stages 1 to 5, checked against small cases worked out by hand
3. Sources, costs and advice
4. `compare` mode, a full demo day and a report of every difference
5. Approval and daily limit
6. Screens, then `plan` mode after the owner approves the report

**Done when:** all tests pass, every difference in `compare` mode is explained, and total
approved funding never exceeds the real gap.
