# CLEM spec: Phase 6, Realistic input

Status: draft for your approval. Nothing here is built. It assumes Phases 1 and 2 are live (they
are) and Phases 3, 4, 5 and 7 are built as in their specs. If they are not, the "Depends on"
notes say what changes.

## 1. The problem we are solving, and why this phase exists

**Challenge:** "Cash & Liquidity Exception Management". A bank has cash in many places: nostro
and vostro accounts, custodians, clearing agents, payment systems and internal books. What we
expect (the plan) rarely equals what really moved (the bank record). The job is to detect
unusual movements and shortfalls early and to predict funding and settlement problems while
there is still time to act.

**CLEM's aim:** protect every time-critical payment, using only cash the bank record proves,
while there is still time to act. Fixed rules decide, two people approve, the AI only explains.

**The gap this phase closes: CLEM only understands its own made-up bank.** Today a person can
load a plan or a movement file, but:
- only the 3 demo USD accounts exist (`NOSTRO-USD-1`, `OPS-USD-1`, `CUSTODY-USD-1`) and only the 11 banks in the code; there is no screen or file to add your own;
- opening balances, a bank's past late receipts and past unplanned cash are made-up data in the code, so the arrival chance and the forecast cannot learn from real history;
- one wrong row refuses the whole file, so a real file with one bad row loads nothing;
- an unknown bank name blocks the file, and a bank written in another way ("KESTREL BK") is not recognised;
- the business day is the demo day in one time zone, so a US-hours account is judged by the wrong calendar.

A judge who brings real-looking data will hit these walls in minutes. This phase makes CLEM work
on data it has not seen, while still refusing to count anything it cannot prove.

## 2. How judges may read this (my judgement, no official rules were found)

Two judge profiles were shared: an engineering manager for AI and machine learning (machine
learning, DevOps, integration, business value) and a director of learning and development
(generative and agentic AI, hackathons). "Works on outside data" is the clearest test of whether
a prototype is real, so this phase protects the credibility of every other phase. It should not
claim live bank connections, and it should say plainly when data is made up.

## 3. Goals

1. **Bring your own bank.** A data owner can add accounts, banks, aliases and opening balances
   from a file or a screen, without a code change. Measure: a new account and bank, added in
   under 5 minutes, appear in matching, balances and cases.
2. **One bad row does not block the day.** Good rows load; bad rows go to a visible quarantine
   list with the row, the reason and the fix; the account is marked "data incomplete". Measure:
   tests 38 and the new tests below pass.
3. **Real history, honestly labelled.** A bank's past receipt delays and past unplanned cash can
   be loaded, and every screen says whether it uses real or made-up history. Measure: after
   loading, the arrival chance for that bank changes and the "Made-up data" label disappears for it.
4. **Right business day.** An account is judged by its own time zone and calendar, kept as data,
   not code. Measure: test 40 passes, and the demo day does not change.
5. **Nothing unproven counts.** Quarantined, unknown or unclear rows never change usable cash.
   Measure: a quarantined row changes no balance; zero exceptions.

## 4. Non-goals

- Live connections to a bank, SWIFT or payment systems. File loading stays the only intake.
- More than one currency. USD only, as before.
- Automatic guessing of unknown banks or accounts. A person confirms every new bank or account.
- Multi-day planning. CLEM still plans one business day at a time.
- Rewriting the matching rules. Phase 4 owns them. This phase only supplies the names and
  aliases they use.

## 5. Users

| Person | What they need |
|---|---|
| Data owner (Dev) | Add accounts, banks, aliases, balances and history; see what was loaded, quarantined or refused, and fix it |
| Analyst | Load the day's plan and movements; see quarantined rows and what they affect |
| Treasurer (Tara) | Know when an account's data is incomplete before relying on its advice |
| Senior (Sunita) | Approve changes to balances and permitted use, and answer review questions |
| A judge | Bring a file and see CLEM cope with it without cheating |

## 6. Requirements

### P0 (cannot ship without)

**P0.1 Reference data files.** Load three kinds of reference data from CSV or Excel, with a
sample file and a "check" step that changes nothing, like the existing loader:

| File | Columns (required first) | Notes |
|---|---|---|
| Accounts | code, name, bank, currency, opening_balance, opening_balance_date, minimum_balance, permitted_use, calendar | Currency USD only. Opening balance needs a date |
| Banks | name, group, bic, lei, agent, tolerance_minutes | Group such as large banks, regional banks, clearing houses, agents, own accounts |
| Aliases | alias, bank | An alias belongs to exactly one bank. The same alias for two banks is refused |

Rules: whole-file check first; every mistake listed with its row and fix; limits as today
(5 MB, 5,000 rows, 60 MB unpacked); idempotent (loading the same file twice changes nothing; a
changed row for an existing code is a change request, see P0.2).
Acceptance: tests 94 to 97.

**P0.2 Changes to balances and accounts are reviewed.** A new account or bank is created at
once but starts "not approved for use" until a second person (a senior) approves it. A change to
an opening balance, minimum balance or permitted use of an existing account also needs a second
person and is saved as a new version; history is never edited. Reuse the Phase 2 proposal and
approval patterns and the add-only history table style.
Acceptance: test 98 (the loader cannot approve its own account).

**P0.3 Quarantine replaces all-or-nothing for plan and movement files.** Good rows load. A bad
row, or a row naming an unknown bank or account, is saved to a quarantine list with the row
number, the values, the reason and the file. Quarantined rows never count as cash, never match,
and never open late cases. The account shows "data incomplete" with the count, and the banner
links to the quarantine list. Loading a corrected row clears its quarantine entry and, when none
are left, the incomplete flag.
Acceptance: test 38 plus tests 99 to 102.
This **replaces** the Phase 1 rule "refuse the whole file" for CSV and Excel. Phase 1 test 53
(a CSV with one old row loads nothing) changes: the old row is held by the shared date check and
the good rows load. Show the old and new result before changing that test.

**P0.4 Unknown bank on a bank movement goes to review, not to a block.** A movement whose bank
or counterparty is not known is loaded as an entry with "unknown bank" and goes to the review
list. It does not count as expected, never matches, and never blocks other rows.
Acceptance: test 103.

**P0.5 Alias resolution.** Names are cleaned (case, spaces, punctuation, common words such as
"Bank" and "Ltd" only if an alias says so) and resolved through the alias table to one bank. An
unresolved name is never guessed. Resolution is used by the readers, the matcher and the screens.
Acceptance: test 39.

**P0.6 Account calendar and time zone as data.** Each account has a time zone and a calendar of
open days and cut-off times, stored in tables, not code. `business_date(account, time)` (Phase 1)
reads them. A new test account with a US calendar does not change the demo day.
Acceptance: test 40: in winter, 08:00 Friday and 05:00 Saturday India time both fall on Friday's
business day for a US account.
Note: the earlier design note says the US payment system's day opens the evening before and
closes at 7 p.m. Eastern time. Check that against the operator's own page before relying on it,
and keep the hours in data so they can be corrected.

**P0.7 Real history can be loaded and is labelled.** Two history files: past receipt delays per
bank (bank, expected time, actual time, amount) and past unplanned cash per account (date, half-hour
slot, net amount). History feeds the arrival chance and the forecast for that bank or account only.
Every screen that shows a chance or a forecast says "real history, N cases" or "made-up history".
Rows that cannot be proven (no real booking time) are quarantined, as in Phase 1 rule E.
Acceptance: tests 104 and 105.

**P0.8 Everything stays safe.** Files are untrusted data. Roles: data owner, analyst and senior
may load; treasurer and checker may not. Every load is saved (who, when, file fingerprint, counts).
No file can create a reference starting with `CLEM-` or funding. Uploaded text is never sent to
the AI unmasked (Phase 7 masking applies to new names too).

### P1 (should have)

P1.1 **Banks and accounts screen** under Settings: list, status (approved or not), alias list,
versions, who approved. Reuse the Settings feature folder; no new feature folder without approval.
P1.2 **Quarantine screen** on Bank feeds: filter by file, reason, account; "fix and reload" and
"dismiss with a reason" (a dismissed row stays recorded).
P1.3 **Reference sample pack**: one downloadable zip with accounts, banks, aliases, history, a
plan and a bad-row file, so anyone can try the outside-data flow in minutes.
P1.4 **"Data origin" badge** on Cash position, Value and Proof: real, mixed or made-up.

### P2 (later)

P2.1 Bank profiles (fee limit, sequence reliability, format quirks per bank). P2.2 More than one
currency. P2.3 Multi-day calendars with holidays and settlement lags. P2.4 Importing a real
statement history for the opening balance.

## 7. Design notes (to keep the build small and safe)

- Extend existing places: readers in `facts/services/readers/upload/`, the shared gate
  `check_entry` and `business_date` from Phase 1, the Phase 2 approval pattern, the Settings
  feature for screens. Do not add a second loader or a second gate.
- Migration: one reversible migration (next free number), tested forward, backward and with a
  forced failure; the undo stops if it would lose reference data that new accounts depend on.
- The demo day must not change. The demo accounts, banks and history become ordinary reference
  rows marked "made-up", so the same code path serves both.
- Quarantine is a table of rows and reasons, never a place where cash can be counted.

## 8. End-to-end acceptance: the outside-data script

Run on a clean local database, demo mode on, AI off.

1. Download the sample pack. Sign in as the data owner. Load the banks file, then the aliases file,
   then the accounts file (new account `EUR-STYLE-USD-9`, a new bank, an opening balance with a date).
   Result: the new bank and account appear as "not approved". The loader cannot approve its own
   account.
2. A senior approves the account. It now appears on Cash position with its opening balance.
3. Load the past-delays file for the new bank. The arrival chance for that bank now says "real
   history, N cases". The demo banks still say "made-up".
4. Load a plan file with 5 rows: 3 good, 1 with an unknown bank, 1 with a bad amount. The 3 load,
   2 are quarantined with reasons, the account shows "data incomplete (2)". Balances use only the
   3 good rows.
5. Fix the 2 rows and reload them. The quarantine clears and the incomplete flag goes.
6. Load a bank movement written with an alias ("KESTREL BK"). It resolves to the right bank and
   matches. Load one with a name nobody knows. It goes to review and blocks nothing.
7. Add a test account with a US calendar. At 08:00 Friday and 05:00 Saturday India time, both fall
   on Friday's business day. The demo day is unchanged.
8. Run the day: a late receipt opens a case, advice appears, two people approve. Nothing from the
   quarantine ever counted.

## 9. Tests

Use tests 38, 39 and 40 from `docs/clem-spec.md`. Add:

| No. | Test | Right answer |
|---|---|---|
| 94 | Load a good accounts file | New account "not approved"; nothing counted yet |
| 95 | Load the same accounts file twice | No change the second time |
| 96 | Same alias for two banks | Refused with a clear message |
| 97 | Account in a currency other than USD | Refused with a clear message |
| 98 | The person who loaded an account tries to approve it | Refused; a second person can |
| 99 | Plan file: 3 good rows, 1 unknown bank, 1 bad amount | 3 load; 2 quarantined; account "data incomplete (2)" |
| 100 | A quarantined movement | Balance unchanged; no match; no late case |
| 101 | Corrected row loaded again | Quarantine entry clears; flag clears when none remain |
| 102 | Quarantine entry for another account | Only that account is marked incomplete |
| 103 | Movement with an unknown bank | Loaded, goes to review, blocks nothing |
| 104 | Load 30 past delays for one bank | Arrival chance for that bank changes and says "real history, 30 cases"; other banks unchanged |
| 105 | A history row with no real booking time | Quarantined; not used |
| 106 | Treasurer tries to load a reference file | Refused |
| 107 | A row whose reference starts with `CLEM-` | Quarantined with the reason |
| 108 | Migration forward, backward, forced failure | Everything as before; undo stops if new accounts depend on the data |

Rules, as in every phase: write tests first and show which fail today; never weaken or skip a
test; compare all balances before and after (the demo day must be identical); run backend and
frontend tests, ruff, tsc and the frontend build.

## 10. Success metrics

| Metric | Target | How measured |
|---|---|---|
| Time to add a new bank and account | Under 5 minutes | Timed with a new person using the sample pack |
| Rows that change cash without proof | 0 | Tests 100, 105; a check on the demo day |
| Good rows lost because of one bad row | 0 | Tests 38, 99 |
| Screens that show history without saying real or made-up | 0 | P1.4, a screen check |
| The outside-data script in section 8 | Passes on a clean database | Run by someone outside the team |

## 11. Order and timeline

- **Depends on:** Phase 1 (date gate, `business_date`) and Phase 2 (approval pattern). It is easiest
  after Phase 4, because aliases feed the matcher. If it is built before Phase 4, the alias
  resolution only affects readers and screens, and Phase 4 must reuse it.
- **If time is short, cut from the bottom:** P0.3 and P0.4 (quarantine, unknown bank) first, then
  P0.1 and P0.2 (own accounts and banks), then P0.5 (aliases), then P0.7 (history), then P0.6
  (calendars).
- **Quarantine plus own accounts and banks are what make "test on outside data" possible**, so if
  outside data testing matters before the other phases, build these two parts first.
- One local branch in a separate copy with its own local database. No push and no Neon change
  without your approval, as before.
- I could not find a deadline. Your template footer says 25.12.2026. If that is the deadline, only
  a small part of this phase fits today; say which, and I will cut to it.

## 12. Risks

- **Quarantine can hide a real problem.** A quarantined movement may be real money that CLEM does
  not see. That is why the account shows "data incomplete", the banner shows the count, and a rule
  decides whether advice may "wait and accept the risk" on an incomplete account (open question 2).
- **New reference data is a new attack and error surface.** Two-person approval, file limits, no
  `CLEM-` references and masking before the AI cover it.
- **Calendars are easy to get wrong.** Keep them as data, test across a daylight-saving change, and
  verify the payment system's hours from the operator's own page.
- **The demo day must not change.** The demo bank becomes ordinary reference data, so every change
  is checked against the demo day before and after.
- **Not tested live:** nothing here has run. The AI test uses the daily Groq limit.

## 13. Open questions

| # | Question | Who | Blocking? |
|---|---|---|---|
| 1 | What is the final date, and what are the judging rules? | You | Yes, for the cut line |
| 2 | On an account marked "data incomplete", block "Wait and accept the risk"? My suggestion: block it only when the quarantined rows are bank movements for that account | You | No |
| 3 | Who approves a new account or an opening balance: the senior only, or any second person who is not the loader? My suggestion: the senior | You | No |
| 4 | Is there supplied or outside data, and what are its columns? The column names above should be adapted to it | You | No |
| 5 | Which time zones and calendars must be supported first? My suggestion: India and US Eastern | You | No |
| 6 | Should the demo accounts stay in the data as "made-up" reference rows (my suggestion) or be removed when you load your own? | You | No |
| 7 | Phase 3's "under review" bucket and Phase 4's alias use must agree with this phase's names | Engineering | Yes, before building |
