// CBBQuant live proxy (Cloudflare Worker, free plan): lets the website read ESPN's public scoreboard and game
// summaries from the browser. Only these two read-only endpoints are allowed; responses are cached at the edge for
// 15 seconds (scoreboard) / 20 seconds (summary), so thousands of visitors still mean ~4 ESPN requests per minute.
const BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball";
const ALLOW = { "/scoreboard": 15, "/summary": 20 };
const CORS = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET, OPTIONS" };

export default {
  async fetch(req, env, ctx) {
    if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
    if (req.method !== "GET") return new Response("method not allowed", { status: 405, headers: CORS });
    const url = new URL(req.url);
    const ttl = ALLOW[url.pathname];
    if (!ttl) return new Response("not found", { status: 404, headers: CORS });
    const q = new URLSearchParams();
    for (const k of ["dates", "groups", "limit", "event"]) if (url.searchParams.has(k)) q.set(k, url.searchParams.get(k).slice(0, 20));
    const target = `${BASE}${url.pathname}?${q}`;
    const cache = caches.default;
    const key = new Request(target);
    let res = await cache.match(key);
    if (!res) {
      const up = await fetch(target, { headers: { "User-Agent": "CBBQuant live proxy (cbbquant.com)" }, cf: { cacheTtl: ttl } });
      if (!up.ok) return new Response(JSON.stringify({ error: `upstream ${up.status}` }), { status: 502, headers: { ...CORS, "Content-Type": "application/json" } });
      res = new Response(up.body, { headers: { "Content-Type": "application/json", "Cache-Control": `public, max-age=${ttl}` } });
      ctx.waitUntil(cache.put(key, res.clone()));
    }
    const out = new Response(res.body, res);
    for (const [k, v] of Object.entries(CORS)) out.headers.set(k, v);
    out.headers.set("X-CBBQuant-Fetched", new Date().toISOString());
    return out;
  },
};
