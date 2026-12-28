// Kör Worker:n i Miniflare med en tom D1 i minnet och fångar utgående anrop
// (ntfy), så att inget når nätet.  npm test
import { test, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { randomBytes } from "node:crypto";
import { Miniflare, convertV4MiniflareOptions } from "miniflare";

const KEY = "test-nyckel";
const toml = readFileSync(new URL("../wrangler.toml", import.meta.url), "utf8");
const compatibilityDate = toml.match(/^compatibility_date\s*=\s*"([^"]+)"/m)[1];
const schema = readFileSync(new URL("../schema.sql", import.meta.url), "utf8")
  .replace(/--.*$/gm, "").split(";").map((s) => s.trim()).filter(Boolean);

// Samma moduler som wrangler buntar: JS som ESModule, .html/.svg som text
// ([[rules]] i wrangler.toml). index.js först, det är ingången.
const src = new URL("../src/", import.meta.url);
const modules = readdirSync(src)
  .sort((a, b) => (b === "index.js") - (a === "index.js"))
  .map((f) => ({
    type: f.endsWith(".js") ? "ESModule" : "Text",
    path: new URL(f, src).pathname,
    contents: readFileSync(new URL(f, src), "utf8"),
  }));

let mf, db, pushes;

beforeEach(async () => {
  pushes = [];
  mf = new Miniflare(convertV4MiniflareOptions({ workers: [{
    name: "telemetri",
    modules,
    compatibilityDate,
    d1Databases: { DB: "test" },
    bindings: { LAMP_KEY: KEY, NTFY_TOPIC: "test", NTFY_URL: "https://ntfy.test", INTERVAL_S: "" },
    outboundService: async (req) => {
      pushes.push(await req.json());
      return new Response("ok");
    },
  }] }));
  db = await mf.getD1Database("DB");
  for (const s of schema) await db.prepare(s).run();
});

afterEach(() => mf.dispose());

const id = () => randomBytes(8).toString("hex");
const post = (body, headers = {}) =>
  mf.dispatchFetch("http://w/v1/rapport", {
    method: "POST",
    headers: { "x-lovglod-key": KEY, "content-type": "application/json", ...headers },
    body: typeof body === "string" ? body : JSON.stringify(body),
  });
const report = (lampId, extra = {}) =>
  post({ v: 2, lvl: 2, id: lampId, name: "Falsk", fw: "1.0.0", events: [], ...extra });

// Signalerna skickas med waitUntil, efter svaret. Vänta tills de slutat komma.
async function settle() {
  let n = -1;
  while (n !== pushes.length) {
    n = pushes.length;
    await new Promise((r) => setTimeout(r, 300));
  }
}

const count = async (sql) => (await db.prepare(sql).first()).n;

test("en vanlig lampa tas emot, signaleras och spärras per ID", async () => {
  const lamp = id();
  assert.equal((await report(lamp)).status, 200);
  assert.equal((await report(lamp)).status, 429);
  await settle();
  assert.equal(pushes.length, 1);
  assert.equal(pushes[0].title, "Ny LövGlöd: Falsk");
});

test("1000 nya ID från samma avsändare: nästan alla 429, signalerna har tak", async () => {
  const codes = { 200: 0, 429: 0 };
  for (let i = 0; i < 1000; i++) {
    const res = await report(id(), { events: Array.from({ length: 32 }, () => ({ type: "boot", t: 1 })) });
    codes[res.status] = (codes[res.status] ?? 0) + 1;
    await res.arrayBuffer();
  }
  await settle();
  assert.equal(codes[200], 20);
  assert.equal(codes[429], 980);
  assert.equal(await count("SELECT COUNT(*) AS n FROM lamps"), 20);
  assert.equal(await count("SELECT COUNT(*) AS n FROM reports"), 20);
  // Tio signaler om enskilda lampor, en sammanfattning, sedan tyst.
  assert.equal(pushes.length, 11);
  assert.equal(pushes.filter((p) => p.title.startsWith("Ny LövGlöd")).length, 10);
  assert.equal(pushes.at(-1).title, "Många nya LövGlöd");
});

test("samtidiga första rapporter delar inte på samma plats under taket", async () => {
  const res = await Promise.all(Array.from({ length: 200 }, () => report(id())));
  await Promise.all(res.map((r) => r.arrayBuffer()));
  await settle();
  assert.equal(res.filter((r) => r.status === 200).length, 20);
  assert.equal(await count("SELECT COUNT(*) AS n FROM lamps"), 20);
  assert.equal(await count("SELECT COUNT(*) AS n FROM reports"), 20);
  assert.equal(pushes.filter((p) => p.title.startsWith("Ny LövGlöd")).length, 10);
  assert.equal(pushes.filter((p) => p.title === "Många nya LövGlöd").length, 1);
});

test("en riktig lampa som slår i taket registreras när den försöker igen", async () => {
  for (let i = 0; i < 20; i++) assert.equal((await report(id())).status, 200);
  const real = id();
  assert.equal((await report(real, { name: "Köket" })).status, 429);
  assert.equal(await count(`SELECT COUNT(*) AS n FROM lamps WHERE id = '${real}'`), 0);

  // En timme senare (lampan försöker igen efter 30 min, sedan igen) har taket släppt.
  await db.prepare("UPDATE lamps SET first_seen = first_seen - 3601").run();
  assert.equal((await report(real, { name: "Köket" })).status, 200);
  const row = await db.prepare("SELECT name FROM lamps WHERE id = ?").bind(real).first();
  assert.equal(row.name, "Köket");
  // Kända lampor rapporterar som vanligt även när taket är nått.
  for (let i = 0; i < 20; i++) await report(id());
  await db.prepare("UPDATE lamps SET last_seen = last_seen - 3600 WHERE id = ?").bind(real).run();
  assert.equal((await report(real, { name: "Köket" })).status, 200);
});

test("för stor kropp avvisas på Content-Length och vid läsning", async () => {
  // Med Content-Length (som lampan skickar): avvisas innan kroppen läses.
  const big = JSON.stringify({ v: 2, id: id(), pad: "x".repeat(9000) });
  assert.equal((await post(big)).status, 413);

  // Utan Content-Length (chunkad): läsningen avbryts efter gränsen.
  const enc = new TextEncoder().encode(big);
  const stream = new ReadableStream({
    start(c) { for (let i = 0; i < enc.length; i += 1000) c.enqueue(enc.slice(i, i + 1000)); c.close(); },
  });
  const res = await mf.dispatchFetch("http://w/v1/rapport", {
    method: "POST", headers: { "x-lovglod-key": KEY }, body: stream, duplex: "half",
  });
  assert.equal(res.status, 413);

  // Byte räknas, inte tecken: 3000 "ö" är 6000 byte och går igenom.
  assert.equal((await report(id(), { pad: "ö".repeat(3000) })).status, 200);
  assert.equal(await count("SELECT COUNT(*) AS n FROM reports"), 1);
});

test("fel nyckel avvisas", async () => {
  const res = await post({ v: 2, id: id() }, { "x-lovglod-key": "fel" });
  assert.equal(res.status, 401);
});
