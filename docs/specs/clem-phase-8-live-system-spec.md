# CLEM spec: Phase 8, From demo to a live system

Status: built on 2026-12-25, all four parts. The owner answered questions 1 and 2:

1. **Yes**, every new person needs a second approval.
2. The one-time link goes to the new person **by email** (at most 50 a day). The person who approves sees the 6-digit code and gives it to them another
   way. Without a mail server, the Admin copies the link.

What was built in another way than written below:

- **B: an entry that comes a day late counts by itself** when CLEM worked out the opening balance, because then CLEM knows that the entry is not in it.
  When a bank or a person gave the balance, a person is still asked.
- **C9: changing or cancelling one payment for one day** works for every open payment of the plan, and also needs a senior.
- **D2 is strict.** A holiday or payday that was loaded today is not used in the test of an earlier day. So load holidays early.
- **D6: a failed monthly test** shows a red note on the Proof screen for the model owner. It opens no case.
- **D: two words for each day, and the newest 120 days.** With seven separate series and 250 days, one forecast took 17 seconds and everybody had to wait.
  Now it takes about 3.
- **D: migration 0014 is there from the start**, because the test results must be saved. Everything stays off until a test passes and two people agree.

You decided: a separate Admin role, and this order of work:

| Part | What | Ships as |
|---|---|---|
| A | Users and the Admin role | its own merge and migration |
| B | Real clock and automatic new day | its own merge and migration |
| C | Holiday file and repeating payouts | its own merge and migration |
| D | Covariates in Chronos, only if a test shows that they help | its own merge |

Each part works alone and can go live before the next one starts.

## 1. The problem

CLEM runs on a made-up bank. To use it with a real bank, four things are in the way:

- **Users are fixed.** Six demo users come from the code, and all share one password. There is no way to add, change or block a person.
- **Time is not real.** The clock is moved by hand or by the demo. A new day starts only with a button, and that button **empties the day's tables**.
- **CLEM does not know holidays.** Calendars know weekends and hours only. Payouts that come every month must be loaded again each time.
- **The forecast does not know what kind of day it is.** Chronos gets only past amounts. It is not told about a payday or the day before a holiday.

## 2. What the code does today

I read the code for this spec. These points decide the design:

| Finding | Where | Why it matters |
|---|---|---|
| The sign-in page and the user menu show every user, also before sign-in | `auth/routes.py` `people()`, `UserMenu.tsx` | Must be demo only |
| A sign-in lasts 12 hours and cannot be ended from the server | `core/security.py` | A blocked person must lose access at once |
| Work always goes to the **first** user of a role | `reference_cache.py` `first_user()` | With two seniors, one gets everything, even when blocked |
| Setup always creates the made-up bank | `setup.py` `prepare()` | A live database must start empty |
| The simulated bank confirms loans, sends receipts and makes payments | `engine.py` `_process()` | In a live system only bank messages may do this |
| `start_day()` empties the tables of the day | `seed.py` | A live day must be kept |
| "Today" is fixed when a step starts, and flows due before today are not read | `worker/day.py` | At midnight an unpaid receipt of yesterday would silently disappear |
| Unplanned cash of a normal day is never saved as history. Only made-up and loaded days are | `history_store.py`, `seed.py` | The forecast would never learn from live days |
| The day looks back at most 4 closed days | `LONGEST_CLOSED` in `worker/day.py` | A holiday beside a weekend can be longer |
| The installed Chronos 3 accepts `past_covariates` and `future_covariates`. CLEM sends neither, and `make_forecast()` does not know the dates of the past days | `chronos3/pipeline.py`, `forecaster.py` | Part D is possible, but the dates must be passed on |

## 3. Goals

1. **An Admin can add a person in under 2 minutes,** without code, and no single person can give themselves power over money.
2. **A live CLEM runs for 5 business days without anybody touching the clock,** and every earlier day can still be read.
3. **No money and no open problem is lost at the change of the day.** The closing balance of one day equals the opening balance of the next, to the cent.
4. **Holidays and repeating payouts need no daily work.**
5. **Covariates are used only when they are proven better** on days that the model has not seen.
6. **The demo stays identical.** The same balances, advice and guided stories as today.

## 4. Not in this phase

- Automatic connections to a bank (SFTP or API) and to a treasury system. Data still comes from files. This is the next phase.
- Sign-in with the bank's own system (SSO), and codes from a phone. See P2.
- Several banks in one CLEM. Each bank gets its own CLEM and its own database.
- Other currencies, automatic payments, and planning more than one business day ahead.

---

## 5. Part A: users and the Admin role

### Who may do what

| Role | Change |
|---|---|
| **Admin (new)** | Creates people, changes a role, blocks, and gives a new sign-in link. **Nothing else:** no loading, no approving of money, no proposing, no feedback |
| Senior | May approve what the Admin asks for |
| All other roles | No change |

One person has one role. An Admin who also needs to work with cash is not possible, on purpose.

### Requirements

**A1. Screen "People"** (in Settings, a third tab, for Admin and senior). It lists name, email, role, state and last sign-in.
The Admin can add a person with **name, email and role**.

**A2. A second person approves every new person and every change of role.** That is another Admin or a senior, never the one who asked
and never the person it is about. Blocking works at once and needs no approval. Unblocking needs one.

> This is stricter than what I said in our chat, where only new seniors and Admins needed approval. Reason: an Admin who can alone create a
> treasurer **and** a checker could sign in as both, propose a loan and approve it.

**A3. Each person sets their own password.** The Admin never types or sees one.
- After approval, CLEM makes a **one-time link**, valid for 24 hours. The Admin gets the link. A **6-digit code** is shown only to the person who
  approved. The new person needs both, so the Admin alone cannot use the link.
- Only a fingerprint of the link and the code is saved. After 5 wrong codes the link is dead.
- A password has at least 12 characters and is not the email, the name or a well-known password.
- "Forgot my password" goes the same way: the Admin asks, a second person approves.

**A4. Today's security stays:** scrypt hashing, a signed `httponly` cookie, and the wait after 5 wrong tries. New: in a live system the cookie is
sent only over HTTPS, and CLEM refuses to start without `COOKIE_SECURE=true`.

**A5. Access ends at once.** The cookie gets a session number. Blocking, a new role or a new password raises that number, so older cookies stop
working with the next click.

**A6. A person is never deleted.** Their name stays in the history of every case. A database trigger refuses the delete.

**A7. CLEM can never lock itself out.** The last active Admin cannot be blocked or get another role. The same holds for the last active senior.

**A8. The first two people** come from one command on the server, `python -m app.setup --first-people`. It asks for one Admin and one senior and
prints their links. It works only while the database has no active Admin.

**A9. Work is shared.** `first_user()` is replaced: a new case goes to the active person of that role with the fewest open cases. When a person is
blocked, their open cases move to another active person of that role, and the case history says so. When nobody is left, the senior gets them.

**A10. Demo mode only:** the list of people at sign-in, and the menu that switches between them. The six demo users and `clem-demo` stay as they
are, plus one demo Admin. In a live system `/api/auth/people` answers "not found", and people type their email.

**A11. Everything is written down:** who asked, who approved, old and new role, blocked and why, each sign-in and each refused sign-in. The list
is add-only. It never holds a password, link or code.

**A12. No names go to the AI.** New names and emails are hidden, as the names of users are today.

### Data (migration 0011)

- `user`: add `email` (unique, compared in small letters, empty for demo users), `status` (`waiting`, `invited`, `active`, `blocked`), `session_number`, `last_sign_in`. `password_hash` may be empty.
- `user_change`: what was asked, old, new, asked by, answered by, state. CHECK: two different people. An answered row never changes.
- `sign_in_link`: user, fingerprints of link and code, valid until, wrong tries, used at.
- `sign_in_event`: add-only.
- Undo stops while there are people who are not demo users.

### Addresses

`GET /api/people`, `POST /api/people`, `POST /api/people/{id}/role|block|unblock|link`, `POST /api/people/changes/{id}/answer`, `POST /api/auth/first-password`.
The code goes into the existing `auth` and `settings` folders, so no new feature folder is needed.

---

## 6. Part B: real clock and automatic new day

### Two kinds of CLEM

A database is **demo** or **live**. This is chosen once, at the first start (`CLEM_KIND=live`), saved in the database, and can never be changed.
CLEM refuses to start when the setting and the database disagree. So nobody can turn the demo into the real system, or empty a live one by mistake.

| | Demo (as today) | Live |
|---|---|---|
| Clock | Moved by hand or by the demo | The real time |
| Made-up bank, accounts and history | Yes | None. The database starts empty |
| Simulated bank | Sends money, confirms loans | **Never runs** |
| New day | Button, empties the day | By itself, keeps everything |
| Demo controls and guided demo | Yes | Not shown, and refused by the server |

### Requirements

**B1. The clock is the real time.** CLEM looks at everything once a minute, and at once when a person does something. Nobody can move it.
The time comes from the server, never from the browser.

**B2. Every account changes its day by its own calendar.** An account in India changes at midnight in India. An account with US hours changes when
the US day ends. A change of the day is one saved step for one account.

**B3. What happens at the change of the day,** in this order, all or nothing:
1. The closing balance is worked out: opening balance plus every entry that counted.
2. It becomes the opening balance of the next business day. The old day is saved and can never be changed.
3. **Nothing open is lost.** An unpaid receipt or payment goes on as "from an earlier day", with its first due time. Its case, owner, clock and
   approved funding go on too.
4. Held entries are looked at again with the new date, by the same date check as today.
5. The unplanned cash of the day is saved as real history for the forecast, but only when no feed was silent and no row was waiting in quarantine.
6. Repeating payouts of the new day are created (part C).

**B4. The bank has the last word.** The opening balance is marked "worked out by CLEM" until the bank's statement for that day (camt.053 or MT940) arrives.
- They agree: it is marked "confirmed by the bank".
- They differ: CLEM opens a case for the senior with both numbers and the difference. It does **not** correct the balance by itself. Until the
  answer, this account is not a source of funding, and its card never says "wait and accept the risk".

**B5. CLEM was switched off.** At the start it goes through the missed time step by step, including each change of the day, in the right order. The
screen says "CLEM was off from … to …". Clocks that ran out in that time are shown as "found late", not as missed by the owner. Up to 7 days must be
caught up in under 2 minutes.

**B6. Look back.** A date can be chosen on Cash position, Exceptions and Value. An earlier day can only be read. Cards of earlier days can still be built
again exactly.

**B7. Loans and payments.** In a live system an approved loan becomes cash only when a bank message shows it, and a payment counts as paid only in the
same way. If nothing comes, the case for unconfirmed funding opens, as today.

**B8. Files can say when they are late.** An account that lives from files can have "expect a file by 09:00". Without one, the account says "no data yet today".

**B9. One clock only.** A lock in the database makes sure that one CLEM moves the day. A second one waits, and takes over when the first stops.

### Data (migration 0012)

- `account_day`: account, business date, opening, closing, state (`worked out`, `confirmed`, `differs`), statement, closed at. Unique for account and date.
  A closed day never changes.
- `expected_flow`: `carried_from`. `account`: `file_due_by`. The kind of the database is saved in `app_state` and kept by a trigger.
- `account.opening_balance` stays as the first opening balance. From then on, `account_day` is the only source.
- The function that empties tables is refused in a live database **by the database itself**, not only by the code.

### Cost to know

A live CLEM writes every minute, so the Neon database never sleeps. Check your Neon plan before going live.

---

## 7. Part C: holiday file and repeating payouts

### Holidays

**C1. Only a senior can upload it,** on Bank feeds, as you asked. Columns: `calendar` (US, IN, …), `date`, `name`, `closes_early` (a time, may be empty).
It has a sample file and the same check as other files. One wrong row refuses the whole file, because half a calendar is dangerous.

**C2. A second senior approves it.** One wrong date moves the business day of every account on that calendar. So a live system needs two seniors.
A person sees exactly which dates are new or taken away.

**C3. Effect.** `business_date()` jumps over holidays as it does over weekends, and an early close moves the end of that day. The look-back of 4 days is replaced
by the real number of closed days.

**C4. The past is never changed.** An approved file changes only **future** business days. A holiday of today or earlier is saved as "past", and is used only
to learn (part D). No balance that was already closed moves.

**C5. A missing calendar is visible.** From 1 December, CLEM warns when next year has no holidays. In a year without a file, each account on that calendar says
"holidays not loaded".

**C6.** An account without a calendar has no holidays. In a live system every new account must have one.

### Repeating payouts

**C7. A payout that is known is a plan, not a forecast.** Columns: `name`, `account`, `bank`, `amount`, `direction`, `time`, `fixed_deadline`, `late_charge`, `starts`, `ends`, and:

| Column | Values |
|---|---|
| `repeats` | `weekly` (with a weekday), `monthly` (with a day 1 to 31), `last business day` |
| `if_closed` | `day before`, `day after`, `skip` |

Day 31 in a shorter month means its last day.

**C8.** Data owner, analyst or senior loads or adds one. A senior who is not that person approves. Changing or stopping one needs approval too, and
works from the next day.

**C9.** At each new day CLEM creates the expected payments of that day, with the reference `REP-<number>-<date>`. Running it twice creates nothing twice.
One payment can be changed or cancelled for one day, with a reason, without touching the rest.

**C10. Never count twice.** When the daily plan has the same account, bank, direction, amount and day, CLEM keeps one payment open and asks a person if it is the
same. Until the answer **both** stay in the plan for money that leaves (the careful side), and only **one** for money that comes.

**C11. Clean history.** When a payout becomes a plan, past unplanned cash still has it inside. CLEM shows the matching past entries, and after a person
confirms, the forecast leaves them out. Otherwise the same money would be planned and forecast.

### Data (migration 0013)

`calendar_holiday` (calendar, date, name, early close, version), `repeating_payment` (with versions), and the kinds `holidays` and `payouts` in `reference_change`, so approval, versions
and the screen of Phase 6 are used again.

---

## 8. Part D: covariates in Chronos, if they help

**D1. What the model is told,** for each half hour, for the past and for the hours to come:

| Covariate | From |
|---|---|
| Weekday | The date |
| First or last open day of the month | The calendar of the account |
| Day before and day after a holiday | The holiday file |
| **A partner country is closed** (for example India is closed, a US account is open) | The other calendars |
| Payday | A list of days that a senior keeps |

"Today is a holiday" is not in the list on purpose: on that day the account is closed, so there is nothing to forecast.
Known payouts are not in the list either, because they are in the plan (C7).

**D2. Always known in advance.** A covariate may use only what was known on that day. A holiday that was loaded later is not used in the test of an
earlier day.

**D3. The test decides.** On the Proof screen the model owner runs, for the same days:
(1) the simple average, (2) Chronos as today, (3) Chronos with covariates. It goes day by day, and never shows the model a day before its turn.
The score is the pinball loss that `forecast_test.py` already uses, with the share of real values inside the range.

**D4. Covariates may be turned on only when all of these are true:**
- at least **250 real past days** for that account, with at least **10** special days among the tested ones. Made-up days do not count;
- the loss is at least **5% lower** than Chronos as today over all days, and not worse on special days;
- the share inside the 10% to 90% range is between 75% and 85%, so the range is honest.

These numbers are my suggestion, not a standard.

**D5. A person turns it on.** The model owner asks, a senior approves, for each account. The test is saved with the answer. Off is the usual state.

**D6. It stays honest.** The forecast says which covariates it used, on the screen and in the saved card. The test runs again each month. When it no longer
passes, CLEM tells the model owner. When Chronos fails with covariates, it is tried without them, and then the simple average is used, as today.

**D7.** If no account passes, part D ends with "it did not help", and CLEM stays as it is. That is a valid result.

Data (migration 0014, only when something passes): `forecast.covariates`, and the state for each account.

---

## 9. Rules that must not break

Everything in section 11 of `docs/PROJECT_OVERVIEW.md` still holds. New:

| Rule | What protects it |
|---|---|
| Nobody gives themselves access | CHECK for two people, link and code go to two people |
| A live database is never emptied and never becomes a demo | Triggers in the database |
| A closed day never changes | Trigger on `account_day` |
| Closing balance = next opening balance | A new check on the Checks screen |
| An open item is never lost at the change of the day | The same check counts open items before and after |
| Only future business days can change | `calendar_holiday` approval |

## 10. Tests

Written first, and shown to fail on today's code. Numbers go on after 108.

**Part A**
- 109 The Admin cannot load, propose, approve money or change a setting.
- 110 The one who asked, and the person it is about, cannot approve. The database refuses it too.
- 111 The link without the code fails. After 5 wrong codes, after 24 hours, and after use, it is dead.
- 112 A blocked person is refused with their next click, with a cookie that was valid before.
- 113 The last active Admin and the last active senior cannot be blocked.
- 114 With two seniors, work is shared. Blocking one moves their open cases.
- 115 A live system shows no list of people. No log line and no answer has a password, link or code.

**Part B**
- 116 A live database starts empty, and no simulated money ever appears.
- 117 A live database refuses the demo reset, also with direct SQL. A demo database refuses to start as live.
- 118 Five days in a row: each closing balance equals the next opening balance, to the cent.
- 119 A receipt that is late at midnight is still late in the morning, in the same case.
- 120 An account in India and one with US hours change their day at different moments, also in the week when the US changes its clocks.
- 121 The bank's statement differs by $0.01: a case opens, and the balance is not corrected.
- 122 CLEM is off from Friday to Tuesday. The result is the same as if it had been on.
- 123 The process is killed in the middle of the change of the day. Nothing is half done, and nothing is done twice.
- 124 Two CLEMs on one database: the day changes once.

**Part C**
- 125 Only a senior can upload holidays, and only another senior can approve.
- 126 A holiday on Friday and one on Monday: a payment is moved over 4 closed days.
- 127 A holiday of last week changes no balance.
- 128 A monthly payout on day 31, in February, on a closed day, for all three choices.
- 129 The day is created twice, and the payout exists once.
- 130 The same payout in the daily plan asks a person, and the careful side is used until the answer.

**Part D**
- 131 The test never sees the future: changing a later day changes no earlier forecast.
- 132 With a made-up payday effect that is really there, covariates win. With pure noise, the rule keeps them **off**.
- 133 Chronos fails with covariates: the forecast is made without them.
- 134 Cards made before this phase can still be built again exactly.

**For each part:** all old tests, the demo day before and after (must be identical), the migration forward, back and with a forced failure on a copy, Ruff, types,
the build, and a run in the browser.

**Before anybody relies on it:** a live CLEM runs for 5 business days beside the present process, and all balances are compared each day.

## 11. Success

| What | Target |
|---|---|
| Time for an Admin to add a person | Under 2 minutes |
| Days without a hand on the clock | 5 business days |
| Difference between closing and next opening balance | $0.00 |
| Open items lost at the change of the day | 0 |
| Work for holidays | 1 file a year for each calendar |
| Forecast loss with covariates | 5% lower, or they stay off |

## 12. Risks

- **The change of the day is the riskiest part.** Today every step thinks of one day only. That is why B has the most tests, and why it needs a trial of a week.
- **A small team.** The rules need at least one Admin, two seniors, a treasurer and a checker. With fewer people, work will wait.
- **The person who approves must really check.** The code must reach the new person by another way than the link, such as a call.
- **Opening balances worked out by CLEM can carry a mistake forward.** B4 finds it only when the bank's statement is loaded every day.
- **There may be too little history for part D for a long time.** The demo has 60 made-up days. D needs 250 real ones. Load past days from the bank to start earlier.
- **Holiday lists change.** Take them from the operator of the payment system, not from memory.

## 13. Later (P2)

Sign-in with the bank's own system (SSO), a second factor, sending the link by email, taking bank files automatically (the next phase), several banks in one CLEM, keeping
and deleting old data by the bank's rules.

## 14. Questions for you

| # | Question | My suggestion | Needed before |
|---|---|---|---|
| 1 | Does **every** new person need a second approval, or only those with power over money? | Every one (A2) | Part A |
| 2 | Is a link for the Admin and a code for the approver fine, or should CLEM send emails? Emails need a mail service | Link and code | Part A |
| 3 | Which calendars first? | US and India | Part C |
| 4 | Does the first bank send a statement every day (camt.053 or MT940)? | It should, B4 depends on it | Part B |
| 5 | Can the bank give a year of past unplanned cash? | Ask now, D needs it | Part D |
| 6 | Where will the live CLEM run? The demo needs its own database beside it | A new Neon database for live, the present one stays the demo | Part B |

**To start part A, I need your answers to questions 1 and 2.** The others can wait.
