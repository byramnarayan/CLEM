# The problem that CLEM solves

Read this page first. Then read [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md).

This page was put together from `README.md`, `docs/clem-spec.md` and the first design notes of the project.
Nobody has interviewed a treasurer, so how often this happens in a real bank is still an assumption.

## The problem in plain words

A bank keeps cash on accounts at other banks. During the day, money comes in and payments go out.
Some payments have a fixed deadline. If the cash is not there in time, the payment fails, and that costs money and trust.

The bank has a plan: which money should come in, and when. The bank's real records show what did happen.
**The problem starts when the plan and the records differ.**

| What goes wrong | Example |
|---|---|
| Money is late, short or missing | $6M was due at 13:00 and is not there |
| A payment will be short of cash | $8M must leave at 14:30, and only $5M is on the account |
| The same money is reported twice | A credit is booked again, and the balance looks too high |
| An outgoing amount is wrong | The payment says $900M, and the plan says $7.8M |
| Cash moves that nobody planned | $1.1M leaves an account without a reason |
| A bank's reports stop | Money may have arrived, but nobody can see it |

## The decision that is hard

When money is late, a treasurer can wait, borrow, move cash from another account, or accept the risk.

- **Act too early:** the bank pays for a loan that it did not need.
- **Act too late:** approval and funding take time, so the payment fails.

So the real question is not only "what is wrong?". It is: **what should we do, what does each choice cost, and how long can
we still wait?** The last safe moment is the **decide-by time**.

## The rules that the project owner set

1. **Use the least intelligence the task needs.** Matching, dates, balances, costs and advice use fixed rules. Statistics
   estimate chances. AI only explains and drafts text.
2. **No digital break.** Every problem goes through all steps: detect, assign, investigate, resolve, accept. Every case has
   an owner, a clock, an escalation and evidence.
3. **Two people decide.** One person proposes and a different person approves.
4. **CLEM never moves money.** It advises and records. The bank's own systems pay.
5. **Only the bank's record proves cash.** A promise, an approval or a phone call is not cash.
6. **When something breaks, CLEM becomes more careful,** never more sure.

## Who uses it

| Role | Main job |
|---|---|
| Analyst | Checks duplicates and unusual cash |
| Treasurer | Proposes what to do |
| Checker | Approves or rejects |
| On-call senior | Takes over when time runs out, and approves large amounts |
| Data owner | Looks after the bank feeds |
| Model owner | Approves what CLEM learns |

## What is not part of the problem

Moving money, fraud detection, 13-week forecasting, netting, cover payments, a second currency, several AI agents, and
replacing the bank's payment or reconciliation system.

## Words to know

| Word | Meaning |
|---|---|
| Receipt | Money that should come in |
| Shortfall, gap | The cash that is missing for a payment |
| Booking date | The day on which the bank writes the entry |
| Value date | The day from which the money can be used |
| Held entry | A bank entry that does not count, because its date is not today or is not clear |
| Feed | The stream of reports from one bank |
| Unscheduled cash | Normal small movements that are not in the plan |
| Decision card | CLEM's advice for one problem, with costs and the decide-by time |
| Case | One problem, with its owner, clock, decisions and history |
