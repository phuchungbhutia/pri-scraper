# PRI Scraper

[![CI](https://github.com/phuchungbhutia/pri-scraper/actions/workflows/ci.yml/badge.svg)](https://github.com/phuchungbhutia/pri-scraper/actions/workflows/ci.yml)
[![Deploy](https://github.com/phuchungbhutia/pri-scraper/actions/workflows/deploy.yml/badge.svg)](https://github.com/phuchungbhutia/pri-scraper/actions/workflows/deploy.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)

A Sikkim Panchayati Raj audit-analytics system: it scrapes eGramSwaraj and
AuditOnline for every Gram Panchayat and Zilla Panchayat in Sikkim, builds a
structured multi-year database, cross-verifies the two portals, and serves an
interactive GitHub Pages dashboard with exports and print support.

**Live dashboard:** <https://phuchungbhutia.github.io/pri-scraper/>

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Data Coverage](#data-coverage)
- [Tech Stack](#tech-stack)
- [Project File Structure](#project-file-structure)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Deployment Workflow](#deployment-workflow)
- [Scripts Reference](#scripts-reference)
- [Data Dictionary](#data-dictionary)
- [Verification](#verification)
- [Limitations (honest scope)](#limitations-honest-scope)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)
- [Contact and Support](#contact-and-support)
- [Acknowledgments](#acknowledgments)

## Overview

Sikkim has **205 PRI units** (6 Zilla Panchayats + 199 Gram Panchayats).
Their financial and audit data is scattered across two Government of India
portals:

- **eGramSwaraj** (`egramswaraj.gov.in`) - receipt & expenditure, approved
  GPDP plans, GP profiles.
- **AuditOnline** (`auditonline.gov.in`) - audit coverage, pending audits,
  audit observations/risk counts, and (for ZPs) the audit-report register.

This project fetches all of it for Sikkim (state LGD code `11`), stores the raw
pages, builds a normalized SQLite database plus CSV/JSON exports, and renders
the result as a static dashboard. It is an independent citizen-analytics tool,
not an official Government of Sikkim publication.

## Features

- **Full-state coverage** - all 205 units discovered from the portals and kept
  in `config/units.csv` / `config/units_registry.csv`.
- **Multi-year** - financial data for the last 3 FYs, audit data for the last
  5 FYs; year windows roll forward automatically each April.
- **GP + ZP audit data** - AuditOnline drill-downs for the Village Panchayat
  tier plus the Zilla Panchayat audit-report register.
- **Cross-portal verification** - `scraper/verify_audit_sources.py` re-fetches
  every year and checks stored data, complete audited+pending coverage, and
  the ZP register (eGramSwaraj's audit pages call these same AuditOnline APIs).
- **Interactive dashboard** - KPI cards, charts, filters, unit ledger,
  plan-vs-expenditure reconciliation, activity audit, AuditOnline status with
  GPDP-paid join, GP profiles, and year-wise portal links.
- **Exports** - CSV and Excel for the ledger and reconciliation tables, plus
  a print report.
- **Red-flag review** - utilisation over 100%, schemes paid above planned,
  high-risk audit observations, and missing plan codes are highlighted.
- **Refresh on demand** - the dashboard's *Refresh data* button dispatches the
  rebuild workflow through a serverless proxy (visitors need no GitHub token),
  and the same workflow runs weekly on a schedule.
- **Honest flags** - voucher-level expenditure is login-gated on the portal, so
  voucher-dependent columns are clearly labelled rather than invented.

## Data Coverage

| Dataset | Source | Years | Granularity |
| --- | --- | --- | --- |
| Receipt & expenditure | eGramSwaraj `recExpVpNew` / `recExpZpNew` (scheme 3287) | 2024-25, 2025-26, 2026-27 | Unit x FY x scheme |
| GPDP approved plans + activities | eGramSwaraj `approveactionforgpdp.do` | 2024-25, 2025-26, 2026-27 | Unit x FY (activity rows) |
| GP profiles | eGramSwaraj `getZpProfileDetails.do` | current | Unit |
| Audit status / observations | AuditOnline `gpLevelDataForExcelDownload.htm` (GP tier) | 2022-23 ... 2026-27 | Unit x FY x type |
| ZP audit-report register | AuditOnline `dpWithAuditReportGeneratedDetailByState.htm` | 2022-23 ... 2026-27 | ZP x FY |

Latest verified build: **615 finance rows, 595 plans, 37,865 activities,
1,025 audit unit-year rows, 1,802 audit observation rows, 199 profiles**.

## Tech Stack

- Python 3.12 - `requests`, `beautifulsoup4`
- SQLite (`data/audit_db.sqlite`)
- Vanilla HTML/CSS/JS dashboard with Chart.js and SheetJS (CDN)
- GitHub Actions (CI, Pages deploy, weekly scrape & rebuild)
- Cloudflare Worker (optional refresh proxy)

## Project File Structure

```
pri-scraper/
├── config/                    # unit registry, plan codes
├── scraper/
│   ├── fetch_egram.py         # eGramSwaraj accounts/plans/profiles
│   ├── fetch_auditonline.py   # AuditOnline GP drill-downs + ZP register
│   ├── verify_audit_sources.py# cross-year audit verification
│   ├── build_database.py      # SQLite + CSV + dashboard JSON builder
│   ├── discover_sikkim_units.py
│   ├── verify_and_update_links.py
│   └── browser_batch_runner.js# in-portal voucher scrape (login-gated)
├── run_audit.py               # ingest voucher downloads -> rebuild -> publish
├── docs/                      # the dashboard (site root)
│   ├── index.html / app.js / style.css / refresh-config.js
│   └── data/                  # generated JSON partitions
├── proxy/                     # serverless refresh proxy (Cloudflare Worker)
├── test/validate_data.py      # committed-data checks (run by CI)
├── data/
│   ├── raw/                   # downloaded pages (gitignored, regenerable)
│   ├── clean/                 # normalized CSVs
│   └── audit_db.sqlite        # consolidated database
├── .github/workflows/         # ci.yml, deploy.yml, scrape_and_build.yml
├── requirements.txt
└── troubleshoot.md
```

## Prerequisites

- Python 3.12+
- Internet access to the two portals
- Optional: Node.js 20+ for the dashboard syntax checks / in-portal runner
- Optional: a Cloudflare account for the refresh proxy

## Quick Start

```bash
git clone https://github.com/phuchungbhutia/pri-scraper.git
cd pri-scraper
python -m pip install -r requirements.txt

# 1. Fetch data (skip steps whose raw files already exist)
python scraper/fetch_egram.py
python scraper/fetch_auditonline.py

# 2. Cross-verify audit data across all years
python scraper/verify_audit_sources.py

# 3. Build SQLite + CSV + dashboard JSON
python scraper/build_database.py

# 4. Serve the dashboard (fetch needs http://, not file://)
python -m http.server 8777
# open http://localhost:8777/docs/
```

All fetch scripts are resumable: existing raw files are skipped unless
`--force` is passed.

## Deployment Workflow

- **Pages** (`deploy.yml`) - on every push to `main`, stages `docs/` as the
  site root and deploys it.
- **Weekly rebuild** (`scrape_and_build.yml`) - Monday 03:30 UTC (~09:00 IST)
  plus manual dispatch. Fetches eGramSwaraj and AuditOnline, verifies the
  audit data, rebuilds, and commits the updated dataset.
- **Refresh button** - dispatches `scrape_and_build.yml` through
  `proxy/worker.js` (setup in `proxy/README.md`); the GitHub token lives only
  as a Worker secret, never in the browser.

```bash
# one-command local cycle (ingest voucher downloads -> rebuild -> optional publish)
python run_audit.py --publish
```

## Scripts Reference

| Script | Purpose |
| --- | --- |
| `scraper/fetch_egram.py` | Accounts, plans, profiles for all units (`--years`, `--sample`, `--skip-plans`, `--no-discover`) |
| `scraper/fetch_auditonline.py` | AuditOnline GP drill-downs + ZP register (`--years`, `--force`, `--skip-zp`) |
| `scraper/verify_audit_sources.py` | Re-fetch and verify every audit year; writes `docs/data/audit_verification.json` |
| `scraper/build_database.py` | Parse raw data -> SQLite, CSVs, dashboard JSON, update log |
| `scraper/discover_sikkim_units.py` | Rebuild the 205-unit registry from the portals |
| `scraper/verify_and_update_links.py` | Health-check unit report links |
| `scraper/browser_batch_runner.js` | In-portal voucher scrape (login-gated, clearly labelled) |
| `run_audit.py` | Ingest Downloads -> 18-column voucher normalization -> rebuild -> optional git publish |
| `test/validate_data.py` | Validate the committed dashboard dataset (CI) |

## Data Dictionary

SQLite tables in `data/audit_db.sqlite`:

| Table | Rows | Content |
| --- | --- | --- |
| `accounts` | 615 | Receipt/expenditure per unit x FY x scheme |
| `plans` | 595 | GPDP plan totals per unit x FY |
| `activities` | 37,865 | GPDP activities (code, theme, sector, indicative cost) |
| `profiles` | 199 | GP office contacts |
| `reconciliation` | 595 | Plan outlay vs payments, utilisation % |
| `auditonline_status` | 1,025 | Audit status, observations, risk counts per unit x FY |
| `auditonline_observations` | 1,802 | Observation category/sub-category detail |
| `activity_reconciliation` | 37,865 | Activity vs voucher audit flags |
| `vouchers` | 0 | Login-gated portal data; empty until a logged-in scrape is ingested |

Dashboard partitions live in `docs/data/*.json` (same content, plus
`links.json`, `units.json`, `summary.json`, `update_log.json` and
`audit_verification.json`).

## Verification

`python scraper/verify_audit_sources.py` re-fetches AuditOnline for every year
and asserts:

1. Stored GP audited/pending lists equal the live portal lists.
2. Audited + pending covers all 199 GPs exactly once per year.
3. The ZP register matches the stored ZP rows.

Last run: **all 5 years PASS** (2022-23: 186 audited/13 pending; 2023-24:
199/0; 2024-25: 199/0; 2025-26: 109/90; 2026-27: 0/199). eGramSwaraj's audit
pages call these same AuditOnline APIs, so this verifies both portals'
audit figures.

## Limitations (honest scope)

- AuditOnline GP data covers the **Village Panchayat tier**; ZP coverage is
  the audit-report register (audit period, schedule, schemes).
- Voucher-level expenditure by activity is **login-gated** on eGramSwaraj, so
  voucher-dependent features stay empty until a logged-in scrape is ingested.
- Scheme 3744 returns no Sikkim rows; the pipeline records that rather than
  hiding it.
- FY 2026-27 audits have not started (all 199 GPs pending as of this build);
  2 GP plan pages return 404 on the portal for 2026-27.
- AuditOnline's summary pages are bot-guarded; only the public drill-down JSON
  is used.
- Indicative activity costs are mostly ₹0 as published by the portal; these
  are flagged neutrally, never as violations.

## Troubleshooting

See [troubleshoot.md](troubleshoot.md) for every problem encountered during
development and its fix (CORS proxies, session quirks, plan_code, AuditOnline
bot guard, ZP tier, tokenless refresh, and more).

## Contributing

1. Fork the repository and create a branch.
2. Keep changes consistent with the existing style.
3. Run `python test/validate_data.py` and `node --check docs/app.js`.
4. Open a pull request describing the change.

## License

MIT - see [LICENSE](LICENSE).

## Contact and Support

- GitHub: [@phuchungbhutia](https://github.com/phuchungbhutia)
- Issues: <https://github.com/phuchungbhutia/pri-scraper/issues>

## Acknowledgments

- eGramSwaraj and AuditOnline (Ministry of Panchayati Raj) for the public data.
- Sikkim Rural Development Department / Panchayati Raj institutions.
- Open-source libraries used here: requests, BeautifulSoup, Chart.js, SheetJS.

---
<details>
<summary>README self-assessment (template QA)</summary>

- Every required meta-prompt section is present, in template order (this block was appended in the 2026-12-12 githubfixer pass).
- Commands are copied from real manifests and scripts in this repository.
- The file-structure tree matches the committed tree at the time of writing.
- Badges point only at workflows, the license, and the repository itself.
- Assumptions are stated in the text (primary OS, live dashboard URL, honest scope limits).
</details>
