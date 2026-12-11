# Gotchas that cost real time

## PowerShell (Windows shell used here)

- No `&&` chaining - use `;` or separate calls.
- `$Input` is reserved; avoid it as a variable name.
- Use `${Var}:` braces when a colon follows a variable.
- Native commands that write to stderr look like errors (exit 1) even on
  success - judge by the output text, e.g. `git push` prints its progress to
  stderr but succeeds.
- Quoted globs do NOT expand: `python -m py_compile scraper\*.py` fails; use
  `Get-ChildItem scraper\*.py` or list files.
- `Select-Object -First N` on a native command's output stops the producer
  (broken pipe) - never truncate a running fetch that way; redirect instead.
- No heredocs; complex inline `python -c` quoting breaks - write a temp .py.

## AuditOnline

- Summary pages (`gpLevelAuditStatusReport.htm`, district report pages) are
  bot-guarded: plain requests get a ~2-3 KB challenge page, and the Angular
  APIs return `{}` unless the page flow is right.
- The drill-down JSON (`gpLevelDataForExcelDownload.htm`) is public from a
  warmed session with browser UA + Referer - use that, not the summary API.
- `lbtc` is the tier: 3 = Village Panchayat. ZP rows come from
  `dpWithAuditReportGeneratedDetailByState.htm`, not `lbtc=1/2`.
- Empty response body means "no rows" for a valid type; `Invalid type: X`
  means the type name is wrong. Persist `[]` so "no rows" != "not fetched".
- Cross-origin: an eGramSwaraj page cannot fetch auditonline.gov.in (CORS) -
  run audit probes from an AuditOnline tab.

## eGramSwaraj

- Plan pages: `plan_code=` must be present (empty is fine); omitting the
  parameter is HTTP 400.
- Accounts feed is district+scheme only - do not claim per-unit filtering.
- Warm the session on the report page before JSON endpoints.
- Scheme 3744 returns nothing for Sikkim - record 0 rows, don't hide it.

## Data honesty

- FY 2025-26 has 90 pending GP audits as published - it is not a bug.
- Voucher-level data is login-gated; leave voucher columns empty/labelled.
- Indicative activity costs are mostly ₹0 as published - flag neutrally.
- `data/raw/` is gitignored: a fresh clone has no raw data and
  `build_database.py` intentionally exits without overwriting committed data.
