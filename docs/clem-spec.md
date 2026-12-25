# Part A: CLEM integration spec

## 1. Goal

Protect every time-critical payment on an account, using only cash the bank record proves, while there is still time to act.

**Not included:** 13-week forecasting, more AI agents, automatic payments, netting, cover payments and a second currency.

## 2. Existing features and what changes

| Feature | Today | Decision |
|---|---|---|
| Bank data loading | CSV, Excel, camt, MT | **Change:** one shared date, status and identity check |
| Matching | Exact reference, then suggestions | **Rewrite:** fees, instalments, overpayments, ties |
| Feed watching | Detects silence | **Extend:** detect gaps and wrong balances |
| Cash position | One balance | **Change:** show three separate figures |
| Arrival chance | Simple average, 10 cases minimum | **Change:** use a cautious upper limit |
| Decision card | One card per case | **Rewrite:** one plan per account |
| Approval | One decision per case | **Change:** one decision per action and plan version |
| Two-person rule, clocks, history | Works | **Keep** |
| AI explanation | Drafts and explains only | **Keep**, but mask references |
| Learning | Trains after 30 reviews | **Freeze** |
| Stress, Value, Checks, Report | Work | **Keep**, but read the new plan |

## 3. Bank rules behind the design

| Rule | Design result |
|---|---|
| BNY separates the time an entry posts from the time its funds can be used | Store and check both dates |
| MT field 61 may omit the entry date, which has only month and day | Work out the year; hold unclear dates |
| NatWest's camt.052 guide lists booked, pending and information statuses | Count booked entries only |
| Only the servicer's reference is meant to stay the same across camt.052, 053 and 054 | Use it as the main identity |
| In camt, a debit marked as a reversal cancels an earlier credit. MT uses RC and RD | Treat reversals as new, linked entries |
| Closing balances come only on the last page of an end-of-day camt.052 | Check intraday reports against interim balances |
| Version 08 can show the instructed and booked amounts separately | Use the difference to detect fees |
| SEPA permits "NOTPROVIDED" as a reference | Treat it as blank |
| Fedwire's day opens at 9 p.m. ET the evening before and closes at 7 p.m. ET. Longer hours are planned | Keep calendars as data, not code |

## 4. New design

```
Bank files
   |
Intake --> Entry check --> Matching --> Cash ledger --> Account timeline
   |            |              |                             |
Quarantine   Held items    Review list                       v
                                        Arrival limit --> Planner
Reference data (parties, accounts, calendars) ------------>  |
                                                             v
                                   AI explanation <-- Cases and approval
```

**Three figures that must never be mixed**

| Figure | Meaning |
|---|---|
| **Bank balance** | Opening balance plus all booked entries. Used to prove the statement |
| **Usable cash** | Bank balance minus credits still under review. Used for decisions |
| **Committed funding** | Approved but not yet confirmed by the bank. Shown separately |

## 5. Component design

### 5.1 Entry check (`facts`)
- **Input:** entries from any parser. **Output:** counted or held, with a reason.
- **Date results:** `COUNTS_TODAY`, `HELD_PRIOR_DAY`, `HELD_FUTURE`, `HELD_VALUE_DATE`, `HELD_UNCLEAR`.
- **Status:** a pending entry that becomes booked updates the same record.
- **Identity:** account plus servicer reference. Without that reference, a similar entry goes to review and doesn't count.
- **Business date:** get it from one function, `business_date(account, time)`. It uses the current time zone now and account calendars in Phase 6.

### 5.2 Statement proof (`facts/proof`)
- Opening balance plus all booked entries must equal the reported balance.
- The opening balance must equal the previous closing balance.
- Check sequence numbers only where the bank's profile says they are reliable.
- **On failure:** mark the account "unproven" and block "Wait and accept the risk".

### 5.3 Matching (`facts/matching`)

| Order | Rule | Result |
|---|---|---|
| 1 | Same UETR, account and direction | Match |
| 2 | Same cleaned reference | Match up to the expected amount |
| 3 | Same reference, short by no more than the fee limit | Match and record a charge |
| 4 | Shortened reference, same bank and amount | Suggest |
| 5 | Several credits add up to one receipt | Suggest |
| 6 | No reference, but bank, amount and time fit | Suggest; if two fit, select neither |

Rules 1 and 2 share the same amount limits. When the total exceeds the expected amount, hold the excess. If it equals an earlier credit, open a duplicate case. Otherwise, open an overpayment review.

### 5.4 Reversals (`facts/ledger`)
- Entries are never edited. A reversal is a new entry linked to the original.
- A reversed credit reduces usable cash, reopens the receipt and reopens a closed case.
- An unlinked reversal that removes cash counts immediately. One that adds cash waits for review.

### 5.5 Arrival limit (`estimates`)
- Use the one-sided 95% upper limit (Clopper-Pearson) for the chance of no arrival.
- With no misses, 10 cases give 25.9% and 60 cases give 4.9%.
- With no history, assume the money won't come.

### 5.6 Planner (`decision/planner`)
1. Build the account's timeline from usable cash and committed funding.
2. Test every combination of late receipts, up to 10. Above that, assume none arrive.
3. Find the smallest combinations that cause a shortfall.
4. For each one, use the lowest individual limit in it. Add these up, to a maximum of 100%. This avoids assuming that receipts are independent.
5. Remove actions that are past cut-off, or whose cash isn't owned or allowed.
6. Choose the cheapest set that covers every payment at risk.
7. Give each action its own "decide by" time. **Only actions due now can be proposed.** Later ones stay planned.

Step 7 joins the two options: the plan covers the whole account, while approval still happens for each action.

### 5.7 Cases and approval (`cases`)
- One plan can link to several cases, and each case shows the same plan.
- A proposal stores the plan version and its actions. If either changed, return HTTP 409.
- PostgreSQL can enforce uniqueness on only the rows that meet a condition. Use this to allow one live decision per action.
- SQLAlchemy's version check doesn't cover bulk updates, so don't use bulk updates for approvals.
- Close a case only when all its linked payments have a confirmed result or are no longer at risk.

### 5.8 Reference data (`reference`)
- **Parties:** legal name, aliases, BIC, LEI and group.
- **Accounts:** owner, permitted use, minimum balance and calendar.
- **Bank profiles:** time zone, fee limit, sequence reliability and format differences.

## 6. Data model

```
bank_entry     id, account_id, servicer_ref, uetr, end_to_end_id, amount,
               direction, bank_status, date_status, hold_reason, booking_date,
               value_date, original_date_text, received_at, reverses_id, file_id
match          id, entry_id, expected_id, amount_applied, difference, reason,
               rule, state
statement      id, account_id, sequence, opening, closing, entries_total,
               proof_state
plan           id, account_id, version, facts_version, risk_limit, state
plan_action    id, plan_id, payment_id, type, source_id, amount, cost,
               decide_by, state
plan_case      plan_id, case_id
proposal       id, plan_id, plan_version, proposed_by, state
proposal_item  proposal_id, plan_action_id
approval       id, proposal_id, approved_by, approved_at
action_source  id, account_id, type, limit, committed, lead_minutes, cutoff,
               cost_rule
```

**Entry:** received → held or counted → reversed
**Action:** planned → proposed → approved → confirmed, failed or cancelled

## 7. Decisions you own

| Decision | Starting value |
|---|---|
| Fee limit | $50 per receipt, adjustable by bank |
| Prior-day credit | Hold for a person |
| Minimum balance | $0, as today |
| Checker limit | $10M in total per checker per day |
| Maximum failure chance for clearing-house payments | Off until you set it |

A 1% maximum would need 299 clean past cases before CLEM could advise accepting the risk. In practice, it would almost always act.

## 8. New acceptance tests

Tests 1–20 are in the second option. Unless stated, these use `plan.csv` and the $12M opening balance.

| No. | Phase | Test | Right answer |
|---|---|---|---|
| 21 | 3 | $5M pending, then booked | $12M, then $17M; counted once |
| 22 | 3 | $5M credit, then reversed | $12M; receipt and case reopened |
| 23 | 3 | Same entry in camt.054 and camt.053 | $17M |
| 24 | 3 | The copy has no servicer reference | $17M; copy held |
| 25 | 3 | Opening balance differs from last closing | Unproven; accepting the risk is blocked |
| 26 | 4 | Two $2.5M credits | $17M; no duplicate |
| 27 | 4 | $4,999,975 credit | $16,999,975; $25 charge; no late case |
| 28 | 4 | $50M credit | $17M usable; $45M held |
| 29 | 4 | $5M received twice | $17M usable; one duplicate case |
| 30 | 4 | One $5M credit fits two receipts | Both shown; none selected; $12M usable |
| 31 | 4 | Reference is "NOTPROVIDED" | Never matched by reference |
| 32 | 5 | $3M and $4M both late, $14M due out | One plan, $2M shortfall, two linked cases |
| 33 | 5 | Same plan, only the $3M is late | No funding needed |
| 34 | 5 | Bug 1 plan again | $2M first, then $3M |
| 35 | 5 | No misses in 10 and in 60 cases | 25.9% and 4.9% |
| 36 | 5 | Borrowing cut-off has passed | Borrowing not offered |
| 37 | 5 | Chirag approves $6M twice | Second goes to Sunita |
| 38 | 6 | One bad CSV row | Good rows load; one quarantined; data marked incomplete |
| 39 | 6 | A known alias is used | Resolves to the right bank |
| 40 | 6 | US calendar, winter: 08:00 Friday and 05:00 Saturday, India time | Both are Friday's business day |
| 41 | 7 | AI request is inspected | No real reference or bank name |
