"""
File:    app/api/v1/facts/services/readers/upload/sample_pack.py
Feature: Read bank data and match feeds (1, 2)
Purpose: One zip with every file that is needed to bring a new bank and account to CLEM. Everything in it is made up.
"""
import io
import zipfile
from datetime import datetime, timedelta

from app.api.v1.facts.services.entry_check import business_date
from app.api.v1.facts.services.readers.upload.columns import USES
from app.api.v1.facts.services.readers.upload.samples import NEW_ACCOUNT, NEW_BANK, as_csv, sample
from app.core.clock import zone
from app.models import Account, Calendar

STEPS = f"""CLEM sample pack. Everything in it is made up. The dates fit the CLEM clock at the time of the download.

Number format of every file: 1,234.56. Load the files on Bank feeds, Load your own data.

 1_banks.csv            A new bank, {NEW_BANK}.
 2_aliases.csv          Other names: LAKESIDE BK and KESTREL BK.
 3_accounts.csv         A new account, {NEW_ACCOUNT}, with an opening balance.
    Now a senior approves all three in Settings, Banks and accounts. The person who loaded them cannot do that.
 4_past_delays.csv      30 past receipts of the new bank. Its chances then say: real history, 30 cases.
 5_past_unplanned.csv   10 past days of unplanned cash, for the forecast of the new account.
 6_plan_two_mistakes.csv  5 rows. 3 load. 2 wait in quarantine, and the account says: data incomplete (2).
 7_plan_corrected.csv   The same rows, corrected. The quarantine is empty again.
 8_movements.csv        One row says KESTREL BK, and it matches. One row has a bank that nobody knows, and a person
                        must look at it. It does not count before that.
 9_account_us_hours.csv An account with the business day of the US dollar payment system.
"""


def sample_pack(now: datetime, calendars: dict[str, Calendar]) -> bytes:
    here = now.astimezone(zone())

    def at(minutes: int) -> str:
        moment = here + timedelta(minutes=minutes)
        return moment.strftime("%H:%M") if moment.date() == here.date() else "23:59" if minutes > 0 else "00:00"

    base = {"account": NEW_ACCOUNT, "currency": "USD", "date": here.date().isoformat()}
    receipt = base | {"direction": "in", "kind": "Trade settlement"}
    payment = base | {"direction": "out", "kind": "FX settlement"}
    good = [
        receipt | {"reference": "LKS-9001", "counterparty": "LAKESIDE BK", "amount": "2000000.00", "time": at(30)},
        receipt | {"reference": "KST-9002", "counterparty": "Kestrel Bank", "amount": "300000.00", "time": at(60)},
        payment | {"reference": "OUT-9003", "counterparty": "Oakhurst Bank", "amount": "1500000.00", "time": at(240),
                   "fixed_deadline": "yes"}]
    wrong = [
        receipt | {"reference": "NEW-9004", "counterparty": "Nowhere Bank", "amount": "50000.00", "time": at(90)},
        payment | {"reference": "OUT-9005", "counterparty": "Aldgate Bank", "amount": "12.50O", "time": at(240),
                   "late_charge": "100"}]
    right = [wrong[0] | {"counterparty": NEW_BANK}, wrong[1] | {"amount": "12500.00"}]
    moved = [
        base | {"bank_reference": "LKB-1", "reference": "KST-9002", "counterparty": "KESTREL BK", "direction": "in",
                "amount": "300000.00", "time": at(-2)},
        base | {"bank_reference": "LKB-2", "reference": "WHO-77", "counterparty": "Nobody Knows Bank",
                "direction": "in", "amount": "45000.00", "time": at(-1)}]
    us_hours = {"code": "US-HOURS-USD-1", "name": "USD in US hours", "bank": NEW_BANK, "currency": "USD",
                "opening_balance": 750000, "minimum_balance": 0, "permitted_use": USES[1], "calendar": "US",
                "opening_balance_date": business_date(Account(calendar=calendars.get("US")), now)}
    files = {
        "0_READ_ME.txt": STEPS.encode(),
        "1_banks.csv": sample("banks", "csv", now), "2_aliases.csv": sample("aliases", "csv", now),
        "3_accounts.csv": sample("accounts", "csv", now), "4_past_delays.csv": sample("past_delays", "csv", now),
        "5_past_unplanned.csv": sample("past_unplanned", "csv", now),
        "6_plan_two_mistakes.csv": as_csv("expected_flows", good + wrong),
        "7_plan_corrected.csv": as_csv("expected_flows", good + right),
        "8_movements.csv": as_csv("bank_movements", moved),
        "9_account_us_hours.csv": as_csv("accounts", [us_hours])}
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as pack:
        for name, data in files.items():
            pack.writestr(name, data)
    return packed.getvalue()
