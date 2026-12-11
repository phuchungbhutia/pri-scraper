#!/usr/bin/env python3
"""Health-check every registry URL against the live portal and record link_status.

Endpoint contracts (probed live 2026-12-11):
  profile_url  getZpProfileDetails.do?lbc={uid}                 -> HTML tables (Sarpanch/Officer/Office)
  plan_url     approveactionforgpdp.do?...&plan_code={pc}       -> HTML tables (Activity Code)
  accounts_url recExpVpNew.do?...&districtCode={zp}             -> JSON list (GP finance rows)

Usage:
  python scraper/verify_and_update_links.py                 # sample of 5 units
  python scraper/verify_and_update_links.py --limit 30
  python scraper/verify_and_update_links.py --all --fy 2025-2026   # rotate year + verify all
"""
import argparse
import csv
import json
import os
import time

import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
           "Accept": "application/json, text/plain, */*",
           "Referer": "https://egramswaraj.gov.in/"}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY = os.path.join(ROOT, "config", "units_registry.csv")


def rotate_year(rows, fy):
    for r in rows:
        r["fin_year"] = fy
        for col in ("plan_url", "accounts_url"):
            u = r[col]
            import re
            u = re.sub(r"planyrflg=[^&]+", f"planyrflg={fy}", u)
            u = re.sub(r"finYear=[^&]+", f"finYear={fy}", u)
            r[col] = u
        r["link_status"] = "UNVERIFIED"
    return rows


def check(session, url, kind):
    try:
        r = session.get(url, headers=HEADERS, timeout=25)
    except Exception:
        return "TIMEOUT"
    if r.status_code != 200:
        return f"HTTP_{r.status_code}"
    if kind == "accounts":
        try:
            data = r.json()
            return "OK" if isinstance(data, list) else "BAD_JSON"
        except Exception:
            return "BAD_JSON"
    low = r.text.lower()
    marker = "sarpanch" if kind == "profile" else "activity code"
    return "OK" if marker in low else "NO_MARKER"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--fy", default="", help="rotate registry to this financial year first")
    args = ap.parse_args()

    with open(REGISTRY, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = list(reader)
    if args.fy:
        rows = rotate_year(rows, args.fy)
        print(f"Rotated registry to FY {args.fy}")

    session = requests.Session()
    try:
        session.get("https://egramswaraj.gov.in/", headers=HEADERS, timeout=20)
    except Exception as e:
        print(f"Cannot reach portal: {e}")
        return

    subset = rows if args.all else rows[: args.limit]
    for r in subset:
        uid = r["unit_id"]
        statuses = []
        for label, col, kind in [("Profile", "profile_url", "profile"),
                                 ("Plan", "plan_url", "plan"),
                                 ("Accounts", "accounts_url", "accounts")]:
            if kind == "plan" and not r.get("plan_code"):
                statuses.append("Plan:NO_PLAN_CODE")
            else:
                statuses.append(f"{label}:{check(session, r[col], kind)}")
            time.sleep(0.25)
        r["link_status"] = " | ".join(statuses)
        print(f"[{uid}] {r['unit_name']}: {r['link_status']}")

    with open(REGISTRY, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader(); w.writerows(rows)
    print(f"Updated {REGISTRY} ({len(subset)} units verified)")


if __name__ == "__main__":
    main()
