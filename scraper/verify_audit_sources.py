#!/usr/bin/env python3
"""Re-verify AuditOnline audit data for Sikkim across all years.

eGramSwaraj does not store audit status itself: its audit-report pages call
AuditOnline APIs (verified in auditReportGeneratedReport.service.js), so the
authoritative source for both portals is AuditOnline's public drill-downs.
This script re-fetches them fresh and checks the stored dataset:

  1. Audited + PendingAudit unit lists per district-year equal the stored files.
  2. Audited + PendingAudit together cover every registered GP exactly once
     (a unit must be either audited or pending).
  3. Zilla Panchayat register (dpWithAuditReportGeneratedDetailByState) equals
     the stored ZP file.

Outputs: docs/data/audit_verification.json + data/clean/audit_verification.csv
Exit code 1 if anything mismatches.
"""
import csv
import json
import os
import sys

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw", "auditonline")
DOCDATA = os.path.join(ROOT, "docs", "data")
CLEAN = os.path.join(ROOT, "data", "clean")
BASE = "https://auditonline.gov.in/"
DISTRICTS = ["216", "217", "218", "219", "300083", "300084"]
H = {"User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"),
     "Accept": "application/json, text/html, */*",
     "Referer": BASE + "gpLevelAuditStatusReport.htm"}


def load_units():
    ids = {}
    with open(os.path.join(ROOT, "config", "units.csv"), newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            ids[r["unit_id"].strip()] = r["unit_type"].strip().upper()
    return ids


def get_json(session, path):
    r = session.get(BASE + path, headers=H, timeout=60)
    body = (r.text or "").strip()
    if not body:
        return []
    try:
        d = json.loads(body)
    except ValueError:
        raise RuntimeError(f"non-JSON from {path[:60]}: {body[:80]!r}")
    return d if isinstance(d, list) else (d.get("data") or [])


def stored_ids(fy, district, typ):
    path = os.path.join(RAW, fy, district, f"{typ}.json")
    if not os.path.exists(path):
        return None
    rows = json.load(open(path, encoding="utf-8"))
    return sorted({str(r.get("gp_code") or r.get("local_body_code") or "") for r in rows} - {""})


def main():
    units = load_units()
    all_gps = sorted(u for u, t in units.items() if t == "GP")
    all_zps = sorted(u for u, t in units.items() if t == "ZP")
    years = sorted(d for d in os.listdir(RAW) if os.path.isdir(os.path.join(RAW, d)))
    session = requests.Session()
    session.get(BASE + "gpLevelAuditStatusReport.htm", headers=H, timeout=45)

    results, failures = [], 0
    for fy in years:
        fresh_aud, fresh_pend = set(), set()
        mismatches = []
        for dc in DISTRICTS:
            for typ, bucket in (("Audited", fresh_aud), ("PendingAudit", fresh_pend)):
                live = sorted({str(r.get("gp_code") or r.get("local_body_code") or "") for r in
                               get_json(session, f"gpLevelDataForExcelDownload.htm?stateCode=11&auditYear={fy}&zpCode={dc}&lbtc=3&type={typ}")} - {""})
                old = stored_ids(fy, dc, typ)
                bucket.update(live)
                if old is not None and old != live:
                    mismatches.append(f"{dc}/{typ}: stored {len(old)} vs live {len(live)}")
        covered = fresh_aud | fresh_pend
        ok_cover = covered == set(all_gps) and not (fresh_aud & fresh_pend)
        zp_live = [str(r.get("code")) for r in get_json(
            session, f"dpWithAuditReportGeneratedDetailByState.htm?year={fy}&stateCode=11")]
        zp_path = os.path.join(RAW, fy, "zp", "audit_reports.json")
        zp_old = sorted(str(r.get("code")) for r in json.load(open(zp_path, encoding="utf-8"))) if os.path.exists(zp_path) else None
        ok_zp = zp_old is None or sorted(zp_live) == zp_old
        ok = not mismatches and ok_cover and ok_zp
        failures += 0 if ok else 1
        results.append({
            "fin_year": fy, "ok": ok,
            "gps_audited": len(fresh_aud), "gps_pending": len(fresh_pend),
            "gps_registered": len(all_gps),
            "coverage_complete": ok_cover,
            "zp_audit_reports": len(zp_live), "zp_registered": len(all_zps),
            "zp_matches_stored": ok_zp,
            "file_mismatches": mismatches,
            "note": "eGramSwaraj audit pages call these same AuditOnline APIs",
        })
        print(f"{fy}: {'PASS' if ok else 'FAIL'} | audited={len(fresh_aud)} pending={len(fresh_pend)} "
              f"coverage={'ok' if ok_cover else 'BAD'} | ZP reports={len(zp_live)}/{len(all_zps)}"
              + (f" | mismatches={mismatches}" if mismatches else ""))

    os.makedirs(DOCDATA, exist_ok=True)
    with open(os.path.join(DOCDATA, "audit_verification.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False)
    os.makedirs(CLEAN, exist_ok=True)
    with open(os.path.join(CLEAN, "audit_verification.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["fin_year", "ok", "gps_audited", "gps_pending", "gps_registered",
                    "coverage_complete", "zp_audit_reports", "zp_registered", "zp_matches_stored"])
        for r in results:
            w.writerow([r[k] for k in ["fin_year", "ok", "gps_audited", "gps_pending",
                                      "gps_registered", "coverage_complete",
                                      "zp_audit_reports", "zp_registered", "zp_matches_stored"]])
    print(f"\n{'All years verified.' if not failures else str(failures) + ' year(s) FAILED.'} -> docs/data/audit_verification.json")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
