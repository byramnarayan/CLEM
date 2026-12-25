# CLEM spec: Phases 4, 5 and 7 (matching, account planner, safety and demo)

Status: draft for your approval. Nothing here is built. It assumes Phases 1 and 2 are live
(they are) and Phase 3 is built as written in `docs/phase-3-reliable-cash.md`. Where this
spec needs something Phase 3 may not give, it says so. Phase 6 is not in this spec.

## 1. The problem we are solving, and why this spec exists

**Challenge:** "Cash & Liquidity Exception Management". A bank has cash in many places: nostro
and vostro accounts, custodians, clearing agents, payment systems and internal books. The plan
(what we expect) rarely equals the bank record (what really moved). The job is to detect
unusual movements and shortfalls early, and to predict funding and settlement problems while
there is still time to act.

**Who feels it:** the treasury desk and the people who approve funding. A late receipt, a wrong
amount, a silent bank feed or a duplicate can leave a time-critical payment short of cash. A
missed fixed-deadline payment is costly. Today people find out late, by phone and spreadsheet.

**Our idea (the aim to keep in front of you):** protect every time-critical payment, using only
cash the bank record proves, while there is still time to act. CLEM watches expected versus
actual cash, opens a case with an owner, a clock and evidence, shows the cheapest safe action,
and needs two people to approve. Fixed rules decide. The AI only explains.

**What Phases 1 to 3 already give (do not rebuild):** every bank entry passes one date and
status gate; held entries stay out of balances; each payment has its own decision, approval and
result; funding that no bank record confirms is "not confirmed"; an old card is refused with
HTTP 409; one database lock covers every change; the three figures (bank balance, usable cash,
committed funding) are kept apart; reversals reopen receipts and cases.

**What is still wrong or missing, and what these three phases fix**

| Gap today | Phase | Why it matters to the problem |
|---|---|---|
| Matching is exact-reference only. A $50M credit for a $5M receipt counted as usable cash (the "$50M" bug). A $25 fee opens a false late case. Instalments and ties are not handled | 4 | Expected versus actual is the core of the challenge. Real data never matches exactly |
| Each late receipt gets its own card. Two late receipts together can break a payment that neither breaks alone, and CLEM does not see it | 5 | "Predict funding and settlement issues" means seeing the combined risk, not one alert at a time |
| The arrival chance uses a plain average, which is too hopeful with little history | 5 | Advice must be careful when evidence is thin |
| Real references go to the AI provider. Anyone signed in can move the clock and press most demo buttons. Value, Stress, Checks and the report still read the old cards. There is no end-to-end demo of the joint shortfall | 7 | Trust, safety and a demo that tells one clear story |

## 2. How judges may read this (my judgement, no official rules were found)

Two judge profiles were shared: an engineering manager for AI and machine learning (machine
learning, DevOps, integration, business value) and a director of learning and development
(generative and agentic AI, hackathons). So the project should show: a clear business story
with numbers, honest proof on cases the team did not write, an AI that is useful but cannot do
harm, and software that is tested and easy to run. It should not claim anything that is not
built.

## 3. Goals

1. **Correct cash on messy data.** A credit counts as usable cash only for the amount a person
   or rule can tie to a known expected receipt. Everything else is held and visible.
   Measure: tests 26 to 31 pass; no unexpected credit ever raises usable cash.
2. **See the combined risk.** One plan for each account, built from usable cash and committed
   funding, finds the smallest sets of late receipts that cause a shortfall and ranks payments
   by real risk, not by size. Measure: the "two late receipts" case (tests 32 to 34) gives one
   joint shortfall of $2M and two linked cases.
3. **Be careful with thin evidence.** The chance that money does not arrive uses a cautious
   upper limit. Measure: with no misses, 10 cases give 23.8% and 60 cases give 4.8%; with no
   history, assume the money will not come.
4. **Keep humans in control and the AI safe.** Fixed code decides; two people approve; real
   references and bank names never reach the AI provider. Measure: test 41 passes.
5. **One clear, repeatable demo.** A new person can run the whole story in under 10 minutes,
   with the AI off, and the screens agree with each other. Measure: the demo script in section 9
   passes on a clean local database.

## 4. Non-goals

- New AI agents, a chatbot, 13-week forecasts, netting, cover payments, a second currency,
  Kafka or microservices. They do not help find a shortage and add risk.
- Training the AI's own weights (true RLHF). The existing Yes/No feedback and the small
  critical/not-critical model stay as they are. See open question 3.
- Quarantine, bank profiles, account calendars and a Banks screen. They belong to Phase 6.
  Only the parts listed as P1 below are pulled forward.
- Automatic payments. CLEM never sends money.

## 5. Users

| Person | What they need |
|---|---|
| Treasurer (Tara) | See which payments are at risk, why, how long she can wait, and propose the cheapest fix |
| Checker (Chirag) | Approve or refuse with the facts on one screen, within the approval limit |
| Senior (Sunita) | Take over when no mix of sources is enough, answer review questions, confirm lender answers |
| Data owner (Dev) | Load bank files and plans, see what was counted and what was held, and why |
| Model owner (Meera) | See that each model earns its place and approve new versions |
| A judge or new reader | Understand the story in minutes and trust the numbers |

## 6. Phase 4: Matching

### 6.1 User stories
- As a treasurer, I want a receipt that arrives with a small bank fee taken off to match, with
  the fee recorded, so I am not alerted to a late receipt that already came.
- As a treasurer, I want one big credit that is larger than the receipt to count only for the
  receipt, so my usable cash is never too high.
- As a data owner, I want a credit that could fit two receipts to be shown to me and not chosen
  for me, so a wrong guess never changes cash.
- As a checker, I want to see why each match was made, so I can trust the numbers I approve on.

### 6.2 Requirements

**P0 (cannot ship without)**

P0.1 **Ordered matching rules.** Only entries that Phase 3 counted can match. Rules run in this
order and the first that fits applies; the rule, the applied amount and the reason are saved
for every match.

| Order | Rule | Result |
|---|---|---|
| 1 | Same UETR, account and direction | Match |
| 2 | Same cleaned reference | Match up to the expected amount |
| 3 | Same reference, short by no more than the fee limit | Match, record the charge |
| 4 | Shortened reference, same bank and amount | Suggest, do not apply |
| 5 | Several credits that add up to one receipt (instalments) | Suggest, do not apply |
| 6 | No reference, but bank, amount and time fit | Suggest; if two receipts fit, select neither |

Rules 1 and 2 share the same amount limits. "NOTPROVIDED" counts as no reference.
Acceptance: tests 26 to 31.

P0.2 **Excess is held, never usable.** When credits add up to more than the expected amount, the
excess goes into the same "under review" bucket Phase 3 built, with a reason. If the excess
equals an earlier credit, open a duplicate case; otherwise open an overpayment review.
Acceptance: test 28 ($50M credit: $17M usable, $45M held) and test 29 (same $5M twice: $17M
usable, one duplicate case).

P0.3 **Fee limit.** $50 per receipt, set in Settings per bank later; default $50. A shortfall
within the limit matches, records a "charge" and opens no late case.
Acceptance: test 27 ($4,999,975 credit gives $16,999,975, a $25 charge, no late case).

P0.4 **Applied amounts, not copies.** Each match links to the Phase 3 entry and stores an applied
amount. A partial reversal from Phase 3 reopens only the part that was undone. Nothing else
copies entry data.
Acceptance: a $5M credit matched $5M, then $2M reversed, reopens $2M of the receipt.

P0.5 **Matching result is visible.** The case page and Bank feeds show, for each credit, which
rule matched it, the applied amount, and any excess held.

**P1 (should have)**
P1.1 A person can accept or refuse a suggested match (rules 4 to 6) with a reason. Accepting
applies it once; a second click changes nothing.
P1.2 Settings page shows the fee limit and the clearing-house failure limit (off by default).

**P2 (later)**
P2.1 Undo of an accepted match. P2.2 More suggestion types and a full Matching screen.
P2.3 Alias names for banks (Phase 6).

### 6.3 Design notes
- Reuse the existing `match` table and matcher in `facts/services/matching/`; extend, do not
  add a second matcher.
- The matcher must never change the bank balance. It only decides which expected receipt an
  entry settles, and how much of the entry stays under review.

## 7. Phase 5: Account planner

### 7.1 User stories
- As a treasurer, I want one plan for the whole account, so two late receipts are judged
  together and not one at a time.
- As a treasurer, I want payments ranked by real risk and by how long I can still wait, so I
  work on the right one first even when another receipt is bigger.
- As a checker, I want each action in the plan to have its own decide-by time, so I am not
  asked to approve something that is not due yet.
- As a senior, I want the plan to tell me when no mix of sources is enough, so I can take over
  early.

### 7.2 Requirements

**P0**

P0.1 **Account timeline.** For each account, build the timeline of payments and expected
receipts from usable cash and committed funding (the Phase 3 figures). Never read a raw balance.

P0.2 **Joint shortfall.** Test every combination of late receipts, up to 10 receipts. Above 10,
assume none of the extra receipts arrive. Find the smallest combinations that cause a shortfall.
For each, use the lowest individual limit in it, and add these up to a maximum of 100%. This
avoids assuming receipts are independent.
Acceptance: tests 32 to 34. With $3M and $4M late and $14M due out, one plan shows a $2M
shortfall and two linked cases; if only the $3M is late, no funding is needed.

P0.3 **Cautious arrival limit.** Use the one-sided 95% upper limit for the chance that money
does not arrive. With no misses the limit is `1 - 0.05^(1/(n+1))`: 23.8% for 10 clean cases and
4.8% for 60. With no history, assume the money will not come. This replaces the plain average in
advice (the plain average may stay as a shown number).
Acceptance: test 35.

P0.4 **Actions have cut-offs and rules.** Remove actions that are past their cut-off or whose
cash CLEM does not own or may not use. If borrowing's cut-off has passed, borrowing is not offered.
Choose the cheapest set that covers every payment at risk. Combined funding is used only when no
single source is enough.
Acceptance: test 36.

P0.5 **Each action has its own decide-by time and only actions due now can be proposed.** Later
actions stay planned. Current sources must still add up to 30 minutes in total, so today's demo
timings do not change.

P0.6 **One approval path.** The plan reuses the Phase 2 proposal, decision, funding and 409
rules: one open proposal per payment, card version checks, not-confirmed funding. The plan adds
a plan version and a plan-to-cases link, but must not create a second approval structure.
If the plan version changed, the proposal is refused with HTTP 409 and the current plan.

P0.7 **Safe rollout.** The planner is behind a setting that is off by default. First run the old
card and the new plan side by side and show every difference. The setting is turned on only
after you approve the comparison. Old decisions keep their history.

P0.8 **Daily checker limit.** The $10M limit moves from per proposal to the total approved by
one checker for the day. A second approval that would exceed it goes to the senior.
Acceptance: test 37 (Chirag approves $6M twice: the second goes to Sunita).

**P1**
P1.1 Plan screen: for each account, the timeline, the payments ranked by risk, the actions with
their decide-by times, and the reason each action was chosen or removed.
P1.2 "What if" switches for "arrives / does not arrive" on each late receipt, so a person can
see the plan change.
P1.3 Per-source lead times (approval, funding, confirm) replace the three fixed minutes.

**P2**
P2.1 Plan version history screen. P2.2 Account calendars and cut-off times from reference data
(Phase 6). P2.3 Maximum failure chance for clearing-house payments (setting exists, off).

### 7.3 Design notes
- Reuse the Phase 2 `proposal`, `case_payment`, `proposal_result` and funding tables. Add
  `plan`, `plan_action` and `plan_case` only for what they do not already hold.
- Stress, Value, Checks and the report must be switched to read the plan in Phase 7, not here.

## 8. Phase 7: Safety and demo

### 8.1 User stories
- As a data owner, I want real references and bank names kept away from the AI provider, so
  confidential data never leaves the bank.
- As a judge, I want to run one clear story without the AI, so I can trust the numbers.
- As a senior, I want demo buttons blocked when demo mode is off, so nobody changes real data.

### 8.2 Requirements

**P0**

P0.1 **Mask before the AI.** Hide real references and bank names, and the identifiers Phase 3
adds (servicer reference, UETR, end-to-end reference), before any text goes to the AI provider.
Restore them only inside CLEM. The AI's answer is checked against the masked facts.
Acceptance: test 41 (an AI request, inspected, contains no real reference or bank name).

P0.2 **Demo buttons obey demo mode.** With demo mode off, the clock, reset and the demo buttons
are refused for every user; today any signed-in person can move the clock and press most of them.
With it on, only the intended users can. Acceptance: tests for every demo address, on and off.

P0.3 **The "two late receipts" demo day.** A guided day, driven by the simulator, shows: two
late receipts that together leave a payment short; CLEM ranks by risk and not by size; the plan
and cost; two people approve; the bank confirms; the payment settles. It must run with the AI
off, and with the demo reset. The simulator must keep working with Phase 3's new messages
(status booked, servicer reference).
Acceptance: the demo script in section 9 passes on a clean local database.

P0.4 **All reports read the plan.** Stress, Value, Checks and the Excel case report read the new
plan and the three figures, and list each payment with its decision, proposer, approver and
result.
Acceptance: the same numbers appear on the case screen, Stress, Value and in the report.

P0.5 **Docs and run notes up to date.** README, `docs/PROJECT_OVERVIEW.md` and the project notes
describe the current code, including: run one backend only (two make the demo clock run double
speed) and how to run the separate local test copy.

**P1**
P1.1 **Honest proof.** A short set of 20 cases written by someone outside the team. Compare CLEM
with "largest first" and "oldest first", and show the failures too. Put the result on the Proof
screen with the "Made-up data" label where it applies.
P1.2 **Statement and entries visible in the demo.** The demo script shows the Phase 3 Entries
tab and the statement check once.
P1.3 The AI trap-case test run, if the daily Groq limit allows.

**P2**
P2.1 True RLHF (see open question 3). P2.2 Docker compose run check. P2.3 Screen polish.

## 9. End-to-end acceptance: the demo script

Run on a clean local database, demo mode on, AI off, then once with the AI on.

1. Start the day again and load the plan (three payments and receipts, as in tests 1 to 10).
2. A $5M receipt is late. At 13:15 the advice is to wait; the card shows the decide-by time.
3. A second receipt is late. The plan shows both together: one $2M shortfall, two linked cases.
   A larger late receipt that no payment needs is ranked below the payment at risk.
4. Tara proposes the cheapest action; Chirag approves; the bank confirms; the payment settles;
   the case closes only after every linked payment has a result.
5. Load a bank file with a $50M credit for a $5M receipt: $5M is matched, $45M is held, usable
   cash does not jump.
6. Load a $25 short receipt: matched with a $25 charge, no late case.
7. Check: Value shows the cost avoided; Stress shows the same plan; the Excel report lists each
   payment; the AI request, inspected, has no real reference.

## 10. Tests

Use tests 26 to 37 and 41 from `docs/clem-spec.md` (test 35 is 23.8% and 4.8%). Add:

| No. | Phase | Test | Right answer |
|---|---|---|---|
| 83 | 4 | Excess matches a second receipt later | Held excess stays held until a person answers |
| 84 | 4 | Reversal of part of a matched credit | Only that part of the receipt reopens |
| 85 | 4 | Two receipts fit one credit | Both shown, none selected, usable cash unchanged |
| 86 | 5 | Old card and new plan side by side | Every difference is listed |
| 87 | 5 | A late $9M receipt that no payment needs | Ranked below the $14M payment at risk |
| 88 | 5 | Plan version changes before approval | HTTP 409 with the current plan, nothing saved |
| 89 | 5 | No history for a bank | Assume the money will not come |
| 90 | 7 | Every demo address, demo mode off | Refused for every user, no row changes |
| 91 | 7 | Stress, Value, Checks and report on the same day | Same numbers as the case screen |
| 92 | 7 | Masking round trip | AI answer is restored with real names inside CLEM only |
| 93 | 7 | Full demo script, AI off | Passes end to end |

Rules for every phase: write tests first and show which fail today; never weaken or skip a
test; migrations reversible, tested forward, backward and with a forced failure; compare all
balances before and after; run backend and frontend tests, ruff, tsc and the frontend build.

## 11. Success metrics

| Metric | Target | How measured |
|---|---|---|
| Unexpected credits counted as usable cash | 0 | Tests 28 and 29; a check on the demo day |
| False late cases from fees | 0 | Test 27 |
| Joint shortfalls found in the demo | 100% of planted cases | Tests 32 to 34, 87 |
| Cases where CLEM's top payment differs from "largest first" and is right | Report the count honestly | 20-case proof (P1.1) |
| Real references in AI requests | 0 | Test 41 and 92 |
| Time to run the demo script | Under 10 minutes | A new person, timed |
| Automatic tests | All pass on GitHub for each change | GitHub Actions |

## 12. Order and timeline

My recommended order, if time is short (cut from the bottom):
1. Phase 3 must-do (already specified).
2. Phase 4 P0.1 to P0.4 (the $50M bug and fees).
3. Phase 5 P0.3 (cautious limit, small) then P0.1, P0.2, P0.4 to P0.7.
4. Phase 7 P0.1, P0.2, P0.3, P0.4.
5. Phase 7 P0.5, then P1 items. Phase 5 P0.8 (daily limit) last, since it changes approvals.

Each phase is one local branch in a separate copy with its own local database, one migration
(0008 for Phase 4 if needed, 0009 for Phase 5, 0010 for Phase 7 if needed), and no push or Neon
change without your approval. I could not find a deadline; your template footer says
25.12.2026. If that is the deadline, today is too short for all of this, and the cut line above
matters.

## 13. Risks

- **Phase 5 is the largest and riskiest change.** It touches approvals. The side-by-side run and
  the off-by-default setting are the safety net. If it does not fit, ship Phases 4 and 7 and the
  cautious arrival limit, and show the joint shortfall in the simulator only.
- **Phase 3 may differ from this spec's assumptions** (for example where it puts the "under
  review" bucket). Check before building Phase 4.
- **A wrong rule is worse than no rule.** Suggestions (rules 4 to 6) never change cash.
- **Neon is far from India.** Pages take 2 to 9 seconds. Do the demo on the local copy.
- **Nothing here has been tested live.** The AI test uses the daily Groq limit.

## 14. Open questions

| # | Question | Who | Blocking? |
|---|---|---|---|
| 1 | What is the final date, and are there official judging rules? | You | Yes, for the cut line |
| 2 | Is there supplied or outside data, and what are its columns? Matching rules 3 to 6 should be tuned to it | You | No |
| 3 | Phase 7 as written stops new model training. You want the feedback loop shown. Keep the learning running (recommended) or freeze it? | You | No |
| 4 | Fee limit: keep $50 per receipt for all banks? | You | No |
| 5 | Checker limit $10M per checker per day from Phase 5: confirmed? | You | No |
| 6 | Where should Phase 3 put the "under review" bucket so Phase 4 can reuse it? | Engineering | Yes, for Phase 4 |
| 7 | Reconcile `plan_action` with the Phase 2 proposal tables so there is one approval path | Engineering | Yes, for Phase 5 |
| 8 | Who writes the 20 outside cases for the honest proof? | You | No |
