import { createExecutionContext, env, waitOnExecutionContext } from "cloudflare:test";
import worker from "../src/index.js";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

// Worker:n anropas direkt med en egen ntfy-adress, och fetch fångas så att
// inga signaler når nätet.
const ENV = { ...env, NTFY_TOPIC: "test", NTFY_URL: "https://ntfy.test", INTERVAL_S: "" };

let pushes;

beforeAll(async () => {
  await env.DB.batch(JSON.parse(env.SCHEMA).map((q) => env.DB.prepare(q)));
});

beforeEach(async () => {
  await env.DB.batch(["lamps", "reports", "events"].map((t) => env.DB.prepare(`DELETE FROM ${t}`)));
  pushes = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
    pushes.push(JSON.parse(init.body));
    return new Response("ok");
  });
});

afterEach(() => vi.restoreAllMocks());

const hex = () => Array.from(crypto.getRandomValues(new Uint8Array(8)), (x) => x.toString(16).padStart(2, "0")).join("");

// Signalerna skickas med waitUntil, efter svaret; vänta in dem.
async function post(body, headers = {}) {
  const ctx = createExecutionContext();
  const res = await worker.fetch(new Request("https://telemetri.test/v1/rapport", {
    method: "POST",
    headers: { "x-lovglod-key": env.LAMP_KEY, "content-type": "application/json", ...headers },
    body: typeof body === "string" ? body : JSON.stringify(body),
  }), ENV, ctx);
  await waitOnExecutionContext(ctx);
  return res;
}

const report = (id, extra = {}) =>
  post({ v: 2, lvl: 2, id, name: "Falsk", fw: "1.0.0", events: [], ...extra });

const count = async (sql, ...args) => (await env.DB.prepare(sql).bind(...args).first()).n;
const titles = (prefix) => pushes.filter((p) => p.title.startsWith(prefix)).length;

describe("nya lampor", () => {
  it("en vanlig lampa tas emot, signaleras och spärras per ID", async () => {
    const lamp = hex();
    expect((await report(lamp)).status).toBe(200);
    expect((await report(lamp)).status).toBe(429);
    expect(pushes.map((p) => p.title)).toEqual(["Ny LövGlöd: Falsk"]);
  });

  it("1000 nya ID från samma avsändare: nästan alla 429, signalerna har tak", async () => {
    const codes = { 200: 0, 429: 0 };
    const events = Array.from({ length: 32 }, () => ({ type: "boot", t: 1 }));
    for (let i = 0; i < 1000; i++) codes[(await report(hex(), { events })).status]++;
    expect(codes).toEqual({ 200: 20, 429: 980 });
    expect(await count("SELECT COUNT(*) AS n FROM lamps")).toBe(20);
    expect(await count("SELECT COUNT(*) AS n FROM reports")).toBe(20);
    // Tio signaler om enskilda lampor, en sammanfattning, sedan tyst.
    expect(pushes).toHaveLength(11);
    expect(titles("Ny LövGlöd")).toBe(10);
    expect(pushes.at(-1).title).toBe("Många nya LövGlöd");
  }, 60_000);

  it("samtidiga första rapporter delar inte på platserna under taket eller hoppar över sammanfattningen", async () => {
    const res = await Promise.all(Array.from({ length: 200 }, () => report(hex())));
    expect(res.filter((r) => r.status === 200)).toHaveLength(20);
    expect(await count("SELECT COUNT(*) AS n FROM lamps")).toBe(20);
    expect(await count("SELECT COUNT(*) AS n FROM reports")).toBe(20);
    expect(titles("Ny LövGlöd")).toBe(10);
    expect(titles("Många nya LövGlöd")).toBe(1);
  }, 60_000);

  it("en riktig lampa som slår i taket registreras när den försöker igen", async () => {
    for (let i = 0; i < 20; i++) expect((await report(hex())).status).toBe(200);
    const real = hex();
    expect((await report(real, { name: "Köket" })).status).toBe(429);
    expect(await count("SELECT COUNT(*) AS n FROM lamps WHERE id = ?", real)).toBe(0);

    // En timme senare (lampan försöker igen efter 30 min, sedan igen) har taket släppt.
    await env.DB.prepare("UPDATE lamps SET first_seen = first_seen - 3601").run();
    expect((await report(real, { name: "Köket" })).status).toBe(200);
    expect((await env.DB.prepare("SELECT name FROM lamps WHERE id = ?").bind(real).first()).name).toBe("Köket");

    // Kända lampor rapporterar som vanligt även när taket är nått.
    for (let i = 0; i < 20; i++) await report(hex());
    await env.DB.prepare("UPDATE lamps SET last_seen = last_seen - 3600 WHERE id = ?").bind(real).run();
    expect((await report(real, { name: "Köket" })).status).toBe(200);
  });
});

describe("rapportens kropp", () => {
  it("för stor kropp avvisas på Content-Length och vid läsning", async () => {
    // Med Content-Length (som lampan skickar): avvisas innan kroppen läses.
    const big = JSON.stringify({ v: 2, id: hex(), pad: "x".repeat(32 * 1024) });
    expect((await post(big, { "content-length": String(big.length) })).status).toBe(413);

    // Utan Content-Length (chunkad): läsningen avbryts efter gränsen.
    const bytes = new TextEncoder().encode(big);
    const stream = new ReadableStream({
      start(c) { for (let i = 0; i < bytes.length; i += 1000) c.enqueue(bytes.slice(i, i + 1000)); c.close(); },
    });
    const req = new Request("https://telemetri.test/v1/rapport", {
      method: "POST", headers: { "x-lovglod-key": env.LAMP_KEY }, body: stream, duplex: "half",
    });
    expect(req.headers.get("content-length")).toBeNull();
    expect((await worker.fetch(req, ENV, createExecutionContext())).status).toBe(413);

    // Byte räknas, inte tecken: 3000 "ö" är 6000 byte och går igenom.
    expect((await report(hex(), { pad: "ö".repeat(3000) })).status).toBe(200);
    expect(await count("SELECT COUNT(*) AS n FROM reports")).toBe(1);
  });

  it("fel nyckel avvisas", async () => {
    expect((await post({ v: 2, id: hex() }, { "x-lovglod-key": "fel" })).status).toBe(401);
  });
});

describe("två produkter i samma flotta", () => {
  it("listan, signalen och veckobrevet skiljer LövGlöd från Hejaklack", async () => {
    const old = hex(), lamp = hex(), face = hex();
    await report(old, { name: undefined, fw: "1.9.0" });                      // före fältet product
    await report(lamp, { product: "lovglod", fw: "1.10.0", strip: "WS2812", leds: 60 });
    await report(face, { product: "hejaklack", name: undefined, fw: "0.2.0", board: "LCD 1.46", theme: "guld" });
    expect(pushes.map((p) => p.title)).toEqual([
      `Ny LövGlöd: Lampa ${old.slice(0, 4)}`, "Ny LövGlöd: Falsk", `Ny Hejaklack: Hejaklack ${face.slice(0, 4)}`]);
    expect(pushes[2].message).toContain("LCD 1.46");

    const get = (path) => worker.fetch(new Request(`https://telemetri.test${path}`, {
      headers: { authorization: "Bearer ratt-losenord-0123" } }), ENV, createExecutionContext());
    const list = Object.fromEntries((await (await get("/v1/lampor")).json()).map((l) => [l.id, l]));
    expect([old, lamp, face].map((id) => list[id].product)).toEqual(["lovglod", "lovglod", "hejaklack"]);
    expect(list[face]).toMatchObject({ board: "LCD 1.46", theme: "guld", strip: null });

    // Gammal nog att påminnas om en ny version: bara LövGlöd 1.9.0 ligger efter.
    await env.DB.prepare("UPDATE lamps SET first_seen = first_seen - 3 * 86400").run();
    const html = await (await get("/v1/veckobrev")).text();
    expect(html).toContain("Versioner, LövGlöd");
    expect(html).toContain("Versioner, Hejaklack");
    expect(html).toContain("Kör 1.9.0, nyaste LövGlöd är 1.10.0");
    expect(html).not.toContain("Kör 0.2.0");
  });
});
