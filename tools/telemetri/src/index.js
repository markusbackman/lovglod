// Driftstatistik för LövGlöd och Hejaklack — tar emot hälsorapporterna och sparar dem i D1.
// "Lampa" är här båda sorterna; fältet product i rapporten skiljer dem åt.
//
//   POST /v1/rapport               från lampan, se telemetry.cpp
//   GET  /                         översiktssidan över alla lampor
//   POST /logga-in, /logga-ut      skapar och tar bort en inloggningssession
//   GET  /v1/lampor                senaste läget per lampa        (ADMIN_TOKEN)
//   GET  /v1/lampor/:id            rapporter, händelser, avbrott   (ADMIN_TOKEN)
//   GET  /v1/handelser             senaste händelserna, alla lampor (ADMIN_TOKEN)
//   GET  /v1/avbrott               senaste avbrotten, alla lampor  (ADMIN_TOKEN)
//   GET  /v1/veckobrev             förhandsvisa veckobrevet         (ADMIN_TOKEN)
//   POST /v1/veckobrev             skicka veckobrevet nu            (ADMIN_TOKEN)
//
// Lampornas rapporter läser aldrig avsändarens IP-adress, och den sparas
// aldrig. Bara inloggningen och Bearer-anrop till admin-vägarna läser den, som
// nyckel i räknaren som bromsar gissningar på ADMIN_TOKEN (se throttled). Det enda som
// identifierar en lampa är det slumpade ID:t och smeknamnet ägaren satt.

import page from "./dashboard.html";
import logo from "./logo.svg";
import icon from "./icon.svg";
import { PRODUCT_SQL, mail, manyNewLamps, newLamp, weekly } from "./brev.js";

const MAX_BODY = 32 * 1024;
const MIN_GAP_S = 5 * 60;          // en lampa rapporterar var 6:e timme eller dygn; tätare än så är fel
const SUPPORT_GAP_S = 60;          // ...utom när ägaren tryckt "Skicka till support"
const MAX_EVENTS = 32;
const OUTAGE_STAGES = ["no_ap", "auth_fail", "no_ip", "dns_fail", "srv_fail"];
// Nyckeln är publik och ID:t väljer avsändaren, så spärren per ID hindrar inte
// någon som hittar på nya. Därför tak för hela flottan, utan att läsa IP:n:
// så många nya ID per timme tas emot, resten får 429 och försöker igen senare
// (lampan om 30 minuter, med kön kvar). Och så många signaler om nya lampor
// per dygn; den efter taket blir en sammanfattning, sedan tyst.
const NEW_LAMPS_PER_HOUR = 20;
const NEW_LAMP_SIGNALS_PER_DAY = 10;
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
  const when = (t, b, u) => uint(t) || (b === r.boots && reportUp != null && uint(u) != null
    ? now - Math.max(0, reportUp - u) : null);
  const started = when(o.startedAt, boot, up) ?? (Number.isFinite(earliest) ? earliest : null);
  const recovered = when(o.recovery?.t, o.recovery?.boot, o.recovery?.up);
  const ended = recovered != null && recovered <= now && (started == null || recovered >= started)
    ? recovered : now;
  const duration = started == null ? null : Math.max(0, ended - started);
  return db.prepare(
    `INSERT INTO outages
       (lamp_id, report_id, started_boot, started_up, started_at, ended_at, duration_s, cause,
        restarts, portal_entered, portal_opened, wifi_changed, dropped, body)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
     ON CONFLICT (lamp_id, started_boot, started_up) DO NOTHING`
  ).bind(r.id, reportId, boot, up, started, ended, duration, cause,
    uint(o.restartCount) ?? 0, uint(o.setup?.enteredBoot) ? 1 : 0, uint(o.setup?.portalOpened) ?? 0,
    o.setup?.wifiChanged === true ? 1 : 0, uint(o.dropped) ?? 0, JSON.stringify(o));
}

// Läser högst max byte och ger upp direkt efter, i stället för att först ta
// emot hela kroppen. null = för stor.
async function readBody(request, max) {
  const declared = request.headers.get("content-length");
  if (declared !== null && !(Number(declared) <= max)) return null;
  if (!request.body) return "";
  const reader = request.body.getReader();
  const chunks = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > max) {
      await reader.cancel();
      return null;
    }
    chunks.push(value);
  }
  const buf = new Uint8Array(size);
  let at = 0;
  for (const c of chunks) { buf.set(c, at); at += c.byteLength; }
  return new TextDecoder().decode(buf);
}

async function report(request, env, ctx) {
  if (request.headers.get("x-lovglod-key") !== env.LAMP_KEY) return json({ error: "nyckel" }, 401);

  const raw = await readBody(request, MAX_BODY);
  if (raw === null) return json({ error: "för stor" }, 413);

  let r;
  try { r = JSON.parse(raw); } catch { return json({ error: "inte json" }, 400); }
  // v1: före nivåerna, alltid hela rapporten. v2: lvl 1 = grund, 2 = utökad.
  if ((r?.v !== 1 && r?.v !== 2) || !ID_RE.test(r.id ?? "")) return json({ error: "okänt format" }, 400);

  const now = Math.floor(Date.now() / 1000);
  const lamp = await env.DB.prepare("SELECT last_seen FROM lamps WHERE id = ?").bind(r.id).first();
  const gap = r.support === true ? SUPPORT_GAP_S : MIN_GAP_S;
  if (lamp && now - lamp.last_seen < gap) return json({ error: "för tätt" }, 429);
  // Ett nytt ID tar sin plats under taket i samma sats som räknar, så att
  // samtidiga rapporter inte delar på den sista. Raden fylls i nedan.
  let slotRow;
  if (!lamp) {
    const slot = await env.DB.prepare(
      `INSERT INTO lamps (id, first_seen, last_seen)
       SELECT ?1, ?2, ?2 WHERE (SELECT COUNT(*) FROM lamps WHERE first_seen > ?3) < ?4
       ON CONFLICT (id) DO NOTHING`
    ).bind(r.id, now, now - 3600, NEW_LAMPS_PER_HOUR).run();
    if (!slot.meta.changes) return json({ error: "för många nya" }, 429);
    slotRow = slot.meta.last_row_id;
  }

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

  // Första rapporten från ett okänt ID: säg till, upp till taket per dygn.
  // Skickas efter svaret, så lampan väntar aldrig på ntfy eller mejlen.
  // Platsen räknas på radens ordning, inte på hur många som hunnit in, så att
  // exakt en lampa blir den som utlöser sammanfattningen.
  if (!lamp) {
    ctx.waitUntil(
      env.DB.prepare("SELECT COUNT(*) AS n, SUM(first_seen > ?1 AND rowid <= ?2) AS day FROM lamps")
        .bind(now - 86400, slotRow).first()
        .then((c) => {
          const day = c?.day ?? 1;
          if (day <= NEW_LAMP_SIGNALS_PER_DAY) return newLamp(env, r, c?.n ?? 1);
          if (day === NEW_LAMP_SIGNALS_PER_DAY + 1) return manyNewLamps(env, NEW_LAMP_SIGNALS_PER_DAY, c?.n ?? day);
        })
    );
  }

  const reply = { enabled: true };
  const interval = parseInt(env.INTERVAL_S, 10);
  if (interval > 0) reply.interval = interval;
  return json(reply);
}

// Samma lösenord två vägar: som Bearer för curl, och via inloggningen för
// sidan. Cookien bär ett slumpat sessions-ID, aldrig lösenordet. I D1 ligger
// bara ID:ts HMAC med ADMIN_TOKEN som nyckel och när sessionen går ut, så ett
// nytt ADMIN_TOKEN gör alla gamla sessioner ogiltiga. Utloggningen tar bort raden.
const COOKIE = "lg_admin";
const SESSION_S = 90 * 86400;
const SESSION_RE = /^[0-9a-f]{64}$/;

const enc = new TextEncoder();
const sha256 = async (s) => new Uint8Array(await crypto.subtle.digest("SHA-256", enc.encode(s)));
const hex = (b) => Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
const nowS = () => Math.floor(Date.now() / 1000);

function cookie(request, name) {
  for (const part of (request.headers.get("cookie") ?? "").split(";")) {
    const [k, ...v] = part.trim().split("=");
    if (k === name) return v.join("=");
  }
  return null;
}

// Jämför hasharna, inte strängarna, så att tiden inte avslöjar något.
async function tokenOk(given, env) {
  if (!env.ADMIN_TOKEN || typeof given !== "string") return false;
  const [a, b] = await Promise.all([sha256(given), sha256(env.ADMIN_TOKEN)]);
  return crypto.subtle.timingSafeEqual(a, b);
}

// Varje inloggningsförsök och varje Bearer-anrop räknas mot LOGIN_LIMIT (se
// wrangler.toml), per avsändare. IP-adressen är bara nyckeln i räknaren och
// sparas aldrig.
async function throttled(request, env) {
  const key = request.headers.get("cf-connecting-ip") ?? "okänd";
  const { success } = await env.LOGIN_LIMIT.limit({ key });
  return !success;
}

async function sessionHash(id, env) {
  const key = await crypto.subtle.importKey(
    "raw", enc.encode(env.ADMIN_TOKEN), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]
  );
  return hex(new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode(id))));
}

const sessionKey = async (request, env) => {
  const id = cookie(request, COOKIE);
  return env.ADMIN_TOKEN && id && SESSION_RE.test(id) ? sessionHash(id, env) : null;
};

async function sessionOk(request, env) {
  const key = await sessionKey(request, env);
  if (!key) return false;
  const row = await env.DB.prepare("SELECT expires FROM sessions WHERE id = ?").bind(key).first();
  return !!row && row.expires > nowS();
}

// null = välkommen, annars svaret att skicka.
async function denied(request, env) {
  const no = json({ error: "behörighet" }, 401);
  if (!env.ADMIN_TOKEN) return no;
  const auth = request.headers.get("authorization");
  if (auth !== null) {
    if (await throttled(request, env)) return json({ error: "för många försök" }, 429);
    if (auth.startsWith("Bearer ") && (await tokenOk(auth.slice(7), env))) return null;
  }
  return (await sessionOk(request, env)) ? null : no;
}

async function login(request, env) {
  if (await throttled(request, env)) {
    return new Response("För många försök. Vänta en minut.\n", {
      status: 429,
      headers: { "content-type": "text/plain; charset=utf-8", "retry-after": "60" },
    });
  }
  const form = await request.formData().catch(() => null);
  if (!(await tokenOk(form?.get("token"), env))) {
    return new Response(null, { status: 303, headers: { location: "/?fel=1" } });
  }
  const id = hex(crypto.getRandomValues(new Uint8Array(32)));
  const now = nowS();
  await env.DB.prepare("INSERT INTO sessions (id, created, expires) VALUES (?, ?, ?)")
    .bind(await sessionHash(id, env), now, now + SESSION_S).run();
  return new Response(null, {
    status: 303,
    headers: {
      location: "/",
      "set-cookie": `${COOKIE}=${id}; Path=/; Max-Age=${SESSION_S}; HttpOnly; Secure; SameSite=Strict`,
    },
  });
}

async function logout(request, env) {
  const key = await sessionKey(request, env);
  if (key) await env.DB.prepare("DELETE FROM sessions WHERE id = ?").bind(key).run();
  return new Response(null, {
    status: 303,
    headers: {
      location: "/",
      "set-cookie": `${COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict`,
    },
  });
}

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
            COALESCE(json_extract(r.body, '$.lvl'), 2) AS lvl,
            ${PRODUCT_SQL} AS product,
            json_extract(r.body, '$.board') AS board, json_extract(r.body, '$.theme') AS theme,
            json_extract(r.body, '$.strip') AS strip, json_extract(r.body, '$.leds') AS leds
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
      "SELECT * FROM outages WHERE lamp_id = ? ORDER BY ended_at DESC, id DESC LIMIT 100"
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
    if (pathname === "/logga-ut" && request.method === "POST") return logout(request, env);

    if (pathname === "/v1/handelser") {
      const no = await denied(request, env);
      if (no) return no;
      return recentEvents(env);
    }

    if (pathname === "/v1/avbrott") {
      const no = await denied(request, env);
      if (no) return no;
      if (request.method !== "GET") return json({ error: "GET" }, 405);
      return recentOutages(env);
    }

    if (pathname === "/v1/rapport") {
      if (request.method !== "POST") return json({ error: "POST" }, 405);
      return report(request, env, ctx);
    }

    if (pathname === "/v1/veckobrev") {
      const no = await denied(request, env);
      if (no) return no;
      const brev = await weekly(env);
      if (request.method === "POST") return json({ skickat: await mail(env, brev), amne: brev.subject });
      return new Response(brev.html, { headers: { ...PAGE_HEADERS, "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'" } });
    }

    if (pathname.startsWith("/v1/lampor")) {
      const no = await denied(request, env);
      if (no) return no;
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
      env.DB.prepare("DELETE FROM sessions WHERE expires < ?").bind(nowS()),
    ]);
  },
};
