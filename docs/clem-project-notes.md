# CLEM project notes

Things that are easy to forget when you run or change CLEM.

## Run only one backend for the demo

- One backend is enough for the demo. Do not start a second one on the same database.
- Two backends cannot damage decisions. Every change takes one lock in the database, so approvals never cross.
- **Clock limit:** each backend moves the demo clock while it is running. With two backends, the clock runs at double
  speed. Paused, it stays correct.

## Demo mode

- `DEMO_MODE=true` in `.env` allows the clock, the demo buttons, the guided demo and a new day. Start the backend again
  after a change. Without this line the server refuses all of them, for every person.
- There are two demo days. "Two late receipts" always uses the account plan. "One late receipt" follows the setting.
- "The lender does not pay" removes only a simulated loan that is still on its way.

## Decisions and funding

- A decision belongs to a case, a payment and a card version. The database refuses a second open proposal for the same
  case or payment, a second live approval on the same card, and any change of an approved proposal.
- What happened after an approval is a new row in `proposal_result`. Nothing is written over the approval.
- Funding that nobody can see is "not confirmed". It fills the gap, but it is not cash. Only the senior records what the
  lender said, and only a bank record makes it cash.

## Account plan

- The plan and the cards use the same rules in `advice_rules.py`. Never add a second set of rules for the plan.
- The plan has no approval of its own. People propose and approve on the card of a linked case.
- The setting "One plan for each account decides" is read only at the start of a day (`planner` in `app_state`).
- Compare first: `scripts/compare_plans.py` lists every difference to the cards over the demo day. Use a test database.
- Old cards have no `careful` or `joint` in their facts, and they must give the same answer as before.

## The AI service

- Names and references are hidden in `masking.py`. A new kind of name or number must be added to `full_mask()` or
  `known_references()`. Test 41 looks at what is really sent.

## Test copy

- Use a local PostgreSQL on port 5433 for tests and for trials (README, section 6). Tests empty their database.
- Use another database there, such as `clem_dev`, to run the app. Set `DATABASE_URL` only in that terminal.

## One change at a time

- Every change starts with `changing()` in `backend/app/worker/engine.py`. It opens one transaction and takes
  `pg_advisory_xact_lock` before the first read. The lock ends with the transaction, so it is safe with Neon's pooled
  address. Never use a session-level lock.
- A change with several steps uses `change_and_update()`. If one step fails, all its steps are undone.
- Never start a change inside another change. CLEM refuses it.
- Never call the AI provider or another outside service inside a change. Read first, call without the lock, then lock,
  check that the facts are the same, and save. See `run_investigation()` in `agent_jobs.py`.
- A change that waits longer than 20 seconds stops with "CLEM is busy with another change. Please try again."
- Bank details and past delays are kept in memory. A mark in `app_state` tells each backend when to read them again.
