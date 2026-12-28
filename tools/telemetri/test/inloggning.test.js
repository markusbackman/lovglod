import { env } from "cloudflare:test";
import { exports } from "cloudflare:workers";
import worker from "../src/index.js";
import { beforeAll, describe, expect, it } from "vitest";

const BASE = "https://telemetri.test";
let ip = 0;
const nextIp = () => `203.0.113.${++ip}`;

beforeAll(async () => {
  await env.DB.batch(JSON.parse(env.SCHEMA).map((q) => env.DB.prepare(q)));
});

const call = (path, { ip, ...init } = {}) =>
  exports.default.fetch(new Request(BASE + path, {
    redirect: "manual",
    ...init,
    headers: { "cf-connecting-ip": ip ?? "198.51.100.1", ...init.headers },
  }));

const login = (token, ip) => {
  const body = new FormData();
  body.set("token", token);
  return call("/logga-in", { method: "POST", body, ip });
};

const enc = new TextEncoder();
async function sessionHash(id, token) {
  const key = await crypto.subtle.importKey("raw", enc.encode(token), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return Array.from(new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode(id))),
    (x) => x.toString(16).padStart(2, "0")).join("");
}

const sessionCookie = (res) => res.headers.get("set-cookie")?.match(/^lg_admin=([^;]*)/)?.[1];

describe("inloggningen", () => {
  it("bromsar upprepade felaktiga försök med 429, även när lösenordet till slut är rätt", async () => {
    const from = nextIp();
    for (let i = 0; i < 5; i++) {
      const res = await login("fel", from);
      expect(res.status).toBe(303);
      expect(res.headers.get("location")).toBe("/?fel=1");
    }
    expect((await login("fel", from)).status).toBe(429);
    const res = await login("ratt-losenord-0123", from);
    expect(res.status).toBe(429);
    expect(res.headers.get("set-cookie")).toBeNull();
  });

  it("ger en slumpad session i stället för lösenordet, och utloggningen gör den ogiltig", async () => {
    const res = await login("ratt-losenord-0123", nextIp());
    expect(res.status).toBe(303);
    expect(res.headers.get("location")).toBe("/");
    const id = sessionCookie(res);
    expect(id).toMatch(/^[0-9a-f]{64}$/);
    expect(res.headers.get("set-cookie")).not.toContain(encodeURIComponent("ratt-losenord-0123"));

    const headers = { cookie: `lg_admin=${id}` };
    expect((await call("/v1/lampor", { headers })).status).toBe(200);
    expect((await call("/v1/avbrott", { headers })).status).toBe(200);

    const out = await call("/logga-ut", { method: "POST", headers });
    expect(out.status).toBe(303);
    expect((await call("/v1/lampor", { headers })).status).toBe(401);
    expect((await call("/v1/handelser", { headers })).status).toBe(401);
    expect((await call("/v1/avbrott", { headers })).status).toBe(401);
  });

  it("godtar inte lösenordet självt som cookie", async () => {
    const headers = { cookie: `lg_admin=${encodeURIComponent("ratt-losenord-0123")}` };
    expect((await call("/v1/lampor", { headers })).status).toBe(401);
  });

  it("godtar inte en utgången session", async () => {
    const id = "ab".repeat(32);
    const key = await sessionHash(id, "ratt-losenord-0123");
    const past = Math.floor(Date.now() / 1000) - 1;
    await env.DB.prepare("INSERT INTO sessions (id, created, expires) VALUES (?, ?, ?)")
      .bind(key, past - 100, past).run();
    expect((await call("/v1/lampor", { headers: { cookie: `lg_admin=${id}` } })).status).toBe(401);
  });
});

describe("nytt ADMIN_TOKEN", () => {
  it("gör sessioner från det gamla ogiltiga", async () => {
    const id = sessionCookie(await login("ratt-losenord-0123", nextIp()));
    const req = () => new Request(BASE + "/v1/lampor", { headers: { cookie: `lg_admin=${id}` } });
    expect((await worker.fetch(req(), env, {})).status).toBe(200);
    expect((await worker.fetch(req(), { ...env, ADMIN_TOKEN: "nytt-losenord-4567" }, {})).status).toBe(401);
  });
});

describe("Bearer", () => {
  it("släpper in rätt lösenord", async () => {
    const res = await call("/v1/lampor", { ip: nextIp(), headers: { authorization: "Bearer ratt-losenord-0123" } });
    expect(res.status).toBe(200);
  });

  it("bromsar upprepade gissningar med 429", async () => {
    const from = nextIp();
    const headers = { authorization: "Bearer fel" };
    for (let i = 0; i < 5; i++) expect((await call("/v1/lampor", { ip: from, headers })).status).toBe(401);
    expect((await call("/v1/lampor", { ip: from, headers })).status).toBe(429);
    const right = { authorization: "Bearer ratt-losenord-0123" };
    expect((await call("/v1/lampor", { ip: from, headers: right })).status).toBe(429);
  });
});

describe("räknaren", () => {
  it("bromsar inte översiktssidan, som hämtar med sessionen", async () => {
    const from = nextIp();
    const id = sessionCookie(await login("ratt-losenord-0123", from));
    const headers = { cookie: `lg_admin=${id}` };
    for (let i = 0; i < 12; i++) {
      expect((await call("/v1/lampor", { ip: from, headers })).status).toBe(200);
      expect((await call("/v1/handelser", { ip: from, headers })).status).toBe(200);
    }
  });

  it("gäller inte lampornas rapporter, som inte läser IP-adressen", async () => {
    const from = nextIp();
    for (let i = 0; i < 6; i++) await login("fel", from);
    expect((await login("fel", from)).status).toBe(429);

    const res = await call("/v1/rapport", {
      ip: from,
      method: "POST",
      headers: { "x-lovglod-key": env.LAMP_KEY, "content-type": "application/json" },
      body: JSON.stringify({ v: 2, lvl: 1, id: "0123456789abcdef", fw: "1.0.0", up: 10, events: [] }),
    });
    expect(res.status).toBe(200);
    const row = await env.DB.prepare("SELECT body FROM reports WHERE lamp_id = ?").bind("0123456789abcdef").first();
    expect(row.body).not.toContain(from);
  });
});
