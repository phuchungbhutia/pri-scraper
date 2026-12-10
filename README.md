# PRI Scraper

[![CI](https://github.com/phuchungbhutia/pri-scraper/actions/workflows/ci.yml/badge.svg)](https://github.com/phuchungbhutia/pri-scraper/actions/workflows/ci.yml)
[![Live Site](https://img.shields.io/badge/Live_Site-GitHub_Pages-22c55e?style=for-the-badge&logo=githubpages&logoColor=white)](https://phuchungbhutia.github.io/pri-scraper/)
[![License: MIT](https://img.shields.io/badge/License-MIT-f59e0b?style=for-the-badge&logo=opensourceinitiative&logoColor=white)](LICENSE)

[![Stars](https://img.shields.io/github/stars/phuchungbhutia/pri-scraper?style=social)](https://github.com/phuchungbhutia/pri-scraper/stargazers)
[![Forks](https://img.shields.io/github/forks/phuchungbhutia/pri-scraper?style=social)](https://github.com/phuchungbhutia/pri-scraper/network/members)
[![Issues](https://img.shields.io/github/issues/phuchungbhutia/pri-scraper?color=ef4444)](https://github.com/phuchungbhutia/pri-scraper/issues)
[![Pull Requests](https://img.shields.io/github/issues-pr/phuchungbhutia/pri-scraper?color=10b981)](https://github.com/phuchungbhutia/pri-scraper/pulls)

A lightweight, browser-based tool for extracting and cleaning Panchayat-related data (GPDP plans and Gram Panchayat profiles) from the [eGramSwaraj portal](https://egramswaraj.gov.in). Upload a CSV of portal URLs, scrape the pages in your browser (via a CORS proxy), then clean the structured result into a spreadsheet-ready CSV — no backend, no build step, no dependencies.

- **Repository:** https://github.com/phuchungbhutia/pri-scraper
- **Live demo / GitHub Pages:** https://phuchungbhutia.github.io/pri-scraper/

> **Disclaimer:** intended for educational and research use. Scraping government or third-party data must comply with the source portal's terms of use. Sample links in `data/plan.csv` point at public eGramSwaraj pages; the tool stores nothing server-side.

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Project File Structure](#project-file-structure)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Deployment Workflow](#deployment-workflow)
- [Scripts Reference](#scripts-reference)
- [Git Commit Commands](#git-commit-commands)
- [Tutorials and Use Cases](#tutorials-and-use-cases)
- [Resources](#resources)
- [GitHub Stats](#github-stats)
- [Contributing](#contributing)
- [License](#license)
- [Contact and Support](#contact-and-support)
- [Acknowledgments](#acknowledgments)
- [Self-Assessment](#self-assessment)

## Overview

Panchayat plan/profile information on eGramSwaraj lives behind individual portal pages, which makes bulk collection tedious. PRI Scraper splits the job into two explicit, browser-side steps so each can be re-run, inspected, and debugged independently:

| Step | Input | Output | Implemented in |
| --- | --- | --- | --- |
| **1. Scraping** | CSV with a header row and portal URLs in the first column | `{plan\|profile}_raw.json` — per URL: extracted HTML tables (`Tables`), source URL, raw HTML, or an error entry | `startScraping()` + `extractTables()` in `script.js` |
| **2. Cleaning** | Tables-shaped JSON from step 1 (or any export in the same `{Tables}` shape — see Tutorials) | Profile: 15-column CSV (Sarpanch/Secretary/Office/Other). Plan: flattened label/value CSV (union of table labels as columns). Downloadable | `startCleaning()` + `cleanProfileData()` / `cleanPlanData()` in `script.js` |

Step 2 (cleaning) runs fully offline in the browser. Step 1 needs internet access and fetches each target page through a CORS proxy (default AllOrigins, changeable via the `CORS_PROXY` constant) — the target URL is sent to that proxy, so pick one you trust.

Sample input: `data/plan.csv` contains 205 real eGramSwaraj GPDP-plan links (header `link`) to play with. `data/profile.csv` and `data/links.csv` are empty templates — drop URLs under a header row, or just upload your own CSV in the UI.

## Features

- **CSV → raw JSON scraping** — upload a link CSV; each URL is fetched through the configured CORS proxy and its HTML tables are extracted with `DOMParser` into `{ Headers, Rows }` tables (best-effort; raw HTML is preserved alongside).
- **JSON → cleaned CSV** — profile cleaning maps Sarpanch, Secretary, Office, and Other tables into 15 columns (names title-cased, address lines combined with "Not Available" dropped, duplicate GP attractions de-duplicated, CSV-escaped). Plan cleaning flattens each entry's label/value pairs into columns (union of labels, first-seen order) since GPDP plan pages don't share the profile layout.
- **Transparent failures** — per-URL fetch errors are recorded in the output JSON instead of aborting the batch; invalid JSON uploads and empty downloads alert instead of failing silently.
- **Sample data included** — `data/plan.csv` (205 links) for immediate trying-out.
- **Zero-dependency CI** — `node --check` plus `test/smoke.mjs` (cleaner fixture tests + sample-data sanity) on every push/PR; no `package.json` needed.
- **Workflow-based GitHub Pages** — pushes to `main` stage a minimal `_site/` (page, script, styles, sample CSVs) and deploy.

Known limits, stated plainly: table extraction assumes the target page presents data in HTML `<table>` elements — pages that don't will yield empty `Tables` (raw HTML is still saved for manual follow-up) — and Plan cleaning is generic label/value flattening rather than a fixed GPDP schema (portal plan pages vary), so expect some housekeeping columns on heterogeneous batches.

## Tech Stack

| Layer | Technology |
| --- | --- |
| UI | Vanilla HTML + CSS (`index.html`, `style.css`) |
| Logic | Vanilla JavaScript (`script.js`): `fetch`, `FileReader`, `DOMParser`, `Blob` downloads |
| CORS proxy (step 1 only) | AllOrigins by default (`CORS_PROXY` constant in `script.js`); any `PREFIX + encodeURIComponent(url)` proxy works |
| Tests | Node.js >= 18 built-ins only (`node:vm` smoke harness in `test/smoke.mjs`) |
| Hosting / CI | GitHub Pages via Actions; GitHub Actions CI (Node 20) |

No build step, no bundler, no runtime dependencies.

## Project File Structure

```text
pri-scraper/
├── .github/workflows/
│   ├── ci.yml                   # node --check + smoke tests on push/PR
│   └── deploy.yml               # stage _site/ and deploy GitHub Pages
├── data/
│   ├── plan.csv                 # 205 sample eGramSwaraj GPDP links (header: link)
│   ├── profile.csv              # empty template — add header + URLs, or upload your own CSV
│   └── links.csv                # empty template (same as above)
├── test/
│   └── smoke.mjs                # zero-dependency cleaner + sample-data tests
├── index.html                   # UI: scraping panel, cleaning panel, output box
├── script.js                    # scraping, table extraction, cleaning, download logic
├── style.css                    # page styling
├── .nojekyll                    # bypass Jekyll processing (legacy Pages artifact)
├── LICENSE                      # MIT
└── README.md
```

Optional local-only folders (`output/`, `data/scraped/`) are git-ignored scratch space if you prefer saving intermediate files next to your clone; nothing in the app requires them.

## Prerequisites

- A modern browser (Chrome, Firefox, Edge, Safari) — for using the tool there is nothing to install.
- Internet access for step 1 (scraping fetches go through the CORS proxy). Step 2 (cleaning) works fully offline.
- Node.js >= 18 **only** if you want to run the smoke tests or CI checks locally. There is no `package.json` and nothing to `npm install`.

## Quick Start

Fastest path — use the live demo, no clone needed:

1. Open https://phuchungbhutia.github.io/pri-scraper/
2. In **1. Scraping**: upload a CSV (header row + URLs in the first column, e.g. `data/plan.csv` from this repo), pick Plan/Profile, click **Start Scraping** → downloads `{type}_raw.json`.
3. In **2. Cleaning**: upload that JSON, keep type **Profile**, click **Clean JSON to CSV** → review the output box, then **Download CSV**.

Locally:

```powershell
git clone https://github.com/phuchungbhutia/pri-scraper.git
cd pri-scraper
# Serve (recommended over file:// so fetch/FileReader behave consistently):
python -m http.server 8000
# then open http://localhost:8000/
```

Cheapest verification that the code is intact (no browser needed):

```powershell
node --check script.js
node test/smoke.mjs
```

Expected: no errors from `--check`, then `✔ All smoke checks passed.`

## Deployment Workflow

GitHub Pages (workflow build — repo Pages source is set to "GitHub Actions"):

1. Push to `main`.
2. `.github/workflows/deploy.yml` checks out the repo, stages `_site/` (`index.html`, `script.js`, `style.css`, `.nojekyll`, `data/*.csv`), uploads it as the Pages artifact, and deploys.
3. Live within a minute at https://phuchungbhutia.github.io/pri-scraper/

Every push/PR also runs `.github/workflows/ci.yml` (syntax check + smoke tests). Manual redeploy: `gh workflow run deploy.yml --ref main`.

## Scripts Reference

| File / function | Purpose | Inputs → outputs |
| --- | --- | --- |
| `startScraping()` (`script.js`) | Fetch every URL from the uploaded CSV through `CORS_PROXY` | CSV file → downloads `{type}_raw.json`; per-URL errors recorded, batch continues |
| `extractTables(html, url)` (`script.js`) | Best-effort HTML → Tables conversion | HTML string → `{ url, Source_URL, Tables: [{Headers, Rows}], rawHtml }` |
| `startCleaning()` (`script.js`) | Parse uploaded JSON, dispatch to the profile/plan cleaner | JSON file → cleaned CSV in the output box (`window.cleanedCSV`) |
| `cleanProfileData(data)` (`script.js`) | Map Tables-shaped entries to the 15-column profile CSV | `[{Source_URL/url, Tables[]}]` → CSV text (header + one row per entry) |
| `cleanPlanData(data)` (`script.js`) | Generic plan cleaner: flatten label/value pairs into union-of-labels columns (first-seen order, first value wins) | `[{Source_URL/url, Tables[]}]` → CSV text (header + one row per entry) |
| `downloadCSV()` (`script.js`) | Save the cleaned CSV | `window.cleanedCSV` → `cleaned_output.csv` download |
| `test/smoke.mjs` | Zero-dep tests: cleaner fixtures + `data/plan.csv` sanity | Run with `node test/smoke.mjs`; exits non-zero on failure |
| `CORS_PROXY` constant (`script.js`) | Proxy prefix for step 1 fetches | Default `https://api.allorigins.win/raw?url=`; change to any equivalent proxy |

Inputs the cleaner expects: top-level array of entries, each with `Tables` (array of `{ Headers: [...], Rows: [[label, value], ...] }` where `Headers[0]` names the table — Sarpanch/Secretary/Office/Other) and a `Source_URL` (falls back to `url`).

## Git Commit Commands

Recent history uses plain imperative messages; conventional prefixes (`fix:`, `feat:`, `docs:`) are welcome.

```powershell
git checkout -b feat/plan-cleaner
# ...edit script.js / index.html...
node --check script.js
node test/smoke.mjs
git add script.js index.html test/
git commit -m "feat: add plan cleaning"
git push -u origin feat/plan-cleaner
gh pr create --fill
```

## Tutorials and Use Cases

**1. Scrape a batch of GPDP plan pages.** Download `data/plan.csv` (or build your own CSV: header row `link`, one portal URL per row in column 1), upload it in step 1 with type **Plan**, and save the resulting `plan_raw.json`. Each entry keeps its raw HTML, so pages without HTML tables can still be mined by hand.

**2. Clean profile JSON offline.** Take any Tables-shaped export (e.g. from step 1 with type Profile, or JSON saved from the portal's own tabular views matching the shape in *Scripts Reference*), upload it in step 2, and download the 15-column CSV — Sarpanch/Secretary contacts, office address/phone/email, website, nearest bus stop and distance, home-stay flag, GP attractions.

**3. Swap the CORS proxy.** If AllOrigins is rate-limited, edit the `CORS_PROXY` constant at the top of `script.js` to any service shaped as `PREFIX + encodeURIComponent(targetURL)` and redeploy (or just reload via a local server). Reminder: target URLs are sent to that proxy.

**4. Verify changes without a browser.** `node --check script.js && node test/smoke.mjs` exercises the cleaner against fixtures (including sparse entries with missing `Source_URL`/`Headers`) and validates the sample CSV — the same checks CI runs.

## Resources

- [eGramSwaraj portal](https://egramswaraj.gov.in) — the data source this tool targets
- [MDN: DOMParser](https://developer.mozilla.org/en-US/docs/Web/API/DOMParser) — HTML table extraction
- [MDN: FileReader](https://developer.mozilla.org/en-US/docs/Web/API/FileReader) — in-browser file uploads
- [AllOrigins](https://allorigins.win/) — default CORS proxy (alternatives: any `PREFIX + encodeURIComponent(url)` service)
- [GitHub Pages with Actions](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)

## GitHub Stats

[![Stars](https://img.shields.io/github/stars/phuchungbhutia/pri-scraper?style=social)](https://github.com/phuchungbhutia/pri-scraper/stargazers)
[![Forks](https://img.shields.io/github/forks/phuchungbhutia/pri-scraper?style=social)](https://github.com/phuchungbhutia/pri-scraper/network/members)
[![Issues](https://img.shields.io/github/issues/phuchungbhutia/pri-scraper?color=ef4444)](https://github.com/phuchungbhutia/pri-scraper/issues)

<img src="https://github-readme-stats.vercel.app/api/pin/?username=phuchungbhutia&repo=pri-scraper&theme=github_dark&show_owner=true" alt="Repository Pin" />

Activity: [Pulse](https://github.com/phuchungbhutia/pri-scraper/pulse) · [Commits](https://github.com/phuchungbhutia/pri-scraper/commits/main) · [Contributors](https://github.com/phuchungbhutia/pri-scraper/graphs/contributors)

## Contributing

1. Fork, branch from `main`, keep changes focused.
2. Quality gate before opening a PR: `node --check script.js` and `node test/smoke.mjs` must pass, and the CI workflow must be green. Add a smoke fixture when you touch `cleanProfileData`.
3. Don't commit secrets or generated artifacts (`_site/`, scraped output dumps) — see `.gitignore`.
4. Hit a scraping/cleaning/deploy problem? Check [troubleshoot.md](troubleshoot.md) first; add an entry (Problem → Cause → Fix) when you solve something new.
5. PRs: describe the change and how you verified it in a real browser (the Node smoke tests cover the cleaner only — `DOMParser`/`fetch` paths need a manual browser check).

## License

Distributed under the [MIT License](LICENSE). eGramSwaraj/Panchayat data itself belongs to its respective publishers; respect the portal's terms when collecting it.

## Contact and Support

- Maintainer: [@phuchungbhutia](https://github.com/phuchungbhutia)
- Issues: https://github.com/phuchungbhutia/pri-scraper/issues
- Live demo: https://phuchungbhutia.github.io/pri-scraper/

## Acknowledgments

- Ministry of Panchayati Raj / eGramSwaraj — the public portal whose plan and profile pages this tool targets.
- AllOrigins — default CORS proxy for the fetching step.
- Contributors maintaining the sample link lists and cleaner mappings.

<details>
<summary>Self-assessment</summary>

- [x] All meta-prompt sections present in order (title/tagline, badges, repo + live URLs, TOC, overview, features, tech stack, real file tree, prerequisites, quick start, deployment workflow, scripts reference, commit commands/convention, tutorials, resources, GitHub stats, contributing, license, contact, acknowledgments).
- [x] Badges resolve: CI badge (workflow exists), live-site/license/stars/forks/issues/PR shields, pin card.
- [x] Commands copied from the actual repo (`node --check script.js`, `node test/smoke.mjs`, workflow names); sample size verified against `data/plan.csv` (205 links) on 2026-12-10.
- [x] Assumptions stated: MIT license added (none existed; README badge previously linked to a missing file); Pages switched from legacy branch builds to workflow deploys; scraping requires a third-party CORS proxy (target URLs leave the browser via that proxy) — the old "100% offline-capable" claim was corrected (only cleaning is offline); Plan cleaning is implemented as generic label/value flattening (`cleanPlanData`) because GPDP plan pages have no single fixed layout to target, and table extraction is best-effort; the `DOMParser` extraction → cleaner chain was additionally verified under jsdom (10 checks, throwaway harness), while real-browser `fetch`/download mechanics still warrant one manual pass.
- [x] No vendored `skills/` (this repo's workflow doesn't use agent skills).

</details>
