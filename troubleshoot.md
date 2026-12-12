# PRI Scraper — Troubleshooting

Every problem that cost more than ~15 minutes to diagnose, with symptom → cause → fix.
Found during the 2026-12-10 repo repair; see `README.md` for normal usage.

---

## 1. Setup & Environment

### 1.1 Scraping fails for every fresh visitor: CORS proxy returns 403

- **Problem:** Step 1 completes but every entry in `{type}_raw.json` is `{ "url": ..., "error": ... }`; browser console shows `403 Forbidden` on `https://cors-anywhere.herokuapp.com/...`.
- **Cause:** The `cors-anywhere.herokuapp.com` *demo* server is opt-in gated — each visitor must click "unlock" in their own browser before it proxies anything. As shipped, scraping was broken for anyone who had not done that ritual.
- **Fix:** The proxy is now a named constant at the top of `script.js`:

  ```js
  const CORS_PROXY = "https://api.allorigins.win/raw?url=";
  // fetch(CORS_PROXY + encodeURIComponent(url))
  ```

  AllOrigins needs no opt-in. Any service shaped as `PREFIX + encodeURIComponent(targetURL)` can replace it. Verify a proxy from the command line before wiring it in:

  ```powershell
  curl.exe "https://api.allorigins.win/raw?url=https%3A%2F%2Fexample.com"
  ```

  Note the privacy implication: target URLs are sent to the chosen proxy (step 1 only; step 2 cleaning never leaves the browser).

### 1.2 README claimed folders and a license that didn't exist

- **Problem:** The folder-structure section listed `output/`, `data/scraped/*.json`, and `LICENSE`; none existed in the tree. The License badge linked to a missing file, and the License section linked to `https://chatgpt.com/c/LICENSE`.
- **Cause:** README was written aspirationally (and partly template-generated) without being checked against the committed tree.
- **Fix:** README rewritten against the real tree; MIT `LICENSE` added; `output/` and `data/scraped/` documented as optional git-ignored scratch dirs; `data/profile.csv` / `data/links.csv` documented as empty templates (`data/plan.csv` is the real 205-link sample).

### 1.3 `style.css` truncated mid-rule; styles duplicated inline

- **Problem:** `style.css` ended abruptly at `button:hover { ba` (no closing); `index.html` carried a second inline `<style>` block duplicating body/textarea rules, so the two could drift.
- **Cause:** Incomplete file write committed as-is; inline styles added instead of editing the stylesheet.
- **Fix:** Completed the hover rule in `style.css`, moved the textarea height (200px) into the stylesheet, and removed the inline `<style>` block from `index.html` (single source of truth).

---

## 2. Runtime: Scraping & Downloading

### 2.1 Scraped JSON couldn't be cleaned — the two steps never connected

- **Problem:** Even when fetching worked, step 2 had nothing usable: step 1 saved `{ url, rawHtml }` placeholders (the code literally said "Use DOMParser, regex, or custom parser here"), while `cleanProfileData` consumes `{ Source_URL, Tables: [{Headers, Rows}] }`.
- **Cause:** The HTML→Tables conversion layer was never written.
- **Fix:** `extractTables(html, sourceUrl)` in `script.js` runs the fetched HTML through `DOMParser`, converts every `<table>` to `{ Headers: first row, Rows: remaining rows }` (cell text whitespace-normalised), and returns `{ url, Source_URL, Tables, rawHtml }`. Raw HTML is retained so table-less pages aren't lost. Extraction is best-effort: it assumes data lives in HTML tables.

### 2.2 Fetch failures were silent or abortive

- **Problem:** A non-OK proxy response (403/429/500) was saved as if it were page HTML; a batch page failure produced garbage tables downstream instead of a recorded error.
- **Cause:** `response.text()` was called without checking `response.ok`.
- **Fix:** Check `response.ok` and throw `HTTP <status>`; the per-URL `try/catch` records `{ url, error }` and the batch continues with the next URL.

### 2.3 CSV parsing assumed a pristine header + first column

- **Problem:** `lines.slice(1).map(l => l.split(",")[0])` kept blank lines, stray whitespace, a possible BOM, and any non-URL text as "URLs" to fetch.
- **Cause:** Naive split without validation.
- **Fix:** Strip BOM, split on `/\r?\n/`, trim the first column, and keep only values matching `/^https?:\/\//i`. Documented format: header row + URLs in column 1 (`data/plan.csv` follows it).

---

## 3. Runtime: Cleaning

### 3.1 "Plan" cleaning produced an empty file with no explanation

- **Problem:** Selecting type **Plan** in step 2 left the output box empty and **Download CSV** saved an empty file.
- **Cause:** `startCleaning` had `type === "profile" ? cleanProfileData(json) : ""` — plan cleaning was never implemented, and the empty string was indistinguishable from an empty result.
- **Fix:** Non-profile types now put an explicit "not implemented yet" notice in the output box and clear `window.cleanedCSV`; `downloadCSV()` alerts when there is nothing cleaned yet instead of downloading an empty file. Implementing a plan cleaner remains future work.
- **Update (same day):** Plan cleaning was then implemented generically as `cleanPlanData` — every label/value pair across an entry's tables is flattened into union-of-labels columns (first-seen order, first value wins on repeats, CSV-escaped), since GPDP plan pages have no fixed layout to target. Covered by fixtures in `test/smoke.mjs` (incl. table-less entries and repeated labels), and the HTML→extract→clean chain for both types was verified under jsdom.

### 3.2 Cleaner crashed on sparse real-world JSON

- **Problem:** `TypeError` when a table lacked `Headers` (`t.Headers[0]`), when an entry had `url` but no `Source_URL` (`.replace` on `undefined`), or when a cell value was numeric/null.
- **Cause:** Direct property access on optional fields, no coercion before string methods.
- **Fix:** Guards throughout `cleanProfileData`: `String(t?.Headers?.[0] ?? "")`, `entry.Source_URL || entry.url || ""`, `String(... ?? "")` coercions in `extract`/`formatName`/`getAttractions`/row serialisation. Covered by a sparse-entry fixture in `test/smoke.mjs`.

### 3.3 Invalid JSON upload threw an uncaught error

- **Problem:** Uploading a non-JSON `.json` file crashed the handler with `SyntaxError` and no user feedback.
- **Cause:** `JSON.parse` outside any `try/catch`.
- **Fix:** Wrapped parse in `try/catch` → `alert("Could not parse JSON: ...")`.

---

## 4. Publishing & Repo

### 4.1 Pages deploy workflow was stale and never the active build

- **Problem:** `deploy.yml` pinned `upload-pages-artifact@v2` / `deploy-pages@v2` (v2 artifact actions were shut down by GitHub), while the repo's Pages build type was `legacy` (branch `/` deploy) — so the workflow was decorative and no runs were visible.
- **Cause:** Workflow authored once in 2025 and never updated; Pages later (re)configured to legacy branch builds.
- **Fix:** Pages build type switched to `workflow` (`gh api -X PUT repos/phuchungbhutia/pri-scraper/pages -f build_type=workflow`); `deploy.yml` modernised to `checkout@v4` / `configure-pages@v4` / `upload-pages-artifact@v3` / `deploy-pages@v4`, staging only public files into `_site/` (no `.github/` in the artifact), plus `workflow_dispatch` for manual redeploys. Verified with a dispatched run + live fetch of the new `script.js`.

### 4.2 "100% offline-capable and privacy-friendly" was false for step 1

- **Problem:** README advertised full offline capability, but scraping *requires* network fetches through a third-party CORS proxy (target URLs leave the machine).
- **Cause:** Marketing copy never reconciled with the architecture.
- **Fix:** README now states precisely: cleaning is fully offline; scraping sends target URLs to the configured proxy. Plumbing the proxy choice centrally (`CORS_PROXY`) keeps that surface auditable in one line.

### 4.3 No automated check existed for a browser-only app

- **Problem:** A JS syntax error or cleaner regression could only be caught by manually opening the page.
- **Cause:** No `package.json`/test harness; the app is static files.
- **Fix:** Zero-dependency Node harness (`node --check script.js` + `test/smoke.mjs`, which loads `script.js` in a `vm` sandbox and exercises the pure `cleanProfileData` — including the sparse-entry crash cases — plus `data/plan.csv` sanity). Wired into `.github/workflows/ci.yml` on push/PR. Browser-only paths (`DOMParser`, `fetch`, downloads) still need a manual browser check — the smoke tests honestly cover only the cleaner and syntax. **Follow-up verification (2026-12-10):** the `DOMParser` extraction path was additionally exercised end-to-end under jsdom (profile + plan HTML fixtures chained through both cleaners, 10 checks) in a throwaway harness; real-browser `fetch`/download mechanics still warrant a manual pass.

### 4.4 GitHub-side deploy-pages outage: "No artifacts named github-pages were found" (2026-12-10 ~17:34Z)

- **Problem:** Four consecutive `deploy.yml` runs failed at the Deploy step with `Found 0 artifact(s)` / `No artifacts named "github-pages" were found for this workflow run`, despite the Upload step succeeding and the `github-pages` artifact being visible via `GET /repos/{owner}/{repo}/actions/runs/{id}/artifacts`. The identical workflow had deployed successfully three times earlier the same day, and a diagnostic dispatch on an unrelated repo (`mlbb-database`, same action versions) failed with the identical error at the same minute.
- **Cause:** GitHub-side incident in the artifact-metadata search `deploy-pages@v4` relies on (status page lagged — it still reported "All Systems Operational"). Not a repo/workflow defect: nothing in the workflow or site files had changed since the last green deploy.
- **Fix:** None available repo-side — wait and re-dispatch (`gh workflow run deploy.yml --ref main`). The incident cleared within ~10 minutes; the next dispatch deployed cleanly and the live site served the new build. Lesson: when *upload* succeeds but *deploy* can't see the artifact, check a second repo before touching workflow versions.

---

## 5. Audit Pipeline & AuditOnline (2026-12-11)

### 5.1 GPDP plan page returned HTTP 400 without a plan_code

- **Problem:** Plan pages for units missing a `plan_code` were skipped entirely ("no code, no plan").
- **Cause:** The portal rejects requests that *omit* the `plan_code` parameter, but accepts it empty.
- **Fix:** Always send `plan_code=` (empty when unknown): `approveactionforgpdp.do?gp_code=…&planyrflg=…&state_code=11&plan_code=&local_body_typ_cd=3`. Verified live for GP and ZP units; the fetcher no longer needs discovered plan codes.

### 5.2 eGramSwaraj accounts feed has no per-unit filter

- **Problem:** The "Accounts" button opened raw district-wide, scheme-wise JSON, not the unit's own figures.
- **Cause:** Probed `bpCode`, `gpCode`, `localBodyCode`, `lbc` on `recExpVpNew` - every extra LGD parameter is ignored; only `districtCode` + `schemeCode` filter.
- **Fix:** The dashboard's Accounts action now filters its own Unit Ledger by LGD code + FY; the raw district JSON is kept as a secondary "JSON" pill for provenance, and the section note explains why.

### 5.3 AuditOnline summary pages are bot-guarded, but drill-down JSON is public

- **Problem:** `gpLevelAuditStatusReport.htm` POST returned a 3 KB challenge page from plain requests (and the API returned `{}`).
- **Cause:** Bot protection on the rendered summary page / its API.
- **Fix:** The drill-down endpoint `gpLevelDataForExcelDownload.htm?stateCode=11&auditYear=…&zpCode=…&lbtc=3&type=…` is reachable from a plain warmed `requests` session (Referer set). `fetch_auditonline.py` uses only that, storing `[]` for empty results so "no rows" is distinguishable from "not fetched".

### 5.5 ZP rows returned `{}` from the GP-tier API

- **Problem:** `lbtc=1/2/4` returned empty for Sikkim, so the ZP register was missing.
- **Cause:** Zilla Panchayat data has a separate Angular report, not the GP tier endpoint.
- **Fix:** `dpWithAuditReportGeneratedDetailByState.htm?year=…&stateCode=11` returns the 6 ZPs with audit period, schedule dates, schemes and report count. Stored under `data/raw/auditonline/<FY>/zp/audit_reports.json`; ZPs absent from the list are recorded as Pending.

### 5.6 "90 pending" for FY 2025-26 looked wrong

- **Problem:** The audit card showed 109 audited / 90 pending for 2025-26 when it "should be all completed".
- **Cause:** Verified against AuditOnline's own district summary: 2024-25 is complete (199/199, 0 pending), but 2025-26 genuinely has 90 GPs still awaiting audit (Gangtok 4, Mangan 11, Namchi 31, Gyalshing 21, Pakyong 18, Soreng 5). Audits finish in the following year.
- **Fix:** None needed - the dashboard keeps the portal's honest status. The "Pending" filter and badge make the in-progress year explicit.

### 5.7 eGramSwaraj "reflects" AuditOnline data - how it was verified

- **Problem:** The task asked to re-verify all years "from both portals", but eGramSwaraj's GP/plan pages contain no audit-status fields (only incidental "audit fee" activity text).
- **Cause:** eGramSwaraj does not store audit status itself; its audit-report pages call AuditOnline APIs (`auditReportGeneratedReport.service.js` fetches `auditonline.gov.in/...`).
- **Fix:** `verify_audit_sources.py` re-fetches AuditOnline for every year and asserts (1) stored lists equal live lists, (2) audited + pending covers all 199 GPs exactly once, (3) the ZP register matches. All 5 years PASS. Its output (`docs/data/audit_verification.json`) documents the check.

### 5.8 PowerShell `Select-Object -First N` truncated a running fetch

- **Problem:** A fetch command piped into `Select-Object -First 12` exited with code 1 midway.
- **Cause:** PowerShell stops the upstream native command when the downstream cmdlet has enough objects (broken pipe).
- **Fix:** Never truncate native command output with `Select-Object -First`; redirect to a file or let it run fully.

### 5.9 Refresh needed a GitHub token in the browser

- **Problem:** One-click refresh required pasting a fine-grained token, stored in `localStorage`.
- **Cause:** `workflow_dispatch` is an authenticated GitHub API call and the dashboard is static.
- **Fix:** Optional Cloudflare Worker proxy (`proxy/worker.js`) holds `GH_TOKEN` server-side; the dashboard calls it with no token. Rate limiting via optional KV (5/IP/hour, 20/day) and the workflow's concurrency group. Scheduled weekly updates work with no token at all.

### 5.10 `data/raw/` excluded from git

- **Problem:** Raw portal pages were ~90+ MB of regenerable downloads.
- **Fix:** `.gitignore` now excludes `data/raw/`; the clean CSVs, SQLite DB and dashboard JSON remain versioned, and the weekly workflow re-fetches raw data as needed.

---

*Last updated 2026-12-11 alongside the multi-year audit pipeline (GP + ZP), AuditOnline integration and verification, tokenless refresh proxy, and the dashboard-as-root rewrite. Add an entry whenever a problem costs more than 15 minutes to diagnose.*


---

## 8. githubfixer verification pass (2026-12-12)

### 8.1 Thin lint workflow added alongside the full CI pipeline
- **Problem:** CI existed (`.github/workflows/ci.yml`) but there was no lightweight `lint.yml` gate; syntax regressions only surfaced inside the full pipeline run.
- **Cause:** the original repair pass optimised for one comprehensive workflow.
- **Fix:** added `.github/workflows/lint.yml` (byte-compile plus the existing py_compile, node --check and test/validate_data.py) so a fast, focused check runs on every push and pull request next to the full pipeline, which still regenerates outputs.
- Re-verified in the 2026-12-12 githubfixer pass across all 11 assigned repositories; see the lint workflow runs for the live result.
