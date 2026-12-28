// LövGlöd driftstatistik — tar emot lampornas hälsorapporter och sparar dem i D1.
//
//   POST /v1/rapport               från lampan, se src/telemetry.cpp
//   GET  /                         översiktssidan över alla lampor
//   POST /logga-in, /logga-ut      sätter och tar bort inloggningscookien
//   GET  /v1/lampor                senaste läget per lampa        (ADMIN_TOKEN)
//   GET  /v1/lampor/:id            rapporter, händelser, avbrott   (ADMIN_TOKEN)
//   GET  /v1/handelser             senaste händelserna, alla lampor (ADMIN_TOKEN)
//   GET  /v1/avbrott               senaste avbrotten, alla lampor  (ADMIN_TOKEN)
//   GET  /v1/veckobrev             förhandsvisa veckobrevet         (ADMIN_TOKEN)
//   POST /v1/veckobrev             skicka veckobrevet nu            (ADMIN_TOKEN)
//
// Avsändarens IP-adress läses aldrig och sparas inte. Det enda som
// identifierar en lampa är det slumpade ID:t och smeknamnet ägaren satt.

import page from "./dashboard.html";
import logo from "./logo.svg";
import icon from "./icon.svg";
import { mail, newLamp, weekly } from "./brev.js";

const MAX_BODY = 32 * 1024;
const MIN_GAP_S = 5 * 60;          // en lampa rapporterar var 6:e timme eller dygn; tätare än så är fel
const SUPPORT_GAP_S = 60;          // ...utom när ägaren tryckt "Skicka till support"
const MAX_EVENTS = 32;
const OUTAGE_STAGES = ["no_ap", "auth_fail", "no_ip", "dns_fail", "srv_fail"];
const ID_RE = /^[0-9a-f]{16}$/;
const WEEKLY_CRON = "41 5 * * 1";  // måndag 06:41/07:41 svensk tid, se wrangler.toml

const json = (data, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8" },
  });

const str = (v, max) => (typeof v === "string" ? v.slice(0, max) : null);
const int = (v) => (Number.isFinite(v) ? Math.trunc(v) : null);
const uint = (v) => Number.isInteger(v) && v >= 0 && v <= 0xffffffff ? v : null;
const list = (v) => Array.isArray(v) ? v : [];

function outageStatement(db, r, reportId, now) {
  const o = r.offline;
  if (o?.v !== 1) return null;
  const boot = uint(o.startedBoot), up = uint(o.startedUp);
  if (!boot || up == null) return null;

  const counts = new Map(OUTAGE_STAGES.map((stage) => [stage, uint(o.merged?.[stage]) ?? 0]));
  let earliest = Infinity;
  const observe = (stamp) => {
    const t = uint(stamp?.t);
    if (t) earliest = Math.min(earliest, t);
  };
  for (const f of list(o.failures)) {
    if (counts.has(f?.stage)) counts.set(f.stage, counts.get(f.stage) + (uint(f.count) ?? 0));
    observe(f?.first);
    observe(f?.last);
  }
  const disconnects = list(o.disconnects);
  for (const d of disconnects) observe(d);
  for (const b of list(o.restarts)) observe(b);

  let cause = disconnects.length || uint(o.disconnectCount) ? "disconnect" : "unknown";
  let max = 0;
  for (const [stage, count] of counts) {
    if (count > max) {
      cause = stage;
      max = count;
    }
  }

  const reportUp = uint(r.up);
  const started = uint(o.startedAt) || (boot === r.boots && reportUp != null
    ? now - Math.max(0, reportUp - up)
    : Number.isFinite(earliest) ? earliest : null);
  const duration = started == null ? null : Math.max(0, now - started);
  return db.prepare(
    `INSERT INTO outages
       (lamp_id, report_id, started_boot, started_up, started_at, ended_at, duration_s, cause,
        restarts, portal_entered, portal_opened, wifi_changed, dropped, body)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
     ON CONFLICT (lamp_id, started_boot, started_up) DO NOTHING`
  ).bind(r.id, reportId, boot, up, started, now, duration, cause,
    uint(o.restartCount) ?? 0, uint(o.setup?.enteredBoot) ? 1 : 0, uint(o.setup?.portalOpened) ?? 0,
    o.setup?.wifiChanged === true ? 1 : 0, uint(o.dropped) ?? 0, JSON.stringify(o));
}

async function report(request, env, ctx) {
  if (request.headers.get("x-lovglod-key") !== env.LAMP_KEY) return json({ error: "nyckel" }, 401);

  const bytes = await request.arrayBuffer();
  if (bytes.byteLength > MAX_BODY) return json({ error: "för stor" }, 413);
  const raw = new TextDecoder().decode(bytes);

  let r;
  try { r = JSON.parse(raw); } catch { return json({ error: "inte json" }, 400); }
  // v1: före nivåerna, alltid hela rapporten. v2: lvl 1 = grund, 2 = utökad.
  if ((r?.v !== 1 && r?.v !== 2) || !ID_RE.test(r.id ?? "")) return json({ error: "okänt format" }, 400);

  const now = Math.floor(Date.now() / 1000);
  const lamp = await env.DB.prepare("SELECT last_seen FROM lamps WHERE id = ?").bind(r.id).first();
  const gap = r.support === true ? SUPPORT_GAP_S : MIN_GAP_S;
  if (lamp && now - lamp.last_seen < gap) return json({ error: "för tätt" }, 429);

  const ins = await env.DB.prepare(
    `INSERT INTO reports (lamp_id, received_at, fw, beta, up, boots, bad_boots, reset,
                          heap, min_heap, rssi, shl_err, sse_re, body)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
  ).bind(
    r.id, now, str(r.fw, 32), r.beta ? 1 : 0, int(r.up), int(r.boots), int(r.badBoots),
    str(r.reset, 16), int(r.heap), int(r.minHeap), int(r.rssi), int(r.shlErr), int(r.sseRe), raw
  ).run();
  const reportId = ins.meta.last_row_id;

  // Lampans klocka kan ha varit osynkad när händelsen inträffade (t = 0). Då
  // räknas tiden fram från upptiden: rapporten skickades vid r.up, händelsen
  // skedde vid e.up, och vi tog emot rapporten nu.
  const events = Array.isArray(r.events) ? r.events.slice(0, MAX_EVENTS) : [];
  const stmts = events
    .filter((e) => typeof e?.type === "string")
    .map((e) => {
      const at = e.t > 0 ? int(e.t) : now - Math.max(0, (int(r.up) ?? 0) - (int(e.up) ?? 0));
      return env.DB.prepare(
        "INSERT INTO events (lamp_id, report_id, at, type, detail) VALUES (?, ?, ?, ?, ?)"
      ).bind(r.id, reportId, at, str(e.type, 24), str(e.detail, 120));
    });
  if (r.support === true) {
    stmts.push(env.DB.prepare(
      "INSERT INTO events (lamp_id, report_id, at, type, detail) VALUES (?, ?, ?, 'support', NULL)"
    ).bind(r.id, reportId, now));
  }
  const outage = outageStatement(env.DB, r, reportId, now);
  if (outage) stmts.push(outage);

  // En grundrapport har inget namn, och då tas det gamla bort: den som gått
  // ner från utökad ska inte ligga kvar med smeknamnet.
  stmts.push(
    env.DB.prepare(
      `INSERT INTO lamps (id, name, fw, first_seen, last_seen, last_report)
       VALUES (?1, ?2, ?3, ?4, ?4, ?5)
       ON CONFLICT (id) DO UPDATE SET name = ?2, fw = ?3, last_seen = ?4, last_report = ?5`
    ).bind(r.id, str(r.name, 32), str(r.fw, 32), now, reportId)
  );
  await env.DB.batch(stmts);

  // Första rapporten från ett okänt ID: säg till. Skickas efter svaret, så
  // lampan väntar aldrig på ntfy eller mejlen.
  if (!lamp) {
    ctx.waitUntil(
      env.DB.prepare("SELECT COUNT(*) AS n FROM lamps").first()
        .then((c) => newLamp(env, r, c?.n ?? 1))
    );
  }

  const reply = { enabled: true };
  const interval = parseInt(env.INTERVAL_S, 10);
  if (interval > 0) reply.interval = interval;
  return json(reply);
}

// Samma lösenord två vägar: som Bearer för curl, och som cookie för sidan.
const COOKIE = "lg_admin";

function cookie(request, name) {
  for (const part of (request.headers.get("cookie") ?? "").split(";")) {
    const [k, ...v] = part.trim().split("=");
    if (k === name) return decodeURIComponent(v.join("="));
  }
  return null;
}

function authorized(request, env) {
  if (!env.ADMIN_TOKEN) return false;
  return request.headers.get("authorization") === `Bearer ${env.ADMIN_TOKEN}` ||
         cookie(request, COOKIE) === env.ADMIN_TOKEN;
}

async function login(request, env) {
  const form = await request.formData().catch(() => null);
  const ok = env.ADMIN_TOKEN && form?.get("token") === env.ADMIN_TOKEN;
  const headers = { location: ok ? "/" : "/?fel=1" };
  if (ok) {
    headers["set-cookie"] =
      `${COOKIE}=${encodeURIComponent(env.ADMIN_TOKEN)}; Path=/; Max-Age=${90 * 86400}; ` +
      "HttpOnly; Secure; SameSite=Strict";
  }
  return new Response(null, { status: 303, headers });
}

const logout = () =>
  new Response(null, {
    status: 303,
    headers: {
      location: "/",
      "set-cookie": `${COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict`,
    },
  });

// Namnen kommer från lamporna och är alltså inte betrodda. Sidan sätter dem
// med textContent, och CSP:n stänger dörren för allt som ändå skulle slinka
// igenom.
const PAGE_HEADERS = {
  "content-type": "text/html; charset=utf-8",
  "cache-control": "no-store",
  "content-security-policy":
    "default-src 'self'; script-src 'self' 'unsafe-inline'; " +
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; " +
    "font-src https://fonts.gstatic.com; img-src 'self'; frame-ancestors 'none'",
  "referrer-policy": "no-referrer",
};

const svg = (body) =>
  new Response(body, {
    headers: { "content-type": "image/svg+xml", "cache-control": "public, max-age=86400" },
  });

async function recentEvents(env) {
  const { results } = await env.DB.prepare(
    `SELECT e.lamp_id, l.name, e.at, e.type, e.detail
       FROM events e LEFT JOIN lamps l ON l.id = e.lamp_id
      ORDER BY e.at DESC LIMIT 50`
  ).all();
  return json(results);
}

async function recentOutages(env) {
  const { results } = await env.DB.prepare(
    `SELECT o.*, l.name
       FROM outages o LEFT JOIN lamps l ON l.id = o.lamp_id
      ORDER BY o.ended_at DESC, o.id DESC LIMIT 100`
  ).all();
  return json(results);
}

async function lamps(env) {
  const { results } = await env.DB.prepare(
    `SELECT l.id, l.name, l.fw, l.first_seen, l.last_seen,
            r.beta, r.up, r.boots, r.bad_boots, r.reset, r.heap, r.min_heap, r.rssi, r.shl_err, r.sse_re,
            COALESCE(json_extract(r.body, '$.lvl'), 2) AS lvl
       FROM lamps l LEFT JOIN reports r ON r.id = l.last_report
      ORDER BY l.last_seen DESC`
  ).all();
  return json(results);
}

async function lampDetail(env, id) {
  if (!ID_RE.test(id)) return json({ error: "okänt id" }, 404);
  const [reports, events, outages] = await env.DB.batch([
    env.DB.prepare(
      `SELECT received_at, fw, up, boots, bad_boots, reset, heap, min_heap, rssi, shl_err, sse_re
         FROM reports WHERE lamp_id = ? ORDER BY received_at DESC LIMIT 200`
    ).bind(id),
    env.DB.prepare(
      "SELECT at, type, detail FROM events WHERE lamp_id = ? ORDER BY at DESC LIMIT 200"
    ).bind(id),
    env.DB.prepare(
      "SELECT * FROM outages WHERE lamp_id = ? ORDER BY ended_at DESC, id DESC LIMIT 50"
    ).bind(id),
  ]);
  return json({ reports: reports.results, events: events.results, outages: outages.results });
}

export default {
  async fetch(request, env, ctx) {
    const { pathname } = new URL(request.url);

    if (pathname === "/" && request.method === "GET") return new Response(page, { headers: PAGE_HEADERS });
    if (pathname === "/logo.svg") return svg(logo);
    if (pathname === "/icon.svg") return svg(icon);
    if (pathname === "/logga-in" && request.method === "POST") return login(request, env);
    if (pathname === "/logga-ut" && request.method === "POST") return logout();

    if (pathname === "/v1/handelser") {
      if (!authorized(request, env)) return json({ error: "behörighet" }, 401);
      return recentEvents(env);
    }

    if (pathname === "/v1/avbrott") {
      if (!authorized(request, env)) return json({ error: "behörighet" }, 401);
      if (request.method !== "GET") return json({ error: "GET" }, 405);
      return recentOutages(env);
    }

    if (pathname === "/v1/rapport") {
      if (request.method !== "POST") return json({ error: "POST" }, 405);
      return report(request, env, ctx);
    }

    if (pathname === "/v1/veckobrev") {
      if (!authorized(request, env)) return json({ error: "behörighet" }, 401);
      const brev = await weekly(env);
      if (request.method === "POST") return json({ skickat: await mail(env, brev), amne: brev.subject });
      return new Response(brev.html, { headers: { ...PAGE_HEADERS, "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'" } });
    }

    if (pathname.startsWith("/v1/lampor")) {
      if (!authorized(request, env)) return json({ error: "behörighet" }, 401);
      const id = pathname.split("/")[3];
      return id ? lampDetail(env, id) : lamps(env);
    }

    return json({ error: "finns inte" }, 404);
  },

  async scheduled(event, env) {
    if (event.cron === WEEKLY_CRON) {
      await mail(env, await weekly(env));
      return;
    }
    const days = parseInt(env.RETENTION_DAYS, 10) || 365;
    const cutoff = Math.floor(Date.now() / 1000) - days * 86400;
    await env.DB.batch([
      env.DB.prepare("DELETE FROM reports WHERE received_at < ?").bind(cutoff),
      env.DB.prepare("DELETE FROM events WHERE at < ?").bind(cutoff),
      env.DB.prepare("DELETE FROM outages WHERE ended_at < ?").bind(cutoff),
    ]);
  },
};
