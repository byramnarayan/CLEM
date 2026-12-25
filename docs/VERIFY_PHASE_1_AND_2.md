# Check Phase 1 and Phase 2 from the screens

This guide shows what changed, where to see it, and how to check it yourself. Every step says what to do and what you must see.

- **PASS:** you see what the step says.
- **FAIL:** you see something else. Write down the step number and take a screenshot.

There are two parts:

| Part | Where | Changes data? | Time |
|---|---|---|---|
| **A. Look only** | Your real CLEM, <http://localhost:3000> | No | 5 minutes |
| **B. Full test** | A separate copy on this PC, <http://127.0.0.1:3100> | Only in the copy | 30 to 40 minutes |

**Why two parts?** Your real CLEM uses your Neon database. The full test loads files and moves the clock, so it must run in the copy.

## What changed

| | Before | Now | Checked in |
|---|---|---|---|
| **Phase 1** | A bank entry with an old date could mark a receipt as arrived, but the balance did not change | CLEM checks the date of every bank entry. Only money of today counts. The rest is held, with a reason | B1 to B7 |
| **Phase 2** | After you approved a fix for one payment, a second payment in the same case was blocked | Each payment has its own decision and result. Old cards cannot be approved. Money that nobody can see is "not confirmed" | B8 to B15 |
| **`layout.tsx`** | Browser extensions caused a warning in the browser console | The warning is ignored. No screen looks different | A5 |

## People and password

These are made-up demo users.

| Name in CLEM | Role | Used for |
|---|---|---|
| Sunita Rao | On-call senior | Loading files, answering questions, calling the lender |
| Tara Dsouza | Treasurer | Proposing |
| Chirag Patel | Checker | Approving |

- **Password in the copy (Part B):** `clem-demo` for all of them.
- **Password in your real CLEM (Part A):** the same, unless you set another one before the first start.
- To change person, use the name list at the top right. After you reload the page, choose **Sign out** there and sign in again.

---

## Part A: look only, on your real CLEM

Open <http://localhost:3000> and sign in. **Do not use Demo controls and do not load files here.**

| Step | Do this | PASS | If you do not see it |
|---|---|---|---|
| **A1** | Open **Exceptions**, then a case with "is late" | The panel **Payments in this case** has the columns Payment, Amount, Decision, Proposed by, Approved by and Result | There may be no case, or no payment at risk in it. This is not a FAIL. Use Part B |
| **A2** | Open **Bank feeds** | The page opens and lists three feeds. The tab **Entries** shows a number only when an entry needs an answer. Its button **Held** lists the held entries | No held entry today is normal |
| **A3** | Open **Cash position** | Three accounts, each with **Bank balance**, **Usable cash** and **Committed funding**. In this guide, the cash of an account is its usable cash | FAIL if the page shows an error |
| **A4** | Click **Demo controls**, only to look. Scroll to the end | With demo mode off: "Start the day again" works only in demo mode, and there is no button "The lender does not pay" | With demo mode on, both are there |
| **A5** | Press **F12**, open **Console**, press **F5** | No warning with the words "hydrated" or "hydration" about the `<html>` tag | Other messages, such as "React DevTools", are normal |

---

## Part B: full test in the separate copy

### Start the copy

It is ready on this PC: the code is in `G:\Virtusa\CLEM-phase-2` and its own database is in `G:\Virtusa\CLEM-check-db`. It never uses Neon. Demo mode is
on and the AI is off in this copy. Your real CLEM can stay open.

**1.** Open a PowerShell window and start the small local database:

```powershell
& "C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe" -D G:\Virtusa\CLEM-check-db -o "-p 5434 -h 127.0.0.1" -l G:\Virtusa\CLEM-check-db\server.log start
```

**2.** Make the test files. Do this on the same day as the test, because the dates must be right:

```powershell
powershell -ExecutionPolicy Bypass -File G:\Virtusa\CLEM-check-files\make-files.ps1
```

**3.** Start the backend. Leave this window open:

```powershell
cd G:\Virtusa\CLEM-phase-2\backend; uv run uvicorn app.main:app --port 8100
```

**4.** Open a second PowerShell window and start the frontend. Leave it open:

```powershell
cd G:\Virtusa\CLEM-phase-2\frontend; $env:BACKEND_URL="http://127.0.0.1:8100"; npm run dev -- --hostname 127.0.0.1 --port 3100
```

**5.** Open <http://127.0.0.1:3100>. Use this exact address. With `localhost:3100`, the browser would sign you out of your real CLEM.

### A new day

Several steps say **"new day"**. It means:

1. Open **Demo controls** and click **Start the day again**, at the end. It works at once and does not ask again. The clock shows 12:30.
2. Only if the step says "with the plan": as **Sunita**, open **Bank feeds**, tab **Load a file**. Under **Load your own data from CSV or Excel**, choose the file `1-plan.csv`, click
   **Check the file**, then **Load 4 new rows**. You see "Loaded. 4 new rows."

"Load a bank file" means: **Bank feeds**, the tab **Load a file**, the panel **Load a bank file**, choose the file, click **Read the file**. Leave "Format" and "Sent by" as they are.

All test files are in `G:\Virtusa\CLEM-check-files`.

### Phase 1: only the right money counts

**Start:** new day with the plan, as **Sunita**. Look at the account **USD Custody** on **Cash position**. It has **$12M**.

| Step | Do this | PASS |
|---|---|---|
| **B1. Money dated yesterday** | Load the bank file `2-credit-yesterday.xml` | "1 held". Click it. The list shows `EXT-1001`, +$5M, "The booking date is before today, so this may already be in the opening balance". On **Cash position**, USD Custody is still **$12M** and `EXT-1001` says **Waiting** |
| **B2. The corrected entry** | Load `3-credit-today.xml`. It is the same bank message, with today's date | The held entry is gone. USD Custody is **$17M** and `EXT-1001` says **Arrived 12:20**. The $5M counts once |
| **B3. Money for tomorrow** | Load `4-value-tomorrow.xml`, then `8-value-tomorrow-2.xml` | The tab **Entries**, button **Held**, shows two entries: "The money can only be used from its value date, which is later than today". USD Custody is still **$17M** |
| **B4. A CSV file with an old row** | Under **Load your own data**, choose **Bank movements that happened** and `6-old-row.csv`. Click **Check the file** | "1 mistake found. Nothing was loaded." It names row 3 and the column `date`. There is no button to load it |

**B5. "Is this money already in the opening balance?"** This continues the same day, so do not start a new day.

1. In **Demo controls**, click **17:00**. Then click **+15 min** 28 times, until the clock shows **00:00**. (Letting the clock run does not work here, because it stops at 19:00.)
2. Look at USD Custody on **Cash position**. It has **$11M**.
3. Open **Exceptions**, then "$700,000 was held until today and needs a check". **PASS:** you see the question, the opening balance and the amount, with three buttons.
4. Click **Not sure: keep it held**. **PASS:** the question stays, and USD Custody is still $11M. No message appears, but the tab **History** has a new line.
5. Click **No: add it once**. **PASS:** the case closes, and USD Custody is **$11.7M**.
6. Open the case about **$600,000** and click **Yes: never add it**. **PASS:** the case closes, and USD Custody is still **$11.7M**.

**B6. A payment out with no date.** New day with the plan.

1. Load `5-debit-no-date.xml`. **PASS:** the tab **Entries**, button **Held**, shows `CHECK-DEBIT`, −$400,000, "The booking date or the status is not known".
2. Open **Cash position**. **PASS:** USD Custody says "Cash may be too high by $400,000".
3. In **Demo controls**, click **13:30**. Open the case "$5M from Marlow Savings is late". **PASS:** on the card, "Wait and accept the risk" says "Not available. A held debit of $400,000 must be checked first."

**B7. Known limit, not a FAIL.** An entry from yesterday, or without a date, has no button to release it. You can only load it again with a right date, as in B2.

### Phase 2: a safe decision for every payment

**Start:** new day with the plan.

**B8. The first payment**

1. In **Demo controls**, click **13:15**. Open "$5M from Marlow Savings is late". **PASS:** the card says **Wait. Decide by 13:30**.
2. Click **13:30**. **PASS:** the card says **Borrow $2M**, for the payment `EXT-2001`.
3. Change to **Tara** and click **Send for approval**. **PASS:** "Waiting for approval", and Tara has no Approve button.
4. Change to **Chirag** and click **Approve**. **PASS:** in **Payments in this case**, `EXT-2001` shows Borrow $2M, "Funding on its way", Tara Dsouza and Chirag Patel.

**B9. The second payment, in the same case.** This was blocked before Phase 2.

1. Look at the same page. **PASS:** there is a second row, `EXT-2002`, with "No decision yet". The card now says there is a gap of **$3M** and shows "Approved funding on its way: $2M. Cash that the
   bank confirmed: $12M."
2. As **Tara**, click **Send for approval**. As **Chirag**, click **Approve**. **PASS:** both rows have their own decision, Borrow $2M and Borrow $3M.

**B10. The results**

1. In **Demo controls**, click **14:00**. **PASS:** `EXT-2001` says **Paid** and `EXT-2002` says **Not known yet**.
2. Click **15:00**. **PASS:** both say **Paid**, and "What really happened" shows the cost: $294 and $442.
3. As **Tara**, click **Close the case**. **PASS:** the case is closed.

**B11. An old proposal cannot be approved.** New day, without the plan.

1. Click **14:00**. Open "$6M from Kestrel Bank is late". As **Tara**, click **Send for approval**.
2. Change to **Chirag**. The **Approve** button is there. Do not click it.
3. In **Demo controls**, click **Send $4M of the $6M**, then **+1 min**.
4. **PASS:** the proposal says **Out of date**, the text explains what changed, and the Approve button is gone.

**B12. The message for an old card (optional, needs Chrome or Edge tools).** Pages refresh by themselves, so you must stop that first.

1. New day with the plan. Click **13:30**. As **Tara**, open the case "$5M from Marlow Savings is late" and click **Send for approval**. Change to **Chirag**.
2. Press **F12**, open **Network**, and reload the page. Right-click the line named **live** and choose the entry to **block this request URL**. Keep the tools open and reload again.
3. Open a **private window** at the same address. Sign in as **Sunita** and load the bank file `7-part-credit.xml`. It brings $1M of the missing $5M.
4. Go back to Chirag's window. It still shows "Borrow $2M". Click **Approve**.
5. **PASS:** "The card has changed. Please read the new card first. Nothing was saved. The card now shows a gap of $1M." The card now says Borrow $1M.
6. Remove the block in the **Network** tools again.

**B13. A double click makes one decision.** New day with the plan. Click **13:30** and open "$5M from Marlow Savings is late". As **Tara**, double-click **Send for approval**.

- **PASS:** there is only **one** proposal in the panel **Decision**.
- **Known fault in the words:** you may also see "A proposal is already waiting for approval. Nothing was saved." The first click **was** saved. Only the second one was refused.

**B14. Approved money that nobody can see.** New day, without the plan.

1. Click **14:00**. Open "$6M from Kestrel Bank is late". **Tara** proposes and **Chirag** approves **Borrow $3M**.
2. In **Demo controls**, click **Break the Meridian feed**, then **+15 min**, then **+5 min**. The clock shows 14:20.
3. **PASS:** the panel **Funding not confirmed** says "It is not cash yet, and it cannot be borrowed again". The owner is now Sunita Rao.
4. Change to **Sunita**. Choose **The lender did not pay**, write a name and a reason, and click **Save the answer**.
5. **PASS:** the decision says "the funding did not arrive", the card says **Borrow $3M** again, and the tab **History** has the name and the reason.

**B15. "The lender does not pay", and demo mode**

1. New day. Click **14:00**. **Tara** proposes and **Chirag** approves, as in B14.
2. In **Demo controls**, click **The lender does not pay**, then **+15 min**, **+5 min** and **+1 min**. The clock shows 14:21.
3. **PASS:** the decision says "Funding did not arrive", and the card says Borrow $3M again.
4. Now turn demo mode off. In the backend window press **Ctrl+C**, then run:

   ```powershell
   $env:DEMO_MODE="false"; uv run uvicorn app.main:app --port 8100
   ```

5. Reload the page and open **Demo controls**. **PASS:** "Start the day again" works only in demo mode, and the button "The lender does not pay" is gone.
6. Turn it on again: press **Ctrl+C**, then run:

   ```powershell
   Remove-Item Env:DEMO_MODE; uv run uvicorn app.main:app --port 8100
   ```

### Stop the copy

Press **Ctrl+C** in both windows. Then stop the small database:

```powershell
& "C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe" -D G:\Virtusa\CLEM-check-db -m fast stop
```

---

## What was tried before you got this guide

Tried on 2026-12-25 in the copy, with the code of commit `911cc54`.

| Steps | How it was tried |
|---|---|
| B1 to B11, B14, B15 | In the browser, on the real screens. All passed |
| B12 | In the browser, with live updates turned off in another way. The message and the gap were right. **The clicks in the F12 tools were not tried**, and their names can differ in your browser |
| B13 | In the browser. One proposal was saved, with the confusing message described there |
| A1 to A4 | The same screens were seen in the copy. **Your real CLEM was not opened**, so its data was not looked at |
| A5 | No warning in the copy. The test browser has no extensions, so **only your own browser can prove this one** |

The database lock of Phase 2 has no screen. The automatic tests check it (`backend/tests/flows/test_one_change.py` and `backend/tests/flows/test_two_backends.py`).

## The test files

`make-files.ps1` writes the eight files with the right dates. If the file is lost, save this text as `G:\Virtusa\CLEM-check-files\make-files.ps1`:

```powershell
$dir = "G:\Virtusa\CLEM-check-files"
New-Item -ItemType Directory -Force $dir | Out-Null
$today = Get-Date -Format "yyyy-MM-dd"
$yesterday = (Get-Date).AddDays(-1).ToString("yyyy-MM-dd")
$tomorrow = (Get-Date).AddDays(1).ToString("yyyy-MM-dd")

function Save-CheckFile($name, $text) { Set-Content -Path "$dir\$name" -Value $text -Encoding ascii }
function New-BankFile($number, $reference, $amount, $side, $bookingDate, $valueDate) {
@"
<Document>
  <BkToCstmrDbtCdtNtfctn><Ntfctn>
    <Id>$number</Id>
    <Acct><Id><Othr><Id>CUSTODY-USD-1</Id></Othr></Id></Acct>
    <Ntry>
      <NtryRef>$reference</NtryRef>
      <Amt Ccy="USD">$amount</Amt>
      <CdtDbtInd>$side</CdtDbtInd>
      <Sts><Cd>BOOK</Cd></Sts>
      $bookingDate
      $valueDate
    </Ntry>
  </Ntfctn></BkToCstmrDbtCdtNtfctn>
</Document>
"@
}

Save-CheckFile "1-plan.csv" @"
reference,account,counterparty,direction,kind,amount,currency,date,time,fixed_deadline,late_charge
EXT-1001,CUSTODY-USD-1,Marlow Savings,in,Trade settlement,5000000.00,USD,$today,12:45,no,
EXT-2001,CUSTODY-USD-1,Oakhurst Bank,out,Clearing payment,14000000.00,USD,$today,14:00,yes,
EXT-2002,CUSTODY-USD-1,Fenwick Trust,out,Clearing payment,3000000.00,USD,$today,15:00,yes,
EXT-1002,CUSTODY-USD-1,Fenwick Trust,in,Trade settlement,11000000.00,USD,$today,15:30,no,
"@
Save-CheckFile "2-credit-yesterday.xml" (New-BankFile "CHECK-1" "EXT-1001" "5000000.00" "CRDT" "<BookgDt><DtTm>${yesterday}T12:00:00+05:30</DtTm></BookgDt>" "")
Save-CheckFile "3-credit-today.xml" (New-BankFile "CHECK-1" "EXT-1001" "5000000.00" "CRDT" "<BookgDt><DtTm>${today}T12:20:00+05:30</DtTm></BookgDt>" "")
Save-CheckFile "4-value-tomorrow.xml" (New-BankFile "CHECK-2" "CHECK-TOMORROW" "700000.00" "CRDT" "<BookgDt><DtTm>${today}T12:20:00+05:30</DtTm></BookgDt>" "<ValDt><Dt>$tomorrow</Dt></ValDt>")
Save-CheckFile "5-debit-no-date.xml" (New-BankFile "CHECK-3" "CHECK-DEBIT" "400000.00" "DBIT" "" "")
Save-CheckFile "6-old-row.csv" @"
bank_reference,reference,account,counterparty,direction,amount,currency,date,time
BNK-9001,CHECK-A,CUSTODY-USD-1,Aldgate Bank,in,90000.00,USD,$today,12:10
BNK-9002,CHECK-B,CUSTODY-USD-1,Aldgate Bank,in,80000.00,USD,$yesterday,12:10
"@
Save-CheckFile "7-part-credit.xml" (New-BankFile "CHECK-4" "EXT-1001" "1000000.00" "CRDT" "<BookgDt><DtTm>${today}T12:20:00+05:30</DtTm></BookgDt>" "")
Save-CheckFile "8-value-tomorrow-2.xml" (New-BankFile "CHECK-5" "CHECK-TOMORROW-2" "600000.00" "CRDT" "<BookgDt><DtTm>${today}T12:20:00+05:30</DtTm></BookgDt>" "<ValDt><Dt>$tomorrow</Dt></ValDt>")
Get-ChildItem $dir -Exclude *.ps1 | Select-Object Name, Length
```
