#!/usr/bin/env python3
"""Fetch AuditOnline (auditonline.gov.in) audit-status data for Sikkim PRIs.

Probed live 2026-12-11: the public citizen report pages are Angular/bot-guarded,
but the drill-down JSON endpoints are reachable from a plain warmed `requests`
session (no CSRF token, no browser). We therefore fetch GP-wise audit data
directly:

  gpLevelDataForExcelDownload.htm?stateCode=11&auditYear=<FY>&zpCode=<district>
                                   &lbtc=3&type=<Type>

Verified shapes (Sikkim, lbtc=3 Village Panchayat):
  Audited               zp_code, zp_name, bp_name, gp_code, gp_name, scheme_name, audit_status
  PendingAudit          same shape (empty body = no pending units)
  ObsInReport           ... category_name, sub_category_name, count
  ModerateRisk/LowRisk  ... severity_type, count
  FistReportResponse    ... local_body_code, gp_name, response_replied
  (invalid/absent types answer `Invalid type: <X>` or an empty body)

Output: data/raw/auditonline/<fy>/<district>/<type>.json
        ("[]" is written for an empty result so re-runs are resumable and the
        difference between "no rows" and "not fetched" stays visible.)
"""
import argparse
import json
import os
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "auditonline")
BASE = "https://auditonline.gov.in/"
STATE_CODE = "11"          # Sikkim
LBTC_GP = "3"              # Village Panchayat tier
DISTRICTS = ["216", "217", "218", "219", "300083", "300084"]
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
    "Accept": "application/json, text/html, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": BASE + "gpLevelAuditStatusReport.htm",
}
# Types probed valid against Sikkim data; unknown ones are skipped once and
# remembered in config/auditonline_types.json.
TYPES = [
    "Audited", "PendingAudit", "ObsInReport", "MajorObs", "HighRisk",
    "ModerateRisk", "LowRisk", "ZeroParas", "FistReportResponse",
    "AuditorReviewResponse", "SettlementReport", "ActionImplemented",
    "ActionUnderImplementation",
]


def default_years(count=5):
    """Indian FYs ending with the current one (Apr-Mar), e.g. 2022-2023..2026-2027."""
    from datetime import date
    today = date.today()
    start = today.year if today.month >= 4 else today.year - 1
    return [f"{y}-{y + 1}" for y in range(start - count + 1, start + 1)]


def warm(session):
    """Land on the report page so the portal hands out its session cookie."""
    try:
        session.get(BASE + "gpLevelAuditStatusReport.htm", headers=HEADERS, timeout=45)
    except Exception as e:
        print("  warm-up warning:", e)


def fetch_type(session, fy, district, typ, path):
    """Fetch one type for one district-year; returns row count or None on error."""
    url = (BASE + "gpLevelDataForExcelDownload.htm"
           f"?stateCode={STATE_CODE}&auditYear={fy}&zpCode={district}"
           f"&lbtc={LBTC_GP}&type={typ}")
    try:
        r = session.get(url, headers=HEADERS, timeout=60)
    except Exception as e:
        print(f"    {typ} {district} {fy}: error {e}")
        return None
    body = (r.text or "").strip()
    if body.startswith("Invalid type"):
        return "invalid"
    if not body:
        # Valid type with no rows for this district-year.
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump([], f)
        except OSError:
            pass
        return 0
    try:
        data = json.loads(body)
    except ValueError:
        print(f"    {typ} {district} {fy}: non-JSON HTTP {r.status_code} ({body[:60]!r})")
        return None
    rows = data if isinstance(data, list) else data.get("data")
    if rows is None:
        rows = []
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    return len(rows)


def fetch_zp(session, years, force=False):
    """Zilla Panchayat audit-report register (one row per ZP per year).

    The ZP report page is Angular; its detail API returns the ZPs whose audit
    report was generated, with audit period, schedule dates and schemes:
      dpWithAuditReportGeneratedDetailByState.htm?year=<FY>&stateCode=11
    Saved as data/raw/auditonline/<FY>/zp/audit_reports.json ([] when none)."""
    got = 0
    for fy in years:
        zdir = os.path.join(RAW, fy, "zp")
        os.makedirs(zdir, exist_ok=True)
        path = os.path.join(zdir, "audit_reports.json")
        if os.path.exists(path) and not force:
            print(f"  ZP {fy}: cached")
            continue
        url = (BASE + "dpWithAuditReportGeneratedDetailByState.htm"
               f"?year={fy}&stateCode={STATE_CODE}")
        try:
            r = session.get(url, headers=HEADERS, timeout=60)
            data = r.json()
        except Exception as e:
            print(f"  ZP {fy}: error {e}")
            continue
        rows = data if isinstance(data, list) else (data.get("data") or [])
        with open(path, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False)
        got += 1
        print(f"  ZP {fy}: {len(rows)} Zilla Panchayat rows")
        time.sleep(0.3)
    return got


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--years", nargs="+", default=None,
                    help="financial years (default: last 5 Indian FYs)")
    ap.add_argument("--districts", nargs="+", default=DISTRICTS)
    ap.add_argument("--types", nargs="+", default=TYPES)
    ap.add_argument("--force", action="store_true", help="re-fetch files that already exist")
    ap.add_argument("--skip-zp", action="store_true", help="skip the Zilla Panchayat register")
    args = ap.parse_args()
    years = args.years or default_years(5)

    print(f"AuditOnline Sikkim | years: {years} | districts: {args.districts} | types: {len(args.types)}")
    session = requests.Session()
    warm(session)

    if not args.skip_zp:
        print("[ZP] Zilla Panchayat audit-report register ...")
        fetch_zp(session, years, force=args.force)

    invalid, fetched, skipped, empty = set(), 0, 0, 0
    for fy in years:
        for district in args.districts:
            ddir = os.path.join(RAW, fy, district)
            os.makedirs(ddir, exist_ok=True)
            line = []
            for typ in args.types:
                if typ in invalid:
                    continue
                path = os.path.join(ddir, f"{typ}.json")
                if os.path.exists(path) and not args.force:
                    skipped += 1
                    try:
                        line.append(f"{typ}={len(json.load(open(path, encoding='utf-8')))}")
                    except Exception:
                        line.append(f"{typ}=?")
                    continue
                n = fetch_type(session, fy, district, typ, path)
                if n == "invalid":
                    invalid.add(typ)
                    continue
                if n is None:
                    continue
                fetched += 1
                if n == 0:
                    empty += 1
                line.append(f"{typ}={n}")
                time.sleep(0.25)
            print(f"  {fy} {district}: " + (", ".join(line) if line else "(nothing)"))
    if invalid:
        print("Skipped invalid types:", ", ".join(sorted(invalid)))
    print(f"Done. fetched={fetched} cached={skipped} empty={empty} -> {RAW}")


if __name__ == "__main__":
    main()
