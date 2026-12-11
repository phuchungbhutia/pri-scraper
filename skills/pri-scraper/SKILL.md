---
name: pri-scraper
description: Reproduce, extend or debug the Sikkim PRI audit-analytics pipeline in this repo (eGramSwaraj + AuditOnline scraping -> SQLite/CSV/JSON -> GitHub Pages dashboard). Use when working on pri-scraper, rebuilding or re-verifying Sikkim panchayat finance/audit data, or changing its dashboard.
---

# PRI Scraper (Sikkim PRI audit analytics)

Repo: https://github.com/phuchungbhutia/pri-scraper · Live: https://phuchungbhutia.github.io/pri-scraper/

Read only the reference you need:
- `references/endpoints.md` - verified portal URLs, parameters and their traps.
- `references/pipeline.md` - repo layout, data shapes, row counts, workflows.
- `references/gotchas.md` - PowerShell, bot guards, CORS, session quirks.

## Fast path

```powershell
$env:PYTHONUTF8="1"
python scraper/fetch_egram.py            # accounts + plans + profiles (resumable)
python scraper/fetch_auditonline.py      # AuditOnline GP drill-downs + ZP register
python scraper/verify_audit_sources.py   # re-verify every audit year
python scraper/build_database.py         # SQLite + CSV + dashboard JSON
python test/validate_data.py            # committed-data checks
node --check docs/app.js
python -m http.server 8777              # demo: http://localhost:8777/docs/
git add -A; git commit -m "..."; git push # CI + Pages deploy automatically
```

## Non-negotiable rules

1. **No raw data in git.** `data/raw/` is gitignored and regenerable; commit only `data/clean/`, `data/audit_db.sqlite` and `docs/data/`.
2. **Fresh clone must stay clean.** `build_database.py` refuses to run when `data/raw/` is absent - never bypass that guard.
3. **Honest labels only.** Voucher data is login-gated; do not invent payee/expenditure figures. Pending audits stay "Pending" - FY 2025-26 genuinely has 90 pending GPs.
4. **Verify against the portal before claiming a number.** Re-fetch with the scripts; never trust a remembered count.
5. **Only install verified portal files.** Non-HTML/JSON responses are session/bot pages - inspect before parsing.
6. **PowerShell traps** (read `references/gotchas.md` before writing shell one-liners).
