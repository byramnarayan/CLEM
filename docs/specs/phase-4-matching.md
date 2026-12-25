# Phase 4: Matching

## 1. Purpose
Matching connects real cash to the plan. Today a $50M credit for a $5M receipt gives $50M
of usable cash, and a $25 bank fee opens a late case. This phase counts only the money
that belongs to a receipt and asks a person when the answer is not certain.

**Problem statement part:** unusual cash movements and duplicate payments.
**Depends on:** Phase 3. **Migration:** 0008.
**Not included:** netting, name aliases (Phase 6), AI matching.

## 2. Today and target
| Input | Today | Target |
|---|---|---|
| $50M for a $5M receipt | $50M usable | $5M usable, $45M under review |
| $4,999,975 for $5M | Late case for $25 | Paid, with a $25 charge |
| One credit fits two receipts | First one suggested | Both shown, none selected |
| `NOTPROVIDED` | Used as a reference | Treated as empty |
| Two $2.5M credits | Correct | Stay correct |

## 3. Pipeline stages
Order: clean references -> find candidates -> strong rules -> apply amounts -> weak
suggestions -> person answers -> update receipt and case.

### Stage 1: Clean references
- **What it is:** making references comparable without losing the original.
- **The system must:** use capital letters and remove spaces, `/`, `-` and `.` in a second
  field. Always keep and show the original.
- **Treat as empty:** NOTPROVIDED, NONREF, NONE, UNKNOWN, NA, or only zeros.
- If two planned receipts have the same cleaned reference, a cleaned match is only a
  suggestion. An exact original reference still wins.
- **Files:** new `matching/references.py`.

### Stage 2: Find candidates
- **What it is:** the list of plan lines that this money could belong to.
- **The system must:** use the same account, direction and currency. Include paid plan
  lines, because they are needed to find duplicates. Include approved funding.
- Only entries that passed the Phase 3 gate may enter.

### Stage 3: Strong rules
| Order | Rule | Result |
|---|---|---|
| 1 | Same UETR | Go to stage 4 |
| 2 | Same original reference | Go to stage 4 |
| 3 | Same cleaned reference, only one candidate | Go to stage 4 |

If UETR and reference point to different receipts, match nothing and ask a person.

### Stage 4: Apply the amount
- **What it is:** deciding how much of the money belongs to the receipt.

| Amount compared with what is still open | Result |
|---|---|
| Equal | Paid |
| Less, difference within the fee rule | Paid, difference saved as `charge` |
| Less, larger difference | Part payment. The rest stays open |
| More, and the extra equals an earlier credit | Count the open part. Duplicate case |
| More, any other extra | Count the open part. Overpayment case |

- **Fee rule:** at most $50 and at most 1% of the receipt, in total. The 1% stops a small
  receipt from being closed by a tiny credit.
- The fee rule is only for money coming in.
- If the missing $25 arrives later, count it and remove the charge.
- `usable_amount` on the movement says how much of it is cash. The balance uses this
  value, never the full amount.
- **Files:** `matching/matcher.py`, new `matching/amounts.py`, `worker/day.py`.

### Stage 5: Suggest weak matches
- **What it is:** possible answers when no strong rule fits.

| Suggestion | Condition |
|---|---|
| Shortened reference | One reference starts or ends with the other, at least 6 characters, same bank and amount |
| Several credits, one receipt | 2 or 3 credits add up exactly |
| One credit, several receipts | 2 or 3 receipts add up exactly |
| No reference | Same bank and amount, within 4 hours |

- A suggestion never counts as cash.
- Show the reasons for each suggestion. Do not show a made-up percentage.
- If more than one fits, show all and select none.
- Automatic "best overall pairing" is not needed, because a person confirms every weak
  match.

### Stage 6: A person answers
| Action | Who | Effect |
|---|---|---|
| Accept a match | Analyst, treasurer, senior | Cash counts up to the open amount |
| None of these | Same | Entry becomes unusual cash |
| Extra money belongs to us | Treasurer, senior. Above $10M: only the senior | The extra counts |
| Extra money goes back | Same | It never counts. Wait for the bank's debit |
| Undo a match | Treasurer, senior, with a reason | Receipt and case reopen |

- The same row can be answered only once. The second person gets 409.
- An undo that creates a gap makes a new decision card at once.

### Stage 7: Update receipt and case
- Close the late case only when the receipt is fully paid or paid with a charge.
- Save the delay when the last part arrives, from a real booking time only.
- The bank's own debit for returned extra money must link to the overpayment and must
  not reduce usable cash a second time.

## 4. Data model
```
movement       + usable_amount, clean_reference
expected_flow  + uetr, clean_reference, charge_amount
match          + rule_code, difference, difference_reason, group_key, row_version,
                 answered_by, answered_at, answer_reason
setting        + fee_limit = 50, fee_percent = 1
case type      + overpayment
```
- Database check: `usable_amount` is between 0 and the amount.
- For old rows, copy the amount that counts today. Balances must not change.

## 5. API
| Method and path | Purpose |
|---|---|
| GET `/api/matches` | Suggestions, matches and extras, with filters |
| GET `/api/matches/{id}` | Both sides, reasons and other candidates |
| POST `/api/cases/{id}/matches/{match_id}/answer` | Extend with the row version |
| POST `/api/matches/{id}/undo` | Undo with a reason |
| POST `/api/cases/{id}/excess` | Answer for extra money |

Filters: `search`, `account`, `state`, `rule`, `counterparty`, `min_amount`, `sort`, `page`.
The optional `uetr` column is added to the plan upload file and samples.

## 6. Frontend
### New screen: Matching (`/matching`)
- **Tabs with counts:** Needs an answer, Extra money, Matched, Unusual.
- **Search:** either reference, UETR or bank name. The search also tests the cleaned
  form, so `KST 88210` finds `KST-88210`.
- **Filters:** account, bank, rule, amount. Keep them in the web address.
- **Sort:** money needed soonest first. Other choices are amount and age.

### Compare panel
| Bank record | Plan |
|---|---|
| Reference, amount, bank, time | Reference, amount, bank, due time |

- Mark equal values with a tick, and show each difference in words.
- With two candidates, show both cards without a selection. The button stays off until
  the person chooses one.
- Before saving, show the new usable cash and the payment that this protects.

### Case page
- **Overpayment:** a bar with "belongs to the receipt" and "under review".
- **Charge:** one line, "Bank charge $25", inside the receipt.
- **Undo:** in the match menu, with a reason and a warning if a gap will appear.

### Data flow
1. The screen reads `/api/matches` with the filters.
2. An answer sends the row version.
3. FastAPI takes the lock, checks the version, saves and runs the pipeline.
4. The screen refreshes matches, position and cases.
5. On 409, keep the typed reason and show the new row.

## 7. Tests
Use tests 26 to 31 and 74, and add:

| No. | Test | Right answer |
|---|---|---|
| 83 | Two planned references become the same after cleaning | Suggestion only |
| 84 | A $1 credit for a $40 receipt | Part payment, no charge |
| 85 | $4,999,975, then the missing $25 | Paid in full, charge removed |
| 86 | A match is undone after the case closed | Receipt and case reopen, new card |
| 87 | Three $2.5M credits for $5M | Third one opens one duplicate case |
| 88 | One $7M credit fits a $3M and a $4M receipt | One suggestion with both |
| 89 | Two people answer the same row at once | One saved, one 409 |
| 90 | A loan of $2M arrives as $3M | $2M confirmed, $1M under review |

## 8. Build order
1. Tests, migration 0008 and `usable_amount`, with unchanged balances
2. References and strong rules
3. Amounts, fees and overpayments
4. Suggestions, answers and undo
5. Screens

**Done when:** all tests pass, test 74 proves that extra money never pays anything before
review, and the Phase 3 formula is still exact.
