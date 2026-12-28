-- LövGlöd driftstatistik. Kör om utan risk: allt är IF NOT EXISTS.
--   npx wrangler d1 execute lovglod-telemetri --remote --file=schema.sql

-- En rad per lampa, uppdateras vid varje rapport.
CREATE TABLE IF NOT EXISTS lamps (
    id          TEXT PRIMARY KEY,          -- slumpat i lampan, 16 hex
    name        TEXT,                      -- smeknamnet från admin-sidan
    fw          TEXT,
    first_seen  INTEGER NOT NULL,          -- unix-sekunder, serverns klocka
    last_seen   INTEGER NOT NULL,
    last_report INTEGER                    -- reports.id
);
-- Taket för nya lampor per timme och dygn räknar på first_seen, se index.js.
CREATE INDEX IF NOT EXISTS lamps_first_seen ON lamps (first_seen);

-- Varje hälsorapport. De vanligaste fälten har egna kolumner så att de går att
-- fråga på; hela rapporten ligger kvar i body för det som tillkommer senare.
CREATE TABLE IF NOT EXISTS reports (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    lamp_id     TEXT    NOT NULL,
    received_at INTEGER NOT NULL,
    fw          TEXT,
    beta        INTEGER,
    up          INTEGER,                   -- sekunder sedan start
    boots       INTEGER,
    bad_boots   INTEGER,
    reset       TEXT,
    heap        INTEGER,
    min_heap    INTEGER,
    rssi        INTEGER,
    shl_err     INTEGER,
    sse_re      INTEGER,
    body        TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS reports_lamp ON reports (lamp_id, received_at);

-- Händelser som lampan köat sedan förra rapporten.
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    lamp_id     TEXT    NOT NULL,
    report_id   INTEGER NOT NULL,
    at          INTEGER NOT NULL,          -- när det hände, se index.js
    type        TEXT    NOT NULL,
    detail      TEXT
);
CREATE INDEX IF NOT EXISTS events_lamp ON events (lamp_id, at);

-- Ett kvitterat WiFi-avbrott per startpunkt, även om rapporten skickas igen.
CREATE TABLE IF NOT EXISTS outages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    lamp_id         TEXT    NOT NULL,
    report_id       INTEGER NOT NULL,
    started_boot    INTEGER NOT NULL,
    started_up      INTEGER NOT NULL,
    started_at      INTEGER,
    ended_at        INTEGER NOT NULL,
    duration_s      INTEGER,
    cause           TEXT    NOT NULL,
    restarts        INTEGER NOT NULL DEFAULT 0,
    portal_entered  INTEGER NOT NULL DEFAULT 0,
    portal_opened   INTEGER NOT NULL DEFAULT 0,
    wifi_changed    INTEGER NOT NULL DEFAULT 0,
    dropped         INTEGER NOT NULL DEFAULT 0,
    body            TEXT    NOT NULL,
    UNIQUE (lamp_id, started_boot, started_up)
);
CREATE INDEX IF NOT EXISTS outages_lamp ON outages (lamp_id, ended_at);
CREATE INDEX IF NOT EXISTS outages_ended ON outages (ended_at);

-- Inloggningar på översiktssidan. id är HMAC-SHA-256 av sessions-ID:t i
-- cookien med ADMIN_TOKEN som nyckel; själva ID:t sparas inte, och ett nytt
-- ADMIN_TOKEN gör alla rader oanvändbara. Utloggning tar bort raden, natten
-- rensar utgångna.
CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,
    created     INTEGER NOT NULL,
    expires     INTEGER NOT NULL
);
