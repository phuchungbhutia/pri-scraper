#!/usr/bin/env python3
"""Single-command local CLI: ingest browser-scrape downloads -> clean -> build -> (optional) publish.

Flow:
  1. Move browser-runner downloads (accounts-*.csv, plan-*.html, profile-*.html,
     recexp-*.json) from ~/Downloads into data/raw/.
  2. Normalize voucher CSVs (accounts-{uid}-{fy}.csv) into the 18-column
     horizontal audit schema -> data/clean/clean-accounts-{uid}-{fy}.csv
     (two-pass VoucherID grouping; one row per payee for payments).
  3. Rebuild SQLite + dashboard JSON via scraper/build_database.py
     (which also joins vouchers to GPDP activities for the audit-flag
     reconciliation when voucher data exists).
  4. With --publish: git add data/ docs/data + commit + push.

Usage: python run_audit.py [--publish] [--skip-ingest]
Voucher CSVs come from scraper/browser_batch_runner.js run inside a
logged-in portal tab (voucherWiseReport.do is login-gated — see its header).
Without voucher CSVs this still rebuilds from the API-fetched raw data.
"""
import argparse
import csv
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOWNLOADS = Path.home() / "Downloads"
RAW_DIR = ROOT / "data" / "raw"
CLEAN_DIR = ROOT / "data" / "clean"

SCHEMA = ["UnitID", "FinancialYear", "Month", "Type", "VoucherID", "Date", "Scheme",
          "Particulars", "Receipt Head", "Received In", "Bank Account No",
          "Instrument Type", "Instrument No", "Receipt Amount",
          "Account Head", "Activity Code", "Mode of Payment",
          "Payee Name", "Payee Bank Details", "Payment Amount"]


def clean_txt(val):
    if not val:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"[\t\n\r]", " ", str(val))).strip()


def get_amt(val):
    m = re.search(r"(\d+\.\d+|\d+)", str(val).replace(",", ""))
    return float(m.group(1)) if m else 0.0


def ingest_downloads():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    moved = 0
    for pat in ["accounts-*.csv", "plan-*.html", "profile-*.html", "recexp-*.json"]:
        for fp in DOWNLOADS.glob(pat):
            shutil.move(str(fp), str(RAW_DIR / fp.name))
            moved += 1
            print(f"Moved: {fp.name}")
    if not moved:
        print("No new downloads found (continuing with existing data/raw/).")


def clean_accounts_file(infile: Path, outfile: Path):
    """Two-pass voucher normalization -> 18-column horizontal schema (per payee)."""
    # Pass 1 — group fragmented rows by VoucherID
    groups = {}
    with open(infile, newline="", encoding="utf-8", errors="ignore") as f:
        reader = csv.reader(f)
        try:
            next(reader)  # header: Month,Type,VoucherID,Data
        except StopIteration:
            return 0
        for row in reader:
            if len(row) < 4 or "Report generated" in "".join(row):
                continue
            vid = row[2].strip()
            if vid not in groups:
                groups[vid] = {"Month": row[0], "Type": row[1], "rows": []}
            groups[vid]["rows"].append([clean_txt(c) for c in row[3:]])

    m = re.search(r"accounts-([^-]+)-(\d{4}-\d{4})", infile.name)
    unit_id = m.group(1) if m else "Unknown"
    fin_year = m.group(2) if m else "2025-2026"

    final = []
    seen = set()

    def emit(rec):
        key = tuple(rec[c] for c in SCHEMA)
        if key not in seen:
            seen.add(key)
            final.append(rec)

    for vid, g in groups.items():
        v_type, mth = g["Type"], g["Month"]
        full = " ".join(" ".join(r) for r in g["rows"])

        dt_m = re.search(r"(\d{1,2}/\d{1,2}/\d{4})", full)
        dt = dt_m.group(1) if dt_m else ""
        sch = ""
        if "Scheme" in full:
            parts = re.split(r"Scheme/Own Resources|Scheme Name", full)
            if len(parts) > 1:
                sch = parts[1].split("Voucher")[0].replace(":", "").strip()
        particulars = ""
        if "Particulars" in full:
            particulars = (full.split("Particulars")[-1].split("Activity")[0]
                           .split("Attached")[0].replace(":", "").strip())

        def base():
            return {"UnitID": unit_id, "FinancialYear": fin_year, "Month": mth,
                    "Type": v_type, "VoucherID": vid, "Date": dt, "Scheme": sch,
                    "Particulars": particulars, "Receipt Head": "", "Received In": "",
                    "Bank Account No": "", "Instrument Type": "", "Instrument No": "",
                    "Receipt Amount": "", "Account Head": "", "Activity Code": "",
                    "Mode of Payment": "", "Payee Name": "", "Payee Bank Details": "",
                    "Payment Amount": ""}

        if v_type == "Payment":
            act_m = re.search(r"Activity Code\s*(\d+)", full) or re.search(r"\b(\d{7,10})\b", full)
            rec = base()
            rec["Activity Code"] = act_m.group(1) if act_m else ""
            for r in g["rows"]:
                r_txt = " ".join(r)
                if "Expenditure Heads" in r_txt:
                    rec["Account Head"] = r_txt.replace("Expenditure Heads", "").replace(":", "").strip()
            payees = False
            for r in g["rows"]:
                r_txt = " ".join(r)
                if any(x in r_txt for x in ["PFMS", "To Whom Paid", "Account No."]) and "Mode Of Payment" not in r_txt:
                    nm, bnk, amt = "Unknown", "", 0.0
                    for c in reversed(r):
                        v = get_amt(c)
                        if v > 0:
                            amt = v
                            break
                    if "Account No.:" in r_txt:
                        bnk = r_txt.split("Account No.:")[-1].strip()
                    if "PFMS" in r:
                        idx = r.index("PFMS")
                        nm = r[idx + 2] if len(r) > idx + 2 else "Check Details"
                    elif "To Whom Paid" in r:
                        idx = r.index("To Whom Paid")
                        nm = r[idx + 1] if len(r) > idx + 1 else "Check Details"
                    out = dict(rec)
                    out["Mode of Payment"] = "PFMS" if "PFMS" in r_txt else "Advice"
                    out["Payee Name"] = nm
                    out["Payee Bank Details"] = bnk
                    out["Payment Amount"] = amt
                    emit(out)
                    payees = True
            if not payees:
                out = dict(rec)
                out["Mode of Payment"] = "Direct"
                out["Payee Name"] = "Check Original"
                out["Payment Amount"] = get_amt(full.split("Amount")[-1]) if "Amount" in full else 0.0
                emit(out)
        else:  # Receipt branch
            rec = base()
            r_am = 0.0
            for r in g["rows"]:
                r_txt = " ".join(r)
                if any(x in r_txt for x in ["Expenditure Heads", "Receipt Heads"]):
                    rec["Receipt Head"] = (r_txt.replace("Expenditure Heads", "")
                                           .replace("Receipt Heads", "").replace(":", "").strip())
                if "Received In" in r_txt:
                    rec["Received In"] = r_txt.split(":")[-1].strip()
                if "Label.BankAcNo" in r_txt:
                    rec["Bank Account No"] = r_txt.split(":")[-1].strip()
                if "Voucher Type" in r_txt:
                    rec["Instrument Type"] = r_txt.split(":")[-1].strip()
                if "Cheque No" in r_txt:
                    rec["Instrument No"] = r_txt.split("No :")[-1].split("Date")[0].strip()
                for c in r:
                    r_am = max(r_am, get_amt(c))
            rec["Receipt Amount"] = r_am
            rec["Payee Name"] = "N/A"
            emit(rec)

    with open(outfile, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SCHEMA)
        w.writeheader()
        w.writerows(final)
    return len(final)


def git_publish():
    try:
        subprocess.run(["git", "add", "data/", "docs/data/"], cwd=ROOT, check=True)
        status = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                                capture_output=True, text=True)
        if not status.stdout.strip():
            print("Nothing new to publish.")
            return
        ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        subprocess.run(["git", "commit", "-m", f"chore(audit): update DB & dashboard ({ts})"],
                       cwd=ROOT, check=True)
        subprocess.run(["git", "push"], cwd=ROOT, check=True)
        print("Published updated audit database to GitHub.")
    except subprocess.CalledProcessError as e:
        print(f"Git publish skipped: {e}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--publish", action="store_true", help="git commit + push after build")
    ap.add_argument("--skip-ingest", action="store_true", help="skip Downloads ingest")
    args = ap.parse_args()

    if not args.skip_ingest:
        ingest_downloads()

    total = 0
    for raw in sorted(RAW_DIR.glob("accounts-*.csv")):
        n = clean_accounts_file(raw, CLEAN_DIR / f"clean-{raw.name}")
        total += n
        print(f"Cleaned {raw.name}: {n} rows")
    print(f"Voucher rows normalized: {total}")

    sys.path.insert(0, str(ROOT))
    from scraper import build_database
    build_database.main()

    if args.publish:
        git_publish()


if __name__ == "__main__":
    main()
