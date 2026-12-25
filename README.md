# CLEM: Cash and Liquidity Exception Management

CLEM watches a bank's cash during the day. When money is late or a payment looks wrong, it shows one
**decision card**: what is at risk, what to do, what each choice costs, and how long you can still wait.
A person decides, and a second person approves. CLEM never moves money by itself.

The bank that comes with this project is made up. You can load your own accounts, banks and history beside it.

## 1. How to run it

### Step 1: install what you need once

| Tool | For | How to get it on Windows |
|---|---|---|
| [Git](https://git-scm.com/downloads) | getting the code | download and install |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | the backend (it also installs Python) | `winget install --id=astral-sh.uv -e` |
| [Node.js](https://nodejs.org) 20.9 or newer | the frontend | download the LTS version |
| A [Neon](https://neon.tech) database | CLEM's data | free account, see step 3 |
| [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) | only for way A in step 4 | optional |

Close and open PowerShell after installing, so it finds the new tools.

### Step 2: get the code

```
git clone https://github.com/byramnarayan/CLEM.git
cd CLEM
```

The code is on the `main` branch. To update it later, run `git pull` in the CLEM folder, then `uv sync` in `backend` and
`npm install` in `frontend`.

If you do not use Git, click **Code**, then **Download ZIP** on the GitHub page, and unzip it.

### Step 3: make your private settings file (needed for both ways)

1. In the CLEM folder, copy `.env.example` and name the copy `.env`.
   In PowerShell: `Copy-Item .env.example .env`. On Mac or Linux: `cp .env.example .env`.
2. Open `.env` in Notepad and fill in:

| Setting | Needed? | Where to get it |
|---|---|---|
| `DATABASE_URL` | Yes | Neon dashboard, your project, **Connect**. If it starts with `psql '...'`, use only the part between the quotes |
| `SESSION_SECRET` | Yes | Any long random text |
| `GROQ_API_KEY_1`, `_2`, `_3` | No | [console.groq.com/keys](https://console.groq.com/keys). Without a key, CLEM shows a fixed template |

**Never commit `.env` or share it.** Git already ignores it.

### Step 4, way A: run with Docker

You need Docker Desktop, open and running.

```
docker compose up --build
```

The first build takes a few minutes. It starts two containers: the backend and the frontend. Then open
<http://localhost:3000>.

- Run in the background: `docker compose up --build -d`
- See the messages: `docker compose logs -f`
- Stop: `docker compose down`

### Step 4, way B: run without Docker

The backend and the frontend are separate. Each one runs in its own terminal, and each terminal shows its own messages
and errors. You need uv and Node.js from step 1.

**Terminal 1, the backend (FastAPI):**

```
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

**Terminal 2, the frontend (Next.js):**

```
cd frontend
npm install
npm run dev
```

Then open <http://localhost:3000>. Run `uv sync` and `npm install` again only after an update.
Press Ctrl+C in a terminal to stop that part.

| Terminal | What it shows |
|---|---|
| Backend | Every request with its result, the reason when CLEM refuses one, and the full traceback of a bug |
| Frontend | Every page and API call with its result and time, the reason when one fails, and warnings and errors from the browser |

- The backend starts again by itself when you change Python code (`--reload`). Leave `--reload` out for a demo.
- <http://localhost:8000> is only the backend. Its API list is at <http://localhost:8000/api/docs>.
- To run the frontend as in production: `npm run build`, then `npm start`.
- If the backend runs somewhere else, set `BACKEND_URL` before you start the frontend. The normal value is
  `http://127.0.0.1:8000`.
- For more detail in the backend terminal, set `LOG_LEVEL=DEBUG` in `.env`.

**Add or update a package:** in `backend`, run `uv add <package>`. In `frontend`, run `npm install <package>`.

### What happens on the first start

CLEM makes its own tables in a separate schema called `clem`, and adds the made-up bank. It does not touch other
tables in your database.

## 2. Sign in

The password for every demo user is `clem-demo`, unless you set `DEMO_PASSWORD` before the first start.
The name list at the top right lets you switch between people during a demo.

| Person | Role | What they do |
|---|---|---|
| Asha Menon | Analyst | Checks duplicates and unusual cash |
| Tara Dsouza | Treasurer | Proposes what to do |
| Chirag Patel | Checker | Approves or rejects |
| Sunita Rao | On-call senior | Takes over when time runs out |
| Dev Kulkarni | Data owner | Looks after bank feeds |
| Meera Joshi | Model owner | Approves what CLEM learns |
| Arun Nair | Admin | Adds and blocks people, and nothing else |

A new person is asked for by the Admin or a senior (**Settings, People**), and approved by another one. The person gets a link by email, and the
code from the person who approved. Both are needed to choose a password.

### A live system instead of the demo

The demo has made-up money and its own clock. A live system starts empty and follows the real clock. It needs **its own new database**, because the kind
of a database never changes.

1. Set `CLEM_KIND=live`, `DEMO_MODE=false`, `COOKIE_SECURE=true`, `APP_URL`, the `MAIL_...` lines and a `SESSION_SECRET` of 32 characters or more.
2. Make the first two people. In `backend`: `uv run python -m app.setup --first-people "Name" admin@bank.example "Name" senior@bank.example`.
   Give each of them only their own link and code. Add the others on the screen.
3. Load the holidays (senior), then banks, accounts with the opening balance of today, and the plan. Another person approves them.
4. Load the bank's statement each day. It confirms the balance that CLEM worked out.

## 3. The five-minute demo

**The easy way:** sign in and click **Guided demo** at the top. It has six steps. Each button opens the right page
and moves the clock, and one plain sentence says what happened. It also works without the AI.

**The second story:** in the guided demo, choose **Two late receipts**. It shows one plan for two late receipts, why the
largest amount is not first, one decision for two cases, a $50M credit for a $5M receipt, and a small bank fee.

**By hand:**

1. Sign in as **Tara**. Click **Demo controls**, then **One late receipt** under **Start the day again**. Everything in
   Demo controls needs `DEMO_MODE=true` in `.env`. Without that line the server refuses the clock and every button.
2. Jump to **13:30**. $6M from Kestrel Bank is late. The card says **Wait. Decide by 14:00**.
3. Jump to **14:00**. The card now says **Borrow $3M**. Borrowing costs $442. Missing the payment costs $25,833.
4. Open **Try other numbers** and move the chance to 1%. The advice changes.
5. Click **Send for approval**. Switch to **Chirag** and approve.
6. Jump to **14:30**, then add 5 minutes. Switch to **Tara** and close the case. Closing works only after
   the bank confirms the money.
7. Open **Learning** as **Meera**, load the practice reviews, and train. CLEM shows the test result before
   Meera can approve the new version.

**Screens that show the value and the proof:**

| Screen | What it shows |
|---|---|
| **Stress the day** | Test a bad day: a late receipt, less cash, or a bank feed that stops. It also shows the smallest problem that breaks each payment. Nothing here changes a case |
| **Value** | Cash at risk, cost of the fix, cost avoided and time to decide. Click a figure to see its cases |
| **A case**, "How the AI worked" | Every record the AI read, the proof for each claim, and what CLEM rejected |
| **Proof** | Chronos against the simple forecast, the AI agent on 20 cases with known answers, the learning result, and CLEM's order against "largest first" |
| **Account plan** (from Exceptions or a case) | Every payment of one account, what each gap needs, and what happens if a receipt comes or stays away |
| **Checks** | Six checks on CLEM's own records. A check that cannot run says "Not checked", never "Pass" |
| **Bank feeds** | Load your own CSV or Excel file. **Quarantine** keeps every row with a mistake until a person corrects or dismisses it |
| **Settings**, "Banks and accounts" | Your accounts, banks and their other names. One person adds, a senior approves |

Cases, Value and Stress the day also have **How is this calculated?** notes. A case has a **Download the case report**
button. It gives an Excel file with the decision, the evidence, the approvals and the history.

**Stress the day, by hand.** Start the day again and stay at 12:30. These are the right answers:

| Problem | What fails |
|---|---|
| None | Nothing |
| Kestrel's $6M is late | The $8M payment at 14:30, $3M short |
| 20% less cash | The $3M margin call at 17:00, $1.2M short |
| Meridian feed stops | The $8M payment "cannot be confirmed", $3M |
| Kestrel late and 20% less cash | The $8M payment, $4M short, and the margin call, $1.2M short |

**Combined funding plan, by hand.** Start the day again. Press **Only $2M can be borrowed** and
**Add a flexible payment at 14:15**. Jump to **14:00**. No single source is enough now, so the card joins several. One
approval covers the whole plan, and each part shows if it is done.

**Your own bank, by hand.** This shows CLEM with data that it has never seen.

1. Start the day again. As **Dev**, open **Bank feeds**, then **Load a file**. Download **all files to try a new bank** and unzip it.
2. Load files 1, 2 and 3: a bank, two other names and an account. Nothing uses them yet.
3. As **Sunita**, open **Settings**, then **Banks and accounts**, and approve all three. The person who loaded them can't.
4. As **Dev** again, load files 4 and 5, the history. From now on this bank says "real history, 30 cases".
5. Load file 6. Three rows load and two wait. **Cash position** says "Data incomplete (2)" for the new account.
6. Load file 7, the corrected rows. The note goes away. You can also correct a row by hand in **Quarantine**.
7. Load file 8. One movement uses another name of Kestrel Bank, and it matches. The other names a bank that nobody knows, so it
   doesn't count before a person decides.

More buttons in **Demo controls** (start the day again before each one):

| Button | What to show |
|---|---|
| Break the Meridian feed | After 15 minutes of silence, CLEM stops saying "wait" |
| Send $900M instead of $7.8M | CLEM advises a hold before release |
| Only $2M can be borrowed | CLEM combines our own accounts and borrowing in one plan |
| Add a flexible payment at 14:15 | CLEM can also pay it later today, for a $50 charge |
| Make many receipts late | CLEM stops trusting history for today |
| Make the $8M payment flexible | Being late costs $500, so waiting is cheaper than borrowing |
| Kestrel Bank sends a reply | The AI agent uses the reply to explain the delay |

**One plan for each account.** At first each case has its own card, and the plan is a preview. Its page lists every
difference to the cards. To let the plan decide, two people change **One plan for each account decides** to Yes in **Settings**.
It works from the next start of the day.

## 4. How it is built

The backend is one FastAPI program: the API and a small background clock. The frontend is a separate Next.js app.
The browser only talks to Next.js. Next.js passes each call under `/api` to FastAPI, and FastAPI makes every decision.

```
backend/app/
  core/        settings, database, sign-in, errors
  models/      database tables
  api/         deps.py, errors.py, and the web addresses. Each feature is one folder in api/v1/
    v1/<feature>/routes.py     the web addresses of the feature
    v1/<feature>/schemas.py    what each request must contain
    v1/<feature>/service.py    the front door: other code imports the feature from here
    v1/<feature>/services/     the work itself, in files of one job each
  worker/      runs the steps in order, one change at a time
```

The features in `api/v1`, with the part of CLEM they are:

| Folder | What it does |
|---|---|
| `facts` | reads bank messages and uploaded files, finds duplicates, matches cash to the plan, watches feeds |
| `estimates` | chance that late money arrives, balance forecast, unusual cash. `estimates/learning` learns from reviews |
| `decision` | costs, the advice and the decision card (fixed rules, no AI). `planner` makes one plan for each account |
| `cases` | owner, clock, steps, approval, reviews, closing |
| `agent` | the AI agent: Groq keys, read-only tools, checks on what it says, template |
| `value` | what the advice was worth today |
| `proof` | tests of the forecast and the AI agent, and their saved results |
| `stress` | tests a bad day on a copy of today's plan, and keeps saved scenarios |
| `checks` | checks on CLEM's own records |
| `report` | the Excel case report |
| `simulator` | the made-up bank and the demo buttons |

Three more folders are not features of the product: `auth` (sign-in), `settings` (limits and costs, with approval) and `system` (live updates and the health check). In the backend, paths such as `facts/services/readers/` are inside `backend/app/api/v1/`.

The frontend folders:

```
frontend/src/
  app/         the addresses. (screens)/ has one folder for each page, api/ is the one door to FastAPI
  api/         every call to the backend. One folder for each subject:
               requests.ts (the calls), types.ts (the shapes), hooks.ts (loading data in a screen)
               core/ sends the request, turns a failure into an error, and refreshes the screens
  server/      gateway/ runs only on the Next.js server: passes calls to FastAPI, safe headers, time limit, log
  features/    one folder for each part of CLEM: cases, agent, decision, facts, estimates (and estimates/learning),
               value, proof, stress, checks, settings, auth. Each has components/ (what is shown)
               and, where it has some, services/ (the words and rules for its screens)
  components/  parts that several screens use: layout, ui, charts, demo, guide, explain
  auth/  lib/  styles/
```

The API list is at <http://localhost:8000/api/docs>.

| Job | What does it |
|---|---|
| Money, advice, approvals, clocks | Fixed rules |
| Chance that late money arrives | Counts from past receipts |
| Cash that nobody planned | Amazon Chronos, or a simple average when it is not installed |
| Critical or not critical | A small model that learns from reviews. It can only raise a case to critical |
| Reading a bank's reply | Small language model (`gpt-oss-20b`) |
| Explaining the cause, drafting a message | Larger language model (`gpt-oss-120b`), with a record for every claim |

## 5. Change or connect something

- **New bank file format:** write one reader in `facts/services/readers/` and add one line to `message_reader.py`.
  camt.052, camt.053, camt.054, MT940 and MT950 already work. Send files to `POST /api/bank-files`.
- **Your own data:** on **Bank feeds**, download the sample CSV or Excel file, fill it in, and load it. There are seven kinds: expected payments,
  bank movements, accounts, banks, other names of banks, past receipts and past unplanned cash. CLEM lists every mistake with its row and how
  to fix it. Good rows load and wrong rows wait. A file of accounts, banks or names must be right as a whole. The columns are in
  `facts/services/readers/upload/columns.py`.
- **New check:** add one function and one line in `checks/services/record_checks.py`. It then appears on the Checks screen.
- **New kind of problem for the stress test:** add it in `stress/services/problems.py` and use it in `bad_day_test.py`.
- **New test case for the AI agent:** add it to `proof/services/agent_cases.py`.
- **New demo button:** add one function and one line in `simulator/services/demo_buttons.py`.
- **Costs and limits:** change them on the **Settings** screen. A second person approves.
- **Other language model:** change `GROQ_MODEL`. `backend/app/api/v1/agent/services/groq_client.py` is the only place that calls it.
- **New table or column:** change `models/`, then in `backend` run
  `uv run alembic revision --autogenerate -m "what changed"`. CLEM applies it at the next start.
- **New backend call in the frontend:** add its shape to `types.ts` and one line to `requests.ts` in the right folder of
  `src/api`. No other file in the frontend knows a backend address.
- **New screen:** make its folder in `src/features/<feature>/components`, a small `page.tsx` in `src/app/(screens)`, and one line in the menu
  in `src/components/layout/Shell.tsx`.

**Add Chronos.** It needs a few GB more space. In `backend`, run `uv sync --extra chronos`, then
`uv run --extra chronos uvicorn app.main:app --port 8000`. With Docker, run
`docker compose build --build-arg WITH_CHRONOS=1`. The model downloads at the first start.

## 6. Tests

The tests **delete everything** in the database they use, so never point them at Neon. Use the small test database:

```
docker compose --profile test up -d test-db
cd backend
uv run pytest
```

GitHub runs all tests on every push, without any keys (`.github/workflows/tests.yml`).

For the screens, run `npm run check` and `npm test` in `frontend`. To compare the two forecasts, run
`uv run --extra chronos python ../scripts/compare_forecasts.py` in `backend`.

The model owner can run both model tests on the **Proof** screen. Until then, the screen shows the results that came
with the code, and says so. The AI agent test uses many of the day's Groq requests, so don't run it just before a demo.
If the requests run out, it stops, and you can go on later.

## 7. Limits to know

- **Groq limits belong to the Groq organisation, not to each key.** Three keys from one organisation share one
  limit. Rotation helps when a key fails. It gives more capacity only when keys come from different organisations.
  When the limit is reached, CLEM shows the fixed template and everything else still works.
- Run only **one** copy of CLEM on a database. It makes one change at a time inside the program.
- The demo bank and the results on the Proof screen are made up. Accuracy on a real bank's data is not known.
- Business days know a holiday only when a senior loaded it. Accounts can only be in US dollars.
- A live system reads bank files that people load. It does not fetch them from the bank yet.
- A live system reads all closed cases every minute. After many months, old cases must be moved away to keep it fast.
- Before anybody relies on a live system, run it for five business days beside the present process and compare the balances.
- The stress test uses planned cash only. It is a test, not a prediction.
- CLEM drafts messages and records decisions. It does not send messages or payments.
- Before real use, replace the demo sign-in with the bank's own sign-in, and take out the `simulator` folder and the demo routes.

## 8. If something goes wrong

| You see | Do this |
|---|---|
| "CLEM cannot reach the database" | Check `DATABASE_URL` in `.env`. Copy it again from the Neon dashboard |
| "Only one usage of each socket address" or "port 8000 is already in use" | CLEM already runs in another window. Stop that one with Ctrl+C. If you can't find it, run this in PowerShell to see it: `Get-Process -Id (Get-NetTCPConnection -LocalPort 8000 -State Listen).OwningProcess`. If it is an old CLEM, stop it with the same command and `\| Stop-Process` at the end |
| "Port 3000 is already in use" | The frontend already runs in another window. Stop that one with Ctrl+C |
| "The backend is not running at http://127.0.0.1:8000" in the frontend terminal | Start the backend in the other terminal |
| "Fixed template" on every case | Check the Groq keys, or wait: the daily limit may be used up |
| The first page is slow | Neon sleeps when it is not used. Wait a few seconds and try again |
| The demo looks wrong | Click **Demo controls**, then **Start the day again** |
