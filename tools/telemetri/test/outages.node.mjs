import assert from "node:assert/strict";
import { timingSafeEqual } from "node:crypto";
import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { DatabaseSync } from "node:sqlite";
import test from "node:test";

const hooks = registerHooks({
  load(url, context, next) {
    if (/\.(html|svg)$/.test(url)) {
      return { format: "module", source: "export default ''", shortCircuit: true };
    }
    return next(url, context);
  },
});
const { default: worker } = await import("../src/index.js");
hooks.deregister();

const schema = readFileSync(new URL("../schema.sql", import.meta.url), "utf8");
const NOW = 1798461680;
const ID = "1a00000000000001";
const ADMIN = { Authorization: "Bearer test-admin" };
crypto.subtle.timingSafeEqual ??= timingSafeEqual;

function rig(t) {
  const sql = new DatabaseSync(":memory:");
  t.after(() => sql.close());
  sql.exec(schema);
  sql.exec(schema);

  const DB = {
    prepare(text) {
      const statement = sql.prepare(text);
      let args = [];
      const prepared = {
        bind(...values) {
          args = text.includes("?1") ? [Object.fromEntries(values.map((v, i) => [`?${i + 1}`, v]))] : values;
          return prepared;
        },
        first: async () => statement.get(...args),
        all: () => ({ results: statement.all(...args) }),
        run: () => {
          const { lastInsertRowid, changes } = statement.run(...args);
          return { meta: { last_row_id: lastInsertRowid, changes } };
        },
        execute: () => statement.columns().length ? prepared.all() : prepared.run(),
      };
      return prepared;
    },
    batch(statements) {
      sql.exec("BEGIN");
      try {
        const results = statements.map((s) => s.execute());
        sql.exec("COMMIT");
        return results;
      } catch (error) {
        sql.exec("ROLLBACK");
        throw error;
      }
    },
  };

  const env = {
    DB, LAMP_KEY: "test-lamp", ADMIN_TOKEN: "test-admin",
    LOGIN_LIMIT: { limit: async () => ({ success: true }) },
  };
  const pending = [];
  const ctx = { waitUntil: (p) => pending.push(p) };
  let now = NOW;
  t.mock.method(Date, "now", () => now * 1000);
  async function request(path, options) {
    const response = await worker.fetch(new Request(`https://example.test${path}`, options), env, ctx);
    await Promise.all(pending.splice(0));
    return { status: response.status, body: await response.json() };
  }

  return {
    request,
    post: (data) => request("/v1/rapport", {
      method: "POST",
      headers: { "X-LovGlod-Key": env.LAMP_KEY },
      body: JSON.stringify({ v: 2, id: ID, boots: 12, up: 500, name: "Prov", ...data }),
    }),
    advance: (s) => { now += s; },
    rows: () => sql.prepare("SELECT * FROM outages ORDER BY id").all(),
    cleanup: () => worker.scheduled({ cron: "0 2 * * *" }, env),
  };
}

function outage(stage, fields = {}) {
  return {
    v: 1, startedBoot: 12, startedUp: 20, startedAt: NOW - 3600,
    failures: [{ stage, reason: 201, count: 5 }],
    restartCount: 3, dropped: 2,
    setup: { enteredBoot: 12, portalOpened: 2, wifiChanged: true, retryCount: 5 },
    ...fields,
  };
}

test("POST stores the five diagnosed causes, counts and exact outage body", async (t) => {
  const db = rig(t);
  const stages = ["no_ap", "auth_fail", "no_ip", "dns_fail", "srv_fail"];
  for (const [i, stage] of stages.entries()) {
    const id = String(i + 1).padStart(16, "0");
    const payload = outage(stage);
    const r = await db.post({ id, offline: payload, support: i === 4 });
    assert.equal(r.status, 200);
    const row = db.rows().at(-1);
    assert.equal(row.lamp_id, id);
    assert.equal(row.cause, stage);
    assert.equal(row.ended_at, NOW);
    assert.equal(row.started_at, NOW - 3600);
    assert.equal(row.duration_s, 3600);
    assert.equal(row.restarts, 3);
    assert.equal(row.portal_entered, 1);
    assert.equal(row.portal_opened, 2);
    assert.equal(row.wifi_changed, 1);
    assert.equal(row.dropped, 2);
    assert.deepEqual(JSON.parse(row.body), payload);
  }
});

test("counts merged attempts and estimates time from uptime, other records, or neither", async (t) => {
  const db = rig(t);
  const sameBoot = outage("no_ap", { startedAt: 0, merged: { dns_fail: 9 } });
  const otherBoot = outage("no_ip", {
    startedAt: 0, startedBoot: 2, failures: [
      { stage: "no_ip", count: 4, first: { t: NOW - 50 }, last: { t: NOW - 40 } },
    ],
    restarts: [{ t: 0 }, { t: NOW - 100 }],
    disconnects: [{ t: NOW - 200 }],
  });
  const unknown = outage("ignored", { startedAt: 0, startedBoot: 3, disconnectCount: 1 });
  const empty = outage("ignored", { startedAt: 0, startedBoot: 4, failures: [null] });
  for (const [i, offline] of [sameBoot, otherBoot, unknown, empty].entries()) {
    const r = await db.post({ id: (i + 1).toString(16).padStart(16, "0"), offline });
    assert.equal(r.status, 200);
  }
  assert.deepEqual(db.rows().map((r) => [r.cause, r.started_at, r.duration_s]), [
    ["dns_fail", NOW - 480, 480], ["no_ip", NOW - 200, 200],
    ["disconnect", null, null], ["unknown", null, null],
  ]);
});

test("replays preserve first outage; overview and lamp history require authorization", async (t) => {
  const db = rig(t);
  const first = outage("no_ap");
  assert.equal((await db.post({ offline: first })).status, 200);
  assert.equal((await db.post({ offline: first })).status, 429);
  db.advance(301);
  const replay = { ...first, restartCount: 10 };
  assert.equal((await db.post({ offline: replay })).status, 200);
  db.advance(301);
  assert.equal((await db.post({ offline: outage("srv_fail", { startedUp: 55 }) })).status, 200);
  assert.equal(db.rows().length, 2);
  assert.deepEqual(JSON.parse(db.rows()[0].body), first);
  assert.equal(db.rows()[0].ended_at, NOW);

  for (const path of ["/v1/avbrott", `/v1/lampor/${ID}`])
    assert.equal((await db.request(path)).status, 401);
  const overview = await db.request("/v1/avbrott", { headers: ADMIN });
  assert.equal(overview.status, 200);
  assert.deepEqual(overview.body.map((r) => [r.name, r.lamp_id, r.cause]), [
    ["Prov", ID, "srv_fail"], ["Prov", ID, "no_ap"],
  ]);
  const detail = await db.request(`/v1/lampor/${ID}`, { headers: ADMIN });
  assert.equal(detail.status, 200);
  assert.equal(detail.body.reports.length, 3);
  assert.deepEqual(detail.body.events, []);
  assert.deepEqual(detail.body.outages, overview.body.map(({ name, ...row }) => row));
  assert.deepEqual((await db.request("/v1/lampor/ffffffffffffffff", { headers: ADMIN })).body.outages, []);
});

test("ends the outage at recovery rather than at a delayed report", async (t) => {
  const db = rig(t);
  const startsAt = NOW - 3600;
  const recoveredAt = NOW - 1800;
  const wifi = outage("no_ap", { startedAt: startsAt, recovery: { t: recoveredAt } });
  assert.equal((await db.post({ offline: wifi })).status, 200);
  const dns = outage("dns_fail", { startedAt: 0, recovery: { t: 0, boot: 12, up: 200 } });
  assert.equal((await db.post({ id: "fa00000000000001", offline: dns })).status, 200);
  assert.deepEqual(db.rows().map((r) => [r.ended_at, r.duration_s]), [
    [recoveredAt, 1800], [NOW - 300, 180],
  ]);
});

test("every overview outage is available in the lamp history", async (t) => {
  const db = rig(t);
  for (let i = 0; i < 101; i++) {
    assert.equal((await db.post({ offline: outage("no_ap", { startedUp: i }) })).status, 200);
    db.advance(301);
  }
  const overview = await db.request("/v1/avbrott", { headers: ADMIN });
  const detail = await db.request(`/v1/lampor/${ID}`, { headers: ADMIN });
  assert.equal(overview.body.length, 100);
  assert.deepEqual(detail.body.outages.map((r) => r.id), overview.body.map((r) => r.id));
});

test("accepts ~20 KiB, rejects over 32 KiB in UTF-8 bytes, and keeps legacy reports working", async (t) => {
  const db = rig(t);
  const payload = outage("srv_fail", { padding: "a".repeat(20 * 1024) });
  assert.equal((await db.post({ offline: payload })).status, 200);
  assert.deepEqual(JSON.parse(db.rows()[0].body), payload);
  db.advance(301);
  assert.equal((await db.post({ offline: { ...payload, padding: "å".repeat(17 * 1024) } })).status, 413);
  assert.equal((await db.post({ offline: { ...payload, startedBoot: -1 } })).status, 200);
  db.advance(301);
  assert.equal((await db.post({ v: 1 })).status, 200);
  assert.equal(db.rows().length, 1);
  assert.equal((await db.request(`/v1/lampor/${ID}`, { headers: ADMIN })).body.reports.length, 3);
});

test("scheduled retention removes old outages and leaves recent ones", async (t) => {
  const db = rig(t);
  assert.equal((await db.post({ offline: outage("no_ap") })).status, 200);
  db.advance(366 * 86400);
  assert.equal((await db.post({ offline: outage("no_ip", { startedUp: 55 }) })).status, 200);
  await db.cleanup();
  assert.deepEqual(db.rows().map((r) => r.cause), ["no_ip"]);
});
