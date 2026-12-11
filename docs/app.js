/* Sikkim PRI Audit Analytics — dashboard logic (vanilla JS, JSON partitions) */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
  const fmt = (n) => inr.format(Math.round(Number(n) || 0));
  const fmtCr = (n) => {
    const v = Number(n) || 0;
    if (Math.abs(v) >= 1e7) return "₹" + (v / 1e7).toFixed(2) + " Cr";
    if (Math.abs(v) >= 1e5) return "₹" + (v / 1e5).toFixed(2) + " L";
    return "₹" + fmt(v);
  };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };

  const PAGE = 25;
  let S = {
    accounts: [], recon: [], activities: [], profiles: [], units: {}, summary: {}, meta: {},
    vouchers: [], activityRecon: [], topPayees: [], reconFiltered: [], links: [], updateLog: [],
    auditStatus: [], auditSummary: [], aoPage: 0,
    filtered: [], page: 0, charts: {},
  };

  async function loadJSON(name) {
    const r = await fetch("data/" + name, { cache: "no-cache" });
    if (!r.ok) throw new Error(name + " HTTP " + r.status);
    return r.json();
  }

  function unitName(id) {
    const u = S.units[id];
    return u ? u.unit_name : id;
  }
  function unitDistrict(id) {
    const u = S.units[id];
    return u ? u.district : "";
  }

  function populateFilters() {
    const districts = [...new Set(S.accounts.map(a => a.district).filter(Boolean))].sort();
    const selD = $("districtFilter");
    districts.forEach(d => selD.insertAdjacentHTML("beforeend", `<option value="${esc(d)}">${esc(d)}</option>`));

    const years = [...new Set(S.accounts.map(a => a.fin_year))].sort();
    const selY = $("fyFilter");
    years.forEach(y => selY.insertAdjacentHTML("beforeend", `<option value="${esc(y)}">${esc(y)}</option>`));

    const selU = $("unitFilter");
    Object.entries(S.units)
      .sort((a, b) => a[1].unit_name.localeCompare(b[1].unit_name))
      .forEach(([id, u]) => selU.insertAdjacentHTML("beforeend",
        `<option value="${esc(id)}">${esc(u.unit_name)} (${esc(u.unit_type)})</option>`));

    const actGps = [...new Set(S.activities.map(a => a.unit_id))].sort();
    const selA = $("actUnitFilter");
    actGps.forEach(id => selA.insertAdjacentHTML("beforeend",
      `<option value="${esc(id)}">${esc(unitName(id))}</option>`));

    const statuses = [...new Set(S.activityRecon.map(r => r.audit_status))].sort();
    const selR = $("reconStatusFilter");
    statuses.forEach(s => selR.insertAdjacentHTML("beforeend",
      `<option value="${esc(s)}">${esc(s)}</option>`));

    const linkYears = [...new Set(S.links.map(l => l.fin_year))].sort();
    const selLY = $("linkYearFilter");
    linkYears.forEach(y => selLY.insertAdjacentHTML("beforeend",
      `<option value="${esc(y)}">${esc(y)}</option>`));
    if (linkYears.length) selLY.value = linkYears[linkYears.length - 1];
    const linkDistricts = [...new Set(S.links.map(l => l.district).filter(Boolean))].sort();
    const selLD = $("linkDistrictFilter");
    linkDistricts.forEach(d => selLD.insertAdjacentHTML("beforeend",
      `<option value="${esc(d)}">${esc(d)}</option>`));

    const aoYears = [...new Set(S.auditStatus.map(r => r.fin_year))].sort().reverse();
    const selAY = $("aoYearFilter");
    aoYears.forEach(y => selAY.insertAdjacentHTML("beforeend",
      `<option value="${esc(y)}">${esc(y)}</option>`));
    const aoDistricts = [...new Set(S.auditStatus.map(r => r.district).filter(Boolean))].sort();
    const selAD = $("aoDistrictFilter");
    aoDistricts.forEach(d => selAD.insertAdjacentHTML("beforeend",
      `<option value="${esc(d)}">${esc(d)}</option>`));
  }

  function currentFilters() {
    return {
      district: $("districtFilter").value,
      fy: $("fyFilter").value,
      unit: $("unitFilter").value,
      q: $("searchBox").value.trim().toLowerCase(),
    };
  }

  function applyFilters() {
    const f = currentFilters();
    const inDistrict = (a) => f.district === "ALL" || a.district === f.district;
    S.filtered = S.accounts.filter(a => {
      if (!inDistrict(a)) return false;
      if (f.fy !== "ALL" && a.fin_year !== f.fy) return false;
      if (f.unit !== "ALL" && a.unit_id !== f.unit) return false;
      if (f.q && !`${a.unit_name} ${a.unit_id} ${a.district}`.toLowerCase().includes(f.q)) return false;
      return true;
    });
    S.page = 0;
    renderAll(f);
  }

  function renderAll(f) {
    renderKpis();
    renderCharts(f);
    renderLedger();
    renderRecon(f);
    renderActivityRecon();
  }

  function renderKpis() {
    const rows = S.filtered;
    const receipts = rows.reduce((s, a) => s + a.tot_receipt_direct + a.tot_receipt_auto, 0);
    const payments = rows.reduce((s, a) => s + a.tot_payment, 0);
    const closing = rows.reduce((s, a) => s + a.tot_ub, 0);
    const units = new Set(rows.map(a => a.unit_id)).size;
    $("kpiReceipts").textContent = fmtCr(receipts);
    $("kpiReceiptsSub").textContent = "₹" + fmt(receipts);
    $("kpiPayments").textContent = fmtCr(payments);
    $("kpiPaymentsSub").textContent = "₹" + fmt(payments);
    $("kpiClosing").textContent = fmtCr(closing);
    $("kpiClosingSub").textContent = "₹" + fmt(closing);
    $("kpiUnits").textContent = units;
    $("kpiUnitsSub").textContent = `of ${Object.keys(S.units).length} units in registry`;
  }

  function destroyChart(key) {
    if (S.charts[key]) { S.charts[key].destroy(); delete S.charts[key]; }
  }

  function renderCharts(f) {
    if (typeof Chart === "undefined") return;
    // District chart (from filtered accounts, GP+ZP rows; ZP district = own name)
    const byD = {};
    S.filtered.forEach(a => {
      const d = a.district || "Unspecified";
      byD[d] = byD[d] || { r: 0, p: 0 };
      byD[d].r += (a.tot_receipt_direct + a.tot_receipt_auto) / 1e7;
      byD[d].p += a.tot_payment / 1e7;
    });
    const dLabels = Object.keys(byD).sort();
    destroyChart("district");
    S.charts.district = new Chart($("districtChart"), {
      type: "bar",
      data: { labels: dLabels, datasets: [
        { label: "Receipts", data: dLabels.map(d => +byD[d].r.toFixed(2)), backgroundColor: "#14663c" },
        { label: "Payments", data: dLabels.map(d => +byD[d].p.toFixed(2)), backgroundColor: "#b7791f" },
      ]},
      options: { responsive: true, maintainAspectRatio: false,
        scales: { y: { title: { display: true, text: "₹ crore" } } } },
    });

    // Component doughnut: tied vs untied payments (filtered)
    const tied = S.filtered.reduce((s, a) => s + a.tied_payment, 0) / 1e7;
    const untied = S.filtered.reduce((s, a) => s + a.untied_payment, 0) / 1e7;
    destroyChart("component");
    S.charts.component = new Chart($("componentChart"), {
      type: "doughnut",
      data: { labels: ["Tied Grant", "Basic Grant (untied)"],
        datasets: [{ data: [tied, untied], backgroundColor: ["#14663c", "#7fb069", "#b7791f"] }] },
      options: { responsive: true, maintainAspectRatio: false,
        plugins: { tooltip: { callbacks: { label: (c) => ` ${c.label}: ₹${c.parsed.toFixed(2)} Cr` } } } },
    });

    // Year chart (always statewide, from summary.json — unaffected by unit filter)
    const years = Object.keys(S.summary).sort();
    destroyChart("year");
    S.charts.year = new Chart($("yearChart"), {
      type: "bar",
      data: { labels: years, datasets: [
        { label: "Receipts (₹ Cr)", data: years.map(y => +(S.summary[y].receipts / 1e7).toFixed(2)), backgroundColor: "#14663c" },
        { label: "Payments (₹ Cr)", data: years.map(y => +(S.summary[y].payments / 1e7).toFixed(2)), backgroundColor: "#b7791f" },
      ]},
      options: { responsive: true, maintainAspectRatio: false,
        scales: { y: { title: { display: true, text: "₹ crore" } } } },
    });
  }

  function renderLedger() {
    const start = S.page * PAGE;
    const pageRows = S.filtered.slice(start, start + PAGE);
    const tb = document.querySelector("#ledgerTable tbody");
    tb.innerHTML = pageRows.map(a => `
      <tr>
        <td><strong>${esc(a.unit_name || unitName(a.unit_id))}</strong><br><span class="muted">${esc(a.unit_id)}</span></td>
        <td>${esc(a.unit_type)}</td><td>${esc(a.district)}</td><td>${esc(a.fin_year)}</td>
        <td>${esc(a.scheme_name)}</td>
        <td class="num">${fmt(a.tot_ob)}</td>
        <td class="num">${fmt(a.tot_receipt_direct + a.tot_receipt_auto)}</td>
        <td class="num">${fmt(a.tot_payment)}</td>
        <td class="num">${fmt(a.tot_ub)}</td>
      </tr>`).join("") ||
      `<tr><td colspan="9" class="empty-state">No rows match the current filters.</td></tr>`;
    const totalPages = Math.max(1, Math.ceil(S.filtered.length / PAGE));
    $("ledgerPageInfo").textContent =
      `Page ${S.page + 1} of ${totalPages} — ${S.filtered.length} rows`;
    $("ledgerPrev").disabled = S.page === 0;
    $("ledgerNext").disabled = S.page >= totalPages - 1;
  }

  function renderRecon(f) {
    let rows = S.recon.slice().sort((a, b) => (b.utilisation_pct ?? -1) - (a.utilisation_pct ?? -1));
    if (f.district !== "ALL") rows = rows.filter(r => unitDistrict(r.unit_id) === f.district);
    if (f.fy !== "ALL") rows = rows.filter(r => r.fin_year === f.fy);
    if (f.unit !== "ALL") rows = rows.filter(r => r.unit_id === f.unit);
    if (f.q) rows = rows.filter(r =>
      `${unitName(r.unit_id)} ${r.unit_id}`.toLowerCase().includes(f.q));
    const tb = document.querySelector("#reconTable tbody");
    tb.innerHTML = rows.map(r => {
      const pct = r.utilisation_pct;
      const cls = pct !== null && pct > 100 ? "over"
        : (pct !== null && pct < 25 ? "low" : "");
      const schemeRows = (r.scheme_rows || []).map(s => `
        <tr>
          <td>${esc(s.scheme_name)}</td><td>${esc(s.component)}</td>
          <td class="num">${fmt(s.planned_total)}</td>
          <td class="num${s.paid !== null && s.paid !== undefined && s.paid > s.planned_total ? " flag-red" : ""}">${s.paid === null || s.paid === undefined ? '<span class="badge warn">no feed</span>' : fmt(s.paid) + (s.paid > s.planned_total ? ' <span class="badge danger">exceeds plan</span>' : "")}</td>
        </tr>`).join("");
      return `
      <tr>
        <td><strong>${esc(unitName(r.unit_id))}</strong><br><span class="muted">${esc(r.unit_id)}</span></td>
        <td>${esc(unitDistrict(r.unit_id))}</td><td>${esc(r.fin_year)}</td>
        <td class="num">${fmt(r.planned_total)}</td>
        <td class="num${r.paid_total > r.planned_total ? " flag-red" : ""}">${fmt(r.paid_total)}</td>
        <td class="num">${fmt(r.balance_planned_minus_paid)}</td>
        <td class="util">
          ${pct === null ? "—" : (pct > 100
            ? `<span class="flag-red">${pct.toFixed(1)}% ⚠ exceeds plan</span>`
            : pct.toFixed(1) + "%")}
          <div class="bar"><div class="fill ${cls}" style="width:${Math.min(100, Math.max(0, pct || 0))}%"></div></div>
          <details class="scheme-rows"><summary>scheme detail</summary>
            <table><thead><tr><th>Scheme</th><th>Component</th><th class="num">Planned</th><th class="num">Paid</th></tr></thead>
            <tbody>${schemeRows}</tbody></table>
          </details>
        </td>
      </tr>`;
    }).join("");
    $("reconEmpty").hidden = rows.length > 0;
  }

  function statusBadge(status) {
    // Discrepancies (excess / unplanned spend) are flagged in red.
    const danger = /Excess|Unplanned/.test(status || "");
    return `<span class="badge${danger ? " danger" : ""}">${esc(status)}</span>`;
  }

  function renderPayees() {
    if (!S.topPayees.length) return; // empty-state already in HTML
    const rows = S.topPayees.slice(0, 10).map((p, i) => `
      <tr><td>${i + 1}</td><td>${esc(p.payee)}</td><td class="num">${fmt(p.total_paid)}</td></tr>`).join("");
    $("payeesBody").innerHTML = `
      <table class="data"><thead><tr><th>#</th><th>Payee</th><th class="num">Total paid (₹)</th></tr></thead>
      <tbody>${rows}</tbody></table>`;
  }

  function renderActivityRecon() {
    const status = $("reconStatusFilter").value;
    let rows = S.activityRecon;
    const f = currentFilters();
    if (status !== "ALL") rows = rows.filter(r => r.audit_status === status);
    if (f.district !== "ALL") rows = rows.filter(r => unitDistrict(r.unit_id) === f.district);
    if (f.fy !== "ALL") rows = rows.filter(r => r.fin_year === f.fy);
    if (f.unit !== "ALL") rows = rows.filter(r => r.unit_id === f.unit);
    S.reconFiltered = rows;
    const shown = rows.slice(0, 200);
    const tb = document.querySelector("#activityReconTable tbody");
    tb.innerHTML = shown.map(r => `
      <tr>
        <td>${esc(unitName(r.unit_id))}</td><td>${esc(r.fin_year)}</td>
        <td><code>${esc(r.activity_code)}</code></td>
        <td>${esc(r.activity_name)}</td><td class="muted">${esc(r.sector)}</td>
        <td class="num">${fmt(r.sanctioned_cost)}</td>
        <td class="num">${r.actual_paid === null || r.actual_paid === undefined ? "—" : fmt(r.actual_paid)}</td>
        <td class="num">${r.variance === null || r.variance === undefined ? "—" : fmt(r.variance)}</td>
        <td class="num">${r.voucher_count || 0}</td>
        <td>${statusBadge(r.audit_status)}</td>
      </tr>`).join("") ||
      `<tr><td colspan="10" class="empty-state">No activity rows match.</td></tr>`;
    $("activityReconCount").textContent =
      `Showing ${shown.length} of ${rows.length} activity rows` +
      (rows.length > shown.length ? " — refine filters to narrow." : "");
  }

  function renderVouchers() {
    if (!S.vouchers.length) return; // empty-state already in HTML
    const shown = S.vouchers.slice(0, 200);
    const tb = shown.map(v => `
      <tr>
        <td>${esc(v.date)}</td><td><code>${esc(v.voucher_id)}</code></td>
        <td>${esc(v.type)}</td><td>${esc(unitName(v.unit_id))}</td><td>${esc(v.fin_year)}</td>
        <td>${esc(v.scheme)}</td>
        <td>${v.type === "Payment" ? esc(v.payee_name) : esc(v.receipt_head)}</td>
        <td class="muted">${esc(v.particulars)}</td>
        <td class="num">${fmt(v.type === "Payment" ? v.payment_amount : v.receipt_amount)}</td>
      </tr>`).join("");
    $("voucherBody").innerHTML = `
      <div style="overflow-x:auto"><table class="data">
      <thead><tr><th>Date</th><th>Voucher</th><th>Type</th><th>GP</th><th>FY</th>
      <th>Scheme</th><th>Payee / Receipt head</th><th>Particulars</th><th class="num">Amount (₹)</th></tr></thead>
      <tbody>${tb}</tbody></table></div>
      <p class="muted" style="font-size:13px">Showing ${shown.length} of ${S.vouchers.length} vouchers — use Export (Finance toolbar) for the full set.</p>`;
  }

  function renderLinks() {
    const fy = $("linkYearFilter").value;
    const district = $("linkDistrictFilter").value;
    const q = $("linkSearch").value.trim().toLowerCase();
    let rows = S.links.filter(l => !fy || l.fin_year === fy);
    if (district !== "ALL") rows = rows.filter(l => l.district === district);
    if (q) rows = rows.filter(l =>
      `${l.unit_name} ${l.unit_id}`.toLowerCase().includes(q));
    const missing = rows.filter(l => !l.plan_url).length;
    const linkBtn = (url, label, title) => url
      ? `<a class="link-btn" href="${esc(url)}" target="_blank" rel="noopener"${title ? ` title="${esc(title)}"` : ""}>${label} ↗</a>`
      : `<span class="badge danger">missing plan code</span>`;
    const tb = document.querySelector("#linksTable tbody");
    tb.innerHTML = rows.map(l => `
      <tr>
        <td><strong>${esc(l.unit_name)}</strong></td>
        <td><code>${esc(l.unit_id)}</code></td>
        <td>${esc(l.unit_type)}</td><td>${esc(l.district)}</td><td>${esc(l.fin_year)}</td>
        <td>${linkBtn(l.profile_url, "Profile")}</td>
        <td>${linkBtn(l.plan_url, "Plan")}</td>
        <td>
          <a href="#ledger" class="link-btn acct-link" data-unit="${esc(l.unit_id)}" data-fy="${esc(l.fin_year)}"
             title="Formatted accounts for ${esc(l.unit_name)} (LGD ${esc(l.unit_id)}), FY ${esc(l.fin_year)}">Accounts ↗</a>
          <a class="link-btn json" href="${esc(l.accounts_url)}" target="_blank" rel="noopener"
             title="Portal JSON feed (district-wise, XV Finance Commission scheme — this unit's row is inside it). Raw unformatted JSON.">JSON ↗</a>
        </td>
        <td>${l.audit_status
          ? `<span class="badge ${l.audit_status === "Pending" ? "warn" : "ok"}">${esc(l.audit_status)}</span>` +
            (l.audit_observations ? ` <span class="muted">${fmt(l.audit_observations)} obs</span>` : "")
          : "<span class='muted'>—</span>"}</td>
      </tr>`).join("") ||
      `<tr><td colspan="9" class="empty-state">No units match.</td></tr>`;
    $("linksCount").textContent = `${rows.length} units · FY ${fy || "—"}`;
    $("linkFlagCount").innerHTML = missing
      ? `<span class="flag-red">⚠ ${missing} unit(s) missing a plan code for ${esc(fy)}</span>`
      : "";
  }

  const AO_PAGE = 50;

  function renderAudit() {
    const fy = $("aoYearFilter").value;
    const district = $("aoDistrictFilter").value;
    const status = $("aoStatusFilter").value;
    const q = $("aoSearch").value.trim().toLowerCase();
    let rows = S.auditStatus;
    if (fy !== "ALL") rows = rows.filter(r => r.fin_year === fy);
    if (district !== "ALL") rows = rows.filter(r => r.district === district);
    if (status === "Audited") rows = rows.filter(r => (r.audited_schemes || 0) > 0);
    else if (status === "Pending") rows = rows.filter(r => r.audit_status === "Pending" && !(r.audited_schemes || 0));
    else if (status === "observed") rows = rows.filter(r => (r.observations || 0) > 0);
    else if (status === "highrisk") rows = rows.filter(r => (r.high_risk || 0) > 0);
    if (q) rows = rows.filter(r => `${r.unit_name} ${r.unit_id}`.toLowerCase().includes(q));
    rows = rows.slice().sort((a, b) =>
      String(b.fin_year).localeCompare(String(a.fin_year)) ||
      (b.observations || 0) - (a.observations || 0));

    // join eGramSwaraj payments for the same unit-year (when available)
    const paid = {};
    S.recon.forEach(r => { paid[`${r.unit_id}|${r.fin_year}`] = r.paid_total; });

    const totalPages = Math.max(1, Math.ceil(rows.length / AO_PAGE));
    if (S.aoPage >= totalPages) S.aoPage = totalPages - 1;
    const pageRows = rows.slice(S.aoPage * AO_PAGE, (S.aoPage + 1) * AO_PAGE);
    const badge = (r) => (r.audited_schemes || 0) > 0
      ? `<span class="badge ok">Audited</span>`
      : r.audit_status === "Pending"
        ? `<span class="badge warn">Pending</span>`
        : `<span class="badge">No report</span>`;
    const tb = document.querySelector("#aoTable tbody");
    tb.innerHTML = pageRows.map(r => {
      const p = paid[`${r.unit_id}|${r.fin_year}`];
      return `
      <tr>
        <td><strong>${esc(r.unit_name)}</strong></td>
        <td><code>${esc(r.unit_id)}</code></td>
        <td>${esc(r.district)}</td><td>${esc(r.fin_year)}</td>
        <td>${badge(r)}</td>
        <td class="muted">${esc(r.schemes || "—")}</td>
        <td class="num">${fmt(r.observations)}</td>
        <td class="num">${fmt(r.major_observations)}</td>
        <td class="num ${r.high_risk ? "flag-red" : ""}">${fmt(r.high_risk)}</td>
        <td class="num">${fmt(r.moderate_risk)}</td>
        <td class="num">${fmt(r.low_risk)}</td>
        <td class="num">${fmt(r.first_response)}</td>
        <td class="num">${fmt(r.settlement)}</td>
        <td class="num">${p === undefined ? "—" : fmt(p)}</td>
      </tr>`;
    }).join("") ||
      `<tr><td colspan="14" class="empty-state">No audit rows match.</td></tr>`;
    $("aoPageInfo").textContent = `Page ${S.aoPage + 1} of ${totalPages} — ${rows.length} rows`;
    $("aoPrev").disabled = S.aoPage === 0;
    $("aoNext").disabled = S.aoPage >= totalPages - 1;
    $("aoCount").textContent =
      `${S.auditStatus.length} unit-year audit rows · ${S.auditSummary.length} financial years · source auditonline.gov.in`;

    $("aoYearCards").innerHTML = S.auditSummary.slice().reverse().map(s => `
      <div class="ao-card">
        <div class="ao-card-year">${esc(s.fin_year)}</div>
        <div class="ao-card-nums">
          <span><strong>${fmt(s.units_audited)}</strong> audited</span>
          <span><strong>${fmt(s.units_pending)}</strong> pending</span>
          <span><strong>${fmt(s.observations)}</strong> observations</span>
          <span class="${s.high_risk ? "flag-red" : ""}"><strong>${fmt(s.high_risk)}</strong> high-risk</span>
        </div>
      </div>`).join("");
  }

  function renderActivities() {
    const unit = $("actUnitFilter").value;
    const q = $("actSearch").value.trim().toLowerCase();
    let rows = S.activities;
    if (unit !== "ALL") rows = rows.filter(a => a.unit_id === unit);
    if (q) rows = rows.filter(a =>
      `${a.activity_name} ${a.activity_code} ${a.sector} ${a.theme}`.toLowerCase().includes(q));
    const shown = rows.slice(0, 200);
    const tb = document.querySelector("#activityTable tbody");
    tb.innerHTML = shown.map(a => `
      <tr>
        <td><code>${esc(a.activity_code)}</code></td>
        <td>${esc(a.activity_name)}</td>
        <td class="muted">${esc(a.theme)}</td>
        <td>${esc(a.sector)}</td>
        <td>${esc(unitName(a.unit_id))}</td>
        <td>${esc(a.fin_year)}</td>
        <td class="num">${fmt(a.indicative_cost)}</td>
        <td class="muted">${esc(a.location)}</td>
      </tr>`).join("") ||
      `<tr><td colspan="8" class="empty-state">No activities match.</td></tr>`;
    $("activityCount").textContent =
      `Showing ${shown.length} of ${rows.length} activities` +
      (rows.length > shown.length ? " — refine filters to narrow." : "");
  }

  function renderProfiles() {
    const grid = $("profileGrid");
    grid.innerHTML = S.profiles.map(p => {
      const u = S.units[p.unit_id] || {};
      const row = (k, v) => v ? `<dt>${k}</dt><dd>${esc(v)}</dd>` : "";
      return `
      <div class="profile-card">
        <h4>${esc(u.unit_name || p.unit_id)}</h4>
        <div class="district">${esc(u.district || "")} · GP code ${esc(p.unit_id)}</div>
        <dl>
          ${row("Sarpanch:", p.sarpanch_name)}${row("Mobile:", p.sarpanch_mobile)}
          ${row("Secretary:", p.secretary_name)}${row("Mobile:", p.secretary_mobile)}
          ${row("Office email:", p.office_email)}${row("Phone:", p.office_phone)}
          ${row("Pin code:", p.pincode)}${row("Website:", p.website)}
        </dl>
      </div>`;
    }).join("");
    $("profileEmpty").hidden = S.profiles.length > 0;
  }

  function exportRows() { return S.filtered; }

  function downloadBlob(blob, name) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  function csvEscape(v) {
    const s = String(v ?? "");
    return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }

  function exportCSV() {
    const rows = exportRows();
    const head = ["UnitID", "UnitName", "Type", "District", "FinancialYear", "Scheme",
      "OpeningBalance", "ReceiptDirect", "ReceiptAuto", "Payments", "ClosingBalance"];
    const lines = [head.join(",")];
    rows.forEach(a => lines.push([
      a.unit_id, a.unit_name, a.unit_type, a.district, a.fin_year, a.scheme_name,
      Math.round(a.tot_ob), Math.round(a.tot_receipt_direct), Math.round(a.tot_receipt_auto),
      Math.round(a.tot_payment), Math.round(a.tot_ub),
    ].map(csvEscape).join(",")));
    downloadBlob(new Blob(["\ufeff" + lines.join("\n")], { type: "text/csv;charset=utf-8" }),
      "sikkim-pri-finance.csv");
  }

  function exportXLSX() {
    if (typeof XLSX === "undefined") { exportCSV(); return; }
    const rows = exportRows().map(a => ({
      UnitID: a.unit_id, UnitName: a.unit_name, Type: a.unit_type, District: a.district,
      FinancialYear: a.fin_year, Scheme: a.scheme_name,
      OpeningBalance: Math.round(a.tot_ob),
      ReceiptDirect: Math.round(a.tot_receipt_direct),
      ReceiptAuto: Math.round(a.tot_receipt_auto),
      Payments: Math.round(a.tot_payment),
      ClosingBalance: Math.round(a.tot_ub),
    }));
    const ws = XLSX.utils.json_to_sheet(rows);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "Finance");
    XLSX.writeFile(wb, "sikkim-pri-finance.xlsx");
  }

  function exportReconCSV() {
    const rows = S.reconFiltered || [];
    const head = ["UnitID", "UnitName", "FinancialYear", "ActivityCode", "ActivityName",
      "Sector", "SanctionedCost", "ActualPaid", "Variance", "VoucherCount", "AuditStatus"];
    const lines = [head.join(",")];
    rows.forEach(r => lines.push([
      r.unit_id, unitName(r.unit_id), r.fin_year, r.activity_code, r.activity_name,
      r.sector, Math.round(r.sanctioned_cost || 0),
      r.actual_paid === null || r.actual_paid === undefined ? "" : Math.round(r.actual_paid),
      r.variance === null || r.variance === undefined ? "" : Math.round(r.variance),
      r.voucher_count || 0, r.audit_status,
    ].map(csvEscape).join(",")));
    downloadBlob(new Blob(["\ufeff" + lines.join("\n")], { type: "text/csv;charset=utf-8" }),
      "activity-reconciliation.csv");
  }

  function exportReconXLSX() {
    if (typeof XLSX === "undefined") { exportReconCSV(); return; }
    const rows = (S.reconFiltered || []).map(r => ({
      UnitID: r.unit_id, UnitName: unitName(r.unit_id), FinancialYear: r.fin_year,
      ActivityCode: r.activity_code, ActivityName: r.activity_name, Sector: r.sector,
      SanctionedCost: Math.round(r.sanctioned_cost || 0),
      ActualPaid: r.actual_paid === null || r.actual_paid === undefined ? "" : Math.round(r.actual_paid),
      Variance: r.variance === null || r.variance === undefined ? "" : Math.round(r.variance),
      VoucherCount: r.voucher_count || 0, AuditStatus: r.audit_status,
    }));
    const ws = XLSX.utils.json_to_sheet(rows);
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "ActivityReconciliation");
    XLSX.writeFile(wb, "activity-reconciliation.xlsx");
  }

  /* ⟳ Refresh data: the static Page calls a serverless proxy (proxy/worker.js)
     which holds the GitHub credential server-side and dispatches the
     scrape_and_build workflow. Visitors provide no token. The endpoint URL is
     configured in docs/refresh-config.js (window.PRI_REFRESH_PROXY_URL);
     ?refreshProxy=<url> overrides it for local testing. */
  const GH_ACTIONS_URL = "https://github.com/phuchungbhutia/pri-scraper/actions/workflows/scrape_and_build.yml";

  function refreshProxyUrl() {
    try {
      const qs = new URLSearchParams(location.search);
      return (window.PRI_REFRESH_PROXY_URL || qs.get("refreshProxy") ||
        localStorage.getItem("priAuditRefreshProxyUrl") || "").trim();
    } catch (e) { return ""; }
  }

  function appendActionsLink() {
    const a = document.createElement("a");
    a.href = GH_ACTIONS_URL;
    a.target = "_blank"; a.rel = "noopener";
    a.textContent = "watch it in GitHub Actions ↗";
    $("refreshStatus").appendChild(a);
  }

  function refreshStatus(msg, cls) {
    const el = $("refreshStatus");
    el.textContent = msg || "";
    el.className = "refresh-status" + (cls ? " " + cls : "");
  }

  /* Refresh & update log: persistent build entries (update_log.json) merged
     with this browser's own refresh actions (localStorage only). */
  const LOG_KEY = "priAuditRefreshLog";
  const LAST_DISPATCH_KEY = "priAuditLastDispatchAt";
  const LOGGED_BUILD_KEY = "priAuditLoggedBuildAt";

  function loadLocalLog() {
    try {
      const parsed = JSON.parse(localStorage.getItem(LOG_KEY) || "[]");
      return Array.isArray(parsed) ? parsed : [];
    } catch (e) { return []; }
  }

  function storeLocalLog(entries) {
    try { localStorage.setItem(LOG_KEY, JSON.stringify(entries.slice(0, 30))); }
    catch (e) { /* storage full/blocked: log panel still shows build entries */ }
  }

  function fmtLogTime(ts) {
    const d = new Date(ts);
    if (isNaN(d)) return String(ts || "");
    return d.toLocaleString("en-IN", {
      day: "2-digit", month: "short", year: "numeric",
      hour: "2-digit", minute: "2-digit",
    });
  }

  function renderLog() {
    const list = $("refreshLogList");
    if (!list) return;
    const triggerLabel = (t) => t === "schedule" ? "Weekly scheduled"
      : t === "workflow_dispatch" ? "Manual / refresh dispatch"
      : t === "local" ? "Local build" : "Published build";
    const buildEntries = (S.updateLog || []).map(e => ({
      ts: e.generated_at,
      source: triggerLabel(e.trigger),
      type: "Dataset updated",
      detail: `FY ${(e.years || []).join(", ")} · ${fmt(e.accounts)} accounts · ` +
        `${fmt(e.plans)} plans · ${fmt(e.activities)} activities · ${fmt(e.reconciliation)} reconciliations` +
        (e.actor ? ` · by ${esc(e.actor)}` : ""),
    }));
    const latestBuild = (S.updateLog || []).slice(-1)[0];
    const lastUpdatedEl = $("lastUpdatedLine");
    if (lastUpdatedEl) {
      const when = (S.meta && S.meta.generated_at) || (latestBuild && latestBuild.generated_at) || "";
      const latestTrigger = (latestBuild && latestBuild.trigger) || (S.meta && S.meta.update_trigger) || "";
      const latestYears = (latestBuild && latestBuild.years) || (S.meta && S.meta.years) || [];
      lastUpdatedEl.textContent = when
        ? `Last updated: ${fmtLogTime(when)} · via ${triggerLabel(latestTrigger)} · Years: ${latestYears.join(", ")}`
        : "Last updated: —";
    }
    const entries = [...loadLocalLog(), ...buildEntries]
      .sort((a, b) => String(b.ts || "").localeCompare(String(a.ts || "")))
      .slice(0, 30);
    list.innerHTML = entries.map(e => `
      <li>
        <div class="log-meta"><span>${esc(fmtLogTime(e.ts))}</span><span class="log-source">${esc(e.source)}</span></div>
        <span class="log-type">${esc(e.type)}</span>${e.detail ? ` — ${esc(e.detail)}` : ""}
      </li>`).join("");
    $("refreshLogEmpty").hidden = entries.length > 0;
  }

  function logEvent(type, detail) {
    const entries = loadLocalLog();
    entries.unshift({ ts: new Date().toISOString(), source: "This browser", type, detail: detail || "" });
    storeLocalLog(entries);
    renderLog();
  }

  function clearLocalLog() {
    localStorage.removeItem(LOG_KEY);
    localStorage.removeItem(LAST_DISPATCH_KEY);
    localStorage.removeItem(LOGGED_BUILD_KEY);
    renderLog();
    refreshStatus("Browser refresh entries cleared. Published build entries remain.", "");
  }

  function noteBuildAfterDispatch() {
    const builtAt = (S.meta && S.meta.generated_at) || "";
    const lastDispatch = localStorage.getItem(LAST_DISPATCH_KEY) || "";
    if (builtAt && lastDispatch && builtAt > lastDispatch &&
        localStorage.getItem(LOGGED_BUILD_KEY) !== builtAt) {
      localStorage.setItem(LOGGED_BUILD_KEY, builtAt);
      logEvent("Dataset updated after refresh",
        `Published build ${fmtLogTime(builtAt)} loaded (dispatched ${fmtLogTime(lastDispatch)}).`);
    } else {
      renderLog();
    }
  }

  async function dispatchRefresh() {
    const proxyUrl = refreshProxyUrl();
    if (!proxyUrl) {
      refreshStatus("⟳ One-click refresh is not configured yet — the maintainer still needs to deploy proxy/ and set PRI_REFRESH_PROXY_URL. Scheduled weekly updates continue automatically.", "");
      logEvent("Refresh requested", "No serverless refresh proxy URL configured (docs/refresh-config.js).");
      return;
    }
    refreshStatus("Triggering the scrape & rebuild Action via the refresh proxy…", "");
    logEvent("Refresh requested", "Asking the serverless refresh proxy to dispatch scrape_and_build.yml…");
    try {
      const r = await fetch(proxyUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source: "pri-dashboard", requested_at: new Date().toISOString() }),
      });
      const data = await r.json().catch(() => ({}));
      if (r.ok && data.ok !== false) {
        localStorage.setItem(LAST_DISPATCH_KEY, new Date().toISOString());
        refreshStatus("✓ Update triggered. The Action re-fetches the latest eGramSwaraj data and republishes this page (usually 10–15 min) — then reload. Progress: ", "ok");
        logEvent("Update triggered", "Refresh proxy dispatched scrape_and_build.yml. The published dataset will gain a new build entry when the rebuild lands.");
        appendActionsLink();
      } else if (r.status === 429) {
        refreshStatus("✘ Refresh rate limit reached — please try again later. Scheduled weekly updates continue automatically.", "err");
        logEvent("Refresh failed", `Refresh proxy rate-limited the request (HTTP 429${data.scope ? ", " + data.scope : ""}).`);
      } else if (r.status === 503) {
        refreshStatus("✘ Refresh proxy is deployed but its server-side GitHub secret is not set yet. Scheduled weekly updates continue automatically.", "err");
        logEvent("Refresh failed", "Refresh proxy not configured server-side (HTTP 503).");
      } else {
        const detail = data.detail ? ` (${String(data.detail).slice(0, 160)})` : "";
        refreshStatus(`✘ Refresh proxy returned HTTP ${r.status}${detail}. Try again in a moment.`, "err");
        logEvent("Refresh failed", `Refresh proxy returned HTTP ${r.status}${detail}.`);
      }
    } catch (e) {
      refreshStatus("✘ Could not reach the refresh proxy: " + e.message, "err");
      logEvent("Refresh failed", "Could not reach the refresh proxy: " + e.message);
    }
  }

  // Browser token save/clear UI removed: visitors use the serverless proxy,
  // which holds the GitHub credential server-side (see proxy/README.md).

  async function init() {
    try {
      [S.accounts, S.recon, S.activities, S.profiles, S.units, S.summary, S.meta] =
        await Promise.all([
          loadJSON("accounts.json"), loadJSON("reconciliation.json"),
          loadJSON("activities.json"), loadJSON("profiles.json"),
          loadJSON("units.json"), loadJSON("summary.json"), loadJSON("meta.json"),
        ]);
    } catch (e) {
      $("metaLine").textContent = "Failed to load dashboard data: " + e.message;
      return;
    }
    // voucher-era partitions are optional (empty until a browser scrape lands)
    try {
      [S.vouchers, S.activityRecon, S.topPayees, S.links, S.updateLog,
       S.auditStatus, S.auditSummary] = await Promise.all([
        loadJSON("vouchers.json").catch(() => []),
        loadJSON("activity_reconciliation.json").catch(() => []),
        loadJSON("top_payees.json").catch(() => []),
        loadJSON("links.json").catch(() => []),
        loadJSON("update_log.json").catch(() => []),
        loadJSON("auditonline_status.json").catch(() => []),
        loadJSON("auditonline_summary.json").catch(() => []),
      ]);
    } catch (e) { /* older data builds: sections stay in empty state */ }

    const years = S.meta.years || [];
    $("metaLine").textContent =
      `Data years: ${years.join(", ")} · ${S.accounts.length} finance rows · ` +
      `${S.recon.length} reconciliation rows · ${S.activities.length} activities · ${S.profiles.length} profiles` +
      (S.auditStatus.length ? ` · ${S.auditStatus.length} AuditOnline rows` : "") +
      (S.vouchers.length ? ` · ${S.vouchers.length} vouchers` : "") +
      (S.meta.generated_at ? ` · updated ${fmtLogTime(S.meta.generated_at)}` : "");
    populateFilters();
    applyFilters();
    renderActivities();
    renderProfiles();
    renderPayees();
    renderVouchers();
    renderLinks();
    renderAudit();
    noteBuildAfterDispatch();

    ["districtFilter", "fyFilter", "unitFilter"]
      .forEach(id => $(id).addEventListener("change", applyFilters));
    $("searchBox").addEventListener("input", debounce(applyFilters, 180));
    $("actUnitFilter").addEventListener("change", renderActivities);
    $("actSearch").addEventListener("input", debounce(renderActivities, 180));
    $("reconStatusFilter").addEventListener("change", renderActivityRecon);
    $("linkYearFilter").addEventListener("change", renderLinks);
    $("linkDistrictFilter").addEventListener("change", renderLinks);
    $("linkSearch").addEventListener("input", debounce(renderLinks, 180));
    ["aoYearFilter", "aoDistrictFilter", "aoStatusFilter"]
      .forEach(id => $(id).addEventListener("change", () => { S.aoPage = 0; renderAudit(); }));
    $("aoSearch").addEventListener("input", debounce(() => { S.aoPage = 0; renderAudit(); }, 180));
    $("aoPrev").addEventListener("click", () => { if (S.aoPage > 0) { S.aoPage--; renderAudit(); } });
    $("aoNext").addEventListener("click", () => { S.aoPage++; renderAudit(); });
    // Accounts pill in Unit Links: jump to that LGD unit's own ledger row.
    document.addEventListener("click", (e) => {
      const a = e.target.closest(".acct-link");
      if (!a) return;
      const unitSel = $("unitFilter"), fySel = $("fyFilter");
      if ([...unitSel.options].some(o => o.value === a.dataset.unit)) unitSel.value = a.dataset.unit;
      if ([...fySel.options].some(o => o.value === a.dataset.fy)) fySel.value = a.dataset.fy;
      applyFilters();
      $("ledger").scrollIntoView();
    });
    const goTop = $("goTopBtn");
    window.addEventListener("scroll",
      () => goTop.classList.toggle("show", window.scrollY > 400), { passive: true });
    goTop.addEventListener("click",
      () => window.scrollTo({ top: 0, behavior: "smooth" }));
    $("ledgerPrev").addEventListener("click", () => { if (S.page > 0) { S.page--; renderLedger(); } });
    $("ledgerNext").addEventListener("click", () => { S.page++; renderLedger(); });
    $("exportCsvBtn").addEventListener("click", exportCSV);
    $("exportXlsxBtn").addEventListener("click", exportXLSX);
    $("exportReconCsvBtn").addEventListener("click", exportReconCSV);
    $("exportReconXlsxBtn").addEventListener("click", exportReconXLSX);
    $("printBtn").addEventListener("click", () => window.print());
    $("refreshBtn").addEventListener("click", dispatchRefresh);
    $("clearLogBtn").addEventListener("click", clearLocalLog);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
