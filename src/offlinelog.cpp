#include "offlinelog.h"

#include <Preferences.h>
#include <esp_wifi.h>
#include <freertos/queue.h>
#include <mbedtls/sha256.h>

namespace OfflineLog {
namespace {

constexpr uint32_t kMagic = 0x4c474f46;  // LGOF
constexpr uint32_t kVersion = 1;
constexpr uint32_t kFlushMs = 5 * 60 * 1000;
constexpr uint32_t kDaySec = 24 * 60 * 60;
constexpr uint32_t kDailyWrites = 48;
constexpr size_t kStages = static_cast<size_t>(Stage::Count);
constexpr size_t kEvents = 24;
constexpr uint8_t kNightly = 0xff;

struct Stamp {
    uint32_t t, boot, up;
};

struct Ap {
    uint32_t hash;
    int8_t rssi;
    uint8_t channel;
};

struct Failure {
    Stamp first, last;
    Ap ap;
    uint32_t count;
    int16_t reason;
    Stage stage;
};

struct Disconnect {
    Stamp when;
    uint32_t wasUpSec;
    uint16_t reason;
};

struct Restart {
    Stamp when;
    uint8_t reset;
};

struct Setup {
    Stamp entered;
    uint32_t retryCount, portalOpened;
    bool wifiChanged;
};

struct Recovery {
    Stamp when;
    Ap ap;
    uint32_t joinMs, ipMs, firstReportMs;
    bool viaPortal, report;
};

struct Outage {
    Stamp started;
    uint32_t ssidHash, dropped, restartCount, disconnectCount;
    uint32_t merged[kStages];
    uint8_t failures, disconnects, restarts;
    bool active;
    Setup setup;
    Recovery recovery;
    Failure failure[24];
    Disconnect disconnect[48];
    Restart restart[96];
};

struct Stored {
    uint32_t magic, version, crc;
    uint32_t writeDay, writesToday, budgetElapsed, lastWriteUtc;
    Outage outage;
};

static_assert(sizeof(Stored) >= 3500 && sizeof(Stored) <= 4096, "outage NVS size");
constexpr size_t kClearedBytes = offsetof(Stored, outage);

// WiFi-händelser kommer från Arduinos nätverkstask. Bara loopen ändrar loggen.
struct Event {
    WiFiEvent_t type;
    uint32_t ms, utc;
    Ap ap;
    uint16_t reason;
};

Stored g{};
StaticQueue_t gQueueBuffer;
alignas(Event) uint8_t gQueueStorage[kEvents * sizeof(Event)];
QueueHandle_t gQueue;
portMUX_TYPE gQueueMux = portMUX_INITIALIZER_UNLOCKED;
uint32_t gLostEvents;
uint32_t gBoot, gSsidHash, gLastFlush, gBudgetTick, gRecoverySequence;
uint32_t gAttemptAt, gJoinedAt, gIpAt, gJoinMs, gIpMs;
Ap gAp, gScannedAp;
bool gMonitoring, gJoined, gHasIp, gAttemptFailed;
bool gDirty, gFlushed, gPersistedOutage;

const char *const kStageCode[] = {"no_ap", "auth_fail", "no_ip", "dns_fail", "srv_fail"};
const char *const kStageText[] = {
    "Hittade inte WiFi", "WiFi-anslutning eller lösenord nekades", "Fick ingen IP-adress",
    "DNS svarade inte", "Rapportservern svarade inte"
};

uint32_t utc() {
    const time_t t = time(nullptr);
    return t > 1700000000 ? static_cast<uint32_t>(t) : 0;
}

Stamp now() { return {utc(), gBoot, millis() / 1000}; }
Stamp stamp(const Event &e) { return {e.utc, gBoot, e.ms / 1000}; }

uint32_t crc(const Stored &data) {
    const auto *bytes = reinterpret_cast<const uint8_t *>(&data);
    uint32_t sum = ~0u;
    for (size_t i = 0; i < sizeof(data); ++i) {
        if (i >= offsetof(Stored, crc) && i < offsetof(Stored, crc) + sizeof(data.crc)) continue;
        sum ^= bytes[i];
        for (uint8_t bit = 0; bit < 8; ++bit)
            sum = (sum >> 1) ^ ((sum & 1) ? 0xedb88320u : 0);
    }
    return ~sum;
}

uint32_t hash(const uint8_t *bytes, size_t size) {
    uint8_t digest[32];
    if (mbedtls_sha256_ret(bytes, size, digest, 0) != 0) return 0;
    return (uint32_t(digest[0]) << 24) | (uint32_t(digest[1]) << 16) |
           (uint32_t(digest[2]) << 8) | digest[3];
}

uint32_t apHash(const uint8_t *bssid) {
    if (!bssid || !(bssid[0] | bssid[1] | bssid[2] | bssid[3] | bssid[4] | bssid[5])) return 0;
    return hash(bssid, 6);
}

String hashText(uint32_t value) {
    char text[9];
    snprintf(text, sizeof(text), "%08lx", static_cast<unsigned long>(value));
    return text;
}

void start(Stamp when) {
    if (!g.outage.active) {
        g.outage.active = true;
        g.outage.started = when;
        g.outage.ssidHash = gSsidHash;
    }
    gDirty = true;
}

template<class T, size_t N>
void append(T (&records)[N], uint8_t &used, const T &record) {
    if (used == N) {
        memmove(records, records + 1, (N - 1) * sizeof(T));
        --used;
        ++g.outage.dropped;
    }
    records[used++] = record;
}

void saveFailure(Stage stage, int16_t reason, Stamp when, Ap ap) {
    start(when);
    Outage &out = g.outage;
    size_t oldest = 0;
    for (size_t i = 0; i < out.failures; ++i) {
        Failure &f = out.failure[i];
        if (f.stage == stage && f.reason == reason && f.ap.hash == ap.hash &&
            f.ap.channel == ap.channel) {
            f.last = when;
            if (ap.rssi) f.ap.rssi = ap.rssi;
            ++f.count;
            return;
        }
        const auto &a = f.last;
        const auto &b = out.failure[oldest].last;
        if (a.boot < b.boot || (a.boot == b.boot && a.up < b.up)) oldest = i;
    }

    size_t slot = out.failures;
    if (slot == sizeof(out.failure) / sizeof(out.failure[0])) {
        slot = oldest;
        const Failure &f = out.failure[slot];
        out.merged[static_cast<size_t>(f.stage)] += f.count;
        ++out.dropped;
    } else {
        ++out.failures;
    }
    out.failure[slot] = {when, when, ap, 1, reason, stage};
}

void sampleAssociatedAp() {
    wifi_ap_record_t ap{};
    if (esp_wifi_sta_get_ap_info(&ap) == ESP_OK) {
        gAp = {apHash(ap.bssid), ap.rssi, ap.primary};
    }
}

void saveRecovery(Stamp when, bool report) {
    g.outage.recovery = {when, gAp, gJoinMs, gIpMs, report ? millis() - gIpAt : 0,
                         g.outage.setup.wifiChanged, report};
    gDirty = true;
}

void saveDisconnect(Stamp when, uint16_t reason, uint32_t ms) {
    start(when);
    append(g.outage.disconnect, g.outage.disconnects, {when, (ms - gIpAt) / 1000, reason});
    ++g.outage.disconnectCount;
    g.outage.recovery = {};
}

void handle(const Event &e) {
    if (!gMonitoring) return;
    if (!gHasIp && static_cast<int32_t>(e.ms - gAttemptAt) < 0) return;
    switch (e.type) {
        case ARDUINO_EVENT_WIFI_STA_CONNECTED:
            gJoined = true;
            gJoinedAt = e.ms;
            gJoinMs = e.ms - gAttemptAt;
            gAp = e.ap;
            break;
        case ARDUINO_EVENT_WIFI_STA_GOT_IP:
            if (!gHasIp) {
                gHasIp = true;
                gIpAt = e.ms;
                gIpMs = gJoined ? e.ms - gJoinedAt : 0;
                sampleAssociatedAp();
                if (hasData()) {
                    saveRecovery(stamp(e), false);
                    ++gRecoverySequence;
                }
            }
            break;
        case ARDUINO_EVENT_WIFI_STA_LOST_IP:
        case ARDUINO_EVENT_WIFI_STA_DISCONNECTED: {
            if (!gHasIp && (e.type == ARDUINO_EVENT_WIFI_STA_LOST_IP ||
                            e.reason == WIFI_REASON_ASSOC_LEAVE)) return;
            if (gHasIp) {
                saveDisconnect(stamp(e), e.reason, e.ms);
            } else {
                const bool absent = e.reason == WIFI_REASON_NO_AP_FOUND ||
                                    e.reason == WIFI_REASON_BEACON_TIMEOUT;
                const Stage stage = absent ? Stage::NoAp : gJoined ? Stage::NoIp : Stage::Auth;
                Ap ap = gAp.hash && gAp.hash == e.ap.hash ? gAp : e.ap;
                if (gScannedAp.hash && gScannedAp.hash == e.ap.hash && !ap.channel)
                    ap = gScannedAp;
                if (e.ap.rssi) ap.rssi = e.ap.rssi;
                saveFailure(stage, e.reason, stamp(e), ap);
                gAttemptFailed = true;
            }
            gHasIp = gJoined = false;
            gAp = {};
            gAttemptAt = e.ms;  // Arduino kan själv göra ett nytt försök
            break;
        }
        default:
            break;
    }
}

void drainEvents() {
    Event e{};
    while (xQueueReceive(gQueue, &e, 0) == pdTRUE) handle(e);
    portENTER_CRITICAL(&gQueueMux);
    const uint32_t lost = gLostEvents;
    gLostEvents = 0;
    portEXIT_CRITICAL(&gQueueMux);
    if (lost && hasData()) {
        g.outage.dropped += lost;
        gDirty = true;
    }
}

const char *resetText(uint8_t reset) {
    switch (reset) {
        case kNightly:          return "nightly";
        case ESP_RST_POWERON:   return "poweron";
        case ESP_RST_SW:        return "sw";
        case ESP_RST_BROWNOUT:  return "brownout";
        case ESP_RST_PANIC:     return "panic";
        case ESP_RST_INT_WDT:   return "int_wdt";
        case ESP_RST_TASK_WDT:  return "task_wdt";
        case ESP_RST_WDT:       return "wdt";
        case ESP_RST_EXT:       return "ext";
        case ESP_RST_DEEPSLEEP: return "deepsleep";
        default:               return "unknown";
    }
}

void putStamp(JsonObject out, const Stamp &s) {
    out["t"] = s.t;
    out["boot"] = s.boot;
    out["up"] = s.up;
}

void putAp(JsonObject out, const Ap &ap) {
    if (ap.hash) out["apHash"] = hashText(ap.hash);
    if (ap.channel) out["channel"] = ap.channel;
    if (ap.rssi) out["rssi"] = ap.rssi;
}

void flush(bool acknowledge = false) {
    const uint32_t ms = millis(), t = utc();
    if (!acknowledge && gFlushed && ms - gLastFlush < kFlushMs) return;
    if (!acknowledge && !gFlushed && g.writesToday && ms < kFlushMs &&
        !(g.lastWriteUtc && t >= g.lastWriteUtc + kFlushMs / 1000)) return;

    const uint32_t day = t / kDaySec;
    const uint32_t age = g.budgetElapsed + (ms - gBudgetTick) / 1000;
    uint32_t writes = g.writesToday;
    const bool resetBudget = (g.writeDay && day > g.writeDay) || age >= kDaySec;
    if (resetBudget) writes = 0;
    if (!acknowledge && writes >= kDailyWrites) return;
    const uint32_t previousDay = g.writeDay, previousAge = g.budgetElapsed;
    const uint32_t previousWrites = g.writesToday, previousUtc = g.lastWriteUtc;
    g.writeDay = max(g.writeDay, day);
    g.budgetElapsed = resetBudget ? 0 : age;
    g.writesToday = writes + 1;
    g.lastWriteUtc = t;
    g.crc = crc(g);
    gLastFlush = ms;
    gFlushed = true;
    Preferences p;
    const size_t bytes = g.outage.active ? sizeof(g) : kClearedBytes;
    if (p.begin("offlog", false) && p.putBytes("log", &g, bytes) == bytes) {
        gDirty = false;
        gBudgetTick = ms;
        gPersistedOutage = g.outage.active;
    } else {
        g.writeDay = previousDay;
        g.budgetElapsed = previousAge;
        g.writesToday = previousWrites;
        g.lastWriteUtc = previousUtc;
    }
}

}  // namespace

void begin(uint32_t boot, esp_reset_reason_t reset, bool nightly) {
    gBoot = boot;
    gQueue = xQueueCreateStatic(kEvents, sizeof(Event), gQueueStorage, &gQueueBuffer);
    Preferences p;
    const size_t bytes = p.begin("offlog", true) ? p.getBytesLength("log") : 0;
    if ((bytes != sizeof(g) && bytes != kClearedBytes) ||
        p.getBytes("log", &g, bytes) != bytes ||
        g.magic != kMagic || g.version != kVersion || g.crc != crc(g)) {
        g = {};
        g.magic = kMagic;
        g.version = kVersion;
    }
    gPersistedOutage = hasData();
    if (!gPersistedOutage) return;

    const uint32_t lastBoot = g.outage.restarts ?
        g.outage.restart[g.outage.restarts - 1].when.boot : g.outage.started.boot;
    if (boot > lastBoot) {
        // Bootnumret skrivs redan vid varje start, även om strömmen försvinner
        // innan nästa loggskrivning. Återskapa antalet, inte okända resetorsaker.
        const uint32_t missing = boot - lastBoot - 1;
        g.outage.restartCount += missing + 1;
        constexpr size_t capacity = sizeof(g.outage.restart) / sizeof(g.outage.restart[0]);
        const uint32_t skip = missing < capacity ? 0 : missing - capacity + 1;
        g.outage.dropped += skip;
        for (uint32_t i = skip; i < missing; ++i)
            append(g.outage.restart, g.outage.restarts, {{0, lastBoot + i + 1, 0}, ESP_RST_UNKNOWN});
        const uint8_t code = nightly ? kNightly : static_cast<uint8_t>(reset);
        append(g.outage.restart, g.outage.restarts, {now(), code});
    }
    g.outage.recovery = {};
    gDirty = true;
}

void wifiEvent(WiFiEvent_t event, WiFiEventInfo_t info) {
    Event e{event, millis(), utc(), {}, 0};
    switch (event) {
        case ARDUINO_EVENT_WIFI_STA_CONNECTED:
            e.ap.hash = apHash(info.wifi_sta_connected.bssid);
            e.ap.channel = info.wifi_sta_connected.channel;
            break;
        case ARDUINO_EVENT_WIFI_STA_DISCONNECTED:
            e.ap.hash = apHash(info.wifi_sta_disconnected.bssid);
            e.ap.rssi = e.ap.hash ? info.wifi_sta_disconnected.rssi : 0;
            e.reason = info.wifi_sta_disconnected.reason;
            break;
        case ARDUINO_EVENT_WIFI_STA_GOT_IP:
        case ARDUINO_EVENT_WIFI_STA_LOST_IP:
            break;
        default:
            return;
    }
    if (xQueueSend(gQueue, &e, 0) != pdTRUE) {
        portENTER_CRITICAL(&gQueueMux);
        ++gLostEvents;
        portEXIT_CRITICAL(&gQueueMux);
    }
}

void beginConnect(const String &ssid, bool portalRetry) {
    drainEvents();
    if (gHasIp) saveDisconnect(now(), 0, millis());
    const uint32_t ssidHash = hash(reinterpret_cast<const uint8_t *>(ssid.c_str()), ssid.length());
    if (ssidHash != gSsidHash) gScannedAp = {};
    gSsidHash = ssidHash;
    gMonitoring = true;
    gJoined = gHasIp = gAttemptFailed = false;
    gAp = {};
    gJoinMs = gIpMs = 0;
    gAttemptAt = millis();
    if (portalRetry && hasData()) {
        ++g.outage.setup.retryCount;
        gDirty = true;
    }
}

void connectTimedOut() {
    drainEvents();
    if (gJoined) {
        sampleAssociatedAp();
        saveFailure(Stage::NoIp, 0, now(), gAp);
    } else if (!gAttemptFailed) {
        saveFailure(gScannedAp.hash ? Stage::Auth : Stage::NoAp, 0, now(), gScannedAp);
    }
    gMonitoring = false;
}

void noteOnline() {
    drainEvents();
    if (!gHasIp) {
        gHasIp = true;
        gIpAt = millis();
        sampleAssociatedAp();
        if (hasData()) {
            saveRecovery(now(), false);
            ++gRecoverySequence;
        }
    }
}

void noteSetup() {
    if (!hasData() || g.outage.setup.entered.boot) return;
    g.outage.setup.entered = now();
    gDirty = true;
}

void notePortalOpened() {
    if (!hasData()) return;
    ++g.outage.setup.portalOpened;
    gDirty = true;
}

void noteWifiChanged() {
    if (!hasData()) return;
    g.outage.setup.wifiChanged = true;
    gDirty = true;
}

void noteScannedAp(const uint8_t *bssid, int32_t channel, int32_t rssi) {
    gScannedAp = {apHash(bssid), static_cast<int8_t>(rssi), static_cast<uint8_t>(channel)};
}

void noteFailure(Stage stage, int16_t reason) {
    drainEvents();
    if (!gHasIp || WiFi.status() != WL_CONNECTED) return;
    sampleAssociatedAp();
    g.outage.recovery = {};
    saveFailure(stage, reason, now(), gAp);
}

void noteFirstReport() {
    drainEvents();
    if (!hasData() || !gHasIp) return;
    sampleAssociatedAp();
    const Stamp recovered = g.outage.recovery.when.boot ? g.outage.recovery.when : now();
    saveRecovery(recovered, true);
}

uint32_t recoverySequence() { return gRecoverySequence; }

void loop(bool inLiveWindow) {
    drainEvents();
    if (gDirty && !inLiveWindow) flush();
}

bool hasData() { return g.outage.active; }

void toJson(JsonObject out) {
    const Outage &log = g.outage;
    out["v"] = kVersion;
    out["active"] = !log.recovery.report;
    out["startedAt"] = log.started.t;
    out["startedBoot"] = log.started.boot;
    out["startedUp"] = log.started.up;
    if (log.ssidHash) out["ssidHash"] = hashText(log.ssidHash);
    out["dropped"] = log.dropped;
    out["restartCount"] = log.restartCount;
    out["disconnectCount"] = log.disconnectCount;

    JsonArray failures = out["failures"].to<JsonArray>();
    for (uint8_t i = 0; i < log.failures; ++i) {
        const Failure &f = log.failure[i];
        JsonObject row = failures.add<JsonObject>();
        row["stage"] = kStageCode[static_cast<size_t>(f.stage)];
        row["reason"] = f.reason;
        putStamp(row["first"].to<JsonObject>(), f.first);
        putStamp(row["last"].to<JsonObject>(), f.last);
        putAp(row, f.ap);
        row["count"] = f.count;
    }
    JsonObject merged = out["merged"].to<JsonObject>();
    for (size_t i = 0; i < kStages; ++i)
        if (log.merged[i]) merged[kStageCode[i]] = log.merged[i];

    JsonArray disconnects = out["disconnects"].to<JsonArray>();
    for (uint8_t i = 0; i < log.disconnects; ++i) {
        const Disconnect &d = log.disconnect[i];
        JsonObject row = disconnects.add<JsonObject>();
        putStamp(row, d.when);
        row["reason"] = d.reason;
        row["wasUpSec"] = d.wasUpSec;
    }
    JsonArray restarts = out["restarts"].to<JsonArray>();
    for (uint8_t i = 0; i < log.restarts; ++i) {
        const Restart &r = log.restart[i];
        JsonObject row = restarts.add<JsonObject>();
        putStamp(row, r.when);
        row["reset"] = resetText(r.reset);
    }
    if (log.setup.entered.boot || log.setup.portalOpened || log.setup.wifiChanged) {
        JsonObject setup = out["setup"].to<JsonObject>();
        setup["enteredT"] = log.setup.entered.t;
        setup["enteredBoot"] = log.setup.entered.boot;
        setup["enteredUp"] = log.setup.entered.up;
        setup["retryCount"] = log.setup.retryCount;
        setup["portalOpened"] = log.setup.portalOpened;
        setup["wifiChanged"] = log.setup.wifiChanged;
    }
    if (log.recovery.when.boot) {
        const Recovery &r = log.recovery;
        JsonObject recovery = out["recovery"].to<JsonObject>();
        putStamp(recovery, r.when);
        putAp(recovery, r.ap);
        recovery["joinMs"] = r.joinMs;
        recovery["ipMs"] = r.ipMs;
        if (r.report) recovery["firstReportMs"] = r.firstReportMs;
        recovery["via"] = r.viaPortal ? "portal_changed" : "saved";
    }
}

String summary() {
    if (!hasData()) return F("Inga väntande WiFi-avbrott.");
    const Outage &log = g.outage;
    uint32_t counts[kStages];
    memcpy(counts, log.merged, sizeof(counts));
    for (uint8_t i = 0; i < log.failures; ++i)
        counts[static_cast<size_t>(log.failure[i].stage)] += log.failure[i].count;

    String s = F("WiFi-avbrott — väntar på kvittens");
    if (log.started.t) {
        const time_t t = log.started.t;
        tm time{};
        char text[24];
        gmtime_r(&t, &time);
        strftime(text, sizeof(text), "%Y-%m-%d %H:%M UTC", &time);
        s += "\nStart: " + String(text);
    } else {
        s += "\nStart: omstart " + String(log.started.boot) + ", upptid " + String(log.started.up) + " s";
    }
    for (size_t i = 0; i < kStages; ++i)
        if (counts[i]) s += "\n" + String(kStageText[i]) + ": " + String(counts[i]);
    if (log.disconnectCount) {
        const Disconnect &d = log.disconnect[log.disconnects - 1];
        s += "\nAnslutningen bröts " + String(log.disconnectCount) + " ggr; senast kod " +
             String(d.reason) + " efter " + String(d.wasUpSec) + " s ansluten";
    }
    s += "\nOmstarter under avbrottet: " + String(log.restartCount);
    if (log.restartCount && log.restarts) s += " (senast " + String(resetText(log.restart[log.restarts - 1].reset)) + ")";
    if (log.setup.entered.boot || log.setup.portalOpened || log.setup.wifiChanged) {
        s += "\nSetup: " + String(log.setup.retryCount) + " nya försök, portalen öppnad " +
             String(log.setup.portalOpened) + " ggr";
        if (log.setup.wifiChanged) s += F(", WiFi ändrat");
    }
    if (gHasIp) {
        s += F("\nIP-adress åter, rapporten är inte kvitterad än.");
        if (log.recovery.when.boot)
            s += "\nWiFi: " + String(gJoinMs) + " ms för anslutning, " +
                 String(gIpMs) + " ms för IP-adress";
    }
    if (log.dropped) s += "\nSammanslagna eller saknade poster: " + String(log.dropped);
    return s;
}

void clear() {
    memset(&g.outage, 0, sizeof(g.outage));
    gDirty = gPersistedOutage;
    if (gDirty) flush(true);
}

}  // namespace OfflineLog
