// Serverless refresh proxy for the Sikkim PRI Audit Analytics dashboard.
//
// Why this exists: GitHub's workflow_dispatch API requires an authenticated
// token. A static GitHub Pages site cannot hold that credential safely, so
// this tiny Worker holds it server-side (env.GH_TOKEN secret) and exposes a
// public POST /refresh endpoint for dashboard visitors. Visitors never see
// or paste a token.
//
// Deploy: see proxy/README.md (Wrangler or Cloudflare dashboard paste-in).
// Abuse controls: Origin allowlist + optional KV rate limits + the GitHub
// workflow's own concurrency group. This endpoint is intentionally callable
// by any visitor; tighten further with Cloudflare WAF/Turnstile if needed.

const DEFAULTS = {
  owner: "phuchungbhutia",
  repo: "pri-scraper",
  workflow: "scrape_and_build.yml",
  ref: "main",
  allowedOrigins: "https://phuchungbhutia.github.io,http://localhost:8777,http://127.0.0.1:8777",
  perIpPerHour: 5,
  globalPerDay: 20,
};

function intEnv(value, fallback) {
  const n = Number.parseInt(value ?? "", 10);
  return Number.isFinite(n) ? n : fallback;
}

function allowedOrigins(env) {
  return (env.ALLOWED_ORIGINS || DEFAULTS.allowedOrigins)
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function corsHeaders(request, env) {
  const origin = request.headers.get("Origin") || "";
  const allow = allowedOrigins(env).includes(origin)
    ? origin
    : allowedOrigins(env)[0] || "*";
  return {
    "Access-Control-Allow-Origin": allow,
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Max-Age": "86400",
    Vary: "Origin",
  };
}

function json(request, env, data, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      ...corsHeaders(request, env),
      ...extraHeaders,
    },
  });
}

function clientIp(request) {
  return (
    request.headers.get("cf-connecting-ip") ||
    (request.headers.get("x-forwarded-for") || "").split(",")[0].trim() ||
    "unknown"
  );
}

// Optional KV-backed rate limiting. Fails open if KV is not bound or errors,
// so a KV outage never bricks the public Refresh button; GitHub's workflow
// concurrency group still serialises runs.
async function checkRateLimit(request, env) {
  const kv = env.RATE_LIMIT_KV;
  if (!kv) return { ok: true };
  const perIp = intEnv(env.RATE_LIMIT_PER_IP_PER_HOUR, DEFAULTS.perIpPerHour);
  const global = intEnv(env.RATE_LIMIT_GLOBAL_PER_DAY, DEFAULTS.globalPerDay);
  if (perIp <= 0 && global <= 0) return { ok: true };

  const now = new Date();
  const hourKey = now.toISOString().slice(0, 13); // YYYY-MM-DDTHH
  const dayKey = now.toISOString().slice(0, 10); // YYYY-MM-DD
  const checks = [];
  if (perIp > 0) checks.push({ key: `refresh:ip:${clientIp(request)}:${hourKey}`, limit: perIp, ttl: 3600, scope: "ip" });
  if (global > 0) checks.push({ key: `refresh:global:${dayKey}`, limit: global, ttl: 86400, scope: "global" });

  try {
    for (const c of checks) {
      const current = Number.parseInt((await kv.get(c.key)) || "0", 10) || 0;
      if (current >= c.limit) {
        return { ok: false, scope: c.scope, limit: c.limit, retryAfter: c.ttl };
      }
    }
    for (const c of checks) {
      const current = Number.parseInt((await kv.get(c.key)) || "0", 10) || 0;
      await kv.put(c.key, String(current + 1), { expirationTtl: c.ttl });
    }
  } catch (_) {
    return { ok: true };
  }
  return { ok: true };
}

async function readJsonBody(request) {
  if (!(request.headers.get("Content-Type") || "").includes("application/json")) return {};
  try {
    const body = await request.json();
    return body && typeof body === "object" ? body : {};
  } catch (_) {
    return {};
  }
}

function cleanYearsInput(value) {
  if (typeof value !== "string") return undefined;
  const years = value.trim();
  return /^\d{4}-\d{4}(\s+\d{4}-\d{4})*$/.test(years) ? years : undefined;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: corsHeaders(request, env) });
    }

    if (url.pathname === "/health") {
      if (request.method !== "GET") return json(request, env, { ok: false, error: "method_not_allowed" }, 405);
      return json(request, env, { ok: true, configured: Boolean(env.GH_TOKEN) });
    }

    if (url.pathname !== "/refresh") {
      return json(request, env, { ok: false, error: "not_found" }, 404);
    }
    if (request.method !== "POST") {
      return json(request, env, { ok: false, error: "method_not_allowed" }, 405);
    }

    const origin = request.headers.get("Origin") || "";
    if (origin && !allowedOrigins(env).includes(origin)) {
      return json(request, env, { ok: false, error: "origin_not_allowed" }, 403);
    }

    if (!env.GH_TOKEN) {
      return json(request, env, {
        ok: false,
        error: "proxy_not_configured",
        detail: "Server-side GH_TOKEN secret is not set on the refresh proxy.",
      }, 503);
    }

    const rate = await checkRateLimit(request, env);
    if (!rate.ok) {
      return json(request, env, {
        ok: false,
        error: "rate_limited",
        scope: rate.scope,
        limit: rate.limit,
        retry_after_seconds: rate.retryAfter,
      }, 429, { "Retry-After": String(rate.retryAfter || 3600) });
    }

    const body = await readJsonBody(request);
    const years = cleanYearsInput(body?.inputs?.years || body?.years);
    const payload = { ref: env.GH_REF || DEFAULTS.ref };
    if (years) payload.inputs = { years };

    const owner = env.GH_OWNER || DEFAULTS.owner;
    const repo = env.GH_REPO || DEFAULTS.repo;
    const workflow = env.GH_WORKFLOW || DEFAULTS.workflow;

    const ghResponse = await fetch(
      `https://api.github.com/repos/${owner}/${repo}/actions/workflows/${workflow}/dispatches`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.GH_TOKEN}`,
          Accept: "application/vnd.github+json",
          "Content-Type": "application/json",
          "X-GitHub-Api-Version": "2022-11-28",
          "User-Agent": "pri-scraper-refresh-proxy",
        },
        body: JSON.stringify(payload),
      },
    );

    if (ghResponse.status === 204) {
      return json(request, env, {
        ok: true,
        dispatched: true,
        workflow,
        ref: payload.ref,
        runs_url: `https://github.com/${owner}/${repo}/actions/workflows/${workflow}`,
      });
    }

    const detail = (await ghResponse.text().catch(() => "")).slice(0, 300);
    return json(request, env, {
      ok: false,
      error: "github_dispatch_failed",
      status: ghResponse.status,
      detail,
    }, 502);
  },
};
