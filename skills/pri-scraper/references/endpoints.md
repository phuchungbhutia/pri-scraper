# Verified portal endpoints (probed live, 2026-12-11)

State: Sikkim `state_code=11`. District (ZP) codes: 216 Gangtok, 217 Mangan,
218 Namchi, 219 Gyalshing, 300083 Pakyong, 300084 Soreng.

## eGramSwaraj (https://egramswaraj.gov.in/)

| Purpose | Endpoint |
| --- | --- |
| ZP list | `gpProfileZpReport.do?stateId=11&year=<FY>` |
| GP list | `gpProfileGpReport.do?stateId=11&code=<district>&year=<FY>` |
| GP profile | `getZpProfileDetails.do?lbc=<LGD>` (also `viewGpProfile.do?localBodyCode=<LGD>&stateCode=11`) |
| GPDP plan | `approveactionforgpdp.do?gp_code=<LGD>&planyrflg=<FY>&state_code=11&plan_code=<code-or-empty>&local_body_typ_cd=3` |
| ZP accounts | `recExpZpNew.do?finYear=<FY>&schemeCode=3287&stateCode=11` |
| GP accounts | `recExpVpNew.do?finYear=<FY>&schemeCode=3287&stateCode=11&districtCode=<district>` |

Verified traps:
- **`plan_code` must be present, may be empty.** Omitting it returns HTTP 400.
- **No per-unit filter on accounts.** Extra LGD params are ignored; the feed is
  district+scheme only. Per-unit views come from our own ledger.
- GP rows name fields `bpCode`/`bpName` (portal quirk) and omit `totUb` -
  derive closing = opening + receipts - payments.
- Scheme `3744` returns 0 rows for Sikkim; `3287` = XV Finance Commission.
- `voucherWiseReport.do` / voucher detail are **login-gated** (HTTP 400
  unauthenticated, in-session and same-origin all fail).
- eGramSwaraj audit-report pages do **not** store audit data - their JS calls
  AuditOnline APIs (`auditReportGeneratedReport.service.js`).

## AuditOnline (https://auditonline.gov.in/)

| Purpose | Endpoint |
| --- | --- |
| GP-tier drill-down JSON | `gpLevelDataForExcelDownload.htm?stateCode=11&auditYear=<FY>&zpCode=<district>&lbtc=3&type=<Type>` |
| ZP audit-report register | `dpWithAuditReportGeneratedDetailByState.htm?year=<FY>&stateCode=11` |
| GP summary page | `gpLevelAuditStatusReport.htm` (POST stateCode/lbtc/auditYear) |

- Valid `type` values (probed): `Audited`, `PendingAudit`, `ObsInReport`,
  `MajorObs`, `HighRisk`, `ModerateRisk`, `LowRisk`, `ZeroParas`,
  `FistReportResponse` (typo is the portal's), `AuditorReviewResponse`,
  `SettlementReport`, `ActionImplemented`. `ActionUnderImplementation` is
  rejected (`Invalid type`). Empty body = valid type with no rows.
- Row shapes: `zp_code, zp_name, bp_name, gp_code, gp_name, scheme_name,
  audit_status`; observations add `category_name, sub_category_name,
  severity_type, count`; ZP register rows: `code, name, count, auditPeriod,
  scheduleStartDate, scheduleEndDate, scheme`.
- `lbtc=3` is Village Panchayat. ZP data is a separate Angular report, not
  `lbtc=1/2/4` (those return empty for Sikkim).
- Summary pages are bot-guarded for plain requests; the drill-down JSON works
  from a warmed `requests` session with a browser UA + Referer.
