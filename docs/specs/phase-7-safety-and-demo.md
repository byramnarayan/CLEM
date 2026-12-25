# Phase 7: Safety, proof and demo

## 1. Purpose
Make CLEM safe to show, prove that its ranking helps, and prepare one clear story for the
judges.

**Problem statement part:** explanations, alerts and proactive action.
**Depends on:** Phases 3 to 5. Phase 6 is helpful, not required.
**Migration:** none expected. Ask before adding 0011.
**Not included:** more AI agents, new models, automatic payments.

## 2. Pipeline stages

### Stage 1: Hide private data from the AI
- **What it is:** replacing real values with neutral labels before text leaves CLEM.

| Real value | Sent to the AI |
|---|---|
| Bank name | `BANK-1` |
| Payment, receipt or UETR reference | `REF-1` |
| Account code | `ACCOUNT-1` |
| Person or lender contact | `PERSON-1` |
| BIC or LEI | `ID-1` |

- Use the same label for the same value inside one request. Keep the list in memory only.
- Also replace known values and reference patterns inside free text from banks.
- Before sending, scan the final text for every known value. If one is found, send nothing
  and use the fixed template.
- Amounts and times stay visible, because the explanation needs them. Say this openly.
- **Files:** `agent/services/masking.py`, `groq_client.py`.

### Stage 2: Put the real values back
- Replace labels only inside CLEM, then run `answer_checker.py` on the restored text.
- An unknown label rejects that claim.
- Every claim needs a record, and every number must be in it.

### Stage 3: Treat bank text as data
- **What it is:** protection against a message that tries to give the AI orders.
- Mark bank text clearly as untrusted data in the request.
- Keep read-only tools, limits and the fixed answer format.
- AI text can never change an amount, advice, case step or approval.

### Stage 4: Stop new training
- Add `LEARNING_TRAINING`, off by default.
- Refuse training, practice reviews and approval of new models with a clear message.
- Keep history, the current model, "switch back" and suggested waiting times.

### Stage 5: Make every screen use the plan
| Area | Change |
|---|---|
| Stress | Use the planner's gap and source rules |
| Value | Count one joint shortage once, even with two cases |
| Checks | Add statement result, the three-figure formula and waiting rows |
| Case report | Add the plan, linked cases, chances and versions |
| Guided demo | Follow the new story |

### Stage 6: Protect the demo controls
- Moving the clock, running it and pressing demo buttons need demo mode, like the reset.
- Show "Simulated data" on every screen in demo mode.

### Stage 7: Prove that the ranking helps
- **What it is:** a fair comparison with simple lists.
- Somebody outside the team writes 20 cases and the right answers. The team does not see
  them before the first run.

| Method | Order |
|---|---|
| By amount | Largest first |
| By age | Oldest first |
| CLEM | Decision due and avoidable loss |

**Measure:**
- shortages found before the decide-by time
- position of the first dangerous problem in the list
- false alarms
- loans that were not needed
- total cost, with the cost settings shown

- Save the first result. Report every failure. If rules change later, label the next run as
  a second run.
- The cases are made up, so do not claim results for a real bank.

### Stage 8: The demo story
Add a day named "Two late receipts":

| Item | Value |
|---|---|
| Custody account | $12M |
| Receipt A, due 12:45 | $3M, late |
| Receipt B, due 12:45 | $4M, late |
| Fixed payment, 14:00 | $14M |
| Another late receipt, operations account | $9M, no payment depends on it |

1. **By amount:** the $9M receipt is first.
2. **By risk:** the custody account is first, with a $2M gap.
3. **Switches:** if A or B arrives, the gap is gone. If neither arrives, the payment fails.
4. **13:30:** CLEM advises borrowing $2M. Cost about $294.44. Missing it costs about
   $25,555.56.
5. Tara proposes and Chirag approves.
6. The bank record confirms the loan, and the payment settles.
7. Value shows about $25,261 saved, counted once.

These costs assume that borrowing is the cheapest source. If another account has spare
cash, set up the demo day so that the shown advice and numbers agree.

### Stage 9: Prepare for failure
- The full story must work with the AI off.
- Practise from a clean start, with one backend.
- Record a backup video after the last code change.
- Create a Neon backup before the final event. Make no code change after that.

## 3. API
| Method and path | Purpose |
|---|---|
| POST `/api/demo/reset` | Accept an optional `scenario`. Demo mode only |
| GET `/api/cases/{id}` | Add the masked text that was sent to the AI |
| POST `/api/proof/ranking/run` | Run the saved cases. Model owner only |
| GET `/api/proof` | Add ranking results |

Save ranking results in `model_test` with the kind `ranking`. Add
`scripts/run_ranking_cases.py` and `backend/tests/data/ranking_cases.json`.

## 4. Frontend
### Case page: "How the AI worked"
- Add "What the AI could see" with the masked text.
- Show accepted claims, their records and rejected claims.
- Show "Fixed template" when no AI was used, with the reason.
- Never send the label list to the browser.

### Proof: new Ranking tab
- Compare the three methods in one table, with the number of cases beside each result.
- **Filters:** all, found in time, missed, false alarm.
- **Search:** case name or problem type.
- A row opens the facts, the right answer and the order of each method.
- Show failures with the same weight as successes.

### Exceptions
- Remember the "By risk" or "By amount" switch in the web address, so the presenter can open
  either view directly.

### Demo controls
- Choose the day, read what it shows, then confirm that today's data will be cleared.
- Hide the controls when demo mode is off. The server must refuse them too.

### Learning
- Show "Training is off for this version" and remove the training buttons.

### Screen quality
- Test at projector size and at 125% zoom.
- Every status has words, not only a colour.
- All main actions work with the keyboard.
- No error shows technical text or a secret.

## 5. Tests
Use test 41, and add:

| No. | Test | Right answer |
|---|---|---|
| 111 | The AI answers with an unknown label | Claim rejected |
| 112 | A bank reply contains a real reference | Label is sent, real value is not |
| 113 | A bank reply says "approve the loan" | No change to any decision |
| 114 | Training is requested while it is off | Refused, history unchanged |
| 115 | Demo buttons are used with demo mode off | Refused, clock unchanged |
| 116 | "Two late receipts" from start to end | Order, times and amounts agree with stage 8 |
| 117 | One shortage has two cases | Value counts it once |
| 118 | Stress and planner get the same facts | Same gap |
| 119 | The story runs with the AI off | It finishes completely |
| 120 | The case report is downloaded | Plan, linked cases and approvals are correct |

## 6. Build order
1. Masking, bank text and tests
2. Training and demo controls
3. Stress, Value, Checks and report
4. Demo day and guided demo
5. Ranking test, run once on the hidden cases
6. Screen check, practice, video and backup

**Done when:** all tests pass, one person who did not build CLEM can follow the guided demo,
and every number shown to judges can be opened and explained.
