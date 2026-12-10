// CORS proxy used to fetch target pages from the browser.
// The previous default (cors-anywhere.herokuapp.com) now returns 403 unless
// each visitor unlocks the demo in their own browser, which broke scraping
// for everyone else. The AllOrigins endpoint below works without opt-in.
// Any proxy shaped as PREFIX + encodeURIComponent(targetURL) can replace it —
// note the target URL is sent to whichever proxy you choose.
const CORS_PROXY = "https://api.allorigins.win/raw?url=";

async function startScraping() {
    const fileInput = document.getElementById("csvInput").files[0];
    const type = document.getElementById("scrapeType").value;

    if (!fileInput) return alert("Please select a CSV file.");

    const reader = new FileReader();
    reader.onload = async (e) => {
      // Expected CSV format: one header row, target URLs in the first column
      // (e.g. data/plan.csv, whose header is "link"). Non-URL lines are skipped.
      const urls = e.target.result
        .replace(/^\uFEFF/, "")
        .split(/\r?\n/)
        .map(l => l.split(",")[0].trim())
        .filter(u => /^https?:\/\//i.test(u));

      const results = [];
      for (const url of urls) {
        try {
          const response = await fetch(CORS_PROXY + encodeURIComponent(url));
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          const html = await response.text();
          results.push(extractTables(html, url));
        } catch (err) {
          results.push({ url, error: err.message });
        }
      }

      const blob = new Blob([JSON.stringify(results, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${type}_raw.json`;
      a.click();
    };
    reader.readAsText(fileInput);
  }

// Best-effort conversion of a fetched HTML page into the Tables shape the
// cleaner consumes: each <table> becomes { Headers: first row, Rows: rest }.
// The raw HTML is kept alongside so nothing is lost when a page has no tables.
function extractTables(html, sourceUrl) {
    const doc = new DOMParser().parseFromString(html, "text/html");
    const tables = [];
    doc.querySelectorAll("table").forEach(table => {
      const rows = [...table.querySelectorAll("tr")]
        .map(tr => [...tr.querySelectorAll("th, td")].map(c => c.textContent.trim().replace(/\s+/g, " ")))
        .filter(r => r.length);
      if (rows.length) tables.push({ Headers: rows[0], Rows: rows.slice(1) });
    });
    return { url: sourceUrl, Source_URL: sourceUrl, Tables: tables, rawHtml: html };
  }

  function startCleaning() {
    const fileInput = document.getElementById("jsonInput").files[0];
    const type = document.getElementById("cleanType").value;
    if (!fileInput) return alert("Please upload raw scraped JSON.");

    const reader = new FileReader();
    reader.onload = (e) => {
      let json;
      try {
        json = JSON.parse(e.target.result);
      } catch (err) {
        return alert(`Could not parse JSON: ${err.message}`);
      }
      const cleaned = type === "profile" ? cleanProfileData(json) : cleanPlanData(json);
      document.getElementById("outputBox").value = cleaned;
      window.cleanedCSV = cleaned;
    };
    reader.readAsText(fileInput);
  }

  function cleanProfileData(data) {
    const headers = [
      "Source", "Sarpanch Name", "Sarpanch Mobile", "Sarpanch Email",
      "Secretary Name", "Secretary Mobile", "Secretary Email",
      "Office Address", "Office Phone", "Office Email", "Panchayat Website",
      "Nearest Bus Stop", "Distance (Km)", "Home Stay Available", "GP Attractions"
    ];
    const rows = [headers.join(",")];

    const extract = (rows, key) => rows.find(r => String(r?.[0] ?? "").toLowerCase() === key.toLowerCase())?.[1] ?? "";

    const formatName = (name = "") => String(name).split(" ").map(w => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase()).join(" ");

    const combineAddress = (rows) => ["Address Line 1", "Address Line 2", "Address Line 3"]
      .map(k => extract(rows, k)).filter(v => v && String(v).toLowerCase() !== "not available")
      .map(v => v.charAt(0).toUpperCase() + v.slice(1)).join(", ");

    const getAttractions = (rows) =>
      [...new Set(rows.filter(r => r[0] === "GP Attractions").map(r => r[1]))]
        .map(a => { const s = String(a ?? ""); return s.charAt(0).toUpperCase() + s.slice(1).toLowerCase(); }).join(", ");

    const header0 = (t) => String(t?.Headers?.[0] ?? "");

    (data || []).forEach(entry => {
      const tables = entry.Tables || [];

      const sarpanch = tables.find(t => header0(t).includes("Sarpanch"))?.Rows || [];
      const secretary = tables.find(t => header0(t).includes("Secretary"))?.Rows || [];
      const office = tables.find(t => header0(t).includes("Office"))?.Rows || [];
      const other = tables.find(t => header0(t).includes("Other"))?.Rows || [];

      const row = [
        entry.Source_URL || entry.url || "",
        formatName(extract(sarpanch, "Name")),
        extract(sarpanch, "Mobile Number"),
        extract(sarpanch, "Email Address"),
        formatName(extract(secretary, "Name")),
        extract(secretary, "Mobile Number"),
        extract(secretary, "Email Address"),
        combineAddress(office),
        extract(office, "Phone Number"),
        extract(office, "Email Address"),
        extract(office, "Panchayat Website (.gov.in)"),
        formatName(extract(other, "Nearest Bus Stop")),
        extract(other, "Distance From Nearest Bus Stop (Approx.Km)"),
        extract(other, "Home Stay Available"),
        getAttractions(other)
      ];

      rows.push(row.map(c => `"${String(c ?? "").replace(/"/g, '""')}"`).join(","));
    });

    return rows.join("\n");
  }

  // Generic plan cleaner: GPDP plan pages don't follow the profile layout, so
  // instead of fixed columns we flatten every label/value pair from the
  // entry's tables into columns (union of labels, first-seen order). Repeated
  // labels keep their first value; labels missing from an entry become empty
  // cells. Pair rows are [label, value] — the same shape extractTables emits.
  function cleanPlanData(data) {
    const labels = [];
    const seen = new Set();
    const esc = c => `"${String(c ?? "").replace(/"/g, '""')}"`;

    const entries = (data || []).map(entry => {
      const values = new Map();
      (entry?.Tables || []).forEach(table => {
        (table?.Rows || []).forEach(r => {
          const label = String(r?.[0] ?? "").trim();
          if (!label || values.has(label)) return;
          values.set(label, String(r?.[1] ?? ""));
          if (!seen.has(label)) { seen.add(label); labels.push(label); }
        });
      });
      return { source: entry?.Source_URL || entry?.url || "", values };
    });

    const rows = [["Source", ...labels].map(esc).join(",")];
    entries.forEach(e => {
      rows.push([e.source, ...labels.map(l => e.values.get(l) ?? "")].map(esc).join(","));
    });

    return rows.join("\n");
  }

  function downloadCSV() {
    if (!window.cleanedCSV) return alert("Clean a JSON file first — there is nothing to download yet.");
    const blob = new Blob([window.cleanedCSV], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "cleaned_output.csv";
    a.click();
  }
