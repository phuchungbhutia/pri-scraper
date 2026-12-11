// Refresh proxy endpoint for the dashboard (see proxy/README.md).
// After deploying proxy/worker.js, set this to its /refresh URL, e.g.
//   window.PRI_REFRESH_PROXY_URL = "https://pri-scraper-refresh-proxy.<account>.workers.dev/refresh";
// Visitors never provide a GitHub token; the Worker holds GH_TOKEN server-side.
window.PRI_REFRESH_PROXY_URL = "";
