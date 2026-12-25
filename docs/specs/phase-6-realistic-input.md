# Phase 6: Realistic input

## 1. Purpose
Real bank files have wrong rows, different names, different formats and different business
days. Today one bad row refuses a whole file, and an unknown bank name is a mistake. This
phase loads what is right, isolates what is wrong, and always shows what is missing.

**Problem statement part:** many internal and external sources.
**Depends on:** Phases 3 to 5. **Migration:** 0010.
**Not included:** live bank connections, editing profiles on a screen, LEI downloads,
netting, a second currency.

## 2. Pipeline stages
Order: receive -> choose profile -> check rows -> quarantine -> find the bank ->
find the business day -> show completeness.

### Stage 1: Receive the file
- **What it is:** keeping the original as evidence.
- **The system must:** save the file, fingerprint, person, time and counts before reading.
- The same fingerprint opens the earlier result and loads nothing.
- Keep the limits of 5 MB and 5,000 rows.

### Stage 2: Choose the bank profile
- **What it is:** a small set of facts about how one bank writes its files.

| Profile value | Example of use |
|---|---|
| Time zone and missing offset | Read a time correctly |
| Column names and number format | Read a CSV with other headings |
| Statement numbers reliable | Skip a useless number check |
| Fee limit | Replace the general $50 |
| Words that mean "no reference" | Clean the reference |

- Choose by feed. If none fits, use the general profile and say so.
- Create two made-up profiles: one clean camt bank, and one MT and CSV bank with unusual
  headings and unreliable statement numbers.
- Profiles have versions. Save the version used with the file.

### Stage 3: Check every row
| Fault | Result |
|---|---|
| Cannot open, wrong type, missing required column | Refuse the file |
| Every row is wrong | Refuse the file |
| Some rows are wrong | Load good rows, quarantine the others |
| Date is old, future or unclear | Hold with the Phase 1 rules. Not a wrong row |

- Never guess an amount, currency, direction or account.
- Excel formulas are still refused. Text is always saved as text.

### Stage 4: Quarantine
- **What it is:** a waiting room for rows that CLEM could not read safely.
- **The system must:** save the row, line number, every mistake and how to fix it.
- **Fix:** a person corrects fields, CLEM checks again and loads the row once. Keep the
  original row and the corrected values.
- **Dismiss:** needs a reason. Data owner, analyst or senior.
- While a row waits, its account is "incomplete". If the account cannot be read, every
  account in the file is incomplete.
- "Incomplete" blocks "Wait and accept the risk", because a missing plan row could be a
  payment.

### Stage 5: Find the right bank
- **What it is:** knowing that two names mean the same legal bank, or that one name can
  mean two banks.
- **Order:** LEI, BIC, exact name, approved alias. Compare the first 8 characters when one
  BIC has 8 and the other has 11.

| Result | Bank movement | Plan row |
|---|---|---|
| One bank | Use it | Use it |
| Several banks | Load without a bank, ask | Quarantine |
| No bank | Load without a bank, ask | Quarantine |

- Similar spelling only makes a suggestion. Use the Python standard library.
- One person proposes an alias and another approves it.
- Two companies in one group stay two banks.

### Stage 6: Find the business day
- **What it is:** the bank day that an entry belongs to, which can differ from the local
  date.
- **The system must:** give each account a calendar with time zone, opening time, closing
  time, "opens the evening before", weekends and holidays.
- Change only the inside of `business_date(account, time)`.
- A time between closing and the next opening belongs to the next business day.
- A date without a time is already the bank's business date.
- Use named time zones, so summer time works by itself.
- Demo accounts keep today's behaviour. Test the US calendar on `TEST-US-1`.

**US example, winter, India time**

| India time | New York time | Business day |
|---|---|---|
| Friday 08:00 | Thursday 21:30 | Friday |
| Saturday 05:00 | Friday 18:30 | Friday |

### Stage 7: Check who owns the cash
- Add owner and "may fund other accounts" to each account.
- The planner may use another account only when this is allowed. Existing demo accounts
  are allowed, so the demo does not change.

### Stage 8: Show how complete the data is
One function gives the state of an account. The worst state wins:

1. Feed is silent
2. Statement check failed
3. Rows are missing
4. Entries need an answer
5. Complete

Position, plans, stress and checks all use this function.

## 3. Data model
```
source_file       + profile_id, state, rows_read, rows_loaded, rows_quarantined, raw
quarantine_row      id, file_id, line, raw, mistakes, account_id, state,
                    corrected, event_id, answered_by, answered_at, reason
bank_profile        id, code, version, feed_id, values
counterparty      + legal_name, bic, lei
counterparty_alias  id, counterparty_id, alias, clean_alias, state,
                    proposed_by, approved_by
calendar            id, code, time_zone, opens, closes, opens_day_before
calendar_holiday    calendar_id, day, name
account           + calendar_id, owner_name, may_fund_others
```
- An approved clean alias belongs to one bank only.
- Database check: the person who approves an alias is not the person who proposed it.

## 4. API
| Method and path | Purpose |
|---|---|
| POST `/api/uploads/check` | Add good, held and wrong rows, and the profile |
| POST `/api/uploads/load` | Load good rows and quarantine wrong ones |
| GET `/api/files`, GET `/api/files/{id}` | File list and one result |
| GET `/api/quarantine` | Rows, with filters |
| POST `/api/quarantine/{id}/fix` | Corrected values and row version |
| POST `/api/quarantine/{id}/dismiss` | Reason |
| GET `/api/banks` | Search banks and aliases |
| POST `/api/banks/{id}/aliases` | Propose an alias |
| POST `/api/aliases/{id}/answer` | Approve or reject |

Quarantine filters: `search`, `file`, `account`, `mistake`, `state`, `page`.

## 5. Frontend
### Load a file: four steps
1. **Choose:** drop a file, choose plan or bank record. Show the profile that was found.
2. **Check:** show good, held and wrong rows. Nothing is saved yet.
3. **Confirm:** "Load 47 rows and put 3 in quarantine". Name the accounts that will be
   incomplete.
4. **Result:** links to the entries, the held items and the quarantine.

The browser never decides if a row is right. FastAPI checks again when loading.

### Quarantine tab in Bank feeds
- **Columns:** file, line, account, first mistake, age, state.
- **Search:** text in the row. **Filters:** file, account, kind of mistake, state.
- **Edit panel:** original row on the left, editable fields on the right. The mistake is
  under its field, with an example of a right value.
- "Check" tests the row. "Load" is off until every mistake is gone.
- For an unknown bank, search while typing and offer "Propose as an alias".

### New screen: Banks (`/banks`)
- Search by name, alias, BIC or LEI. Filter: aliases that wait for approval.
- Show the legal name, group, aliases and who approved them.

### All cash screens
- Show one label for each account: Complete, Needs an answer, Rows missing, Statement
  failed or Feed silent. A click opens the cause.
- Show times in CLEM time and in the account's own time zone.

## 6. Tests
Use tests 38 to 40, and add:

| No. | Test | Right answer |
|---|---|---|
| 101 | Every row is wrong | File refused, nothing saved as cash |
| 102 | A plan row with a payment is in quarantine | Accepting the risk is blocked |
| 103 | A fixed row is loaded twice | Counted once |
| 104 | Unknown bank on a bank movement | Other rows load. This one asks |
| 105 | One name fits two banks | No bank chosen |
| 106 | A person approves their own alias | Refused by code and database |
| 107 | Friday 07:00 in India, in July and in January | Friday both times |
| 108 | A US holiday | Next business day |
| 109 | Another account may not fund others | Not offered as a source |
| 110 | Text that looks like a formula | Saved and exported as plain text |

`test_one_bad_row_stops_the_whole_file` changes to the new rule. Show the old and new
result before changing it.

## 7. Build order
1. Tests and migration 0010
2. Files, profiles and quarantine
3. Banks and aliases
4. Calendars and account ownership
5. Completeness and screens

**Done when:** all tests pass, the normal demo day is unchanged, and no missing row is
ever hidden from a person who makes a decision.

**If time is short:** build only quarantine and aliases.
