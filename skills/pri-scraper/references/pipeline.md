# Pipeline layout and data shapes

## Layout

```
config/            units.csv (205 units), units_registry.csv (portal URLs), plan_codes.csv
scraper/
  fetch_egram.py           eGramSwaraj accounts/plans/profiles (resumable)
  fetch_auditonline.py     AuditOnline GP drill-downs + ZP register (resumable)
  verify_audit_sources.py  re-verify every audit year (writes docs/data/audit_verification.json)
  build_database.py        raw -> SQLite + CSV + dashboard JSON + update log
  discover_sikkim_units.py / verify_and_update_links.py / browser_batch_runner.js
run_audit.py       Downloads ingest -> 18-col voucher normalizer -> rebuild -> --publish
docs/              dashboard = Pages site root (index.html, app.js, style.css, data/*.json)
proxy/             optional Cloudflare Worker for tokenless Refresh (GH_TOKEN secret)
test/validate_data.py   committed-data checks (CI)
data/raw/          downloads (gitignored) | data/clean/ CSVs | data/audit_db.sqlite
```

## Unit model

205 units = 6 Zilla Panchayats + 199 Gram Panchayats. Financial years roll
forward automatically: `fetch_egram.py` uses the last 3 Indian FYs (Apr-Mar)
ending with the current one; `fetch_auditonline.py` uses the last 5.

## Current dataset (verify with the scripts, don't trust this snapshot)

- accounts 615 (3 FYs x 205 units, scheme 3287)
- plans 595, activities 37,865, profiles 199
- reconciliation 595 (GPDP planned vs paid, utilisation %)
- AuditOnline status 1,025 unit-year rows (995 GP + 30 ZP), observations 1,802, 5 FYs
- vouchers 0 (login-gated; code paths proven only on a synthetic fixture)
- unit links 615 = 205 units x 3 FYs

## Audit status row (dashboard JSON `auditonline_status.json`)

`unit_id, unit_name, unit_type, district, fin_year, audit_status, schemes,
audited_schemes, observations, major_observations, high_risk, moderate_risk,
low_risk, first_response, settlement, audit_period, schedule_start,
schedule_end`

A GP is "Audited" if any scheme has a report, "Pending" if it has none.
For ZPs, absence from the register means Pending.

## Workflows

- `ci.yml` - py_compile, `node --check docs/app.js` + refresh/proxy JS,
  `python test/validate_data.py` on push/PR.
- `deploy.yml` - stages `docs/` as the Pages site root.
- `scrape_and_build.yml` - weekly Monday 03:30 UTC + dispatch: fetch both
  portals, verify audits, rebuild, auto-commit.
- Refresh button -> `proxy/worker.js` -> `workflow_dispatch`.

## Key numbers / cross-checks

- GP audited+pending must equal 199 every year (verifier enforces it).
- Audit years (last run): 2022-23 186/13, 2023-24 199/0, 2024-25 199/0,
  2025-26 109/90, 2026-27 0/199 (audited/pending).
- 2 GP plan pages 404 on the portal for 2026-27 (254789, 254834).
