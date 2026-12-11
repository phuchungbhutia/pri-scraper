/*
 * eGramSwaraj Multi-Unit Browser Batch Runner (Sikkim PRIs)
 * ----------------------------------------------------------
 * Run INSIDE an open https://egramswaraj.gov.in tab (DevTools console).
 * Same-origin fetch() with credentials — the browser-context twin of
 * scraper/fetch_egram.py. Downloaded files drop into ~/Downloads and are
 * ingested by `python run_audit.py` (or placed into data/raw/ directly):
 *   profile-{uid}.html          (GP profile page)
 *   plan-{uid}-{fy}.html        (GPDP approved-plan page)
 *   recexp-{district}-{fy}-3287.json  (receipt/expenditure API payload)
 *   accounts-{uid}-{fy}.csv     (voucher deep-scrape — see UNVERIFIED note)
 *
 * Endpoints below are the PROBED-REAL ones (2026-12-11). Registry:
 * config/units_registry.csv (generate: python scraper/discover_sikkim_units.py).
 *
 * UNVERIFIED SECTION — voucher deep scrape: voucherWiseReport.do returned
 * HTTP 400 for every public/session variant tried (even same-origin fetch
 * from a portal tab). It is very likely behind a logged-in PRI session.
 * If you are logged into the portal as a PRI user, the deep scrape may
 * work; it is included for completeness and clearly isolated. Files it
 * emits (accounts-{uid}-{fy}.csv) feed run_audit.py's 18-column
 * normalizer. Without a PRI login, skip it — the API pipeline covers
 * finance aggregates and scheme-level reconciliation.
 */
(async function runBatchAuditScraper() {
  "use strict";
  console.log("eGramSwaraj Multi-Unit Batch Runner — Sikkim PRIs");

  const file = await new Promise((resolve) => {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = ".csv";
    input.onchange = (e) => resolve(e.target.files[0]);
    input.click();
  });
  if (!file) return;

  const csvText = await file.text();
  const lines = csvText.split(/\r?\n/).filter((l) => l.trim().length > 0);
  const headers = lines[0].split(",").map((h) => h.trim().replace(/^"|"$/g, ""));
  const units = lines.slice(1).map((line) => {
    const cols = line.match(/(".*?"|[^",\s]+)(?=\s*,|\s*$)/g) || line.split(",");
    const obj = {};
    headers.forEach((h, i) => { obj[h] = (cols[i] || "").trim().replace(/^"|"$/g, ""); });
    return obj;
  });

  // Batch window (edit to split large runs; portal throttles aggressively)
  const BATCH_START = 0, BATCH_END = units.length;
  const targetUnits = units.slice(BATCH_START, BATCH_END);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const BASE = "https://egramswaraj.gov.in/";

  function triggerDownload(content, filename, type) {
    const blob = content instanceof Blob ? content
      : new Blob([content], { type: type || "text/plain;charset=utf-8;" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(link.href);
  }
  async function fetchText(url) {
    const r = await fetch(url, { credentials: "include" });
    if (!r.ok) throw new Error(url.slice(0, 80) + " -> HTTP " + r.status);
    return r.text();
  }

  async function scrapeProfile(unit) {
    const url = unit.profile_url ||
      BASE + "getZpProfileDetails.do?lbc=" + unit.unit_id;
    const html = await fetchText(url);
    if (html.length > 5000) triggerDownload(html, "profile-" + unit.unit_id + ".html", "text/html");
  }

  async function scrapePlan(unit) {
    // plan_code is optional (probed 2026-12-11): LGD code + year suffice —
    // the parameter must be present but may be empty (omitting it => HTTP 400).
    const url = unit.plan_url ||
      BASE + "approveactionforgpdp.do?gp_code=" + unit.unit_id +
      "&planyrflg=" + (unit.fin_year || "2024-2025") +
      "&state_code=11&plan_code=" + (unit.plan_code || "") + "&local_body_typ_cd=3";
    const html = await fetchText(url);
    if (html.includes("Activity Code"))
      triggerDownload(html, "plan-" + unit.unit_id + "-" + (unit.fin_year || "2024-2025") + ".html", "text/html");
  }

  async function scrapeRecexp(unit) {
    if (!unit.accounts_url) return;
    const r = await fetch(unit.accounts_url, { credentials: "include" });
    if (!r.ok) throw new Error("recexp HTTP " + r.status);
    const data = await r.json();
    if (Array.isArray(data) && data.length)
      triggerDownload(JSON.stringify(data), "recexp-" + unit.unit_id + "-" + (unit.fin_year || "2024-2025") + "-3287.json", "application/json");
  }

  /* UNVERIFIED — deep voucher scrape (requires logged-in PRI session; see header). */
  async function scrapeVouchers(unit) {
    const fy = unit.fin_year || "2024-2025";
    const summaryUrl = BASE + "voucherWiseReport.do?localBodyCode=" + unit.unit_id + "&finYear=" + fy;
    let summaryHtml;
    try { summaryHtml = await fetchText(summaryUrl); }
    catch (e) { console.warn("Voucher summary unavailable (expected without PRI login):", unit.unit_id); return; }
    const doc = new DOMParser().parseFromString(summaryHtml, "text/html");
    const monthLinks = [...doc.querySelectorAll('a[href*="voucherWiseReport.do"]')]
      .map((a) => ({ m: a.innerText.trim(), u: new URL(a.getAttribute("href"), BASE).href }));
    if (!monthLinks.length) { console.warn("No month links for " + unit.unit_id); return; }

    let csv = "Month,Type,VoucherID,Data\n", voucherCount = 0;
    for (const m of monthLinks) {
      const monthDoc = new DOMParser().parseFromString(await fetchText(m.u), "text/html");
      const vLinks = [...monthDoc.querySelectorAll('a[href*="VoucherDetail.do"]')]
        .map((a) => ({ i: a.innerText.trim(),
                       u: new URL(a.getAttribute("href"), BASE).href,
                       t: a.href.includes("payment") ? "Payment" : "Receipt" }));
      for (const v of vLinks) {
        const vd = new DOMParser().parseFromString(await fetchText(v.u), "text/html");
        [...vd.querySelectorAll("table tr")].forEach((tr) => {
          const row = [...tr.querySelectorAll("td,th")]
            .map((td) => '"' + td.innerText.trim().replace(/"/g, '""') + '"').join(",");
          if (row.length > 20) csv += '"' + m.m + '","' + v.t + '","' + v.i + '",' + row + "\n";
        });
        voucherCount++;
        await sleep(140); // portal rate-limit courtesy throttle
      }
      await sleep(250);
    }
    if (voucherCount > 0)
      triggerDownload(csv, "accounts-" + unit.unit_id + "-" + fy + ".csv", "text/csv");
  }

  for (let i = 0; i < targetUnits.length; i++) {
    const unit = targetUnits[i];
    if (!unit.unit_id) continue;
    console.log("[" + (i + 1) + "/" + targetUnits.length + "] " + (unit.unit_name || unit.unit_id));
    try {
      await scrapeProfile(unit); await sleep(300);
      await scrapePlan(unit); await sleep(300);
      await scrapeRecexp(unit); await sleep(300);
      await scrapeVouchers(unit); await sleep(600);
    } catch (err) { console.error("Error on unit " + unit.unit_id + ":", err); }
  }
  console.log("Batch extraction complete. Files are in Downloads — run: python run_audit.py");
})();
