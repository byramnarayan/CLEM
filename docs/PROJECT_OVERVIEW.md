# CLEM project overview

**Read [PROBLEM_CONTEXT.md](PROBLEM_CONTEXT.md) first.** It explains the problem. This page explains the project that solves it.

Written on 2026-12-25 after Phase 1 (dates of bank entries), Phase 2 (a decision for each payment), Phase 3 (reliable
cash), Phase 4 (matching rules and held excess), Phase 5 (one plan for each account), Phase 6 (your own accounts, banks
and history), Phase 7 (safety and demo) and Phase 8 (people, real days, holidays and payouts). When this page and the code differ, the code is right.

Contents: [1 CLEM in five sentences](#1-clem-in-five-sentences) · [2 Technology](#2-technology) ·
[3 How the parts connect](#3-how-the-parts-connect) · [4 One late receipt](#4-one-late-receipt-from-start-to-end) ·
[5 Backend](#5-backend) · [6 API](#6-api-endpoints) · [7 Database](#7-database) · [8 Frontend](#8-frontend) ·
[9 Main logic](#9-how-the-main-logic-works) · [10 AI, statistics, rules](#10-ai-statistics-and-fixed-rules) ·
[11 Rules that must never break](#11-rules-that-must-never-break) · [12 Setup](#12-setup) · [13 Tests](#13-tests) ·
[14 Known problems](#14-known-problems-and-wrong-results-today) · [15 Where to change what](#15-where-to-change-what) ·
[16 Documents and code](#16-differences-between-the-documents-and-the-code)

## 1. CLEM in five sentences

1. CLEM (Cash and Liquidity Exception Management) compares the cash a bank expects today with the cash its bank records show.
2. When money is late, short, doubled, wrong or cannot be seen, CLEM opens one case with an owner, a clock and a history.
3. For a payment that may be short of cash, it shows one decision card: what is missing, what each option costs, and until when
   people can still wait.
4. One person proposes and a different person approves, and CLEM then follows the case until a bank record confirms the result.
5. CLEM never moves money, and today it runs on a made-up bank with its own clock, beside which you can load your own accounts, banks and history.

## 2. Technology

| Part | Technology | Version | From |
|---|---|---|---|
| Backend language | Python | 3.13 (3.12 or newer is allowed) | `backend/.python-version`, `backend/pyproject.toml` |
| API | FastAPI, Uvicorn | 0.168.4, 0.58.0 | `backend/pyproject.toml` |
| Database access | SQLAlchemy, psycopg, Alembic | 2.1.10, 3.3.11, 1.20.1 | same |
| Settings, HTTP calls | pydantic-settings, httpx | 2.16.4, 0.29.0 | same |
| Numbers | NumPy, SciPy, scikit-learn | 2.5.5, 1.18.1, 1.10.0 | same |
| Files and safety | openpyxl, defusedxml, itsdangerous, tzdata | 3.1.5, 0.7.1, 2.2.0, 2026.6 | same |
| Forecast (optional) | chronos-forecasting | 3.0.0 | same, extra `chronos` |
| Backend tests and style | pytest, Ruff | 9.2.0, 0.17.8 | same |
| Package tool | uv | 0.11.32 in Docker | `backend/Dockerfile` |
| Database | PostgreSQL | 16 for tests and in GitHub Actions. The app itself uses the address in `DATABASE_URL` (Neon) | `docker-compose.yml`, `.github/workflows/tests.yml` |
| Screens | Next.js, React | 16.5.3, 19.3.1 | `frontend/package.json` |
| Data in the browser | TanStack Query | 5.108.9 | same |
| Frontend language and tests | TypeScript, Vitest | 7.1.2, 5.1.2 | same |
| Node.js | | 20.9 or newer (22 in GitHub Actions) | same, `.github/workflows/tests.yml` |
| Language models (optional) | Groq: `openai/gpt-oss-120b` and `openai/gpt-oss-20b` | names in the settings | `backend/app/core/config.py` |

There is no message queue, no second service and no separate worker program.

## 3. How the parts connect

```
 Browser (React screens)
    |   every call goes to /api/... on the same address
    v
 Next.js server, port 3000          frontend/src/app/api/[...path]/route.ts
    |   passes the call on, with safe headers and a time limit
    v
 FastAPI, port 8000                 backend/app/main.py
    |
    +-- routes (api/v1/<feature>/routes.py) --> services (api/v1/<feature>/services/)
    |                                               |
    |      every change goes through worker/engine.py: changing()
    |      = one transaction + one database lock
    |                                               v
    |                                   PostgreSQL, schema "clem"
    |                                               ^
    +-- clock thread (worker/scheduler.py)          |
    |      every 5 seconds, only while the clock runs
    |        1. simulated bank sends its messages (simulator/services/fake_bank.py)
    |        2. pipeline works out the day again   (worker/pipeline.py)
    |
    +-- agent threads (agent/services/agent_jobs.py)
           read the case --> [no lock] --> Groq, with bank names hidden
           then lock, check that the facts are the same, and save

 Live updates: after each change the backend sends one short line on /api/live, and the open screens read their data again.
```

- The browser never knows the address of FastAPI or of the database.
- The simulated bank writes real camt.054 messages. They go through the same reader as an uploaded bank file.
- The AI is outside the decision path. Without it, every case can still be finished.

## 4. One late receipt from start to end

This is the main demo story. All paths start at `backend/app/`. `v1/` means `api/v1/`.

The account "USD Nostro" has $5M at 12:30. $6M from Kestrel Bank (`KST-88210`) is due at 13:00. $8M (`CLR-4471`) must leave at
14:30 with a fixed deadline. Without the $6M, $3M is missing.

| Time | Step | File and function | Tables |
|---|---|---|---|
| 08:00 | The plan of the day is saved, and what the simulated bank will really do | `v1/simulator/services/seed.py` `start_day()`, `v1/simulator/services/day_plan.py` | writes `event`, `expected_flow`, `sim_event`, `app_state` |
| any | The clock moves from one important moment to the next | `worker/engine.py` `move_clock()`, `_advance()`, `_moments()` | reads and writes `app_state` |
| each moment | The bank sends what is due. Each message is read, saved once, and checked for its date | `v1/simulator/services/fake_bank.py` `deliver()`, `v1/facts/services/readers/event_store.py` `save_events()`, `v1/facts/services/entry_check.py` `check_entry()` | writes `event`, `movement` |
| each moment | New movements are matched to the plan | `worker/pipeline.py` `_match()`, `v1/facts/services/matching/matcher.py` `match_movements()` | writes `match`, `movement`, `movement_change`, `expected_flow` |
| 13:15 | The 15-minute limit of Kestrel Bank has passed, so a case opens. The treasurer owns it | `worker/pipeline.py` `_late_receipts()`, `open_case()` | writes `case`, `case_event` |
| 13:15 | The facts are collected: balance, payments, chance of arrival, spare cash, settings | `v1/decision/services/inputs.py` `funding_inputs()`, `v1/estimates/services/arrival_chance.py` `arrival_chance()` | reads `movement`, `expected_flow`, `receipt_history`, `forecast`, `setting` |
| 13:15 | The advice is worked out: "Wait. Decide by 14:00" | `v1/decision/services/advice_rules.py` `decide_funding()`, `v1/decision/services/cards.py` `update_card()` | writes `decision_card`, `case_payment`, `case_event` |
| 13:15 | The case gets its critical mark and its clock | `worker/pipeline.py` `_score()`, `v1/cases/services/deadline_clock.py` `set_clock()` | writes `case` |
| soon after | The agent explains the likely cause and drafts a message. Without AI, a fixed template does it | `v1/agent/services/agent_jobs.py` `run_investigation()`, `v1/agent/services/investigator.py` `investigate()` | writes `investigation`, `case_event` |
| 14:00 | Waiting is no longer safe. The card says "Borrow $3M". The loan costs $441.67, and missing the payment costs $25,833.33 | `v1/decision/services/advice_rules.py` | writes a new `decision_card` |
| 14:00 | The treasurer proposes. The card version from the screen must be the newest one | `v1/cases/services/decision_step.py` `decide_on()`, `v1/cases/services/approval.py` `propose()` | writes `proposal`, `case_event` |
| 14:00 | The checker approves. CLEM now expects $3M of funding | `v1/cases/services/approval.py` `answer()`, `v1/cases/services/funding.py` `start_funding()` | writes `proposal`, `expected_flow` (kind `funding`), `sim_event`, `case_event` |
| 14:08 | The bank record of the loan arrives and is matched by its reference `CLEM-<case>-FUND-1` | `worker/pipeline.py` `_match()`, `receive()` | writes `event`, `movement`, `match`, `expected_flow` |
| 14:30 | The simulated bank pays the $8M. Its record is the result of the case | `v1/simulator/services/fake_bank.py` `_settle()`, `v1/cases/services/outcomes.py` `settle_cases()` | writes `movement`, `case_payment`, `outcome`, `case` (step `accepting`) |
| later | The owner closes the case. This works only after the bank record | `v1/cases/services/review.py` `accept()` | writes `case`, `case_event` |

If the loan does not come, see [Funding](#funding) in section 9.

## 5. Backend

The layout is the same for every feature in `backend/app/api/v1/`:

- `routes.py`: the web addresses. `schemas.py`: what each request must contain. `service.py`: the front door that other code may
  import. `services/`: the work itself.
- Most features also have `__init__.py` files. They are empty or only name the public parts.
- In the tables, "Pipeline" means `backend/app/worker/pipeline.py`, and "Day" means `backend/app/worker/day.py`.
- "Nothing" under "Reads and writes" means: the file only calculates, from data that it gets.

### 5.1 `backend/app/` (start and shared data)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `main.py` | Builds the FastAPI app, joins the routes, starts the clock and the forecast | Uvicorn | Starts `setup.py` | Runs everything as one program |
| `setup.py` | `prepare()`: updates the tables, creates the made-up bank and the first day. `new_demo_day()`: starts the day again. `need_demo_mode()` | `main.py`, simulator routes, `python -m app.setup` | All tables | A database that is always ready |
| `reference_cache.py` | Keeps users, accounts, banks and past delays in memory. A mark in `app_state` tells every backend when to read again | Day, `api/deps.py`, agent, simulator | Reads `user`, `account`, `counterparty`, `receipt_history`, `unscheduled_day`. Writes `app_state` | Fast work with a database that is far away |

### 5.2 `backend/app/core/` (tools for every feature)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `clock.py` | Business time and time zone | Almost every feature | Nothing | One idea of "today" |
| `config.py` | All settings from the environment or `.env` | Database, login, agent, forecast | Reads `.env` | One place for setup |
| `database.py` | Connection, transactions, the change lock, read-only sessions, reading in parallel | Engine, Day, routes | The connection | One change at a time |
| `errors.py` | Errors that are safe to show: `ClemError`, `NotFound`, `NotAllowed`, `Conflict` | Every feature | Nothing | Clear refusals |
| `explain.py` | The shape of a "How is this calculated?" note | decision, stress, value | Nothing | Figures that people can check |
| `live.py` | Counts changes, so screens know when to refresh | Engine, proof, system | Memory only | Screens that are never old |
| `logging.py` | Readable lines in the terminal | `main.py`, `setup.py` | Nothing | Finding faults |
| `money.py` | Exact decimals, and how money is written | Almost every feature | Nothing | No rounding errors in balances |
| `security.py` | Password hashes and the signed login cookie | auth, `api/deps.py`, seed | Nothing | Login |
| `settings_store.py` | The list of costs, limits and times, with their first values and borders | Day, settings, decision, value | Reads `setting` | Prices of each choice |
| `shutdown.py` | Ends the live lines when Ctrl+C is pressed | `main.py`, system routes | Nothing | A clean stop |

### 5.3 `backend/app/models/` (the tables as Python classes)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `reference.py` | People, accounts, banks, feeds, settings | All features, through `models/__init__.py` | Defines `user`, `feed`, `account`, `counterparty`, `setting`, `setting_change` | Who and where |
| `facts.py` | What the bank said and what was expected | same | Defines `event`, `expected_flow`, `movement`, `movement_change`, `match`, `payment_instruction`, `bank_message` | Plan against record |
| `estimates.py` | History and forecasts | same | Defines `receipt_history`, `unscheduled_day`, `forecast` | Chances |
| `cases.py` | Cases, cards, decisions and results | same | Defines `case`, `decision_card`, `proposal`, `proposal_result`, `case_payment`, `case_event`, `outcome`, `investigation` | No digital break |
| `learning.py` | Reviews and what is learned from them | same | Defines `feedback`, `feedback_result`, `model_version`, `limit_suggestion` | Learning |
| `proof.py` | Results of model tests | same | Defines `model_test` | Proof |
| `stress.py` | Saved scenarios and runs | same | Defines `stress_scenario`, `stress_run` | Bad days |
| `system.py` | The demo clock and the plan of the simulated bank | same | Defines `app_state`, `sim_event` | Demo |

### 5.4 `backend/app/worker/` (the engine)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `engine.py` | `changing()`: one transaction and the lock. `move_clock()`, `change_now()`, `change_if_current()`, `change_and_update()`, `run_clock()` | All routes that change something, scheduler, setup | `app_state`, reads `model_version` | Changes never cross |
| `pipeline.py` | One step in a fixed order: feeds, held entries, matching, late receipts, wrong amounts, unusual cash, funding check, results, cards, clocks | `engine.py` | Writes `case`, `match`, `movement`, `movement_change`, `expected_flow`, `payment_instruction`, `feed`, `forecast`, `receipt_history` | Detect and assign |
| `day.py` | The picture of today, loaded once. Answers questions such as `balance()`, `held_debits()`, `status_of()`, `not_confirmed()` | Pipeline and almost every feature | Reads all tables of the day. Writes new rows and `proposal_result` | One truth for every screen and rule |
| `scheduler.py` | The clock thread. Every 5 seconds while the clock runs. It stops at 19:00 | `main.py`, simulator routes | Through `engine.py` | Time that passes |

### 5.5 `backend/app/api/` (shared web parts)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `deps.py` | `current_user()` from the cookie, and `LoginGuard`: five wrong tries, then one minute of waiting | Every `routes.py` | Reads the cached users | Only known people |
| `errors.py` | Turns errors into `{message, code}`. A busy lock and a missing database give 503 | `main.py` | Nothing | Clear answers |
| `schemas/requests.py` | Request parts that several features share | cases, learning, settings | Nothing | Safe input |
| `v1/router.py` | Joins the routers of all features | `main.py` | Nothing | One API |

### 5.6 `backend/app/api/v1/facts/` (read bank data and match it)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `routes.py` | Uploads, sample files, bank files, feeds | `v1/router.py` | Through the files below | Getting data in |
| `schemas.py` | The bank file request | `routes.py` | Nothing | Safe input |
| `service.py` | Front door | Other code | Nothing | |
| `services/entry_check.py` | **The one date check.** `check_entry()` says "counts today" or why the entry is held | Event store, upload check, Day, Pipeline | Nothing | Old or future money is never counted by mistake |
| `services/waiting_rows.py`, `services/quarantine.py` | Rows with a mistake: which accounts miss data, the list, correct and dismiss | Day, file upload, routes | Writes `quarantine_row` | Missing data is never silent |
| `services/held_entries.py` | Lists held entries, sums held debits. `change_status()` is the only way to change a saved movement | Day, Pipeline, review, opening question | Reads `movement`, `event`. Writes `movement`, `movement_change` | Held money stays visible |
| `services/reversals.py` | Links a reversal to the entry that it cancels, and opens the receipt, the loan and the case again | Pipeline | Writes `movement`, `match`, `expected_flow`, `case`, `proposal_result` | Money that the bank took back |
| `services/statement_check.py` | Does a bank statement add up? Also the answer of the senior | Bank file, routes, Day | Writes `statement` | Proof that no entry is missing |
| `services/bank_file.py`, `services/source_files.py` | Loads one bank file, and knows a file by its content | Feed routes, upload | Writes `source_file` | The same file under another name |
| `services/entry_list.py` | The list of entries with filters, and all facts about one entry | Feed routes | Reads `movement`, `event`, `movement_change` | The tab Entries |
| `services/matching/matcher.py` | `match_movements()`: the ordered rules, with the code and the reason of each link. `share_out()` splits a credit into used, bank charge and too much | Pipeline, opening question | Nothing | Expected against real |
| `services/matching/references.py` | Cleans a reference, and knows words such as `NOTPROVIDED` that are not one | Matcher | Nothing | Messy references |
| `services/matching/feed_monitor.py` | `check_feeds()`: silent when no signal came within the limit | Pipeline | Writes `feed` | Knowing when we cannot see |
| `services/readers/base.py` | `NormalEvent`: the one format of every message | All readers | Nothing | One shape for all banks |
| `services/readers/message_reader.py` | Chooses the reader for a format | Routes, simulated bank | Nothing | Many formats |
| `services/readers/camt.py` | Reads camt.052, camt.053, camt.054 | Message reader | Nothing | ISO 20022 files |
| `services/readers/mt940.py` | Reads MT940 and MT950 | Message reader | Nothing | Older SWIFT files |
| `services/readers/event_store.py` | `save_events()`: saves each message once and makes the movement, payment or bank message. Knows an entry by the bank's own number, so camt.054 and camt.053 give one entry | Day, seed | Writes `event`, `movement`, `movement_change`, `expected_flow`, `payment_instruction`, `bank_message` | The same file twice is safe |
| `services/readers/event_ids.py` | Gives new rows their numbers without asking the database each time | Event store, Day, simulator | Reads the highest ids | Speed |
| `services/readers/file_upload.py` | `check_file()`, `load_file()`, `fix_row()` and `load_reference()`: good rows load, wrong rows wait | Routes | Through the event store, quarantine and reference changes | Your own data |
| `services/readers/history_store.py` | Saves past receipts and past unplanned cash, each once | File upload | Writes `observed_delay`, `unscheduled_day` | Real history |
| `services/readers/upload/read_file.py` | Opens CSV and Excel safely (5 MB, 5,000 rows) | File upload | Nothing | Safe files |
| `services/readers/upload/columns.py` | The columns of each kind of file | Upload files, routes | Nothing | One description |
| `services/readers/upload/fields.py` | `RowReader`: checks each value of a row | Upload check | Nothing | Mistakes with a fix |
| `services/readers/upload/numbers.py` | Reads an amount in the format that the person chose | Fields, file upload | Nothing | 1.234 is never guessed |
| `services/readers/upload/check.py` | Turns rows into events, or into problems. Uses the same date check | File upload | Nothing | |
| `services/readers/upload/reference_rows.py` | Checks accounts, banks and other names | File upload, settings | Nothing | |
| `services/readers/upload/sample_pack.py` | A zip with every kind of file for one new bank | Routes | Nothing | The outside-data demo |
| `services/readers/upload/problems.py` | One mistake: where it is and how to fix it | Upload files | Nothing | |
| `services/readers/upload/samples.py` | Sample files with today's demo date | Routes | Nothing | Easy start |

### 5.7 `backend/app/api/v1/estimates/` (what is likely to happen)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `routes.py` | The cash position | `v1/router.py` | Through the view | |
| `schemas.py`, `service.py` | No request bodies. Front door | Other code | Nothing | |
| `services/arrival_chance.py` | The chance that late money still arrives, from similar past cases, with a 90% range. The careful end of the range is used for the advice | Decision inputs | Nothing | Is it worth waiting? |
| `services/arrival_stress.py` | `many_are_late()`: notices a day on which history is no good guide | Decision inputs | Nothing | Caution on bad days |
| `services/balance_projector.py` | `project()`: the shortfall at a payment, and its chance | Advice rules | Nothing | How much is missing |
| `services/forecaster.py` | Chooses Chronos or the simple forecast. `usual_range()` finds unusual cash | Pipeline, position, inputs, proof | Nothing | Cash that nobody planned |
| `services/forecast_baseline.py` | The simple forecast: past days at this time | Forecaster, proof | Nothing | A safe fallback |
| `services/chronos_forecast.py` | Loads Amazon Chronos in the background | Forecaster, `main.py`, system, proof | Nothing | Better forecast, optional |
| `services/position_view.py` | The data of the cash position screen | Routes | Reads the Day | The balance in one look |

### 5.8 `backend/app/api/v1/estimates/learning/` (learn from reviews)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `routes.py` | Overview, train, approve, switch back, answer a limit | `v1/router.py` | Reads `feedback`, `feedback_result`, `model_version`, `limit_suggestion` | |
| `schemas.py`, `service.py` | No own request bodies. Front door | Other code | Nothing | |
| `services/features.py` | The nine facts about a case that the model looks at | Pipeline, small model | Nothing | |
| `services/small_model.py` | A small logistic model for "critical or not". `mark()` can raise a mark, never lower the rule | Pipeline, reviews, case view | Nothing | What to look at first |
| `services/reviews.py` | `train()`, `approve()`, `roll_back()`. A person must approve a model | Learning routes | Reads `feedback`, `feedback_result`. Writes `model_version` | Controlled learning |
| `services/limit_suggestions.py` | After three false alarms, suggests a longer wait for a bank | Review, learning routes | Writes `limit_suggestion`, `counterparty` | Fewer false alarms |
| `services/similar_cases.py` | Finds a past correction that looks like this case | Case view | Reads `feedback` | Help from past work |

### 5.9 `backend/app/api/v1/decision/` (the decision card)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `routes.py`, `schemas.py` | The addresses of the account plans | `v1/router.py` | Reads the Day | |
| `service.py` | Front door | Other code | Nothing | |
| `services/inputs.py` | `funding_inputs()`, `amount_inputs()`: collects every fact for a card | Pipeline, outcomes, stress picture, proof | Reads the Day | The same facts for all |
| `services/advice_rules.py` | `decide()`: facts in, one advice out. No AI | Cards, what-if, Pipeline, outcomes | Nothing | What to do |
| `services/cost_calculator.py` | The cost of borrowing, moving cash and failing | Advice rules, funding plan | Nothing | What each choice costs |
| `services/funding_plan.py` | `combine()`: the cheapest mix when one source is not enough | Advice rules | Nothing | Larger gaps |
| `services/plan_facts.py` | What a mix may use: other accounts, flexible payments | Inputs | Reads the Day | |
| `services/plan_later.py` | Can a delayed payment still leave today? | Funding plan | Nothing | |
| `services/plan_progress.py` | Where each part of an approved plan is now | Case view, outcomes | Nothing | |
| `services/cards.py` | `update_card()`: saves a new version only after an important change. Ends old proposals | Pipeline, agent jobs | Writes `decision_card`, `case_payment`, `proposal`, `proposal_result` | Nobody approves old advice |
| `services/what_if.py` | The same rules on changed numbers. Nothing is saved | Case routes | Nothing | Try other numbers |
| `services/explain.py` | "How is this calculated?" for a card | Case view | Nothing | Trust |
| `services/planner/facts.py` | Collects the facts of every account. The account with the earliest gap uses shared money first | Plan view, saved plans, compare | Reads the Day | |
| `services/planner/account_plan.py` | `make_plan()`: every payment of one account in time order. It covers the first gap, then works out the next. Also the ranking | Facts, saved plans, ranking test | Nothing | Several gaps, one plan |
| `services/planner/joint_risk.py` | Which late receipts break a payment when they are missing together | Advice rules | Nothing | Two late receipts, one shortage |
| `services/planner/sources.py` | What can fix a gap, the cheapest first, each with its own last time | Advice rules | Nothing | A source that is closed is not offered |
| `services/planner/saved_plans.py` | Saves a new plan version only when something that people decide on has changed | Pipeline, approval | Writes `plan`, `plan_case` | Nobody approves an old plan |
| `services/planner/plan_view.py` | The plan screen, the ranking, "what if", and the lines for other screens | Plan routes, stress, decision step | Nothing | |
| `services/planner/compare.py` | The cards beside the plan, with every difference | Plan routes, script | Nothing | Check the plan before it decides |

### 5.10 `backend/app/api/v1/cases/` (cases, approvals, closing)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `routes.py` | All addresses of a case | `v1/router.py` | Through the files below | |
| `schemas.py` | The request bodies. A proposal and an approval need the card version | Routes | Nothing | |
| `service.py` | Front door | Other code | Nothing | |
| `services/lifecycle.py` | The allowed steps, and which role owns each kind of case | History, review, Day, Pipeline | Nothing | No digital break |
| `services/history.py` | `record()` and `move_case()`: every line of the history | Almost all case files, Pipeline | Writes `case_event`, `case` | Evidence |
| `services/deadline_clock.py` | Sets the clock, reminds, then gives the case to the senior | Pipeline, engine | Writes `case`, `case_event` | Clock and escalation |
| `services/severity.py` | The fixed rule for "critical" | Pipeline | Nothing | What comes first |
| `services/roles.py` | Who may do what (`MAY`), checked with `need()` | Every action | Nothing | Safe roles |
| `services/decision_step.py` | `decide_on()`: works out the card again under the lock, and refuses an old one with 409 and the current card | Case routes | Through `engine.py` | People decide on what is true now |
| `services/approval.py` | `propose()` and `answer()` | Case routes | Writes `proposal`, `payment_instruction`, `case_event` | Two people |
| `services/approved_total.py` | How much cash one person approved today | Approval, case view | Nothing | The limit is for a day |
| `services/funding.py` | `start_funding()`: what CLEM now expects from the bank | Approval | Writes `expected_flow`, `sim_event` | Follow the fix |
| `services/funding_check.py` | Funding that no bank record shows, and the senior's answer from the lender | Pipeline, case routes | Writes `proposal_result`, `expected_flow`, `case` | A promise is not cash |
| `services/outcomes.py` | `settle_cases()`: the result of each payment, its cost, and the total | Pipeline, value | Writes `case_payment`, `outcome`, `feedback_result`, `proposal` | What really happened |
| `services/review.py` | Confirm, dismiss, finish, close, answer a weak match | Case routes | Writes `case`, `movement`, `match`, `feedback` | People stay in control |
| `services/opening_question.py` | "Is this money already in the opening balance?", and every answer about a held entry | Case routes, review, case view | Writes `movement`, `movement_change`, `case` | Money with a later value date |
| `services/feedback.py` | Saves what people say about marks, advice and explanations | Case routes, review | Writes `feedback`, `case` | Learning |
| `services/case_view.py` | Builds the list and the case page, and what this person may do | Case routes, report, decision step | Reads the Day, `case_event`, `investigation`, `bank_message`, `match`, `outcome` | One page for one problem |
| `services/case_rows.py` | A case and a person as a short row | Case view, auth, settings | Nothing | |
| `services/common.py` | `find_open_case()`, `need_reason()` | Case files, stress | Nothing | |
| `services/settings_actions.py` | Ask for and answer a change of a cost or limit | Settings routes | Writes `setting_change`, `setting` | Two people for limits |

### 5.11 `backend/app/api/v1/agent/` (the AI helper)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `schemas.py`, `service.py` | No own addresses. Front door | Other code | Nothing | |
| `services/agent_jobs.py` | Runs in the background with two threads. Reads, asks the AI without the lock, then locks, checks the facts and saves | Scheduler, simulator routes, case routes | Writes `investigation`, `bank_message`, `case_event` | Nobody waits for the AI |
| `services/investigator.py` | The conversation with the model, its limits, and the fallback | Agent jobs, proof | Nothing | Why did it happen? |
| `services/groq_client.py` | The only file that calls Groq | Investigator, replies, proof | Outside service | |
| `services/key_pool.py` | Takes turns between keys | Groq client | Nothing | Busy keys |
| `services/masking.py` | Hides names, accounts, people, references and tracking numbers before text leaves CLEM, and puts them back in the answer | Investigator, replies, agent jobs | Reads references | Privacy |
| `services/answer_checker.py` | Each claim needs a record, and each number must be in it | Investigator, proof | Nothing | No made-up facts |
| `services/reason_checker.py` | Refuses a guessed reason | Investigator, template | Nothing | No guesses |
| `services/template.py` | The fixed explanation and message | Investigator | Nothing | Works without AI |
| `services/replies.py` | Sorts a bank's reply. Keywords are the backup | Agent jobs, case view | Nothing | What did the bank say? |
| `services/proof_records.py` | Keeps the records that prove an explanation | Investigator, case view | Nothing | Proof |
| `services/tools/readonly_tools.py` | The seven tools of the agent. They only read | Investigator, template | Nothing | |
| `services/tools/snapshot.py` | All that the agent may see, read in a read-only transaction | Agent jobs, proof | Reads `case`, `decision_card`, `expected_flow`, `bank_message`, `feedback` | The agent cannot change anything |

### 5.12 `backend/app/api/v1/simulator/` (the made-up bank)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `routes.py` | Demo controls: clock, buttons, reset | `v1/router.py` | `app_state` | Showing CLEM |
| `schemas.py`, `service.py` | Request bodies. Front door | Routes | Nothing | |
| `services/bank_data.py` | Made-up accounts, banks, feeds and history | Seed, proof | Nothing | |
| `services/people.py` | The six demo users | Seed | Nothing | |
| `services/day_plan.py` | The two demo days ("One late receipt" and "Two late receipts"), and what the bank will really do | Seed, buttons, simulated bank | Nothing | |
| `services/seed.py` | Creates the bank once. `start_day()` clears the day (`DAY_TABLES`) | `setup.py` | Writes reference tables, clears day tables | |
| `services/fake_bank.py` | Sends messages, pays payments when there is cash, sends heartbeats | `engine.py` | Writes `sim_event`, `event`, `movement`, `feed`, `expected_flow` | A bank that answers |
| `services/messages.py` | Writes camt.054 text | Simulated bank | Nothing | The real format |
| `services/approved.py` | How the bank reacts to an approval | Approval, funding | Writes `sim_event` | |
| `services/demo_buttons.py` | One function for each demo button | Simulator routes | Writes `sim_event`, `app_state`, `expected_flow` | |
| `services/uploads.py` | Lets the simulated bank pay uploaded payments | File upload | Writes `sim_event` | |
| `services/practice_feedback.py` | 120 made-up reviews, marked as synthetic | Learning routes | Writes `feedback` | Showing the learning |

### 5.13 `backend/app/api/v1/stress/` (test a bad day)

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `routes.py`, `schemas.py`, `service.py` | Addresses, request bodies, front door | `v1/router.py` | Through the files below | |
| `services/picture.py` | A small copy of today's planned cash | Stress run | Reads the Day | Nothing live changes |
| `services/problems.py` | The problems that a person can choose | Stress files | Nothing | |
| `services/bad_day_test.py` | Plays the rest of the day with planned cash | Result, weakest point | Nothing | What fails? |
| `services/result.py` | Pays, fails, or cannot be confirmed | Stress run, scenarios | Nothing | |
| `services/weakest_point_finder.py` | The smallest problem that breaks each payment | Stress run, explain | Nothing | How much room is left? |
| `services/stress_run.py` | What the page asks for | Routes, scenarios | Reads the Day | |
| `services/saved_scenarios.py` | Saves scenarios and runs. A change is a new version | Routes | Writes `stress_scenario`, `stress_run` | Test again later |
| `services/saved_scenarios_view.py` | Reads them, and works out an old result again | Routes | Reads the same tables | Proof |
| `services/explain.py` | "How is this calculated?" | Stress run | Nothing | |

### 5.14 `backend/app/api/v1/value/`, `checks/`, `report/` and `proof/`

Paths here start at `backend/app/api/v1/`.

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `value/routes.py`, `value/schemas.py`, `value/service.py` | Address, no request bodies, front door | `v1/router.py` | Through the files below | |
| `value/services/value_report.py` | Collects today's cases, decisions and results | Value routes | Reads `case`, `case_payment`, `decision_card` and the Day | Was the advice worth it? |
| `value/services/savings_calculator.py` | The sums. One payment is counted once | Value report | Nothing | |
| `value/services/value_explain.py` | "How is this calculated?" | Value report | Nothing | |
| `checks/routes.py`, `checks/schemas.py`, `checks/service.py` | Address, no request bodies, front door | `v1/router.py` | Through the files below | |
| `checks/services/check_facts.py` | The day as CLEM sees it, and the same facts straight from the bank messages | Check run | Reads the Day, `event`, `match`, `proposal` | |
| `checks/services/record_checks.py` | The six checks: balances, owners, two people, counted once, cases and plans agree, feeds | Check run | Nothing | Can we trust CLEM? |
| `checks/services/check_run.py` | Pass, fail or not checked | Checks routes | Nothing | |
| `report/routes.py`, `report/schemas.py`, `report/service.py` | Address, no request bodies, front door | `v1/router.py` | Through the case view | |
| `report/services/excel_report.py` | One case as an Excel file, from the same data as the case page | Report routes | Nothing | Audit |
| `report/services/workbook.py` | Writes plain sheets. Bank text never becomes a formula | Excel report | Nothing | |
| `proof/routes.py`, `proof/schemas.py`, `proof/service.py` | Addresses, no request bodies, front door | `v1/router.py` | Through the files below | |
| `proof/services/proof_view.py` | What the Proof page shows | Proof routes | Reads `model_test`, `model_version` | Do the models help? |
| `proof/services/proof_run.py` | Runs a test in the background and saves it. Results that came with the code are in `proof/services/saved/agent.json` and `proof/services/saved/forecast.json` | Proof routes | Writes `model_test` | |
| `proof/services/forecast_test.py` | Compares both forecasts on made-up days | Proof run, scripts | Nothing | |
| `proof/services/agent_cases.py` | 20 cases with known answers | Agent test | Nothing | |
| `proof/services/agent_picture.py` | Builds a small day in memory for one case | Agent test | Nothing | |
| `proof/services/agent_test.py` | Asks the agent, and can go on later | Proof run | Calls Groq | |
| `proof/services/agent_score.py` | Marks the answers with fixed rules | Agent test | Nothing | |
| `proof/services/ranking_test.py`, `ranking_cases.py` | CLEM's order against "largest first" and "oldest first" on 20 made-up mornings, written by the CLEM team | Proof view | Nothing | Does the ranking help? |

### 5.15 `backend/app/api/v1/settings/`, `auth/` and `system/`

Paths here start at `backend/app/api/v1/`.

| File | What it does | Called by | Reads and writes | Part of the problem it solves |
|---|---|---|---|---|
| `settings/routes.py`, `settings/schemas.py` | Shows costs and limits, asks for and answers a change. The work is in `cases/services/settings_actions.py` | `v1/router.py` | Reads `setting`, `setting_change` | Prices and limits |
| `settings/services/reference_changes.py` | Asks for and answers a new account, bank or other name | Routes, file upload | Writes `reference_change`, `account`, `counterparty`, `counterparty_alias` | Two people for reference data |
| `settings/services/plan_changes.py` | What an approved holiday, payout or one-day change does | `reference_changes.py` | Writes `calendar_holiday`, `repeating_payment`, `expected_flow` | Holidays and payouts |
| `settings/services/clean_history.py` | Leaves a payout that is planned now out of the forecast | Routes | Writes `repeating_payment.cleaned` | Never plan and forecast the same money |
| `auth/routes.py`, `auth/schemas.py` | People, sign in, sign out, who am I | `v1/router.py` | Reads the cached users | **Login** |
| `auth/services/people.py`, `auth/services/links.py` | Asks for, approves and blocks people. The one-time link and its code | Routes, `setup.py` | Writes `user`, `user_change`, `sign_in_link`, `sign_in_event` | Two people for each new person |
| `system/routes.py`, `system/schemas.py` | Live updates and the health check | `v1/router.py` | Asks the database for one number | Screens and monitoring |

### 5.16 Other backend files

| File | What it does |
|---|---|
| `backend/migrations/versions/` | The migrations, see section 7 |
| `backend/migrations/env.py`, `backend/alembic.ini` | Setup of Alembic |
| `backend/tests/` | See section 13 |
| `scripts/compare_forecasts.py` | Compares the two forecasts in the terminal |
| `scripts/save_model_tests.py` | Makes the saved proof results that come with the code |

## 6. API endpoints

- Every path starts with `/api`. A list for developers is at `/api/docs` on the backend.
- "Signed in" means any of the six roles. Roles are in `backend/app/api/v1/cases/services/roles.py`.
- "Owner" means: the owner of the case, a person with the role that normally owns this kind of case, or the senior.
- An error has the form `{message, code}`. Codes: 401 not signed in, 403 not allowed, 404 not found, 409 conflict or old card, 422 wrong
  request, 503 busy or no database.

| Method | Path | Purpose | Who may use it | Screen |
|---|---|---|---|---|
| GET | `/api/auth/people` | The demo users | Everyone | Login, user menu |
| POST | `/api/auth/login` | Sign in | Everyone | Login, user menu |
| POST | `/api/auth/logout` | Sign out | Everyone | User menu |
| GET | `/api/auth/me` | The signed-in person and what they may do | Signed in | Every screen |
| GET | `/api/cases` | All cases of the day | Signed in | Exceptions, guided demo |
| GET | `/api/cases/{case_id}` | One case with everything about it | Signed in | Case, guided demo |
| POST | `/api/cases/{case_id}/confirm` | "It is a real problem" | Analyst, treasurer, senior | Case |
| POST | `/api/cases/{case_id}/dismiss` | End a case with a reason | Analyst, treasurer, senior. A critical case: only the senior | Case |
| POST | `/api/cases/{case_id}/opening-balance` | Is held money already in the opening balance? | Analyst, treasurer, senior. A critical case: only the senior | Case |
| POST | `/api/cases/{case_id}/propose` | Propose an option on a card version | Treasurer, senior | Case, guided demo |
| POST | `/api/cases/{case_id}/proposals/{proposal_id}/answer` | Approve or reject | Checker, senior. Never the proposer. Above the limit: only the senior | Case, guided demo |
| POST | `/api/cases/{case_id}/funding/{funding_id}/answer` | What the lender said about funding that is not confirmed | Senior | Case |
| POST | `/api/cases/{case_id}/finish` | Say what was done (duplicate, unusual cash) | Owner | Case |
| POST | `/api/cases/{case_id}/accept` | Close the case after the bank record | Owner | Case |
| POST | `/api/cases/{case_id}/mark` | Agree with, or change, the critical mark | Analyst, treasurer, senior | Case |
| POST | `/api/cases/{case_id}/opinion` | Was the advice or the explanation useful? | Signed in | Case |
| POST | `/api/cases/{case_id}/matches/{match_id}/answer` | Accept or reject a weak match | Analyst, treasurer, senior | Case |
| POST | `/api/cases/{case_id}/investigate` | Start the agent | Signed in | Case |
| GET | `/api/cases/{case_id}/cards/{version}/check` | Build a saved card again and compare | Signed in | Case |
| POST | `/api/cases/{case_id}/what-if` | Try other numbers. Nothing is saved | Signed in | Case |
| GET | `/api/cases/{case_id}/report` | The case as an Excel file | Signed in | Case |
| POST | `/api/matches/{match_id}/answer` | Accept or refuse a suggested match. A no needs a reason | Analyst, treasurer, senior | Case, Bank feeds |
| GET | `/api/plans` | The plan of every account, the most urgent first | Signed in | Exceptions |
| GET | `/api/plans/{account_id}` | One plan with its timeline | Signed in | Account plan |
| POST | `/api/plans/{account_id}/what-if` | The plan when a receipt comes or stays away. Nothing is saved | Signed in | Account plan |
| GET | `/api/plans/compare` | The cards beside the plans, with every difference | Signed in | Account plan |
| GET | `/api/plans/{account_id}/check` | Build the saved plan again and compare | Signed in | No screen |
| GET | `/api/position` | Balance, plan and forecast of each account | Signed in | Cash position, guided demo |
| GET | `/api/uploads/samples/{file_name}` | A sample CSV or Excel file | Signed in | Bank feeds |
| POST | `/api/uploads/check` | Check a file. Nothing is saved | Data owner, analyst, senior | Bank feeds |
| POST | `/api/uploads/load` | Load a file. Good rows load, wrong rows wait in quarantine | Data owner, analyst, senior | Bank feeds |
| GET | `/api/uploads/sample-pack` | A zip with files of one new bank | Signed in | Bank feeds |
| GET | `/api/uploads/files` | Every loaded file: who, when, rows and fingerprint | Signed in | Bank feeds |
| GET | `/api/uploads/quarantine` | Rows with a mistake, with filters | Signed in | Bank feeds |
| POST | `/api/uploads/quarantine/{id}/fix` | Correct one row and load it | Data owner, analyst, senior | Bank feeds |
| POST | `/api/uploads/quarantine/dismiss` | Dismiss rows with a reason | Data owner, analyst, senior | Bank feeds |
| GET | `/api/settings/reference` | Accounts, banks, other names, their versions and what waits | Signed in | Settings |
| POST | `/api/settings/reference` | Add or change one of them | Data owner, analyst, senior | Settings |
| POST | `/api/settings/reference/answer` | Approve or reject | Senior, not the person who loaded it | Settings |
| GET | `/api/feeds` | The feeds and the held entries | Signed in | Bank feeds |
| POST | `/api/bank-files` | Read a camt or MT file. `?details=true` adds the counts and the statement check | Data owner, analyst, senior | Bank feeds |
| GET | `/api/entries` | Bank entries, with search, filters and pages | Signed in | Bank feeds |
| GET | `/api/entries/{id}` | Dates, versions, links, history and the message of one entry | Signed in | Bank feeds |
| POST | `/api/entries/{id}/answer` | Answer about a held entry | Analyst, treasurer, senior. Only the senior when the account has a critical case | Bank feeds |
| GET | `/api/statements` | The statement checks | Signed in | Bank feeds |
| POST | `/api/statements/{id}/answer` | "Checked with the bank" | Senior | Bank feeds |
| GET | `/api/live` | A line for each change (server-sent events) | Signed in | Every screen |
| GET | `/api/health` | What works. No secrets | Everyone | No screen. Docker uses it |
| GET | `/api/stress` | Today without problems, the weakest points, saved scenarios | Signed in | Stress the day |
| POST | `/api/stress/try` | Test a bad day. Nothing is saved | Signed in | Stress the day, guided demo |
| POST | `/api/stress/scenarios` | Save a scenario | Treasurer, senior | Stress the day |
| POST | `/api/stress/scenarios/{number}/versions` | Save a new version | Treasurer, senior | Stress the day |
| POST | `/api/stress/versions/{scenario_id}/run` | Run a saved scenario | Signed in | Stress the day |
| GET | `/api/stress/runs/{run_id}` | Open a saved result and check it | Signed in | Stress the day |
| GET | `/api/value` | What the advice was worth today | Signed in | Value, guided demo |
| GET | `/api/checks` | Run the six checks | Signed in | Checks |
| GET | `/api/proof` | Saved model tests | Signed in | Proof |
| POST | `/api/proof/{kind}/run` | Run a test (`forecast` or `agent`) | Model owner | Proof |
| GET | `/api/learning` | Reviews, models and suggestions | Signed in | Learning |
| POST | `/api/learning/practice` | Load practice reviews | Model owner | Learning |
| POST | `/api/learning/train` | Train a model | Model owner | Learning |
| POST | `/api/learning/models/{model_id}/approve` | Use a trained model | Model owner | Learning |
| POST | `/api/learning/rollback` | Go back to the model before | Model owner | Learning |
| POST | `/api/learning/limits/{suggestion_id}/answer` | Accept or reject a longer wait | Treasurer, senior | Learning |
| GET | `/api/settings` | Costs, limits and requested changes | Signed in | Settings |
| POST | `/api/settings/changes` | Ask for a change | Treasurer, checker, senior | Settings |
| POST | `/api/settings/changes/{change_id}/answer` | Approve or reject it | Treasurer, checker, senior. Never the person who asked | Settings |
| POST | `/api/settings/payouts/{payout_id}/clean` | Leave this payout out of the past of the forecast | Data owner, analyst, senior | Settings |
| GET, POST | `/api/people` | See people and changes, ask for a new person | Admin, senior | Settings, People |
| POST | `/api/people/changes/{id}/answer` | Approve or reject. The answer shows the code once | Admin, senior. Never the person who asked | Settings, People |
| POST | `/api/auth/first-password` | Choose a password with the link and the code | Everyone with both | Welcome |
| GET | `/api/days` | Live or demo, today, the first day, and when CLEM was off | Signed in | Clock and day picker |
| GET | `/api/position/{day}` | An earlier day. `/api/cases` and `/api/value` take `?day=` | Signed in, only live | Cash position |
| POST | `/api/cases/{case_id}/opening-difference` | The bank or CLEM is right about the opening balance | Senior | Case |
| POST | `/api/cases/{case_id}/same-payout` | One payment, or two? | Analyst, treasurer, senior | Case |
| GET | `/api/proof/covariates` | Does the forecast get better when it knows more about the day? | Signed in | Proof |
| POST | `/api/proof/covariates/{account_id}/test`, `.../ask`, `.../answer` | Test it, ask for it, approve it | Model owner, model owner, senior | Proof |
| POST | `/api/proof/pay-days` | The days on which salaries are paid | Senior | Proof |
| GET | `/api/demo` | Clock, buttons, and if a reset is allowed | Signed in | Demo controls |
| POST | `/api/demo/jump` | Move the clock forward | Signed in, and only in demo mode | Demo controls, guided demo |
| POST | `/api/demo/play/{name}` | Press a demo button | Signed in, and only in demo mode | Demo controls |
| POST | `/api/demo/run` | Let the clock run, or pause it | Signed in, and only in demo mode | Demo controls |
| POST | `/api/demo/reset` | Start one of the two demo days (`day`: `usual` or `two_late`). **It clears the day** | Signed in, and only in demo mode | Demo controls, guided demo |

## 7. Database

All tables are in the PostgreSQL schema `clem`. Money is `NUMERIC(20,2)`. Times are saved with a time zone. All links (foreign keys) are
checked at the end of the transaction. The classes are in `backend/app/models/`.

"Add-only" means that a database trigger refuses every `UPDATE` and `DELETE`. "Day" means that "Start the day again" empties the table.

### Reference data

| Table | Purpose | Main columns | Links | Protection |
|---|---|---|---|---|
| `user` | People | username, email, name, role, status, session_number, password_hash | | Unique username and email. Never deleted |
| `user_change` | A new person, role or block that was asked for | kind, status, asked and answered by | `user` | CHECK: two different people |
| `sign_in_link`, `sign_in_event` | One-time links (only a fingerprint is saved), and who signed in | | `user` | Events are add-only |
| `calendar_holiday` | A closed day, or an early close | day, name, closes_early, counts, known_on | `calendar` | One row for each day |
| `repeating_payment` | A known payout that comes again | key, amount, repeats, on_day, if_closed, starts, ends, cleaned | `account`, `counterparty` | Unique key |
| `feed` | Bank feeds | code, name, limit_minutes, last_heartbeat, state, by_file | | Unique code |
| `account` | Our accounts | code, currency, opening_balance, opening_balance_date, minimum_balance, has_unscheduled, may_move, source | `feed`, `calendar` | Unique code |
| `counterparty` | Other banks | name, group_name, clearing_agent, tolerance_minutes, bic, lei, source | | Unique name |
| `counterparty_alias` | Another name of a bank | name, clean name | `counterparty` | Unique clean name |
| `calendar` | When the business day of an account starts and ends | code, time_zone, opens, closes, open_days | | Unique code |
| `reference_change` | One version of an account, bank or other name | kind, key, version, old, new, status, loaded_by, answered_by | `source_file` | CHECK `reference_two_people`. One waiting change for each record. Trigger `keep_answered()` |
| `setting` | A cost, limit or time | key, version, value, set_by, approved_by | | Unique key and version. A change adds a version |
| `setting_change` | A requested change | key, old_value, new_value, status | `user` twice | CHECK `setting_two_people` |

### Facts

| Table | Purpose | Main columns | Links | Protection |
|---|---|---|---|---|
| `event` | Each bank message, as it came | source, message_id, type, happened_at, learned_at, payload, raw | `event` (corrects_id, copy_of_id), `source_file` | **Add-only.** Unique source and message_id. Day |
| `expected_flow` | Money we expect to receive or must pay, also approved funding (kind `funding`) | reference, direction, kind, amount, due_at, hard_deadline, late_charge, settled_amount, charge_amount, uetr, status | `account`, `counterparty` | Unique reference. Index `ix_expected_open`. Day |
| `movement` | Cash that moved | amount, reference, booked_at, booking_date, value_date, date_state, counted_on, status, bank_status, servicer_ref, entry_key, is_reversal, excess_amount | `event`, `account`, `counterparty`, `movement` (reverses_id), `statement` | Status changes only through `change_status()`. Unique index: one live movement for each `entry_key`. Day |
| `movement_change` | Each status change of a movement | old_status, new_status, by, at, reason | `movement` | **Add-only.** Day |
| `source_file` | A file that a person loaded | fingerprint, name, format, loaded_by, loaded_at, rows_read, rows_loaded, rows_quarantined | | Unique fingerprint. Day, but files of accounts, banks and history stay |
| `quarantine_row` | A row with a mistake, as it came | line, kind, accounts, values, problems, state, reason | `source_file` | Never counts as cash. Day |
| `statement` | One page of a bank statement and its check | number, page, opening, closing, entries_total, business_date, state, reason, answered_by | `account`, `source_file` | Day |
| `match` | A link between plan and movement | rule, rule_code, reason, amount, status, answered_by | `expected_flow`, `movement` | Day |
| `payment_instruction` | A payment in the bank's release queue | amount, reference, release_at, status | `event`, `account`, `counterparty`, `expected_flow` | Day |
| `bank_message` | Free text from another bank | text, category, category_by | `event`, `counterparty` | Day |

### Estimates

| Table | Purpose | Main columns | Links | Protection |
|---|---|---|---|---|
| `receipt_history` | How late each past receipt was | due_at, delay_minutes, source | `counterparty` | A reset deletes only rows with source `observed` |
| `unscheduled_day` | Unscheduled cash on past days | day, slots | `account` | Unique account and day |
| `forecast` | A forecast of unscheduled cash | made_at, model, slots | `account` | **Add-only.** Day |

### Cases and decisions

| Table | Purpose | Main columns | Links | Protection |
|---|---|---|---|---|
| `case` | One problem | key, type, title, step, critical, clock_ends_at, escalated | `user` (owner), `account`, `expected_flow` twice (receipt and payment), `movement`, `payment_instruction`, `feed`, `event` | Unique key: one case for each problem. Day |
| `decision_card` | One version of the advice, with all facts it used | version, advice, headline, option, amount, decide_by, inputs, result | `case` | **Add-only.** Unique case and version. Day |
| `case_payment` | Each payment that was short in a case, and its result | shortfall, cost_of_failing, result, cost | `case`, `expected_flow`, `event` | Unique case and payment. Day |
| `plan` | One version of the plan of an account, with all facts it used. Only while the plan decides | version, headline, facts, result | `account` | **Add-only.** Unique account and version. Day |
| `plan_case` | The cases that a plan covers | | `plan`, `case` | Day |
| `proposal` | A decision that people made | card_version, option, amount, parts, reason, status, funding_reference | `case`, `expected_flow` (payment_id), `payment_instruction`, `plan`, `user` twice | See below. Day |
| `proposal_result` | What happened after an approval | result, by, contact, reason, at | `proposal`, `expected_flow` (funding_id) | **Add-only.** Day |
| `case_event` | The history of a case | move, by, at, text, evidence | `case` | **Add-only.** Day |
| `outcome` | What was predicted and what happened | predicted, shortfall_happened, actual_cost, note | `case` | Unique case. Day |
| `investigation` | An explanation from the agent or the template | mode, model, cause, claims, rejected_claims, draft, records | `case` | Day |

Rules on `proposal`:

| Rule | Meaning |
|---|---|
| CHECK `proposal_two_people` | The person who decides is not the person who proposed |
| CHECK `proposal_is_linked` | An open or approved proposal names a payment or a row in the release queue. Old rows are not checked |
| `uq_proposal_open_case` | One open proposal for each case |
| `uq_proposal_open_payment` | One open proposal for each payment, across all cases |
| `uq_proposal_live_payment` | One approval for each case, payment and card version |
| `uq_proposal_live_queue` | The same, for a decision without a payment |
| Trigger `proposal_keep_approved` | An approved proposal cannot be changed or deleted |

### Learning, proof, stress and system

| Table | Purpose | Main columns | Links | Protection |
|---|---|---|---|---|
| `feedback` | What a person said | kind, old_value, new_value, reason_code, reason_text, features, source | `user` | **Add-only.** A reset keeps it |
| `feedback_result` | Was the person right? | supported, note | `feedback` | Unique feedback |
| `model_version` | A trained small model | version, params, metrics, status | | Unique version |
| `limit_suggestion` | A longer wait for a bank | old_minutes, new_minutes, evidence, status | `counterparty` | CHECK `limit_range` |
| `system_kind` | Demo or live | kind | | Never changes |
| `account_day` | One business day of an account in a live system | opening, closing, state, bank_figure, correction | `account`, `statement` | One open day for each account. A closed day never changes |
| `covariate_test` | Does more knowledge help this account? | result, passed, decision | `account`, `user` | CHECK: passed, and two people |
| `pay_days` | Days on which salaries are paid | days, known_on | `user` | A change adds a row |
| `model_test` | A saved model test | kind, status, result | | A reset keeps it |
| `stress_scenario` | One version of a scenario | number, version, name, reason, review_on, problems | | Unique number and version |
| `stress_run` | One run, with the data it used | problems, picture, result | `stress_scenario` | A reset keeps it |
| `app_state` | The clock, broken feeds, the mark of the cache | key, value | | Day |
| `sim_event` | What the simulated bank will do | due_at, kind, payload, done | | Day |

Alembic also keeps its own small table with the number of the last migration.

### Migrations

CLEM applies new migrations by itself when the backend starts (`prepare()` in `backend/app/setup.py`).
**So starting new code changes the database in `DATABASE_URL`.** The files are in `backend/migrations/versions/`.

| File | What it changed | Undo |
|---|---|---|
| `0001_first_tables.py` | The first tables, the function `clem.refuse_change()` and the add-only triggers on `event`, `decision_card`, `case_event`, `forecast` and `feedback` | Drops everything |
| `0002_agent_proof.py` | Column `investigation.records` | Drops the column |
| `0003_model_tests.py` | Table `model_test` | Drops the table |
| `0004_stress_and_plans.py` | Tables `stress_scenario` and `stress_run`, column `proposal.parts` | Drops them |
| `0005_bank_entry_dates.py` | Phase 1. Dates, date result and `counted_on` on `movement`, table `movement_change`. `booked_at` may be empty | Stops while an entry is held, replaced or not counted, or while there is history that was not saved to a file |
| `0006_payment_decisions.py` | Phase 2. Tables `case_payment` and `proposal_result`, columns `payment_id`, `instruction_id` and `funding_reference` on `proposal`, the rules above, and the function `clem.keep_approved()`. It stops if saved rows break a rule | Stops when a case has decisions about two payments. Loses the contact names and lender answers, see section 14 |
| `0007_reliable_cash.py` | Phase 3. Tables `source_file` and `statement`, the references of a movement, `opening_balance_date`, and one live movement for each bank entry. Old rows keep empty references | Stops while an entry is pending, copied or reversed, or while a person has answered a statement check |
| `0008_matching.py` | Phase 4. Excess on `movement`, charge and tracking number on `expected_flow`, rule code, reason and answer on `match` | Stops while there is an excess, a bank charge or an overpayment case |
| `0009_account_plans.py` | Phase 5. Tables `plan` and `plan_case`, `proposal.plan_id`, `account.may_move` | Stops when a proposal was made on a plan |
| `0010_realistic_input.py` | Phase 6. Tables `calendar`, `counterparty_alias`, `reference_change` and `quarantine_row`, and where accounts, banks and history come from | Stops while there are accounts, banks, names or files of your own, waiting rows, or entries of an unknown bank |
| `0011_people.py` | Phase 8 A. Email, status and session number of a person, changes, links and sign-in events | Stops while there is a person with an email |
| `0012_real_days.py` | Phase 8 B. `system_kind`, `account_day`, `expected_flow.carried_from`, `account.file_due_by` | Stops for a live system |
| `0013_holidays_and_payouts.py` | Phase 8 C. `calendar_holiday` and `repeating_payment` | Stops while there are approved holidays or payouts |
| `0014_covariates.py` | Phase 8 D. `covariate_test`, `pay_days`, `forecast.covariates` | Stops while it is on for an account |

## 8. Frontend

All paths start at `frontend/src/`. A page file in `app/(screens)/` is small. It only shows the screen from `features/`.

### Screens

| Address | File | What the user sees | What the user can do | Endpoints used |
|---|---|---|---|---|
| any, when not signed in | `features/auth/components/LoginPage.tsx` | The demo people and a password box, or an email box | Choose a person, sign in | `/api/auth/me`, `/api/auth/people`, `/api/auth/login` |
| `/` | `app/(screens)/page.tsx`, `features/cases/components/ExceptionsPage.tsx` | How many cases are critical, open and closed. "What matters first" by risk or largest first. A table with owner, step and clock | Open a case or a plan | `/api/cases`, `/api/plans` |
| `/cases/[id]` | `app/(screens)/cases/[id]/page.tsx`, `features/cases/components/CasePage.tsx` | Title, steps, clock, result. Payments in this case. The decision card with costs, notes and parts of a plan. The proposals. Funding that is not confirmed. The critical mark. Tabs: why it happened, the missing money, history | Propose, approve, reject, close. Record the lender's answer. Answer the opening balance question. Accept a weak match. Dismiss, finish, agree or disagree. Try other numbers. Check the card. Start the agent. Download the report | All `/api/cases/{case_id}...` endpoints |
| `/plans/[accountId]` | `app/(screens)/plans/[accountId]/page.tsx`, `features/decision/components/planner/PlanPage.tsx` | One account: late money, each payment in time order with its gap and choices, the balance through the day, and the difference to the cards | Try "it arrives" or "it does not come". Open a case to decide | `/api/plans/...` |
| `/position` | `app/(screens)/position/page.tsx`, `features/estimates/components/PositionPage.tsx` | For each account: bank balance, usable cash and committed funding, chart, plan, forecast. Warnings for a silent feed, held debits, a wrong statement, waiting rows and an old opening balance. Says if data is real or made-up | Read only | `/api/position` |
| `/stress` | `app/(screens)/stress/page.tsx`, `features/stress/components/StressPage.tsx` | What pays and what fails on a bad day, the smallest problem for each payment, saved scenarios | Choose problems, run, save a scenario or a new version, open an old result. `/stress?late=<reference>` starts with one late receipt | All `/api/stress...` endpoints |
| `/value` | `app/(screens)/value/page.tsx`, `features/value/components/ValuePage.tsx` | Cash at risk, cost of the fixes, cost avoided, missed payments, time to decide, held payments | Click a figure to see its cases | `/api/value` |
| `/feeds` | `app/(screens)/feeds/page.tsx`, `features/facts/components/FeedsPage.tsx` | Tabs: Feeds, Entries (search, filters in the address, side panel), Statements, Quarantine (correct or dismiss a row, all loaded files), Load a file (seven kinds) | Answer about a held entry, check a statement (senior), load a CSV or Excel file, load a bank file, download samples (data owner, analyst, senior) | `/api/feeds`, `/api/entries`, `/api/statements`, `/api/uploads/check`, `/api/uploads/load`, `/api/uploads/samples/{file_name}`, `/api/bank-files` |
| `/checks` | `app/(screens)/checks/page.tsx`, `features/checks/components/ChecksPage.tsx` | The six checks: pass, fail or not checked | Check again | `/api/checks` |
| `/learning` | `app/(screens)/learning/page.tsx`, `features/estimates/learning/components/LearningPage.tsx` | The learned model, suggested waiting times, all reviews | Train, load practice reviews, approve, switch back (model owner). Accept a waiting time (treasurer, senior) | All `/api/learning...` endpoints |
| `/proof` | `app/(screens)/proof/page.tsx`, `features/proof/components/ProofPage.tsx` | The saved tests of the forecast, the agent and the learned model | Run a test again (model owner) | `/api/proof`, `/api/proof/{kind}/run` |
| `/settings` | `app/(screens)/settings/page.tsx`, `features/settings/components/SettingsPage.tsx` | Two tabs: all costs, limits and times with requested changes, and Banks and accounts with versions | Ask for a change, answer another person's change (treasurer, checker, senior). Add an account, bank or other name, and approve it (senior) | All `/api/settings...` endpoints |

Other pages: `app/(screens)/error.tsx` (a screen has a fault), `app/not-found.tsx` (wrong address).
The frames are `app/layout.tsx`, `app/(screens)/layout.tsx` and `app/providers.tsx`.

Two panels can open on every screen: **Demo controls** and **Guided demo**.

### Shared components

| Folder or file | What it has |
|---|---|
| `components/layout/` | `Shell.tsx`: menu, clock, side panels. `UserMenu.tsx`: change person, sign out |
| `components/ui/` | `Badge.tsx`, `Button.tsx`, `Dialog.tsx`, `Panel.tsx`, `Tabs.tsx`, `ReasonForm.tsx`, `Status.tsx`, `Logo.tsx`, `PixelField.tsx`, `DataOrigin.tsx` (real or made-up, the same words everywhere), and names of steps in `words.ts` |
| `components/charts/` | `BalanceChart.tsx`, `ChanceBar.tsx`, `DelayChart.tsx` |
| `components/demo/` | `DemoClock.tsx`, `DemoDrawer.tsx` |
| `components/guide/` | `GuidePanel.tsx`, the six steps in `steps.ts`, their actions in `actions.ts`, their words in `story.ts`, the state in `useGuide.ts` |
| `components/explain/HowCalculated.tsx` | "How is this calculated?" |
| `features/decision/components/` | The decision card (`card/DecisionCard.tsx`, `card/OptionsTable.tsx`, `card/WhatIf.tsx`, `card/CardCheck.tsx`) and the parts of a plan (`plan/PartList.tsx`) |
| `features/agent/components/` | `AgentPanel.tsx`, `DraftMessage.tsx`, and the proof in `proof/HowItWorked.tsx` |
| `auth/` | `AuthContext.tsx`: who is signed in. `AuthGate.tsx`: shows the login page when nobody is |
| `lib/format.ts` | Money, times and shares as text |
| `styles/` | Colours, sizes and fonts |

### How data is loaded

1. Each subject has a folder in `api/` with `requests.ts` (the calls), `types.ts` (the shapes) and `hooks.ts` (loading in a screen).
   The folders are auth, cases, checks, demo, feeds, learning, position, proof, settings, stress and value.
2. `api/core/client.ts` is the only file in the browser that sends a request. It always calls `/api/...` on the same address.
3. `app/api/[...path]/route.ts` and `server/gateway/forward.ts` pass the call to FastAPI. They let only safe headers through, refuse
   changes from another website, and stop after 120 seconds.
4. TanStack Query keeps each answer (`api/core/queryClient.ts`).
5. `api/core/useLiveUpdates.ts` listens to `/api/live`. After each change, all open data is read again.
6. `api/core/useSend.ts` sends a change and then refreshes the screens.

### How errors are shown

- `api/core/errors.ts`: every failure becomes an `ApiError` with a message that is safe to show.
- `components/ui/Status.tsx`: `Loaded` shows "Loading", the data or the error. `Problem` shows the message in place.
- **409:** the card is old. The screen reads the current card, says that nothing was saved, and shows the gap that is left
  (`features/cases/components/decision/DecisionPanel.tsx`).
- The gateway answers 502 when the backend is not running, and 504 when it is too slow.
- `app/(screens)/error.tsx` catches a fault on one screen. The menu stays.

## 9. How the main logic works

### Order of one step

`step()` in `backend/app/worker/pipeline.py` always does this: feeds, held entries, matching, late receipts, wrong amounts, unusual cash, funding
check, results, open again, cards, clocks.

### Date checks

`check_entry()` in `backend/app/api/v1/facts/services/entry_check.py`. The first rule that fits wins.

| Result | When | What happens |
|---|---|---|
| `HELD_UNCLEAR` | No booking date | Held |
| `HELD_FUTURE` | Booked later than the CLEM clock | Held, then counted once when the clock reaches it |
| `HELD_PRIOR_DAY` | Booked before today | Held. It may already be in the opening balance |
| `HELD_VALUE_DATE` | Booked today, can be used later | Held. On its value date a person must answer: "Is this money already in the opening balance?" |
| `COUNTS_TODAY` | All others | Goes to matching |

- A missing value date is noted, and the booking date is used. A time without an offset is read as UTC, with a note.
- A date without a time stays without a time, and saves no delay for the bank's history.
- An MT entry without an entry date uses the date of the closing balance.
- The status of the bank comes before the dates. Pending (`HELD_PENDING`) and information (`HELD_INFO`) never count. A camt entry without a status counts, with a note.
- A held entry that comes again with other values is a new version. The old one is "replaced" and never counts.
- An entry from a bank that CLEM does not know is held (`HELD_UNKNOWN_BANK`). It goes on by itself when a senior approves the bank or its other name.
- CSV and Excel use the same check. A movement of an earlier day is held, and a movement of a later day waits in quarantine.
- "Today" is the business day of the account's calendar. An account without one uses CLEM's own time zone.

### Your own accounts, banks and history

- One person loads an account, a bank or another name, from a file or on the screen. It stays a `reference_change` until a senior, who is not
  that person, approves it. Nothing uses it before. A change adds a version, and an answered version never changes.
- A row that cannot be read safely waits in `quarantine_row`, and never counts. While rows wait, the account says "Data incomplete".
  When a bank movement waits, or when the opening balance is not of today, the card never says "wait and accept the risk" for that account,
  and the account does not fund another one.
- Past receipts and past unplanned cash go straight in, because they are facts of the past. Real and made-up history are never mixed for one bank:
  the first real case replaces all made-up cases of that bank. Every chance says "real history, N cases" or "made-up history".
- Past unplanned cash gives a forecast for your own account. It plans only with money that leaves, because an unplanned credit must be checked there.
- The minimum balance of an account stays there when cash moves to another account.

### Demo and live

- The kind is chosen at the first start (`CLEM_KIND`), saved in `system_kind`, and never changes. A live database refuses every reset.
- A live system looks once a minute (`_live_loop` in `worker/scheduler.py`). Only one CLEM does this for a database. After a stop it goes through the missed
  time step by step, and says "Found late" where a clock ran out.
- Each account changes its day by its own calendar (`worker/new_day.py`). The closing balance becomes the next opening balance, and open items go on.
- The bank's statement confirms an opening balance, or a case asks the senior (`facts/services/openings.py`). CLEM never corrects it by itself.
- Holidays: only a senior loads them, another senior approves, and only days that did not begin yet can move (`facts/services/open_days.py`).
- Repeating payouts are added at each new day with the reference `REP-<number>-<date>` (`facts/services/repeating.py`). When the plan holds the same
  payment, a person is asked. Until then money that leaves counts twice, and money that comes counts once (`facts/services/same_payout.py`).
- The forecast may know the weekday, month ends, holidays, closed partner countries and paydays (`estimates/services/covariates.py`). It is off until the test
  on real days passes (`proof/services/covariate_score.py`), the model owner asks, and a senior agrees. Chronos gets this as two words for each day and reads
  the newest 120 days, because each series more makes it slower, and people wait for the forecast. The test of one account can run for an hour or more.

### One entry in several messages

`save_events()` in `event_store.py`. The key is the account, the bank's own number for the entry, and if it is a reversal.

| What comes | Result |
|---|---|
| The same key and the same values | Known. The message is saved, without a movement |
| The same key, and the earlier one is held | A new version. The old one is "replaced" |
| The same key, and the earlier one counts with other values | `HELD_CONFLICT`. A person chooses |
| No number, but another message has the same account, amount, date and reference | `HELD_POSSIBLE_COPY`. A person chooses |

### Reversals

`link_reversals()` in `reversals.py`, after matching. The first entry is found by UETR, then the bank's number, then reference and amount, and only when
exactly one entry fits. The receipt is open again, its case opens again, and a loan that was taken back needs two people again. A reversal of money that
never counted does not lower the usable cash. A debit without a first entry counts, a credit without one is held (`HELD_REVERSAL`).

### Statement check

`statement_check.py`. Opening balance and entries must give the closing balance, the opening must be the last closing, and today's opening must be the one
CLEM uses. The result is proven, failed or not checked. Only "failed" blocks "Wait and accept the risk", until a newer statement is proven or the senior has
checked it with the bank.

### Matching

`match_movements()` in `backend/app/api/v1/facts/services/matching/matcher.py`. The first rule that fits is used:

1. Same tracking number (UETR): **confirmed**.
2. Same reference, account and direction: **confirmed**.
3. Same reference after cleaning (capital letters, spaces, signs): **confirmed**.
4. A small bank fee is missing (setting `fee_limit`, $50 at first): **confirmed**, and the rest is a bank charge.
5. A shortened reference, several parts, or the same bank, amount and time: **suggested**. A person must agree, and a no needs a reason.
   When one credit fits two receipts, both are shown and none is chosen.
6. The same reference and amount again, or already paid: **duplicate**, and a case opens.
7. Nothing fits: **unexpected**, and a case opens.

Words such as `NOTPROVIDED` are never a reference. **Too much money:** only the expected amount is used. The rest is under review, and a case
"overpayment" asks a person.

### Balance

`balance()` in `backend/app/worker/day.py`:

```
opening balance
  - every payment that left the account today
  + credits with status matched, unscheduled or accepted
  +/- reversals of entries that count
```

Always: bank balance = usable cash + credits under review - held debits that are booked (`figures()` in the same file).

Duplicates, suggestions, unexpected credits and held entries do not count. Three things are shown apart from the balance: approved funding on its
way, funding that is not confirmed, and held debits ("cash may be too high by ...").

### Arrival chance

`backend/app/api/v1/estimates/services/arrival_chance.py`. Look at past receipts of this bank that were still missing after the same waiting time.
Count how many of them came before the payment's deadline. With fewer than 10 such cases, use similar banks. With no history, assume 0%.
The card shows the simple share and the 90% range. **The advice uses the careful end of the range** (95% sure that the real chance is not worse).
Example: 10 past cases and no miss give 23.8%, and 60 cases give 4.8%.

If the feed is silent, or many receipts are late today, CLEM assumes that missing money will not come.

### Shortfall and costs

- **Shortfall** (`balance_projector.py`): the cash at the payment's time, if no late receipt arrives and all else goes to plan.
- **Borrow:** amount × yearly rate / 360. **Move our own cash:** a fixed fee. The other account keeps its buffer and the cash for its own payments.
- **Miss a fixed deadline:** a fixed cost plus interest for a day. **Miss a flexible payment:** its late charge.
- **Break-even:** cost of the fix / cost of failing. When the chance of a shortfall is higher than this, acting is cheaper.
- **Combined plan** (`funding_plan.py`): only when no single source is enough. It tries every group of up to 10 flexible payments, the largest other
  accounts, and fills the rest with borrowing.

### Advice

`decide_funding()` in `backend/app/api/v1/decision/services/advice_rules.py`:

| Situation | Advice |
|---|---|
| Enough cash | `no_action` |
| The gap is covered only by funding that is not confirmed or may come too late | `check_funding`: call the lender |
| A needed setting is missing, or no option covers the gap | `no_advice`: a person decides |
| Chance of a shortfall is not above break-even | `accept_risk`: wait and accept the risk |
| Acting is cheaper (or a held debit is not checked), but there is still time, the feed works and funding is confirmed as available | `wait`: "Wait. Decide by ..." |
| Otherwise | `act`: borrow, move cash, or the combined plan |

- **Decide by** = payment time minus the times to approve, to fund and to confirm (10 + 10 + 10 minutes at first).
- With an unchecked held debit, "Wait and accept the risk" is not offered.
- A payment with a wrong amount gets a card of its own: `hold`.
- A new card version is saved only when something that people see has changed.

### One plan for each account

`make_plan()` in `decision/services/planner/account_plan.py` uses the same `decide()` for every payment of an account.

- **Together:** late receipts can fail for one reason, so CLEM never multiplies their chances. It finds the smallest groups that break a payment.
  Each group counts with its lowest chance, and the groups are added up to at most 100%.
- **In time order:** the first gap is covered, then the next one is worked out. The same money is never used twice, also not by two accounts.
- **Sources:** each has a last time (`borrow_cutoff`, `move_cutoff`) and its own "decide by". Loans approved today reduce what is left to borrow.
- **Ranking:** what must be decided now, then the largest loss that people can still avoid, then the earliest time.
- **The setting "One plan for each account decides" is off at first.** Then each case keeps its own card, and the plan screen is a preview. Two people
  turn it on, and it works from the next start of the day. The demo day "Two late receipts" always uses it.
- With the plan on, a proposal also needs the plan version. An old one gives 409 with the current plan. One decision covers all linked cases.

### Approvals

1. `decide_on()` takes the lock, works out everything again, and compares the card version from the screen.
2. An old version gives 409 with the current card and the gap that is left. Only the new card is saved, not the decision.
3. The treasurer (or senior) proposes. Another choice than the advice needs a reason.
4. The checker (or senior) approves or rejects. A rejection needs a reason. A checker may approve up to $10M in one day, all approvals together.
5. A decision belongs to **one case, one payment and one card version**. So one case can hold decisions for several payments.
6. An approved proposal never changes. What happens later is a new row in `proposal_result`: `not_confirmed`, `lender_says_paid`, `failed`,
   `arrived_late`, `out_of_date` or `replaced`.
7. If the advice changes while a proposal is open, the proposal becomes out of date.

### Funding

- After an approval, CLEM expects the money with a reference `CLEM-<case>-FUND-<number>`. Only a bank record with this reference makes it cash.
- **The feed works and the money is overdue:** the funding failed. The gap returns, and the senior gets the case.
- **The feed is silent:** the funding is "not confirmed". It cannot be borrowed again, the payment stays critical, and the senior calls the lender.
- **The senior's answer:** "did not pay" returns the gap. "Says it paid" keeps it not confirmed until a bank record comes.
- **Money that comes after it was called failed** counts once, and a case "extra funding" opens for a person.

### Case steps

```
detected -> assigned -> investigating -> resolving -> accepting -> closed
                                             ^            |           |
                                             +------------+-----------+   a fix failed, or opened again
```

The allowed moves are in `NEXT_STEPS` (`backend/app/api/v1/cases/services/lifecycle.py`). Early steps may be skipped, for example when the money arrives.

- Kinds of case: `late_receipt`, `duplicate`, `wrong_amount`, `feed_silent`, `unusual_cash`.
- The clock first reminds the owner. When it ends, the on-call senior gets the case. CLEM takes no action itself.
- A case goes to `accepting` only when the bank record of every linked payment is there, or when nothing is at risk any more.
- If the same late receipt hits a second payment: while the case is open, that payment joins the case. After the case is closed, it gets its own case.

### The database lock

`changing()` in `backend/app/worker/engine.py`:

1. One transaction for the whole change. If a part fails, everything is undone.
2. Before the first read: `pg_advisory_xact_lock` with one fixed number (`CHANGE_LOCK` in `backend/app/core/database.py`). It works for all backends that share the
   database, and it ends with the transaction.
3. A change waits at most 20 seconds. Then the answer is 503, "CLEM is busy with another change".
4. A change inside another change is refused.
5. The AI and other outside services are never called while the lock is held.

## 10. AI, statistics and fixed rules

| Kind | Used for | Files |
|---|---|---|
| **Fixed rules** | Matching, dates, balances, costs, advice, approvals, clocks, the first critical mark, checks, stress tests | `facts`, `decision`, `cases`, `checks`, `stress` |
| **Statistics** | The arrival chance, the chance of a shortfall, the simple forecast, many receipts late, unusual cash | `estimates/services/` |
| **Small trained model** | Can raise a case to "critical". Only after a person approves the model | `estimates/learning/services/small_model.py` |
| **Forecast model (optional)** | Unscheduled cash, with Amazon Chronos | `estimates/services/chronos_forecast.py` |
| **Language model (optional)** | Explains the likely cause, drafts a message to the other bank, sorts a bank's reply | `agent/services/` |

**When the AI is off, slow or wrong:**

- The explanation and the message come from the fixed template, and the screen says "Fixed template".
- A bank's reply is sorted by keywords.
- Cards, advice, approvals and closing work in the same way. AI never changes an amount or an advice.
- Without Chronos, the simple time-of-day average is used, and the card names it.
- Without an approved small model, only the fixed rule sets the critical mark.

The AI is off when no Groq key is set, or with `AGENT_ENABLED=false`.

## 11. Rules that must never break

| Rule | What protects it |
|---|---|
| A bank message is never changed or deleted | Trigger `event_add_only` |
| Cards, plans, case history, forecasts and reviews are never changed | Triggers `decision_card_add_only`, `plan_add_only`, `case_event_add_only`, `forecast_add_only`, `feedback_add_only` |
| Each status change of a movement is kept | `change_status()` in `facts/services/held_entries.py`, trigger `movement_change_add_only` |
| An approved proposal is never changed | Trigger `proposal_keep_approved` |
| What happened after an approval is never changed | Trigger `proposal_result_add_only` |
| The proposer never approves | `cases/services/approval.py`, CHECK `proposal_two_people` |
| A new account, bank or other name needs two people | `settings/services/reference_changes.py`, CHECK `reference_two_people`, trigger `keep_answered()` |
| A row with a mistake never counts, and is never lost silently | `facts/services/quarantine.py`, "Data incomplete" on the account |
| Real and made-up history are never mixed for one bank | `reference_cache.py` |
| A new person, a new role and an unblock need two people | `auth/services/people.py`, CHECK on `user_change` |
| An Admin has no power over money | `MAY` in `cases/services/roles.py` |
| A demo never becomes live, and live data is never emptied | `system_kind`, trigger `refuse_emptying` |
| A closed day never changes | Trigger on `account_day` |
| Changing a cost or limit needs two people | `cases/services/settings_actions.py`, CHECK `setting_two_people` |
| The same gap is never funded twice | `cases/services/approval.py`, the four unique indexes on `proposal`, the lock |
| The same bank message counts once | `save_events()`, UNIQUE (source, message_id) on `event` |
| Every bank entry gets the same date check | `facts/services/entry_check.py`, called in `event_store.py` and `upload/check.py` |
| Only a bank record makes funding cash | `cases/services/funding_check.py`, `balance()` in `worker/day.py` |
| People decide only on the card they see | `cases/services/decision_step.py`. The version is needed in `cases/schemas.py` |
| One change at a time, all or nothing | `changing()` in `worker/engine.py` |
| No outside service is called under the lock | `run_investigation()` in `agent/services/agent_jobs.py` |
| No real name or reference goes to the AI service | `_hidden()` in `agent/services/investigator.py`, the last step before sending |
| Money above the plan is not usable cash | `usable()` in `worker/day.py`, CHECK `movement_excess` |
| A saved card can be built again exactly | `decision_card.inputs`, checked by `/api/cases/{case_id}/cards/{version}/check` |
| The agent only reads | `read_only_scope()` in `core/database.py`: the database refuses writes |
| The model never lowers the critical rule | `mark()` in `estimates/learning/services/small_model.py` |
| Every open case has an owner and a clock | `owner_id` is needed. The clock is set in `deadline_clock.py`, and the Checks page looks at it |
| The clock, the demo buttons and a new day work only in demo mode | `ONLY_IN_DEMO` in `simulator/routes.py`. The reset uses `TRUNCATE`, which does not start the triggers |
| Balances use exact decimals | `core/money.py`, `NUMERIC(20,2)` |

Working rules of the project owner:

- Write the tests first. Never skip, weaken or delete an existing test.
- Make the smallest change. Every migration can be undone and is tested on a copy.
- **Never run a migration on the shared Neon database without the owner's approval.**
- Do not add: 13-week forecasting, more AI agents, automatic payments, netting, cover payments, a second currency, microservices or Kafka.
- Work in phases (`docs/clem-spec.md`). A new phase needs an approved plan.

## 12. Setup

### Install and run

You need Git, uv and Node.js 20.9 or newer.

1. Copy `.env.example` to `.env` and fill in the needed settings. Never commit or share `.env`.
2. Terminal 1, the backend:

   ```
   cd backend
   uv sync
   uv run uvicorn app.main:app --reload --port 8000
   ```

3. Terminal 2, the frontend:

   ```
   cd frontend
   npm install
   npm run dev
   ```

4. Open <http://localhost:3000>. The password of the demo users is the value of `DEMO_PASSWORD` at the first start.

With Docker: `docker compose up --build`. The first start creates the tables and the made-up bank.

### Setting names

| Name | Needed | For |
|---|---|---|
| `DATABASE_URL` | Yes | Your Neon database, or a local one |
| `SESSION_SECRET` | Yes | Signs the login cookie |
| `GROQ_API_KEY_1`, `GROQ_API_KEY_2`, `GROQ_API_KEY_3` | No | The AI agent |
| `GROQ_MODEL`, `GROQ_SMALL_MODEL`, `GROQ_BASE_URL` | No | Which model, and where |
| `AGENT_ENABLED`, `AGENT_MAX_TOOL_CALLS`, `AGENT_MAX_SECONDS` | No | Switches the agent off, and its limits |
| `DEMO_PASSWORD` | No | Password of the demo users, used only at the first start |
| `DEMO_MODE` | No | See below. Off when it is not set |
| `APP_TIMEZONE`, `DISPLAY_CURRENCY` | No | Time zone and currency |
| `FORECASTER`, `CHRONOS_MODEL` | No | `auto` or `simple`, and the forecast model |
| `LEARNING_MIN_EXAMPLES` | No | Reviews needed for training |
| `COOKIE_SECURE` | No | Use `true` behind https |
| `CLEM_KIND` | No | `demo` or `live`. Chosen once for each database |
| `APP_URL` | No | Where people open CLEM, for the links in emails |
| `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_FROM`, `MAIL_USE_TLS`, `MAIL_DAILY_LIMIT` | No | Sends the sign-in link. Without it the Admin copies the link |
| `LOG_LEVEL` | No | How much the terminal shows |
| `BACKEND_URL` | No | Frontend only: where FastAPI runs |
| `TEST_DATABASE_URL` | No | Tests only: the database that the tests may empty |

Costs, limits and times are not here. They are in the table `setting`, and people change them on the Settings screen.

### Demo mode

`DEMO_MODE=true` allows everything in "Demo controls" and the guided demo. Without it, the server refuses the clock, every button and a new day, for every
person. `.env.example` has it on, because this project is a demo. Start the backend again after a change. **"Start the day again" clears today's cases, movements and history.** It keeps users, settings, reviews,
models and stress scenarios, but it sets changed waiting times of banks back to their first values.

### Use a separate local database

**The backend changes the database in `DATABASE_URL` when it starts, and the tests delete everything in theirs.** So use a local database for new work.

1. Start the small local PostgreSQL from `docker-compose.yml`: `docker compose --profile test up -d test-db`. It listens on port 5433.
2. **Tests** use the database `clem_test` there. This is already the default in `backend/tests/conftest.py`. Tests never read `DATABASE_URL` from `.env`.
3. **The app** needs another database, because the tests empty theirs:

   ```
   docker compose --profile test exec test-db createdb -U clem clem_dev
   ```

4. In the terminal that starts the backend, set the address. It wins over `.env`:

   ```powershell
   $env:DATABASE_URL = "postgresql://clem@127.0.0.1:5433/clem_dev"
   ```

A PostgreSQL that is installed on the computer works too. The Docker commands were not run when this page was written.

### Run the tests

```
cd backend
uv run ruff check .
uv run pytest

cd frontend
npm run check
npm test
npm run build
```

GitHub runs all of these on every push (`.github/workflows/tests.yml`).

## 13. Tests

Numbers in test names, such as `test_64_...`, are the test numbers in `docs/clem-spec.md`.

### Latest result

Run on 2026-12-25 with the Phase 8 code, on a local temporary PostgreSQL:

| Check | Result |
|---|---|
| Backend tests | 645 passed, run in four parts |
| Backend style (Ruff) | No problems |
| Frontend tests | 58 passed, in 15 files |
| Frontend types (`tsc`) | No problems |

The production build (`npm run build`) passed too.
The backend tests take many minutes in one run. Parts can run at the same time when each part has its own database in `TEST_DATABASE_URL`.

### Backend, small parts (`backend/tests/unit/`)

| File | What it covers |
|---|---|
| `test_adapters.py` | camt.054 and MT940 are read. Bad files are refused |
| `test_agent_parts.py` | Key rotation, hidden names, claims without proof, reading replies |
| `test_decide_by_offsets.py` | The same moment with two time offsets is the same advice |
| `test_estimates.py` | Arrival chance, shortfall chance, many late receipts, simple forecast |
| `test_open_days.py` | Phase 8: holidays, and the day of a payout |
| `test_covariates.py` | Phase 8: tests 131 to 134, with a stand-in for Chronos |
| `test_learning.py` | Training, the fixed rule as a floor, a weak model is rejected |
| `test_plan.py` | The combined plan is really the cheapest |
| `test_planner.py` | The sums of the account plan, worked out by hand. Tests 35 and 89 |
| `test_ranking.py` | The 20 mornings, and that wrong answers stay visible |
| `test_proof.py` | The 20 agent cases, their marks, and going on later |
| `test_separate_backend.py` | Messages in the terminal, and a clean stop with Ctrl+C |
| `test_stress.py` | The bad-day sums, exact to the cent |
| `test_upload_files.py` | Number formats, large files, Excel formulas |
| `test_value.py` | Savings, misses, one payment counted once |

### Backend, whole stories with a database (`backend/tests/flows/`)

| File | What it covers |
|---|---|
| `test_agent.py` | The agent with a test model: good, bad, missing and endless answers. It cannot write |
| `test_agent_proof.py` | Records and reasons behind each explanation. No guessed reason |
| `test_api.py` | Login, cookie, the main story through the web addresses, held bank files |
| `test_approval.py` | Two people, roles, limits, old advice, lost funding, records that cannot change |
| `test_bank_dates.py` | Phase 1: tests 11 to 20, 42 to 44 and 48 to 58 |
| `test_checks.py` | The checks find real faults |
| `test_demo_story.py` | Phase 7: test 93, the whole demo script without AI |
| `test_clocks_and_feeds.py` | Reminder, escalation, silent feed |
| `test_combined_plan.py` | Several sources, one approval, a part that fails |
| `test_explain_and_report.py` | The notes and the Excel report |
| `test_feedback.py` | Corrections, training, approval, longer waits |
| `test_matching.py` | Phase 4: tests 26 to 31 and 83 to 85, and the undo of migration 0008 |
| `test_people.py` | Phase 8 A: tests 109 to 115 |
| `test_live_system.py` | Phase 8 B: tests 116 to 124, with a clock that the test moves |
| `test_holidays_and_payouts.py` | Phase 8 C: tests 125 to 130 |
| `test_covariate_switch.py` | Phase 8 D: a passed test and two people turn it on |
| `test_planner.py` | Phase 5: tests 32 to 37 and 86 to 88, and the undo of migration 0009 |
| `test_safety.py` | Phase 7: tests 41 and 90 to 92 |
| `test_late_receipt.py` | The late receipt story, step by step |
| `test_more_exceptions.py` | Wrong amounts, unusual cash, weak matches, a whole day |
| `test_one_change.py` | All or nothing, waiting for another backend |
| `test_proof.py` | Running and saving model tests |
| `test_realistic_input.py` | Phase 6: tests 38 to 40 and 94 to 108, the outside-data script, and the undo of migration 0010 |
| `test_reliable_cash.py` | Phase 3: tests 21 to 25, 72, 73 and 75 to 82, and migration 0007 |
| `test_second_payment.py` | Phase 2: tests 1 to 10, 45, 46 and 59 to 63, and migration 0006 |
| `test_silent_feed.py` | Phase 2: tests 64 to 71 |
| `test_stress.py` | Saved scenarios. Nothing live changes |
| `test_two_backends.py` | Test 47: two real backends approve at once |
| `test_upload.py` | Sample files, mistakes in rows, uploaded receipts and payments |
| `test_value.py` | The value figures after real stories |

Helpers: `backend/tests/conftest.py` (local database, no AI), `backend/tests/flows/conftest.py` (the demo day), `backend/tests/flows/clean_day.py` (a day without
the demo payments).

### Frontend (`frontend/src/`)

| File | What it covers |
|---|---|
| `components/guide/guide.test.ts` | The steps and words of the guided demo |
| `components/guide/twoLate.test.ts` | The second story of the guide |
| `features/decision/services/ranking.test.ts` | By risk and largest first |
| `features/agent/services/words.test.ts` | Names of records and fields |
| `features/facts/services/filters.test.ts` | The filters in the web address, and the effect of an answer in words |
| `features/facts/services/uploads.test.ts` | Words for loaded files, and for real and made-up history |
| `features/settings/services/reference.test.ts` | What a senior agrees to, and the business days |
| `features/proof/services/words.test.ts` | Weak results are called weak |
| `features/stress/services/words.test.ts` | Sentences about problems |
| `lib/format.test.ts` | Money, shares and times |
| `server/gateway/forward.test.ts` | The gateway: cookie, refusals, live updates, backend is off |

There are no automatic tests that click through the screens.

## 14. Known problems and wrong results today

The first list was found with trials in `docs/clem-phase-0-report.md`. For this page, each point was checked again by reading the current code.
The phase that will fix it is in `docs/clem-spec.md`.

### Wrong results

| Input | CLEM today | Right answer | Files | Phase |
|---|---|---|---|---|
| Two late receipts for one payment, while the account plan is off | Two cases, each with a card for the same gap. A second loan for it is refused | One plan, two linked cases: turn on the setting | `worker/pipeline.py` | 5, built, off at first |

### Weak points

| Problem | Files | Phase |
|---|---|---|
| While the account plan is off, the borrowing limit is not reduced by loans that were approved earlier today | `cost_calculator.py`, `funding_plan.py` | 5, right in the plan |
| Cards, costs and plans use floating point numbers, rounded to cents. Balances are exact | `decision/services/` | 5 |
| A calendar knows a holiday only when a senior loaded it. The position says when a year has none | `facts/services/open_days.py` | |
| A live system reads all closed cases every minute, so it gets slower over many months | `worker/day.py` | |
| Only US dollar accounts | `reference_rows.py` | |
| Amounts and times still go to the AI provider. Names and references are hidden, but a bank or person that CLEM does not know, written in free text, is not | `agent/services/masking.py` | |

### Limits of the current design

- **Two backends:** decisions stay correct, but each backend moves a running clock, so it runs at double speed (`worker/scheduler.py`).
  Screens refresh by themselves only for changes made in their own backend (`core/live.py`). Wrong password tries are also counted for each backend
  (`api/deps.py`). Run one backend.
- **A changed reversal:** when a reversal comes again with another amount, a person can only keep the first one. The same is true for an entry that was reversed
  before the change came (`_can_replace()` in `cases/services/opening_question.py`).
- **After migrations 0007 to 0014, older code does not start** on the same database. Undo the migration first.
- **Undoing migration 0006** deletes the table `proposal_result`. The contact names and the answers of lenders are lost, without a saved copy.
- **A demo database needs demo mode.** With `CLEM_KIND=demo` and `DEMO_MODE` off, the clock stands still. Real days need a live system with its own database.
- **In demo mode, any signed-in person can move the clock and press demo buttons.**
- **The 20 mornings on the Proof page were written by the CLEM team,** not by an outside person.
- **The database does not check every status word.** Allowed values are only in the code and its comments (`backend/app/models/`).
- **Demo sign-in:** the demo people share one password. People who were added have their own. A bank may want its own sign-in (SSO), which is not built.
- **Payments on your own accounts are simulated.** The simulated bank pays them. A receipt on your account arrives only when you load it.
- **The demo starts with one senior.** What a senior loads, another senior must approve. Holidays can only be loaded by a senior, so add a second senior first
  (Settings, People).
- **The demo bank is made up.** How exact CLEM is with the data of a real bank is not known.

### Not checked yet

Docker, a real slow AI provider, the guided demo clicked by hand, and the bank rules in section 3 of the spec against their sources.

## 15. Where to change what

Backend paths start at `backend/app/`, frontend paths at `frontend/src/`.

| I want to change | Open these files |
|---|---|
| When a bank entry counts | `api/v1/facts/services/entry_check.py`, tests in `backend/tests/flows/test_bank_dates.py` |
| How money is matched | `api/v1/facts/services/matching/matcher.py`, `worker/pipeline.py` (`_match`, `receive`) |
| What counts as balance | `worker/day.py` (`balance`, `USABLE_IN`), and the check in `api/v1/checks/services/check_facts.py` |
| A new bank file format | A new reader in `api/v1/facts/services/readers/`, one line in `message_reader.py` there, the list in `frontend/src/features/facts/components/BankFileForm.tsx` |
| Columns of the upload files | `api/v1/facts/services/readers/upload/columns.py`, `check.py` and `samples.py` in the same folder |
| What an account, bank or other name must have | `api/v1/facts/services/readers/upload/reference_rows.py`, the form in `frontend/src/features/settings/services/reference.ts` |
| The advice | `api/v1/decision/services/advice_rules.py`. New facts: `inputs.py`. Keep old cards rebuildable |
| A cost formula | `api/v1/decision/services/cost_calculator.py`, the note in `explain.py` |
| A new cost or limit | `core/settings_store.py`. It appears on the Settings screen by itself |
| Who may do what | `api/v1/cases/services/roles.py` |
| Proposal and approval | `api/v1/cases/services/approval.py`, `decision_step.py`, screen `frontend/src/features/cases/components/decision/` |
| Funding that does not come | `api/v1/cases/services/funding_check.py`, screen `frontend/src/features/cases/components/decision/FundingCheck.tsx` |
| Clocks and escalation | `api/v1/cases/services/deadline_clock.py` |
| Case steps and owners | `api/v1/cases/services/lifecycle.py` |
| When a case can close, and its cost | `api/v1/cases/services/outcomes.py`, `review.py` |
| A new kind of case | `worker/pipeline.py` (`open_case`), `lifecycle.py`, `deadline_clock.py` (`DEFAULT_MINUTES`), `frontend/src/components/ui/words.ts` |
| What the AI is told | `api/v1/agent/services/investigator.py` (`RULES`), the template in `template.py` |
| Another AI provider | `api/v1/agent/services/groq_client.py` |
| A new check | `api/v1/checks/services/record_checks.py` (one function, one line in `CHECKS`) |
| A new demo button | `api/v1/simulator/services/demo_buttons.py` |
| The demo day or the made-up banks | `api/v1/simulator/services/day_plan.py`, `bank_data.py` |
| A new kind of stress problem | `api/v1/stress/services/problems.py`, `bad_day_test.py` |
| The Excel report | `api/v1/report/services/excel_report.py` |
| A table or column | `models/`, then `uv run alembic revision --autogenerate -m "what changed"` in `backend`. Write the undo, and test it on a copy |
| A new endpoint | `routes.py` and `schemas.py` of the feature. In the frontend: `types.ts` and `requests.ts` in the right folder of `frontend/src/api/` |
| A new screen | `frontend/src/features/<feature>/components/`, a small `page.tsx` in `frontend/src/app/(screens)/`, and the menu in `frontend/src/components/layout/Shell.tsx` |
| The guided demo | `frontend/src/components/guide/steps.ts`, `story.ts` |

Three habits that save trouble:

1. Every write goes through `worker/engine.py`. Never open a transaction for a change in another place.
2. Make a `Day` before you change anything in the session, and use `day.add()` for new rows.
3. Run the tests on a local database before you start new code on the shared one.

## 16. Differences between the documents and the code

The documents were not changed. This list says where they are out of date.

| Document | What it says | What the code does |
|---|---|---|
| `README.md`, section 7 | CLEM makes one change at a time "inside the program" | The lock is in the database and works for all backends. One backend is still advised, because of the clock |
| `README.md`, section 2 to 3 | Does not name the held entries, the opening balance question or "Funding not confirmed" | All three are on the screens |
| `docs/clem-spec.md`, sections 2 and 5 | Reads like a design of the finished system | Phases 1 to 3 are built. The new matching, the careful arrival limit, one plan for each account, reference data and quarantine are not built |
| `docs/clem-spec.md`, section 2 | "Approval: one decision per case" is called "today" | Since Phase 2 there is one decision for each payment and card version |
| `docs/clem-spec.md`, section 5 | Folders `facts/proof`, `facts/ledger`, `decision/planner` and `reference` | These folders do not exist yet |
| `docs/clem-spec.md`, section 6 | Tables `bank_entry`, `statement`, `plan`, `plan_action`, `plan_case`, `proposal_item`, `approval`, `action_source` | They do not exist. `event` and `movement` are used, and an approval is part of `proposal` |
| `docs/clem-spec.md`, section 7 | The checker limit is $10M for each day | It is for each proposal. The daily limit is planned for Phase 5 |
| `docs/clem-phase-0-report.md` | Both bugs are still there, the lock is inside one process, 409 has no card, approved proposals are not protected | Phases 1 and 2 changed all of this. The report describes the code before them |
| `docs/clem-phase-0-report.md` | 295 backend tests | See section 13 |
| `backend/Dockerfile`, last comment | The rule "one change at a time" lives inside the process | It is in the database now |
| `backend/app/models/facts.py`, `cases.py` | Comments point to `events/ids.py` | The file is `backend/app/api/v1/facts/services/readers/event_ids.py` |

The first design files are in the project folder on the owner's computer, but not in Git. They describe plans, and some points differ from the code:

| Design file | What it says | What the code does |
|---|---|---|
| Application architecture overview | "Nothing has been built yet". Four containers: web, api, worker, database. Folders `web/`, `app/` and `db/` | Built. Two containers: backend and frontend. The worker is a thread in the backend. The database is outside. Folders `frontend/` and `backend/` |
| Application architecture overview | Agent jobs wait in a PostgreSQL table | They run in two threads in memory |
| Technical design | Endpoints such as `POST /events`, `GET /cases/{id}/card`, `/approve`, `/timeline` and `/demo/scenario` | They do not exist. Section 6 has the real list |
| Technical design | Tables `feed_status`, `cost_setting` and `cut_off` | They are called `feed` and `setting`. There are no cut-off times |
| Technical design | A missing setting sends the case to a senior at once | The card gives no advice. The senior gets the case when its clock ends |
| Technical design | The agent uses a separate read-only account | It uses the same account, in a read-only transaction |
| Guide: features, data and testing | "Two problems, not fixed yet": the second payment, and old dates in bank files | Both are fixed, in Phase 2 and Phase 1 |
