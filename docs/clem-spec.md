# Part A: CLEM integration spec

Updated on 2026-12-25 with changes A to R and tests 1 to 20 and 42 to 71, after Phase 0 was approved.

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
- **Value date missing:** use the booking date and record "value date not given".
- **Booking date missing:** `HELD_UNCLEAR`, after the MT statement-date fallback.
- **Time without an offset:** read it as UTC, unless a bank setting says otherwise. Record that UTC was assumed.
- **Date without a time:** store no time. Never turn it into 00:00 UTC or 05:30.
- **Delay history:** save a delay only for a counted entry with a real booking time.
- **MT statement-date fallback:** when the booking date comes from the closing-balance date, record that.
- **Corrected entry:** the held version is marked as replaced. It is never checked or counted again.
- **`HELD_VALUE_DATE`:** when the CLEM date moves, do not add the money automatically. Send it for review with "may
  already be in the opening balance". Ask: "Is this money already in the opening balance?" Show the opening balance and
  the entry beside the question. **Yes:** close the review and never add it. **No:** add it once. **Not sure:** keep it
  held. Save who answered and when. "Real money" alone must never add it.
- **`HELD_FUTURE`:** count it once, when the clock reaches its booking date and time.
- **Held debits:** they do not change the balance. Show the total as "cash may be too high by this amount". The total has
  the debits due later today, the unclear ones and the value-date ones. A debit dated tomorrow or later is only a note.
  While a debit
  is `HELD_UNCLEAR` or `HELD_VALUE_DATE`, do not offer "Wait and accept the risk" on that account, and say that the debit
  must be checked first. Prior-day debits need only a note.
- **Feeds:** a file with only held entries must not make a feed look current.
- **CSV and Excel:** use the same shared check, but refuse the whole file if one row is wrong.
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
- Reuse the existing 95% upper limit in `arrival_chance.py` for the chance of no arrival.
- With no misses, its formula is 1 - 0.05^(1/(n+1)). This was confirmed in the code on 2026-12-25.
- With no misses, 10 cases give 23.8% and 60 cases give 4.8%.
- With no history, assume the money won't come.

### 5.6 Planner (`decision/planner`)
1. Build the account's timeline from usable cash and committed funding.
2. Test every combination of late receipts, up to 10. Above that, assume none arrive.
3. Find the smallest combinations that cause a shortfall.
4. For each one, use the lowest individual limit in it. Add these up, to a maximum of 100%. This avoids assuming that receipts are independent.
5. Remove actions that are past cut-off, or whose cash isn't owned or allowed.
6. Choose the cheapest set that covers every payment at risk.
7. Give each action its own "decide by" time. **Only actions due now can be proposed.** Later ones stay planned.

Money in the planner uses exact decimals. The old card code is converted only when Phase 5 replaces it.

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

### 5.9 Demo reset (`simulator`)
- "Start the day again" is a demo reset. Allow it only in demo mode.

### 5.10 Phase 2 additions
- Allow one open proposal per payment across all cases, as well as one per case.
- Protect approved proposals from change or deletion in the database, except in the demo reset.
- Add a transaction-level PostgreSQL advisory lock around every change.
- An approved "Wait and accept the risk" must not block a new proposal when the card changes.
- HTTP 409 returns the current card.
- Explain when a second payment stays in the same case and when it gets its own. The Bug 1 trial and the test
  `test_a_second_payment_hit_by_the_same_receipt_gets_its_own_case` seem to differ. Test both paths: the second payment
  is already short at the first approval, and it becomes short only after the first case closes.
- Add demo mode, together with the protection of approved proposals.
- Test 45 must cover the case that still blocks: the card already said "Borrow" when "Wait and accept the risk" was
  approved.

Rules approved on 2026-12-25 with the Phase 2 plan:

- **Not confirmed funding.** While the bank feed is silent, or after the lender says it paid, approved funding without a
  bank record is "not confirmed". It does not return to the gap, it is not confirmed cash, and the payment stays at risk
  and critical. Only the amount already covered is blocked. A larger gap, or another payment, can still be proposed.
- **Alert.** The on-call senior is told as soon as the feed goes silent or the funding is overdue.
- **The senior's answer**, with a reason and a contact name. "Lender did not pay" saves the result "failed" and returns
  the amount to the gap. "Lender says it paid" keeps it "not confirmed" until a bank record arrives. A replacement loan
  needs a proposer and a different approver.
- **Failed funding that arrives later** counts once and is shown as extra funding for a person to review. Nothing is
  reversed or cancelled automatically.
- **Approved proposals never change.** Their results are saved in an add-only table.
- **HTTP 409.** The refused decision saves nothing. A recalculated card is saved under the same lock. Repeated requests
  with unchanged facts make no more cards. A request without a card version is refused.
- **The lock** is taken before the first read of any data used in a decision. It is never held during a call to the AI
  provider or another outside service. If one step of a change fails, all its steps are undone.
- **"The lender does not pay"** is a demo button. It is shown only in demo mode and affects only simulated funding.

## 6. Data model

Keep the current `event` and `movement` tables. Together they cover `bank_entry` below.
The `event` row never changes. `movement.status` may change, with history kept.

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
| Fee limit | $50 per receipt, adjustable by bank. Approved |
| Prior-day credit | Hold for a person |
| Minimum balance | The paying account may go to $0. A lending account keeps its current `cash_buffer` of $500,000 |
| Checker limit | $10M in total per checker per day, from Phase 5. Approved |
| Maximum failure chance for clearing-house payments | Off. Approved |

A 1% maximum would need 298 clean past cases before CLEM could advise accepting the risk. In practice, it would almost always act.

## 8. Acceptance tests

All tests use account CUSTODY-USD-1, an opening balance of 12,000,000 USD and current costs, on a day without other demo
payments on the account.

### Tests 1 to 10 (Phase 2)

| Reference | Direction | Amount | Time | Counterparty | Fixed deadline |
|---|---|---|---|---|---|
| EXT-1001 | in | 5,000,000 | 12:45 | Marlow Savings | no |
| EXT-2001 | out | 14,000,000 | 14:00 | Oakhurst Bank | yes |
| EXT-2002 | out | 3,000,000 | 15:00 | Oakhurst Bank | yes |

1. EXT-1001 is late. At 13:30 the advice for EXT-2001 is Borrow 2,000,000.
2. Tara proposes and Chirag approves.
3. The gap for EXT-2002 is then 3,000,000, not 5,000,000. Decide by 14:30. Borrowing costs about 441.67. Missing it costs
   about 25,833.33.
4. A proposal for EXT-2002 succeeds, and another person can approve it.
5. Both payments settle. The case cannot close before the second result.
6. Approving one proposal twice creates one decision and one funding action.
7. Approving an outdated card returns 409 and changes nothing.
8. If EXT-1001 arrives after the first approval, EXT-2002 needs no funding.
9. If the first funding fails, its amount returns to the gap.
10. The proposer cannot approve their own proposal.

### Tests 11 to 20 (Phase 1)

These use `plan.csv`, where EXT-1001 is due today.

11. camt.054 credit dated yesterday: 0 counted, 1 held. EXT-1001 stays open and the balance stays 12,000,000.
12. The same result for camt.052, camt.053, MT940 and MT950.
13. The same credit dated today: matched, balance 17,000,000.
14. One current and one old entry: 1 counted, 1 held.
15. Booked today, value date tomorrow: held and not matched.
16. Booked today, value date yesterday: counted.
17. An offset that moves the entry to another local date uses the converted date.
18. MT value date 31 December 2026 and entry date 0101: booking date is 1 January 2027.
19. A held entry sent again with the correct date is counted once.
20. Loading a counted entry again changes nothing.

### Tests 21 to 71

Unless stated, these use `plan.csv`.

| No. | Phase | Test | Right answer |
|---|---|---|---|
| 21 | 3 | $5M pending, then booked | $12M, then $17M; counted once; no duplicate case |
| 22 | 3 | $5M credit, then reversed | $12M; receipt and case reopened; no unusual cash case |
| 23 | 3 | Same entry in camt.054 and camt.053 | $17M; no duplicate case |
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
| 35 | 5 | No misses in 10 and in 60 cases | 23.8% and 4.8% |
| 36 | 5 | Borrowing cut-off has passed | Borrowing not offered |
| 37 | 5 | Chirag approves $6M twice | Second goes to Sunita |
| 38 | 6 | One bad CSV row | Good rows load; one quarantined; data marked incomplete |
| 39 | 6 | A known alias is used | Resolves to the right bank |
| 40 | 6 | US calendar, winter: 08:00 Friday and 05:00 Saturday, India time | Both are Friday's business day |
| 41 | 7 | AI request is inspected | No real reference or bank name |
| 42 | 1 | A held entry | Saves no delay history |
| 43 | 1 | A current entry with a date but no time | Counts, but saves no delay |
| 44 | 1 | A current entry without a value date | Counts, and is marked "value date not given" |
| 45 | 2 | "Wait and accept the risk" is approved, then the card changes for the same payment | The changed card can be proposed |
| 46 | 2 | Two cases show the same $2M gap, and one is approved | The other case cannot approve a second $2M |
| 47 | 2 | Two backend processes approve the same proposal at once | One decision and one funding action |
| 48 | 1 | $5M credit dated tomorrow, then a corrected copy dated today. Then the date moves to tomorrow | Held, then the copy counts. The first version is never counted |
| 49 | 1 | $5M credit booked today with tomorrow's value date. Then the date moves | Not added automatically. Goes to review |
| 50 | 1 | Credit booked today at 13:10, loaded at 13:00 | Held, then counted and matched once at 13:10. Balance $17M |
| 51 | 1 | A file with only prior-day entries | The feed's last-heard time stays the same |
| 52 | 1 | $3M debit with an unclear date | Balance $12M, warning $3M, "Wait and accept the risk" is not offered |
| 53 | 1 | A CSV file with one old row | Refused by the shared check. Nothing loads |
| 54 | 1 | Opening balance $17M, which already includes a held $5M credit. Answer Yes | Balance stays $17M |
| 55 | 1 | Opening balance $12M, without the held $5M credit. Answer No, then click again | Balance $17M. The second click changes nothing |
| 56 | 1 | Answer Not sure | Balance does not change. The entry stays held |
| 57 | 1 | One debit due later today, and one dated tomorrow | The first is in the warning. The second is only a note |
| 58 | 1 | Undo the migration while an entry is held, replaced or not counted | The undo stops |
| 59 | 2 | "Start the day again" with demo mode off, then on | Off: refused, and no row changes. On: it works |
| 60 | 2 | A direct database update or delete of an approved proposal | Refused |
| 61 | 2 | Plan of tests 1 to 10. EXT-1001 never arrives. Both payments are tried through different cases, with repeated clicks and old cards | Approved borrowing never exceeds 5,000,000 |
| 62 | 2 | The second payment becomes short only after the first case closes | It gets its own case and can be fixed |
| 63 | 2 | A 409 answer | Contains the current card, its version and the remaining gap |
| 64 | 2 | 2,000,000 is approved, then the feed goes silent | The funding is "not confirmed", the payment stays critical, the senior is alerted, and a second loan for the same gap is refused |
| 65 | 2 | The senior records "Lender did not pay" | The 2,000,000 returns to the gap, and two people can approve a replacement |
| 66 | 2 | The feed returns with the bank record | The funding is confirmed and counted once |
| 67 | 2 | 2,000,000 is not confirmed, and EXT-2002 has its own gap of 3,000,000 | The 3,000,000 can still be proposed and approved |
| 68 | 2 | Funding marked failed is replaced, then the first loan arrives | Both real credits count once, and 2,000,000 is shown as extra funding |
| 69 | 2 | An approval without a card version | Refused, and nothing is saved |
| 70 | 2 | Two approvals for the same Hold without `payment_id` | One decision |
| 71 | 2 | An AI request is waiting | Another person can still approve a case |
