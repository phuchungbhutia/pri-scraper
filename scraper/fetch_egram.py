#!/usr/bin/env python3
"""Multi-unit eGramSwaraj fetcher for Sikkim PRIs (GPs + ZPs).

Fetches, per unit and financial year:
  1. Receipt & Expenditure JSON  (recExpVpNew / recExpZpNew APIs)  -> data/raw/recexp-*.json
  2. GPDP approved-plan HTML page (approveactionforgpdp.do)       -> data/raw/plan-*.html
  3. GP profile HTML page (getZpProfileDetails.do)                -> data/raw/profile-*.html

Plan pages need the plan_code parameter present (it may be empty — probed
2026-12-11: LGD code + year resolve the plan; omitting it returns HTTP 400).
Known codes from config/plan_codes.csv are used when available.

Usage:
  python scraper/fetch_egram.py                  # full run (all units, default years)
  python scraper/fetch_egram.py --sample 8       # demo: first N GPs per district
  python scraper/fetch_egram.py --skip-plans     # finance + profiles only
  python scraper/fetch_egram.py --years 2025-2026
"""
import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import date

import requests

BASE = "https://egramswaraj.gov.in/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}
STATE_CODE = "11"  # Sikkim
# eGramSwaraj scheme codes for the Receipt & Expenditure report.
# 3287 = XV Finance Commission (verified live). 3744 referenced in the portal
# template; kept so the pipeline records it if it ever returns Sikkim data.
SCHEMES = {"3287": "XV Finance Commission", "3744": "Scheme 3744"}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")


def load_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def default_years(count=3):
    """Last `count` Indian financial years (Apr-Mar) ending with the current FY.

    Dec 2026 -> ['2024-2025', '2025-2026', '2026-2027']. Rolls forward
    automatically each April, so weekly scheduled runs pick up the new FY
    without anyone editing a year list."""
    today = date.today()
    start = today.year if today.month >= 4 else today.year - 1
    return [f"{y}-{y + 1}" for y in range(start - count + 1, start + 1)]


def load_plan_codes():
    path = os.path.join(ROOT, "config", "plan_codes.csv")
    codes = {}
    if os.path.exists(path):
        for r in load_csv(path):
            if r.get("plan_code"):
                codes[(r["unit_id"].strip(), r["fin_year"].strip())] = r["plan_code"].strip()
    return codes


def save_plan_code(unit_id, fy, plan_code, codes):
    codes[(unit_id, fy)] = plan_code
    path = os.path.join(ROOT, "config", "plan_codes.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["unit_id", "fin_year", "plan_code"])
        for (u, y), pc in sorted(codes.items()):
            w.writerow([u, y, pc])


def fetch(session, url, timeout=45):
    if not url.startswith("http"):
        url = BASE + url
    return session.get(url, headers=HEADERS, timeout=timeout)


def discover_plan_code(session, unit_id, fy, unit_name="", district_code=""):
    """POST approveActionPlanData.do; pull plan_code from the response if present."""
    data = {
        "state_code": STATE_CODE, "plan_year": "", "status_Level": "3",
        "zp_code": district_code, "bp_code": "", "gp_code": unit_id,
        "plan_code": "", "accordionflg": "5", "planyrflg": fy,
        "local_body_typ_cd": "3", "gpname": unit_name, "zpname": "",
        "bpname": "", "state_nam": "Sikkim", "flagpdf": "",
    }
    try:
        r = session.post(BASE + "approveActionPlanData.do", data=data,
                         headers=HEADERS, timeout=45)
    except Exception as e:
        print(f"    discovery error: {e}")
        return ""
    m = re.search(r'name="plan_code"[^>]*value="(\d+)"', r.text) or \
        re.search(r'id="planId"[^>]*value="(\d+)"', r.text) or \
        re.search(r'"plan_code"\s*:\s*"?(\d+)', r.text)
    return m.group(1) if m else ""


def fetch_recexp(session, districts, years, schemes):
    """GP-level (per district) + ZP-level receipt/expenditure JSON."""
    out = []
    # warm the session like a browser landing on the report page
    fetch(session, BASE + "RecExpReportNew.do?finYear=" + years[0] + "&scheme_uid=")
    for fy in years:
        for scode in schemes:
            # ZP (district) level — one call covers all 6 districts
            url = f"recExpZpNew.do?finYear={fy}&schemeCode={scode}&stateCode={STATE_CODE}"
            path = os.path.join(RAW, f"recexp-zp-{fy}-{scode}.json")
            if fetch_json(session, url, path):
                n = len(json.load(open(path, encoding="utf-8")))
                print(f"  recexp-zp FY{fy} scheme{scode}: {n} districts")
                out.append(path)
            time.sleep(0.6)
            # GP (VP) level — one call per district returns all its GPs
            for dcode, dname in districts:
                url = (f"recExpVpNew.do?finYear={fy}&schemeCode={scode}"
                       f"&stateCode={STATE_CODE}&districtCode={dcode}")
                path = os.path.join(RAW, f"recexp-{dcode}-{fy}-{scode}.json")
                if fetch_json(session, url, path):
                    n = len(json.load(open(path, encoding="utf-8")))
                    print(f"  recexp-vp {dname} FY{fy} scheme{scode}: {n} GPs")
                    out.append(path)
                time.sleep(0.6)
    return out


def fetch_json(session, url_path, path):
    if os.path.exists(path):
        return True
    try:
        r = fetch(session, url_path)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        print(f"    ERROR {url_path[:80]}: {e}")
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return True


def fetch_plans(session, gps, years, codes, discover=True, limit=None):
    got, skipped = 0, 0
    # Warm session on a known-good plan page first
    for fy in years:
        for u in gps:
            if limit is not None and got >= limit:
                break
            uid = u["unit_id"].strip()
            path = os.path.join(RAW, f"plan-{uid}-{fy}.html")
            if os.path.exists(path):
                got += 1
                continue
            # plan_code is OPTIONAL on the portal (probed 2026-12-11): the
            # parameter must be present, but an empty value resolves the plan
            # by gp_code + year. Omitting it entirely returns HTTP 400.
            pc = codes.get((uid, fy), "")
            url = (f"approveactionforgpdp.do?gp_code={uid}&planyrflg={fy}"
                   f"&state_code={STATE_CODE}&plan_code={pc}&local_body_typ_cd=3")
            try:
                r = fetch(session, url)
                if r.status_code == 200 and "<table" in r.text:
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(r.text)
                    got += 1
                else:
                    print(f"    plan {uid} FY{fy}: HTTP {r.status_code} ({len(r.text)}b)")
                    skipped += 1
            except Exception as e:
                print(f"    plan {uid} FY{fy} error: {e}")
                skipped += 1
            time.sleep(0.5)
    print(f"  plans: {got} pages, {skipped} skipped")
    return got


def fetch_profiles(session, gps, limit=None):
    got = 0
    for u in gps:
        if limit is not None and got >= limit:
            break
        uid = u["unit_id"].strip()
        path = os.path.join(RAW, f"profile-{uid}.html")
        if os.path.exists(path):
            got += 1
            continue
        try:
            r = fetch(session, f"getZpProfileDetails.do?lbc={uid}")
            if r.status_code == 200 and "Details" in r.text:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(r.text)
                got += 1
            else:
                print(f"    profile {uid}: HTTP {r.status_code}")
        except Exception as e:
            print(f"    profile {uid} error: {e}")
        time.sleep(0.5)
    print(f"  profiles: {got} pages")
    return got


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--years", nargs="+", default=None,
                    help="financial years to fetch (default: last 3 FYs ending with the current FY, rolled forward automatically)")
    ap.add_argument("--sample", type=int, default=0,
                    help="demo mode: first N GPs per district for plans/profiles")
    ap.add_argument("--skip-plans", action="store_true")
    ap.add_argument("--skip-profiles", action="store_true")
    ap.add_argument("--no-discover", action="store_true")
    args = ap.parse_args()
    if not args.years:
        args.years = default_years(3)

    os.makedirs(RAW, exist_ok=True)
    units = load_csv(os.path.join(ROOT, "config", "units.csv"))
    zps = [(u["unit_id"].strip(), u["unit_name"].strip())
           for u in units if u["unit_type"].strip().upper() == "ZP"]
    gps_all = [u for u in units if u["unit_type"].strip().upper() == "GP"]
    if args.sample > 0:
        # evenly spread sample: first N GPs of each district
        gps = []
        counters = {}
        for u in gps_all:
            d = u["district"].strip()
            counters[d] = counters.get(d, 0) + 1
            if counters[d] <= args.sample:
                gps.append(u)
        print(f"Sample mode: {len(gps)} GPs (max {args.sample}/district)")
    else:
        gps = gps_all
    print(f"Units: {len(zps)} ZPs, {len(gps)} GPs | years: {args.years} | schemes: {list(SCHEMES)}")

    session = requests.Session()
    codes = load_plan_codes()

    print("[1/3] Receipt & expenditure ...")
    fetch_recexp(session, zps, args.years, list(SCHEMES))

    if not args.skip_plans:
        print("[2/3] GPDP approved plans ...")
        fetch_plans(session, gps, args.years, codes,
                    discover=not args.no_discover)

    if not args.skip_profiles:
        print("[3/3] GP profiles ...")
        fetch_profiles(session, gps)

    print("Done. Raw files in", RAW)


if __name__ == "__main__":
    main()
