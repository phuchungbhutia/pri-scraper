# Refresh proxy (serverless, tokenless for visitors)

The dashboard is a static GitHub Pages site. GitHub's `workflow_dispatch` API
requires an authenticated token, and a token pasted into a public page would
be exposed to every visitor. So the **Refresh data** button calls this small
Cloudflare Worker instead:

```text
Dashboard (GitHub Pages) --POST /refresh--> Worker --Bearer GH_TOKEN--> GitHub Actions
                                                (secret, server-side)     scrape_and_build.yml
```

Visitors provide **no token**. Any visitor whose browser is on the published
dashboard can trigger a rebuild, subject to the rate limits below.

## One-time setup (maintainer only)

1. **Create a least-privilege GitHub token**
   - GitHub → Settings → Developer settings → Fine-grained tokens.
   - Limit it to repository `phuchungbhutia/pri-scraper` only.
   - Permission: **Actions: Read and write**.
   - This token is stored only as the Worker secret `GH_TOKEN`. Never commit
     it, never paste it into the dashboard, and never put it in
     `wrangler.toml` or any repo file.

2. **Deploy the Worker** (from this `proxy/` directory):

   ```sh
   npm install -g wrangler        # or use npx wrangler ...
   npx wrangler login
   npx wrangler secret put GH_TOKEN   # paste the token at the prompt
   npx wrangler deploy
   ```

   No Cloudflare account handy? The dashboard paste-in route also works:
   Cloudflare → Workers & Pages → Create Worker → paste `worker.js` → set the
   same `[vars]` from `wrangler.toml` under Settings → Variables, add
   `GH_TOKEN` as an encrypted secret, then Deploy.

3. **(Recommended) enable KV rate limiting**

   ```sh
   npx wrangler kv namespace create RATE_LIMIT_KV
   ```

   Copy the printed namespace id into `wrangler.toml`, uncomment the
   `[[kv_namespaces]]` block, and redeploy. Defaults: 5 refreshes/IP/hour and
   20/day globally (tune via `RATE_LIMIT_PER_IP_PER_HOUR` /
   `RATE_LIMIT_GLOBAL_PER_DAY`). Without KV the endpoint still works; the
   GitHub workflow's concurrency group serialises runs, but KV limits are the
   real abuse brake.

4. **Point the dashboard at the Worker**

   Wrangler prints the deployed URL. Set it in `docs/refresh-config.js`:

   ```js
   window.PRI_REFRESH_PROXY_URL = "https://pri-scraper-refresh-proxy.<account>.workers.dev/refresh";
   ```

   Commit and push; the Pages deploy ships `refresh-config.js` with the site.

5. **Verify**: open the dashboard, click **⟳ Refresh data**, and confirm a
   `scrape_and_build` run starts under the repo's Actions tab. `GET /health`
   on the Worker returns `{"ok":true,"configured":true}` once the secret is set.

## Behaviour & limits

- `POST /refresh` → dispatches `scrape_and_build.yml` on `main`, returns
  `{ok:true, runs_url}`. Optional JSON body `{"inputs":{"years":"2025-2026"}}`
  is passed through after validation.
- Origin allowlist (`ALLOWED_ORIGINS`) rejects cross-site browser calls from
  unrelated origins; non-browser clients can spoof `Origin`, so treat this as
  friction, not authentication — the KV rate limits are the protection.
- The endpoint is public by design (any visitor may refresh). If abuse ever
  appears, lower the rate limits, or add a Cloudflare WAF rate-limiting rule /
  Turnstile in front of the Worker route.
- Scheduled token-free refresh still exists independently: the workflow runs
  weekly via cron, and maintainers can always dispatch manually from the
  GitHub Actions tab while logged in.
