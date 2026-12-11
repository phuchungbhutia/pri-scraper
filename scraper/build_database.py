#!/usr/bin/env python3
"""Build the unified Sikkim PRI database + dashboard JSON from raw fetches.

Inputs (data/raw/):
  recexp-*.json        receipt & expenditure (GP/ZP level, per FY & scheme)
  plan-{code}-{fy}.html  GPDP approved-plan pages
  profile-{code}.html  GP profile pages

Outputs:
  data/audit_db.sqlite                 consolidated SQLite (accounts, plans,
                                        activities, profiles, reconciliation)
  data/clean/*.csv                     standardized CSVs (accounts, plans,
                                        activities, profiles, reconciliation)
  docs/data/*.json                     dashboard partitions (accounts, plans,
                                        activities, profiles, reconciliation,
                                        summary, meta)

Reconciliation (honest scope): planned outlay (GPDP plan tables) vs actual
payments (receipt/expenditure API) at GP x FY level, and at GP x FY x scheme
level for schemes present on both sides (XV Finance Commission). The portal
does not publish voucher-level expenditure by Activity Code, so activities
are reported as planned-only with indicative costs.
"""
import csv
import glob
import json
import os
import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone

from bs4 import BeautifulSoup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
CLEAN = os.path.join(ROOT, "data", "clean")
DOCDATA = os.path.join(ROOT, "docs", "data")
SCHEME_NAMES = {"3287": "XV Finance Commission", "3744": "Scheme 3744"}


def num(x):
    if x is None:
        return 0.0
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).replace(",", "").strip()
    try:
        return float(s) if s else 0.0
    except ValueError:
        return 0.0


def clean_text(s):
    return " ".join(str(s or "").split())


def load_units():
    units = {}
    with open(os.path.join(ROOT, "config", "units.csv"), newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            units[r["unit_id"].strip()] = {
                "unit_name": r["unit_name"].strip(),
                "unit_type": r["unit_type"].strip().upper(),
                "district": r["district"].strip(),
            }
    return units


# ---------------------------------------------------------------- accounts
def parse_recexp(units):
    rows = []
    for path in sorted(glob.glob(os.path.join(RAW, "recexp-*.json"))):
        name = os.path.basename(path)
        m = re.match(r"recexp-(zp|\d+)-(\d{4}-\d{4})-(\d+)\.json", name)
        if not m:
            continue
        scope, fy, scode = m.group(1), m.group(2), m.group(3)
        try:
            data = json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
        for it in data:
            if scope == "zp":
                uid = str(it.get("lBCode", ""))
                utype, uname = "ZP", it.get("localBodyNameEnglish", "")
                district = uname.replace(" District", "")
            else:
                # recExpVpNew payloads name the GP fields bpCode/bpName (portal quirk)
                uid = str(it.get("gpCode") or it.get("bpCode") or it.get("lBCode") or "")
                utype = "GP"
                uname = it.get("gpName") or it.get("bpName") or it.get("localBodyNameEnglish") or ""
                district = units.get(uid, {}).get("district", "")
                if not uname and uid in units:
                    uname = units[uid]["unit_name"]
            if not uid:
                continue
            rows.append({
                "unit_id": uid, "unit_name": uname or units.get(uid, {}).get("unit_name", ""),
                "unit_type": utype, "district": district,
                "fin_year": fy, "scheme_code": scode,
                "scheme_name": it.get("schemeName") or SCHEME_NAMES.get(scode, scode),
                "untied_ob": num(it.get("untiedOb")), "untied_receipt_direct": num(it.get("untiedReceiptDirect")),
                "untied_receipt_auto": num(it.get("untiedReceiptAuto")), "untied_payment": num(it.get("untiedPaymentAmount")),
                "untied_ub": num(it.get("untiedUb")),
                "tied_ob": num(it.get("tiedOb")), "tied_receipt_direct": num(it.get("tiedReceiptDirect")),
                "tied_receipt_auto": num(it.get("tiedReceiptAuto")), "tied_payment": num(it.get("tiedPaymentAmount")),
                "tied_ub": num(it.get("tiedUb")),
                "tot_ob": num(it.get("totOb")), "tot_receipt_direct": num(it.get("totReceiptDirect")),
                "tot_receipt_auto": num(it.get("totReceiptAuto")), "tot_payment": num(it.get("totPaymentAmount")),
                # recExpVpNew omits totUb; derive closing balance when absent
                "tot_ub": num(it["totUb"]) if it.get("totUb") is not None else
                          num(it.get("totOb")) + num(it.get("totReceiptDirect"))
                          + num(it.get("totReceiptAuto")) - num(it.get("totPaymentAmount")),
            })
    return rows


# ------------------------------------------------------------------- plans
def table_rows(table):
    out = []
    for tr in table.find_all("tr"):
        cells = [clean_text(c.get_text()) for c in tr.find_all(["th", "td"])]
        # expand colspan so positional mapping stays stable
        raw_cells = tr.find_all(["th", "td"])
        expanded = []
        for c in raw_cells:
            span = int(c.get("colspan", 1) or 1)
            expanded.append(clean_text(c.get_text()))
            expanded.extend([""] * (span - 1))
        out.append(expanded if any(expanded) else cells)
    return [r for r in out if any(r)]


def is_num_row(row):
    return row and re.fullmatch(r"\d+", row[0].strip()) is not None


def parse_plan_html(path, uid, fy):
    soup = BeautifulSoup(open(path, encoding="utf-8").read(), "html.parser")
    tables = soup.find_all("table")
    result = {"unit_id": uid, "fin_year": fy, "identity": {}, "totals": {},
              "sectors": [], "schemes": [], "activities": []}
    if len(tables) < 1:
        return result
    rows0 = table_rows(tables[0])
    if len(rows0) >= 2 and len(rows0[0]) >= 5:
        vals = rows0[1]
        result["identity"] = {
            "plan_year": vals[0], "state": vals[1], "district": vals[2],
            "block": vals[3], "gp_name": vals[4],
        }
    if len(tables) >= 4:
        # table1: allotted vs planned totals — numeric block is
        # [AllotTied SC,ST,Gen,Tot, AllotUntied SC,ST,Gen,Tot,
        #  PlanTied SC,ST,Gen,Tot, PlanUntied SC,ST,Gen,Tot]; totals at 3/7/11/15
        for row in table_rows(tables[1]):
            nums = [c for c in row if re.fullmatch(r"-?[\d,]+(\.\d+)?", c or "")]
            if len(nums) >= 16:
                result["totals"] = {
                    "allotted_tied": num(nums[3]), "allotted_untied": num(nums[7]),
                    "planned_tied": num(nums[11]), "planned_untied": num(nums[15]),
                }
            elif len(nums) >= 4 and not result["totals"]:
                result["totals"] = {
                    "allotted_tied": num(nums[0]), "allotted_untied": num(nums[1]),
                    "planned_tied": num(nums[2]), "planned_untied": num(nums[3]),
                }
        # table2: sector-wise planned outlay (data rows start with S.No.)
        for row in table_rows(tables[2]):
            if is_num_row(row) and len(row) >= 3:
                nums = [num(c) for c in row[2:] if c != ""]
                result["sectors"].append({
                    "sector": row[1],
                    "tied_total": nums[3] if len(nums) > 3 else 0.0,
                    "untied_total": nums[7] if len(nums) > 7 else 0.0,
                    "total": (nums[3] if len(nums) > 3 else 0.0) + (nums[7] if len(nums) > 7 else 0.0),
                })
        # table3: scheme-wise allotted/planned (Tied/Untied x SC/ST/Gen/Total)
        for row in table_rows(tables[3]):
            if is_num_row(row) and len(row) >= 11:
                n = [num(c) for c in row[3:]]
                # n: [AllotTied SC,ST,Gen,Tot, AllotUntied SC,ST,Gen,Tot,
                #     PlanTied SC,ST,Gen,Tot, PlanUntied SC,ST,Gen,Tot] (pad short)
                n += [0.0] * (16 - len(n))
                result["schemes"].append({
                    "scheme_name": row[1], "component": row[2],
                    "allotted_tied": n[3], "allotted_untied": n[7],
                    "planned_tied": n[11], "planned_untied": n[15],
                    "planned_total": n[11] + n[15],
                })
    # activity tables (any table whose header has Activity Code)
    for tb in tables:
        rows = table_rows(tb)
        if not rows or not any("activity code" in c.lower() for c in rows[0]):
            continue
        headers = [h.lower() for h in rows[0]]
        def col(name, default=""):
            return headers.index(name) if name in headers else -1
        ci = {"theme": col("theme name"), "code": col("activity code"),
              "name": col("activity name"), "desc": col("activity description"),
              "for": col("activity for"), "sector": col("sector"),
              "cost": col("total indicative cost"), "loc": col("location of asset")}
        for row in rows[1:]:
            if not is_num_row(row):
                continue
            def g(i):
                return row[i] if 0 <= i < len(row) else ""
            result["activities"].append({
                "unit_id": uid, "fin_year": fy,
                "theme": g(ci["theme"]), "activity_code": g(ci["code"]),
                "activity_name": g(ci["name"]), "description": g(ci["desc"]),
                "activity_for": g(ci["for"]), "sector": g(ci["sector"]),
                "indicative_cost": num(g(ci["cost"])) if ci["cost"] >= 0 else 0.0,
                "location": g(ci["loc"]),
            })
    return result


# ---------------------------------------------------------------- profiles
def parse_profile_html(path, uid):
    soup = BeautifulSoup(open(path, encoding="utf-8").read(), "html.parser")
    tables_out = []
    for tb in soup.find_all("table"):
        rows = table_rows(tb)
        if not rows:
            continue
        title = rows[0][0] if rows[0] else ""
        kv = [[r[0], r[1]] for r in rows[1:] if len(r) >= 2 and r[0]]
        if title and kv:
            tables_out.append({"Headers": [title, ""], "Rows": kv})
    flat = {}
    def find(section_words, label_words):
        for t in tables_out:
            if any(w in t["Headers"][0] for w in section_words):
                for k, v in t["Rows"]:
                    if any(lw.lower() in k.lower() for lw in label_words):
                        return v
        return ""
    flat["sarpanch_name"] = find(["Sarpanch", "President"], ["name"])
    flat["sarpanch_mobile"] = find(["Sarpanch", "President"], ["mobile"])
    flat["secretary_name"] = find(["Secretary", "Officer"], ["name"])
    flat["secretary_mobile"] = find(["Secretary", "Officer"], ["mobile"])
    flat["office_email"] = find(["Office"], ["email"])
    flat["office_phone"] = find(["Office"], ["phone"])
    flat["pincode"] = find(["Office"], ["pin code"])
    flat["website"] = find(["Office"], ["website"])
    return {"unit_id": uid, "tables": tables_out, **flat}


# ---------------------------------------------------------------- vouchers
VOUCHER_FIELDS = ["UnitID", "FinancialYear", "Month", "Type", "VoucherID", "Date",
                  "Scheme", "Particulars", "Receipt Head", "Received In",
                  "Bank Account No", "Instrument Type", "Instrument No",
                  "Receipt Amount", "Account Head", "Activity Code",
                  "Mode of Payment", "Payee Name", "Payee Bank Details",
                  "Payment Amount"]


def parse_vouchers():
    """18-column voucher rows from browser-scrape cleanups (run_audit.py output).

    Present only when voucher CSVs were scraped in a logged-in portal session;
    returns [] otherwise (the API pipeline needs no vouchers)."""
    rows = []
    for path in sorted(glob.glob(os.path.join(CLEAN, "clean-accounts-*.csv"))):
        m = re.search(r"clean-accounts-([^-]+)-(\d{4}-\d{4})", os.path.basename(path))
        with open(path, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                uid = (r.get("UnitID") or (m.group(1) if m else "")).strip()
                fy = (r.get("FinancialYear") or (m.group(2) if m else "")).strip()
                if not uid:
                    continue
                rows.append({
                    "unit_id": uid, "fin_year": fy,
                    "month": r.get("Month", ""), "type": r.get("Type", ""),
                    "voucher_id": r.get("VoucherID", ""), "date": r.get("Date", ""),
                    "scheme": r.get("Scheme", ""), "particulars": r.get("Particulars", ""),
                    "receipt_head": r.get("Receipt Head", ""),
                    "receipt_amount": num(r.get("Receipt Amount")),
                    "account_head": r.get("Account Head", ""),
                    "activity_code": (r.get("Activity Code") or "").strip().removesuffix(".0"),
                    "mode": r.get("Mode of Payment", ""),
                    "payee_name": r.get("Payee Name", ""),
                    "payee_bank": r.get("Payee Bank Details", ""),
                    "payment_amount": num(r.get("Payment Amount")),
                })
    return rows


def activity_reconcile(activities, vouchers):
    """Join GPDP activities (sanctioned = published indicative cost) with voucher
    payments by Activity Code and assign audit observations.

    Statuses (adapted to portal reality — 98% of activities publish no cost):
      No voucher feed | Excess Expenditure | Paid — no sanctioned cost published
      Unutilized (0% Spent) | Within Sanctioned Limit | No cost / no payment recorded
    Voucher payments with codes absent from the plan join as
    'Unplanned / Missing in GPDP'."""
    paid = defaultdict(float)
    vcount = defaultdict(int)
    sample_part = {}
    for v in vouchers:
        if v["type"] != "Payment" or not v["activity_code"]:
            continue
        key = (v["unit_id"], v["fin_year"], v["activity_code"])
        paid[key] += v["payment_amount"]
        vcount[key] += 1
        sample_part.setdefault(key, v["particulars"])

    has_feed = len(vouchers) > 0
    out = []
    seen = set()
    for a in activities:
        key = (a["unit_id"], a["fin_year"], a["activity_code"])
        seen.add(key)
        sanctioned = a["indicative_cost"]
        actual = paid.get(key, 0.0) if has_feed else None
        if not has_feed:
            status = "No voucher feed"
        elif sanctioned > 0 and actual > sanctioned:
            status = "Excess Expenditure"
        elif sanctioned == 0 and actual > 0:
            status = "Paid — no sanctioned cost published"
        elif sanctioned > 0 and actual == 0:
            status = "Unutilized (0% Spent)"
        elif actual and actual > 0:
            status = "Within Sanctioned Limit"
        else:
            status = "No cost / no payment recorded"
        out.append({
            "unit_id": a["unit_id"], "fin_year": a["fin_year"],
            "activity_code": a["activity_code"], "activity_name": a["activity_name"],
            "sector": a["sector"], "theme": a["theme"],
            "sanctioned_cost": sanctioned, "actual_paid": actual,
            "variance": (sanctioned - actual) if actual is not None else None,
            "voucher_count": vcount.get(key, 0) if has_feed else 0,
            "audit_status": status,
        })
    if has_feed:
        for key, amt in paid.items():
            if key in seen:
                continue
            uid, fy, code = key
            out.append({
                "unit_id": uid, "fin_year": fy, "activity_code": code,
                "activity_name": sample_part.get(key, "") or "(from voucher particulars)",
                "sector": "", "theme": "",
                "sanctioned_cost": 0.0, "actual_paid": amt,
                "variance": -amt, "voucher_count": vcount[key],
                "audit_status": "Unplanned / Missing in GPDP",
            })
    return out


# ------------------------------------------------------------- reconcile
def reconcile(accounts, plans):
    acc = defaultdict(float)          # (uid, fy) -> payment (all components)
    acc_comp = defaultdict(float)     # (uid, fy, scheme, tied|untied) -> payment
    for a in accounts:
        acc[(a["unit_id"], a["fin_year"])] += a["tot_payment"]
        acc_comp[(a["unit_id"], a["fin_year"], a["scheme_name"], "tied")] += a["tied_payment"]
        acc_comp[(a["unit_id"], a["fin_year"], a["scheme_name"], "untied")] += a["untied_payment"]

    def component_class(comp_name):
        c = (comp_name or "").lower()
        if "untied" in c or "basic" in c:
            return "untied"
        if "tied" in c:
            return "tied"
        return ""

    out = []
    for p in plans:
        planned = p["totals"].get("planned_tied", 0.0) + p["totals"].get("planned_untied", 0.0)
        paid = acc.get((p["unit_id"], p["fin_year"]), 0.0)
        scheme_rows = []
        for s in p["schemes"]:
            cls = component_class(s["component"])
            cpaid = acc_comp.get((p["unit_id"], p["fin_year"], s["scheme_name"], cls)) if cls else None
            scheme_rows.append({**s, "component_class": cls, "paid": cpaid})
        out.append({
            "unit_id": p["unit_id"], "fin_year": p["fin_year"],
            "planned_total": planned, "paid_total": paid,
            "balance_planned_minus_paid": planned - paid,
            "utilisation_pct": round(100.0 * paid / planned, 2) if planned > 0 else None,
            "scheme_rows": scheme_rows,
        })
    return out


# ---------------------------------------------------------------- outputs
def write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def write_sqlite(accounts, plans, activities, profiles, recon, vouchers=None,
                 activity_recon=None, ao_status=None, ao_obs=None):
    os.makedirs(os.path.dirname(os.path.join(ROOT, "data", "audit_db.sqlite")), exist_ok=True)
    dbpath = os.path.join(ROOT, "data", "audit_db.sqlite")
    if os.path.exists(dbpath):
        os.remove(dbpath)
    conn = sqlite3.connect(dbpath)
    def dump(table, rows, fields):
        if not rows:
            cols = ", ".join(f'"{f}" TEXT' for f in fields)
            conn.execute(f'CREATE TABLE "{table}" ({cols})')
            return
        cols = ", ".join(f'"{f}"' for f in fields)
        ph = ",".join("?" * len(fields))
        conn.execute(f'CREATE TABLE "{table}" ({cols})')
        conn.executemany(f'INSERT INTO "{table}" ({cols}) VALUES ({ph})',
                         [[r.get(f) for f in fields] for r in rows])
    dump("accounts", accounts, list(accounts[0].keys()) if accounts else [])
    plan_rows = [{
        "unit_id": p["unit_id"], "fin_year": p["fin_year"],
        "gp_name": p["identity"].get("gp_name", ""), "district": p["identity"].get("district", ""),
        **p["totals"],
    } for p in plans]
    dump("plans", plan_rows, ["unit_id", "fin_year", "gp_name", "district",
                              "allotted_tied", "allotted_untied", "planned_tied", "planned_untied"])
    dump("activities", activities, list(activities[0].keys()) if activities else
         ["unit_id", "fin_year", "theme", "activity_code", "activity_name", "description",
          "activity_for", "sector", "indicative_cost", "location"])
    prof_rows = [{k: v for k, v in p.items() if k != "tables"} for p in profiles]
    dump("profiles", prof_rows, list(prof_rows[0].keys()) if prof_rows else ["unit_id"])
    dump("reconciliation", recon, ["unit_id", "fin_year", "planned_total", "paid_total",
                                   "balance_planned_minus_paid", "utilisation_pct"])
    if vouchers:
        dump("vouchers", vouchers, list(vouchers[0].keys()))
    if activity_recon:
        dump("activity_reconciliation", activity_recon, list(activity_recon[0].keys()))
    if ao_status:
        dump("auditonline_status", ao_status, list(ao_status[0].keys()))
    if ao_obs:
        dump("auditonline_observations", ao_obs, list(ao_obs[0].keys()))
    conn.commit(); conn.close()
    return dbpath


AO_RAW = os.path.join(RAW, "auditonline")
# AuditOnline drill-down types -> (dataset label, rows are per-unit?)
AO_TYPES = {
    "Audited": "audited",
    "PendingAudit": "pending",
    "ObsInReport": "observation",
    "MajorObs": "observation",
    "HighRisk": "observation",
    "ModerateRisk": "observation",
    "LowRisk": "observation",
    "ZeroParas": "observation",
    "FistReportResponse": "response",
    "AuditorReviewResponse": "response",
    "SettlementReport": "settlement",
    "ActionImplemented": "settlement",
}


def parse_auditonline(units):
    """Read data/raw/auditonline/<fy>/<district>/<Type>.json drill-downs.

    Returns per-unit-year status rows plus observation detail rows. The files
    come from scraper/fetch_auditonline.py (public citizen drill-down JSON,
    fetched with a plain warmed requests session) or from the in-browser
    scraper. Empty bodies are stored as [] so "no rows" is distinguishable
    from "not fetched"."""
    status = {}   # (unit_id, fy) -> row
    obs = []      # observation detail rows
    if not os.path.isdir(AO_RAW):
        return [], []
    for path in sorted(glob.glob(os.path.join(AO_RAW, "*", "*", "*.json"))):
        parts = os.path.relpath(path, AO_RAW).split(os.sep)
        if len(parts) != 3:
            continue
        fy, district, fname = parts[0], parts[1], parts[2]
        typ = os.path.splitext(fname)[0]
        if typ not in AO_TYPES and not (district == "zp" and typ == "audit_reports"):
            continue
        try:
            rows = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(rows, list):
            continue
        if district == "zp" and typ == "audit_reports":
            # Zilla Panchayat audit-report register: one row per ZP whose audit
            # report was generated (audit period, schedule dates, schemes).
            zp_units = {uid: u for uid, u in units.items() if u.get("unit_type") == "ZP"}
            seen = set()
            for r in rows:
                uid = str(r.get("code") or "").strip()
                if uid not in zp_units:
                    continue
                seen.add(uid)
                u = zp_units[uid]
                cnt = int(num(r.get("count")))
                key = (uid, fy)
                st = status.setdefault(key, {
                    "unit_id": uid, "unit_name": u.get("unit_name", uid),
                    "unit_type": "ZP", "district": u.get("district", ""),
                    "fin_year": fy, "audit_status": "", "schemes": set(),
                    "audited_schemes": 0, "observations": 0,
                    "major_observations": 0, "high_risk": 0, "moderate_risk": 0,
                    "low_risk": 0, "first_response": 0, "settlement": 0,
                    "audit_period": "", "schedule_start": "", "schedule_end": "",
                })
                st["audit_status"] = "Audited" if cnt else "Pending"
                st["audited_schemes"] += cnt
                st["schemes"].add(clean_text(r.get("scheme")))
                st["audit_period"] = clean_text(r.get("auditPeriod"))
                st["schedule_start"] = clean_text(r.get("scheduleStartDate"))
                st["schedule_end"] = clean_text(r.get("scheduleEndDate"))
            for uid, u in zp_units.items():
                if uid in seen:
                    continue
                status.setdefault((uid, fy), {
                    "unit_id": uid, "unit_name": u.get("unit_name", uid),
                    "unit_type": "ZP", "district": u.get("district", ""),
                    "fin_year": fy, "audit_status": "Pending", "schemes": set(),
                    "audited_schemes": 0, "observations": 0,
                    "major_observations": 0, "high_risk": 0, "moderate_risk": 0,
                    "low_risk": 0, "first_response": 0, "settlement": 0,
                    "audit_period": "", "schedule_start": "", "schedule_end": "",
                })
            continue
        for r in rows:
            uid = str(r.get("gp_code") or r.get("local_body_code") or "").strip()
            if not uid:
                continue
            u = units.get(uid, {})
            key = (uid, fy)
            st = status.setdefault(key, {
                "unit_id": uid, "unit_name": u.get("unit_name") or clean_text(r.get("gp_name")),
                "unit_type": u.get("unit_type", "GP"), "district": u.get("district") or clean_text(r.get("zp_name")),
                "fin_year": fy, "audit_status": "", "schemes": set(),
                "audited_schemes": 0, "observations": 0,
                "major_observations": 0, "high_risk": 0, "moderate_risk": 0, "low_risk": 0,
                "first_response": 0, "settlement": 0,
                "audit_period": "", "schedule_start": "", "schedule_end": "",
            })
            sch = clean_text(r.get("scheme_name"))
            if sch:
                st["schemes"].add(sch)
            if AO_TYPES[typ] == "audited":
                st["audit_status"] = clean_text(r.get("audit_status")) or "Yes"
                st["audited_schemes"] += 1
            elif AO_TYPES[typ] == "pending":
                st["audit_status"] = "Pending"
            elif AO_TYPES[typ] == "response":
                st["first_response"] += 1
            elif AO_TYPES[typ] == "settlement":
                st["settlement"] += 1
            elif AO_TYPES[typ] == "observation":
                cnt = int(num(r.get("count"))) or 1
                st["observations"] += cnt
                if typ == "MajorObs":
                    st["major_observations"] += cnt
                elif typ == "HighRisk":
                    st["high_risk"] += cnt
                elif typ == "ModerateRisk":
                    st["moderate_risk"] += cnt
                elif typ == "LowRisk":
                    st["low_risk"] += cnt
                obs.append({
                    "unit_id": uid, "fin_year": fy, "type": typ,
                    "scheme": sch,
                    "category": clean_text(r.get("category_name")),
                    "sub_category": clean_text(r.get("sub_category_name")),
                    "severity": clean_text(r.get("severity_type")),
                    "count": cnt,
                })
    out = []
    for key in sorted(status):
        st = status[key]
        st["schemes"] = " | ".join(sorted(st["schemes"]))
        if not st["audit_status"]:
            st["audit_status"] = "Audited" if st["audited_schemes"] else ""
        out.append(st)
    return out, obs


def build_auditonline_summary(status_rows, obs_rows):
    """Per-FY audit KPIs for the dashboard (units, pending, observations...)."""
    by_fy = {}
    for r in status_rows:
        s = by_fy.setdefault(r["fin_year"], {
            "fin_year": r["fin_year"], "units": set(), "audited": set(), "pending": set(),
            "observations": 0, "major_observations": 0, "high_risk": 0,
            "moderate_risk": 0, "low_risk": 0, "first_response": 0, "settlement": 0,
        })
        s["units"].add(r["unit_id"])
        if r["audited_schemes"]:
            s["audited"].add(r["unit_id"])
        if r["audit_status"] == "Pending" and not r["audited_schemes"]:
            s["pending"].add(r["unit_id"])
        for k in ["observations", "major_observations", "high_risk",
                  "moderate_risk", "low_risk", "first_response", "settlement"]:
            s[k] += r[k]
    out = []
    for fy in sorted(by_fy):
        s = by_fy[fy]
        out.append({
            "fin_year": fy,
            "units_reporting": len(s["units"]),
            "units_audited": len(s["audited"] - s["pending"]),
            "units_pending": len(s["pending"]),
            "observations": s["observations"],
            "major_observations": s["major_observations"],
            "high_risk": s["high_risk"], "moderate_risk": s["moderate_risk"],
            "low_risk": s["low_risk"],
            "first_response": s["first_response"], "settlement": s["settlement"],
        })
    return out


def build_links(units, years, ao_status=None):
    """Year-wise portal links per unit (LGD code + profile/plan/accounts URLs).

    URLs use the probed-live endpoint shapes. Plan links work with LGD code
    + year alone (probed 2026-12-11): the plan_code parameter must be present
    but may be empty — omitting it returns HTTP 400. Known codes from
    config/plan_codes.csv are included when available.

    When AuditOnline data is present, each row also carries the unit-year's
    audit status and observation count so the links table can badge it."""
    ao = {(r["unit_id"], r["fin_year"]): r for r in (ao_status or [])}
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    codes = {}
    pc_path = os.path.join(root, "config", "plan_codes.csv")
    if os.path.exists(pc_path):
        with open(pc_path, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if r.get("plan_code"):
                    codes[(r["unit_id"].strip(), r["fin_year"].strip())] = r["plan_code"].strip()
    zp_by_district = {u["district"]: uid for uid, u in units.items()
                      if u.get("unit_type") == "ZP"}
    rows = []
    for fy in years:
        for uid, u in sorted(units.items()):
            pc = codes.get((uid, fy), "")
            dcode = uid if u.get("unit_type") == "ZP" else zp_by_district.get(u.get("district", ""), "")
            aud = ao.get((uid, fy), {})
            rows.append({
                "unit_id": uid, "unit_name": u.get("unit_name", uid),
                "unit_type": u.get("unit_type", ""), "district": u.get("district", ""),
                "fin_year": fy, "plan_code": pc,
                "audit_status": aud.get("audit_status", ""),
                "audit_observations": aud.get("observations", 0),
                "profile_url": f"https://egramswaraj.gov.in/getZpProfileDetails.do?lbc={uid}",
                "plan_url": ("https://egramswaraj.gov.in/approveactionforgpdp.do"
                            f"?gp_code={uid}&planyrflg={fy}&state_code=11"
                            f"&plan_code={pc}&local_body_typ_cd=3"),
                "accounts_url": ("https://egramswaraj.gov.in/recExpVpNew.do"
                                 f"?finYear={fy}&schemeCode=3287&stateCode=11&districtCode={dcode}"),
            })
    return rows


def load_update_log():
    """Existing persistent build log (docs/data/update_log.json), if any."""
    path = os.path.join(DOCDATA, "update_log.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []
    return []


def append_update_log(entry):
    """Append one rebuild entry to the persistent log (newest last, cap 100)."""
    entries = load_update_log()
    entries.append(entry)
    return entries[-100:]


def main():
    os.makedirs(CLEAN, exist_ok=True)
    os.makedirs(DOCDATA, exist_ok=True)
    units = load_units()

    # A fresh clone has no data/raw/ (it is gitignored, regenerable). Refuse to
    # run rather than overwriting the committed dashboard dataset with empties.
    has_raw = bool(glob.glob(os.path.join(RAW, "recexp-*.json"))
                   or glob.glob(os.path.join(RAW, "plan-*.html"))
                   or glob.glob(os.path.join(RAW, "profile-*.html"))
                   or os.path.isdir(AO_RAW))
    if not has_raw:
        print("No raw data in data/raw/ - nothing to build. Run "
              "scraper/fetch_egram.py and scraper/fetch_auditonline.py first. "
              "(The committed dashboard dataset was left untouched.)")
        return

    accounts = parse_recexp(units)
    print(f"accounts rows: {len(accounts)}")

    plans, activities = [], []
    for path in sorted(glob.glob(os.path.join(RAW, "plan-*.html"))):
        m = re.match(r"plan-(\d+)-(\d{4}-\d{4})\.html", os.path.basename(path))
        if not m:
            continue
        p = parse_plan_html(path, m.group(1), m.group(2))
        plans.append(p)
        activities.extend(p["activities"])
    print(f"plans: {len(plans)} | activities: {len(activities)}")

    profiles = []
    for path in sorted(glob.glob(os.path.join(RAW, "profile-*.html"))):
        m = re.match(r"profile-(\d+)\.html", os.path.basename(path))
        if m:
            profiles.append(parse_profile_html(path, m.group(1)))
    print(f"profiles: {len(profiles)}")

    ao_status, ao_obs = parse_auditonline(units)
    ao_summary = build_auditonline_summary(ao_status, ao_obs)
    print(f"auditonline: {len(ao_status)} unit-year rows | {len(ao_obs)} observation rows | "
          f"{len(ao_summary)} FYs")

    recon = reconcile(accounts, plans)
    print(f"reconciliation rows: {len(recon)}")

    vouchers = parse_vouchers()
    print(f"voucher rows (browser scrape): {len(vouchers)}")
    activity_recon = activity_reconcile(activities, vouchers)
    print(f"activity reconciliation rows: {len(activity_recon)}")

    # clean CSVs
    if accounts:
        write_csv(os.path.join(CLEAN, "accounts.csv"), accounts, list(accounts[0].keys()))
    write_csv(os.path.join(CLEAN, "activities.csv"), activities,
              ["unit_id", "fin_year", "theme", "activity_code", "activity_name",
               "description", "activity_for", "sector", "indicative_cost", "location"])
    write_csv(os.path.join(CLEAN, "reconciliation.csv"), recon,
              ["unit_id", "fin_year", "planned_total", "paid_total",
               "balance_planned_minus_paid", "utilisation_pct"])
    if activity_recon:
        write_csv(os.path.join(CLEAN, "activity_reconciliation.csv"), activity_recon,
                  list(activity_recon[0].keys()))
    if ao_status:
        write_csv(os.path.join(CLEAN, "auditonline_status.csv"), ao_status,
                  list(ao_status[0].keys()))
    if ao_obs:
        write_csv(os.path.join(CLEAN, "auditonline_observations.csv"), ao_obs,
                  list(ao_obs[0].keys()))

    dbpath = write_sqlite(accounts, plans, activities, profiles, recon,
                          vouchers, activity_recon, ao_status, ao_obs)
    print("sqlite:", dbpath)

    # dashboard JSON partitions
    def dump(name, obj):
        with open(os.path.join(DOCDATA, name), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
    dump("accounts.json", accounts)
    dump("plans.json", plans)
    dump("activities.json", activities)
    dump("profiles.json", profiles)
    dump("reconciliation.json", recon)
    dump("units.json", units)
    dump("vouchers.json", vouchers)
    dump("activity_reconciliation.json", activity_recon)
    dump("auditonline_status.json", ao_status)
    dump("auditonline_observations.json", ao_obs)
    dump("auditonline_summary.json", ao_summary)
    # top payees (only meaningful with voucher feed)
    payee_totals = defaultdict(float)
    for v in vouchers:
        if v["type"] == "Payment" and v["payee_name"] and v["payment_amount"] > 0:
            payee_totals[v["payee_name"]] += v["payment_amount"]
    dump("top_payees.json", [
        {"payee": name, "total_paid": round(total, 2)}
        for name, total in sorted(payee_totals.items(), key=lambda kv: -kv[1])[:50]
    ])

    years = sorted({a["fin_year"] for a in accounts} | {p["fin_year"] for p in plans})
    summary = {}
    for fy in years:
        fa = [a for a in accounts if a["fin_year"] == fy]
        summary[fy] = {
            "receipts": sum(a["tot_receipt_direct"] + a["tot_receipt_auto"] for a in fa),
            "payments": sum(a["tot_payment"] for a in fa),
            "opening": sum(a["tot_ob"] for a in fa),
            "closing": sum(a["tot_ub"] for a in fa),
            "units": len({a["unit_id"] for a in fa}),
            "by_district": {
                d: {
                    "receipts": sum(a["tot_receipt_direct"] + a["tot_receipt_auto"] for a in fa if a["district"] == d),
                    "payments": sum(a["tot_payment"] for a in fa if a["district"] == d),
                }
                for d in sorted({a["district"] for a in fa})
            },
            "by_scheme": {
                s: sum(a["tot_payment"] for a in fa if a["scheme_name"] == s)
                for s in sorted({a["scheme_name"] for a in fa})
            },
        }
    dump("summary.json", summary)

    links = build_links(units, years, ao_status)
    print(f"unit links: {len(links)} rows ({len(years)} years x {len(units)} units)")
    dump("links.json", links)
    write_csv(os.path.join(CLEAN, "links.csv"), links,
              ["unit_id", "unit_name", "unit_type", "district", "fin_year",
               "plan_code", "audit_status", "audit_observations",
               "profile_url", "plan_url", "accounts_url"])
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    trigger = (os.environ.get("PRI_UPDATE_SOURCE")
               or ("local" if not os.environ.get("GITHUB_ACTIONS") else "github-actions"))
    actor = os.environ.get("PRI_UPDATE_ACTOR") or os.environ.get("GITHUB_ACTOR") or ""
    update_entry = {
        "generated_at": generated_at,
        "source": "build_database.py",
        "trigger": trigger,
        "actor": actor,
        "years": years,
        "accounts": len(accounts), "plans": len(plans),
        "activities": len(activities), "profiles": len(profiles),
        "reconciliation": len(recon), "links": len(links),
        "vouchers": len(vouchers),
        "auditonline_status": len(ao_status), "auditonline_observations": len(ao_obs),
        "auditonline_years": [s["fin_year"] for s in ao_summary],
    }
    update_log = append_update_log(update_entry)
    dump("update_log.json", update_log)
    if update_log:
        write_csv(os.path.join(CLEAN, "update_log.csv"), update_log,
                  list(update_entry.keys()))
    print(f"update log: {len(update_log)} entries (latest {generated_at})")

    dump("meta.json", {
        "generated_from": "scraper/build_database.py",
        "generated_at": generated_at,
        "update_trigger": trigger,
        "years": years,
        "account_rows": len(accounts), "plan_pages": len(plans),
        "activities": len(activities), "profiles": len(profiles),
        "voucher_rows": len(vouchers),
        "auditonline_status_rows": len(ao_status),
        "auditonline_observation_rows": len(ao_obs),
        "auditonline_note": ("Audit status from auditonline.gov.in public citizen drill-down "
                             "reports (GP-wise audited/pending/observations per FY)."),
        "reconciliation_note": ("GPDP planned outlay vs receipt/expenditure payments (scheme level). "
                                "Activity-level audit flags light up when voucher CSVs from a logged-in "
                                "browser scrape are ingested via run_audit.py; until then activities "
                                "show as 'No voucher feed'."),
    })
    print("dashboard JSON ->", DOCDATA)
    print("Done.")


if __name__ == "__main__":
    main()
