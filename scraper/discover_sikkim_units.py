#!/usr/bin/env python3
"""Discover all Sikkim PRI units (LGD State Code 11) from the eGramSwaraj portal.

Uses the portal's own public JSON APIs (probed live 2026-12-11):
  gpProfileZpReport.do?stateId=11&year={fy}          -> 6 Zilla Panchayats
  gpProfileGpReport.do?stateId=11&code={zp}&year={fy} -> GPs of a district

Writes:
  config/units.csv          unit_id, unit_name, unit_type, district, state_code (pipeline registry)
  config/units_registry.csv same + per-unit report URLs for the browser batch runner
                            (profile_url, plan_url, accounts_url, plan_code, link_status)

Usage: python scraper/discover_sikkim_units.py [--year 2024-2025]
"""
import argparse
import csv
import os
import sys

import requests

BASE = "https://egramswaraj.gov.in/"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
           "Accept": "application/json, text/plain, */*"}
STATE_CODE = "11"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fetch_units(session, fy):
    r = session.get(BASE + f"gpProfileZpReport.do?stateId={STATE_CODE}&year={fy}",
                    headers=HEADERS, timeout=40)
    r.raise_for_status()
    districts = r.json()
    units = []
    for d in districts:
        units.append({"unit_id": str(d["code"]), "unit_name": d["name"],
                      "unit_type": "ZP",
                      "district": d["name"].replace(" District", ""),
                      "state_code": STATE_CODE})
        r = session.get(BASE + f"gpProfileGpReport.do?stateId={STATE_CODE}&code={d['code']}&year={fy}",
                        headers=HEADERS, timeout=40)
        r.raise_for_status()
        for g in r.json():
            units.append({"unit_id": str(g["code"]), "unit_name": g["name"],
                          "unit_type": "GP",
                          "district": d["name"].replace(" District", ""),
                          "state_code": STATE_CODE})
    return units


def load_plan_codes():
    path = os.path.join(ROOT, "config", "plan_codes.csv")
    codes = {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if r.get("plan_code"):
                    codes[(r["unit_id"].strip(), r["fin_year"].strip())] = r["plan_code"].strip()
    return codes


def build_registry_rows(units, fy, plan_codes):
    # district code per GP (for the receipt/expenditure API)
    zp_by_district = {u["district"]: u["unit_id"] for u in units if u["unit_type"] == "ZP"}
    rows = []
    for u in units:
        uid = u["unit_id"]
        pc = plan_codes.get((uid, fy), "")
        plan_url = ("https://egramswaraj.gov.in/approveactionforgpdp.do"
                    f"?gp_code={uid}&planyrflg={fy}&state_code={STATE_CODE}"
                    f"&plan_code={pc}&local_body_typ_cd=3")
        dcode = uid if u["unit_type"] == "ZP" else zp_by_district.get(u["district"], "")
        accounts_url = ("https://egramswaraj.gov.in/recExpVpNew.do"
                        f"?finYear={fy}&schemeCode=3287&stateCode={STATE_CODE}&districtCode={dcode}")
        rows.append({
            **u, "fin_year": fy, "plan_code": pc,
            "profile_url": f"https://egramswaraj.gov.in/getZpProfileDetails.do?lbc={uid}",
            "plan_url": plan_url,
            "accounts_url": accounts_url,
            "link_status": "UNVERIFIED",
        })
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--year", default="2024-2025")
    args = ap.parse_args()

    session = requests.Session()
    units = fetch_units(session, args.year)
    zps = [u for u in units if u["unit_type"] == "ZP"]
    gps = [u for u in units if u["unit_type"] == "GP"]
    print(f"Discovered {len(zps)} ZPs + {len(gps)} GPs = {len(units)} units (FY {args.year})")

    cfg = os.path.join(ROOT, "config")
    os.makedirs(cfg, exist_ok=True)
    with open(os.path.join(cfg, "units.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["unit_id", "unit_name", "unit_type", "district", "state_code"])
        w.writeheader(); w.writerows(units)
    print("wrote config/units.csv")

    registry = build_registry_rows(units, args.year, load_plan_codes())
    fields = ["unit_id", "unit_name", "unit_type", "district", "state_code",
              "fin_year", "plan_code", "profile_url", "plan_url", "accounts_url", "link_status"]
    with open(os.path.join(cfg, "units_registry.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader(); w.writerows(registry)
    print(f"wrote config/units_registry.csv ({len(registry) * 3} report URLs)")


if __name__ == "__main__":
    main()
