async function startScraping() {
    const fileInput = document.getElementById("csvInput").files[0];
    const type = document.getElementById("scrapeType").value;
  
    if (!fileInput) return alert("Please select a CSV file.");
  
    const reader = new FileReader();
    reader.onload = async (e) => {
      const lines = e.target.result.split("\n").filter(l => l.trim());
      const urls = lines.slice(1).map(l => l.split(",")[0]);
  
      const results = [];
      for (const url of urls) {
        try {
          const proxyUrl = "https://cors-anywhere.herokuapp.com/";
          const response = await fetch(proxyUrl + url);
          const html = await response.text();
          // Use DOMParser, regex, or custom parser here:
          results.push({ url, rawHtml: html });  // Placeholder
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
  function startCleaning() {
    const fileInput = document.getElementById("jsonInput").files[0];
    const type = document.getElementById("cleanType").value;
    if (!fileInput) return alert("Please upload raw scraped JSON.");
  
    const reader = new FileReader();
    reader.onload = (e) => {
      const json = JSON.parse(e.target.result);
      const cleaned = type === "profile" ? cleanProfileData(json) : ""; // Plan cleaner later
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
  
    const extract = (rows, key) => rows.find(r => r[0]?.toLowerCase() === key.toLowerCase())?.[1] || "";
  
    const formatName = (name = "") => name.split(" ").map(w => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase()).join(" ");
  
    const combineAddress = (rows) => ["Address Line 1", "Address Line 2", "Address Line 3"]
      .map(k => extract(rows, k)).filter(v => v && v.toLowerCase() !== "not available")
      .map(v => v.charAt(0).toUpperCase() + v.slice(1)).join(", ");
  
    const getAttractions = (rows) =>
      [...new Set(rows.filter(r => r[0] === "GP Attractions").map(r => r[1]))]
        .map(a => a.charAt(0).toUpperCase() + a.slice(1).toLowerCase()).join(", ");
  
    data.forEach(entry => {
      const tables = entry.Tables || [];
  
      const sarpanch = tables.find(t => t.Headers[0].includes("Sarpanch"))?.Rows || [];
      const secretary = tables.find(t => t.Headers[0].includes("Secretary"))?.Rows || [];
      const office = tables.find(t => t.Headers[0].includes("Office"))?.Rows || [];
      const other = tables.find(t => t.Headers[0].includes("Other"))?.Rows || [];
  
      const row = [
        entry.Source_URL,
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
  
      rows.push(row.map(c => `"${c.replace(/"/g, '""')}"`).join(","));
    });
  
    return rows.join("\n");
  }
  
  function downloadCSV() {
    const blob = new Blob([window.cleanedCSV], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "cleaned_output.csv";
    a.click();
  }
    