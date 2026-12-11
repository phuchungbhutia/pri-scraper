#!/usr/bin/env python3
"""Validate the committed dashboard dataset (docs/data/*.json).

Asserts the partitions the dashboard loads exist, parse, and hold the
expected Sikkim-wide shape: 205 units (199 GPs + 6 ZPs) and one links row
per unit per data year. Run by CI and locally: python test/validate_data.py
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "data")
PARTITIONS = ["accounts.json", "reconciliation.json", "activities.json",
              "profiles.json", "units.json", "summary.json", "meta.json",
              "plans.json", "links.json", "vouchers.json",
              "activity_reconciliation.json", "top_payees.json",
              "update_log.json", "auditonline_status.json",
              "auditonline_summary.json", "auditonline_observations.json",
              "audit_verification.json"]

failures = []


def check(label, ok, detail=""):
    print(f"{'✔' if ok else '✘'} {label} {detail}")
    if not ok:
        failures.append(label)


loaded = {}
for name in PARTITIONS:
    path = os.path.join(DATA, name)
    try:
        with open(path, encoding="utf-8") as f:
            loaded[name] = json.load(f)
        check(f"{name} parses", True)
    except Exception as e:
        check(f"{name} parses", False, f"({e})")

units = loaded.get("units.json", {})
check("205 registered units", len(units) == 205, f"(got {len(units)})")

meta = loaded.get("meta.json", {})
years = meta.get("years", [])
check("meta lists data years", len(years) >= 1, f"({years})")

links = loaded.get("links.json", [])
check("links = units x years",
      len(links) == len(units) * max(len(years), 1),
      f"(got {len(links)}, expected {len(units) * max(len(years), 1)})")
check("every links row has profile+accounts URLs",
      all(r.get("profile_url") and r.get("accounts_url") for r in links))

check("accounts rows present", len(loaded.get("accounts.json", [])) > 0,
      f"({len(loaded.get('accounts.json', []))})")

update_log = loaded.get("update_log.json", [])
check("update log is a non-empty list",
      isinstance(update_log, list) and len(update_log) > 0,
      f"({len(update_log) if isinstance(update_log, list) else 'not a list'})")
latest_log = update_log[-1] if isinstance(update_log, list) and update_log else {}
check("latest update-log entry matches meta",
      latest_log.get("generated_at") == meta.get("generated_at")
      and latest_log.get("accounts") == meta.get("account_rows")
      and latest_log.get("activities") == meta.get("activities")
      and latest_log.get("reconciliation") == len(loaded.get("reconciliation.json", [])),
      f"({latest_log.get('generated_at')})")
check("latest update-log years match meta",
      latest_log.get("years") == meta.get("years"),
      f"({latest_log.get('years')})")

html_path = os.path.join(ROOT, "docs", "index.html")
app_path = os.path.join(ROOT, "docs", "app.js")
html = open(html_path, encoding="utf-8").read() if os.path.exists(html_path) else ""
app = open(app_path, encoding="utf-8").read() if os.path.exists(app_path) else ""
check("dashboard has Unit Links section", 'id="links"' in html and 'id="linksTable"' in html)
check("dashboard has floating go-to-top", 'id="goTopBtn"' in html and "goTopBtn" in app)
check("no legacy tool link", "Legacy Browser Tool" not in html)
check("refresh uses serverless proxy (no browser token)",
      "ghTokenInput" not in html and "priAuditGhToken" not in app
      and "refresh-config.js" in html and "PRI_REFRESH_PROXY_URL" in app)
check("refresh proxy files present",
      all(os.path.exists(os.path.join(ROOT, "proxy", name))
          for name in ["worker.js", "wrangler.toml", "README.md"]))
check("dashboard shows last-updated line",
      'id="lastUpdatedLine"' in html and "lastUpdatedLine" in app)

ao_status = loaded.get("auditonline_status.json", [])
ao_summary = loaded.get("auditonline_summary.json", [])
check("AuditOnline rows present",
      isinstance(ao_status, list) and len(ao_status) > 0,
      f"({len(ao_status) if isinstance(ao_status, list) else 'not a list'})")
check("AuditOnline units all in registry",
      isinstance(ao_status, list) and all(r.get("unit_id") in units for r in ao_status))
check("AuditOnline summary covers data years",
      isinstance(ao_summary, list) and len(ao_summary) > 0
      and all(s.get("fin_year") for s in ao_summary),
      f"({[s.get('fin_year') for s in ao_summary] if isinstance(ao_summary, list) else 'not a list'})")
check("AuditOnline has FY 2026-2027 pending data",
      any(s.get("fin_year") == "2026-2027" and s.get("units_pending", 0) > 0
          for s in ao_summary if isinstance(s, dict)))
check("links rows carry audit columns",
      all("audit_status" in r for r in links[:5]))
check("dashboard has Audit Status section",
      'id="audit"' in html and 'id="aoTable"' in html and "renderAudit" in app)

verification = loaded.get("audit_verification.json", [])
check("audit verification: every year PASS",
      isinstance(verification, list) and len(verification) > 0
      and all(v.get("ok") for v in verification),
      f"({[v.get('fin_year') for v in verification if isinstance(v, dict) and not v.get('ok')] or 'all ok'})")
check("audit data includes GP and ZP rows",
      any(r.get("unit_type") == "GP" for r in ao_status)
      and any(r.get("unit_type") == "ZP" for r in ao_status))

if failures:
    print(f"\n{len(failures)} check(s) FAILED")
    sys.exit(1)
print("\nAll dashboard data checks passed.")
