#include "testrigg.h"
#include "netlog.h"
#include "vakthund.h"

#include <ArduinoJson.h>
#include <WiFi.h>
#include <esp_freertos_hooks.h>
#include <esp_system.h>
#include <nvs.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <rom/crc.h>

#include "config.h"
#include "leds.h"
#include "portal.h"
#include "settings.h"
#include "shl.h"
#include "telemetry.h"

namespace Testrigg {

const char *const kDeadSsid = "lovglod-testrigg-borta";

namespace {

// Överlever en mjuk omstart (#crash, OTA, nattlig omstart) men inte ett
// strömavbrott — då nollas det i begin(), eftersom RTC-minnet är skräp efter
// ett strömpåslag och av en slump kunde likna märket.
#define TEST_MARK 0x54455354u                          // "TEST"
RTC_NOINIT_ATTR uint32_t rtcTestMark;

bool     gTest      = false;
uint32_t gWifiUntil = 0;           // millis() då "routern" kommer tillbaka, 0 = av
bool     gWifiHold  = false;

// #hog: minne som hålls undan för att prova lampan med ont om heap.
constexpr uint16_t HOG_MAX = 256;
void    *gHog[HOG_MAX];
uint16_t gHogCount = 0;
uint32_t gHogUntil = 0;            // millis() då minnet släpps av sig självt, 0 = aldrig

// Uppstartens milstolpar. Namnen är strängliteraler, så pekaren räcker.
struct Mark { const char *name; uint32_t ms; };
constexpr uint8_t MARK_MAX = 16;
Mark    gMarks[MARK_MAX];
uint8_t gMarkCount = 0;

uint32_t gFetches = 0, gFetchLastMs = 0, gFetchMaxMs = 0;
uint32_t gTeleOk = 0, gTeleFail = 0, gTeleLastMs = 0;

// CPU-lasten per kärna. Varje tick (1 kHz) tittar tick-kroken på vilken task
// som kör; var det kärnans idle-task räknas tiden som ledig. Ett stickprov,
// men 1000 i sekunden räcker, och CPU:n får sova i WFI som vanligt (en
// idle-krok som snurrar skulle ändra effekten pluggen mäter). FreeRTOS ligger
// i IRAM i det här bygget, så kroken klarar även tick under en flashskrivning.
TaskHandle_t       gIdleTask[2];
volatile uint32_t  gTicks[2], gIdleTicks[2];
uint32_t           gLoadAt = 0, gLastTicks[2], gLastIdle[2];
float              gLoad[2] = {-1, -1};

void IRAM_ATTR tickHook0() {
    gTicks[0]++;
    if (xTaskGetCurrentTaskHandleForCPU(0) == gIdleTask[0]) gIdleTicks[0]++;
}
void IRAM_ATTR tickHook1() {
    gTicks[1]++;
    if (xTaskGetCurrentTaskHandleForCPU(1) == gIdleTask[1]) gIdleTicks[1]++;
}

// WiFi-avbrotten och deras orsakskoder (wifi_err_reason_t). Räknas från
// händelsetasken; åtta olika orsaker räcker gott.
struct Reason { uint8_t code; uint16_t count; };
Reason            gReasons[8];
uint8_t           gReasonCount = 0;
volatile uint32_t gWifiDisc = 0;
volatile uint8_t  gWifiLastReason = 0;

void onWifiDisconnect(arduino_event_id_t, arduino_event_info_t info) {
    const uint8_t r = info.wifi_sta_disconnected.reason;
    gWifiDisc++;
    gWifiLastReason = r;
    for (uint8_t i = 0; i < gReasonCount; i++)
        if (gReasons[i].code == r) { gReasons[i].count++; return; }
    if (gReasonCount < 8) gReasons[gReasonCount++] = {r, 1};
}

struct ModeKey { LedMode mode; const char *key; };
const ModeKey kModes[] = {
    {LED_BOOT, "boot"},             {LED_PORTAL, "portal"},
    {LED_PORTAL_RETRY, "portal_retry"}, {LED_CONNECTING, "connecting"},
    {LED_WORKING, "working"},       {LED_STANDBY, "standby"},
    {LED_LIVE, "live"},             {LED_GOAL, "goal"},
    {LED_VICTORY, "victory"},       {LED_UPDATING, "updating"},
    {LED_ERROR, "error"},           {LED_INTERMISSION, "intermission"},
    {LED_OVERTIME, "overtime"},     {LED_DANCE, "dance"},
    {LED_WALKON_BLOCKS, "walkon_blocks"}, {LED_WALKON_LINE, "walkon_line"},
    {LED_COUNTDOWN, "countdown"},
};

const char *modeKey(LedMode m) {
    for (const auto &k : kModes)
        if (k.mode == m) return k.key;
    return "?";
}

bool parseMode(const String &s, LedMode &out) {
    for (const auto &k : kModes)
        if (s == k.key) { out = k.mode; return true; }
    return false;
}

const char *resetKey(esp_reset_reason_t r) {
    switch (r) {
        case ESP_RST_POWERON:  return "poweron";
        case ESP_RST_SW:       return "sw";
        case ESP_RST_PANIC:    return "panic";
        case ESP_RST_INT_WDT:  return "int_wdt";
        case ESP_RST_TASK_WDT: return "task_wdt";
        case ESP_RST_WDT:      return "wdt";
        case ESP_RST_BROWNOUT: return "brownout";
        case ESP_RST_EXT:      return "ext";
        case ESP_RST_DEEPSLEEP:return "deepsleep";
        default:               return "unknown";
    }
}

// ── Svar ────────────────────────────────────────────────────────────────────
void ok(const char *cmd, JsonDocument &doc) {
    Logg.printf("#ok %s ", cmd);
    serializeJson(doc, Logg);
    Logg.println();
}

void ok(const char *cmd) { Logg.printf("#ok %s {}\n", cmd); }

void err(const char *cmd, const char *why) { Logg.printf("#err %s %s\n", cmd, why); }

// Ordet nummer i (0 = kommandot) i en rad med mellanslag emellan.
String word(const String &line, uint8_t i) {
    int start = 0;
    for (uint8_t n = 0; n < i; n++) {
        start = line.indexOf(' ', start);
        if (start < 0) return "";
        while (start < (int)line.length() && line[start] == ' ') start++;
    }
    int end = line.indexOf(' ', start);
    return line.substring(start, end < 0 ? line.length() : end);
}

bool parseHex(const String &s, uint8_t *rgb) {
    if (s.length() != 6) return false;
    char *end;
    const uint32_t v = strtoul(s.c_str(), &end, 16);
    if (*end) return false;
    rgb[0] = v >> 16;
    rgb[1] = v >> 8;
    rgb[2] = v;
    return true;
}

uint8_t briArg(const String &s) {
    return s.length() ? (uint8_t)constrain(s.toInt(), 0, 255) : 64;
}

// ── Läsande ─────────────────────────────────────────────────────────────────
void cmdStatus() {
    JsonDocument d;
    const Leds::RenderStats rs = Leds::renderStats();
    d["fw"]        = FW_VERSION;
    d["up"]        = millis();
    d["state"]     = status.state;
    d["mode"]      = modeKey(Leds::mode());
    d["idle"]      = (int)Leds::idleNow();
    d["holiday"]   = (int)Leds::holiday();
    d["demo"]      = status.demo;
    d["test"]      = gTest;
    d["frozen"]    = Leds::testFrozen();
    d["heap"]      = ESP.getFreeHeap();
    d["heapMin"]   = ESP.getMinFreeHeap();
    d["heapBlock"] = ESP.getMaxAllocHeap();
    d["hog"]       = gHogCount;
    d["stackLoop"] = uxTaskGetStackHighWaterMark(nullptr);
    d["stackLed"]  = Leds::stackFree();
    d["frames"]    = rs.frames;
    d["late"]      = rs.late;
    d["showUs"]    = rs.showLastUs;
    d["showMaxUs"] = rs.showMaxUs;
    d["frameMaxUs"]= rs.frameMaxUs;
    d["showTimeouts"] = rs.showTimeouts;
    d["flashOps"]  = rs.flashOps;
    d["flashLate"] = rs.flashLate;
    d["flashMaxUs"]= rs.flashMaxUs;
    d["evLost"]    = Leds::eventsLost();
    d["reset"]     = resetKey(esp_reset_reason());
    d["bod"]       = status.brownoutLevel;
    if (Vakthund::last().length()) d["wdtNote"] = Vakthund::last();
    d["resetText"] = status.resetReason;
    d["boots"]     = settings.bootCount;
    d["abnormal"]  = settings.abnormalBoots;
    d["wifi"]      = WiFi.status() == WL_CONNECTED;
    d["wifiHeld"]  = gWifiHold;
    d["ap"]        = (WiFi.getMode() & WIFI_AP) != 0;   // setup-nätet sänder
    d["rssi"]      = WiFi.RSSI();
    d["ip"]        = WiFi.localIP().toString();
    d["sse"]       = status.sseLive;
    d["push"]      = status.pushMode;
    d["window"]    = status.inWindow;
    d["timeSynced"]= status.timeSynced;
    d["pending"]   = Leds::pendingGoals();
    d["otaTrial"]  = status.otaOnTrial;
    d["dark"]      = status.dark;
    d["score"]     = status.liveScore;
    d["next"]      = status.nextGame;
    d["last"]      = status.lastResult;
    d["sparkles"]  = Leds::sparkles();
    d["sseReconnects"] = Shl::sseReconnects();
    d["httpErrors"]    = Shl::httpErrors();
    d["fetches"]       = gFetches;
    d["fetchMs"]       = gFetchLastMs;
    d["fetchMaxMs"]    = gFetchMaxMs;
    d["teleOk"]        = gTeleOk;
    d["teleFail"]      = gTeleFail;
    d["teleMs"]        = gTeleLastMs;
    d["cpuMhz"]        = getCpuFrequencyMhz();
    if (gLoad[0] >= 0) {
        d["cpu0"] = roundf(gLoad[0] * 10) / 10;    // WiFi, lwIP och systemet
        d["cpu1"] = roundf(gLoad[1] * 10) / 10;    // loop() och rendertasken
    }
    d["wifiDisc"]      = gWifiDisc;
    d["wifiReason"]    = gWifiLastReason;
    {
        JsonObject rs = d["wifiReasons"].to<JsonObject>();
        for (uint8_t i = 0; i < gReasonCount; i++) rs[String(gReasons[i].code)] = gReasons[i].count;
    }
    d["nvsWrites"]     = Settings::nvsWrites();
    nvs_stats_t ns;
    if (nvs_get_stats(nullptr, &ns) == ESP_OK) {
        d["nvsUsed"] = ns.used_entries;
        d["nvsFree"] = ns.free_entries;
    }
    d["tempC"]         = temperatureRead();
    ok("status", d);
}

// Inga hemligheter: varken SSID, lösenord eller lamp-ID. Loggarna från
// testriggen ska gå att lägga i ett ärende utan att något pekar ut hushållet.
void cmdSettings() {
    JsonDocument d;
    d["wifi"]       = settings.hasWifi();
    d["wifiOk"]     = settings.wifiVerified;
    d["quickPower"] = settings.quickPowerOns;
    d["strip"]      = Leds::stripName(settings.ledStrip);
    d["stripId"]    = (int)settings.ledStrip;
    d["count"]      = settings.ledCount;
    d["bright"]     = settings.brightness;
    d["otaSource"]  = settings.otaSource;
    d["otaBeta"]    = settings.otaBeta;
    d["otaBad"]     = settings.otaBadVersion;
    d["otaBadCount"]= settings.otaBadCount;
    d["otaPending"] = settings.otaPendingVersion;
    d["dbgpush"]    = settings.debugPush;
    d["goalDelay"]  = settings.goalDelayS;
    d["teleBasic"]  = settings.telemetryBasic;
    d["teleExt"]    = settings.telemetryExtended;
    d["teleAvail"]  = Telemetry::available();
    d["lampMode"]   = (int)settings.lampMode;
    d["leadMin"]    = settings.matchLeadMin;
    d["idleFx"]     = (int)settings.idleFx;
    d["idleCycle"]  = settings.idleCycle;
    d["idleSet"]    = settings.idleSet;
    d["idleDwell"]  = settings.idleDwellMin;
    d["countdown"]  = settings.countdown;
    d["holidays"]   = settings.holidays;
    d["teleBasic"]  = settings.telemetryBasic;
    d["teleExt"]    = settings.telemetryExtended;
    d["victoryUntil"] = settings.victoryUntil;
    ok("settings", d);
}

void cmdFrame() {
    static Leds::Frame f;              // 450 byte — inte på loopens stack
    f = Leds::frame();
    static char hex[LED_COUNT_MAX * 6 + 1];
    for (uint16_t i = 0; i < f.count * 3; i++) sprintf(hex + i * 2, "%02x", f.rgb[i]);
    hex[f.count * 6] = 0;
    JsonDocument d;
    d["n"]       = f.count;
    d["mode"]    = modeKey(f.mode);
    d["t"]       = f.at;
    d["bri"]     = f.brightness;
    d["fade"]    = f.fade;
    d["limited"] = f.limited;
    char crc[9];
    snprintf(crc, sizeof(crc), "%08lx", (unsigned long)crc32_le(0, f.rgb, f.count * 3));
    d["crc"]     = crc;
    d["px"]      = (const char *)hex;
    ok("frame", d);
}

// ── Listen ──────────────────────────────────────────────────────────────────
void cmdMode(const String &line) {
    const String a = word(line, 1);
    if (a == "off") { Leds::unlockMode(); ok("mode"); return; }
    LedMode m;
    if (!parseMode(a, m)) { err("mode", "okänt läge"); return; }
    Leds::lockMode(m);
    ok("mode");
}

void cmdMood(const String &line) {
    MatchMood m;
    m.lead         = (int8_t)constrain(word(line, 1).toInt(), -9, 9);
    m.intensity    = (uint8_t)constrain(word(line, 2).toInt(), 0, 255);
    m.pressure     = (int8_t)constrain(word(line, 3).toInt(), -100, 100);
    m.usAtStart    = true;
    // Listens klocka, inte millis(): med fryst klocka ska pausens timglas
    // börja på samma bildruta varje gång.
    m.pauseStartMs = Leds::clock();
    m.pauseEstMs   = 60000;
    Leds::setMood(m);
    ok("mood");
}

void cmdClock(const String &line) {
    const String a = word(line, 1);
    if (a == "freeze")    Leds::testFreeze(true);
    else if (a == "run")  Leds::testFreeze(false);
    else if (a == "step") {
        if (!Leds::testFrozen()) { err("clock", "klockan går — frys den först"); return; }
        Leds::testStep((uint16_t)constrain(word(line, 2).toInt(), 1, 6000));
    } else { err("clock", "freeze, run eller step <bildrutor>"); return; }
    ok("clock");
}

void cmdFill(const String &line) {
    static uint8_t rgb[LED_COUNT_MAX * 3];
    uint8_t c[3];
    if (!parseHex(word(line, 1), c)) { err("fill", "färg som rrggbb"); return; }
    for (uint16_t i = 0; i < LED_COUNT_MAX; i++) memcpy(rgb + i * 3, c, 3);
    Leds::testPattern(rgb, LED_COUNT_MAX, briArg(word(line, 2)));
    ok("fill");
}

void cmdPx(const String &line) {
    static uint8_t rgb[LED_COUNT_MAX * 3];
    memset(rgb, 0, sizeof(rgb));
    const long i = word(line, 1).toInt();
    uint8_t c[3];
    if (i < 0 || i >= LED_COUNT_MAX || !parseHex(word(line, 2), c)) {
        err("px", "<index> <rrggbb> [ljusstyrka]");
        return;
    }
    memcpy(rgb + i * 3, c, 3);
    Leds::testPattern(rgb, LED_COUNT_MAX, briArg(word(line, 3)));
    ok("px");
}

// #pixels <hex för alla dioder i ett svep> [ljusstyrka]
void cmdPixels(const String &line) {
    static uint8_t rgb[LED_COUNT_MAX * 3];
    memset(rgb, 0, sizeof(rgb));
    const String h = word(line, 1);
    if (h.length() % 6 || h.length() > LED_COUNT_MAX * 6) { err("pixels", "rrggbb per diod"); return; }
    for (uint16_t i = 0; i < h.length() / 6; i++)
        if (!parseHex(h.substring(i * 6, i * 6 + 6), rgb + i * 3)) { err("pixels", "inte hex"); return; }
    Leds::testPattern(rgb, h.length() / 6, briArg(word(line, 2)));
    ok("pixels");
}

// ── Fel ─────────────────────────────────────────────────────────────────────
void cmdWifi(const String &line) {
    if (word(line, 1) != "drop") { err("wifi", "drop <sekunder>"); return; }
    const long s = constrain(word(line, 2).toInt(), 1, 3600);
    gWifiHold  = true;
    gWifiUntil = millis() + s * 1000UL;
    Logg.printf("[test] WiFi borta i %ld s\n", s);
    // Svaret först: över nätet är det WiFi som bär det, och det försvinner nu.
    ok("wifi");
    NetLog::flush();
    WiFi.disconnect(false, false);
}

void freeHog() {
    while (gHogCount) free(gHog[--gHogCount]);
    gHogUntil = 0;
}

// #hog <kB> [ms]: med ms släpps minnet av sig självt efter så lång tid. Över
// nätet behövs det: med heapen nästan slut tystnar WiFi, och då når #hog 0
// aldrig fram.
void cmdHog(const String &line) {
    const long kb = constrain(word(line, 1).toInt(), 0, HOG_MAX);
    const long ms = constrain(word(line, 2).toInt(), 0, 120000);
    freeHog();
    while (gHogCount < kb) {
        void *p = malloc(1024);
        if (!p) break;
        gHog[gHogCount++] = p;
    }
    if (gHogCount && ms) gHogUntil = (millis() + ms) | 1;
    JsonDocument d;
    d["kb"]   = gHogCount;
    d["heap"] = ESP.getFreeHeap();
    ok("hog", d);
}

void cmdCrash(const String &line) {
    const String a = word(line, 1);
    if (a == "panic") {
        ok("crash");
        NetLog::flush();
        Serial.flush();
        volatile int *p = nullptr;
        *p = 1;                                     // LoadStoreError → panic
    } else if (a == "abort") {
        ok("crash");
        NetLog::flush();
        Serial.flush();
        abort();
    } else if (a == "render") {
        // Rendertasken står still på låset tills vakthunden slår till.
        ok("crash");
        NetLog::flush();
        Serial.flush();
        Leds::testHoldLock(15000);
        err("crash", "vakthunden slog inte till inom 15 s");
    } else if (a == "restart") {
        ok("crash");
        NetLog::flush();
        Serial.flush();
        ESP.restart();
    } else {
        err("crash", "panic, abort, render eller restart");
    }
}

void help() {
    Logg.println("#ok help {\"read\":[\"ping\",\"status\",\"settings\",\"frame\",\"stats reset\",\"marks\"],"
                   "\"test\":[\"test on|off\",\"mode <läge>|off\",\"mood <lead> <int> <tryck>\","
                   "\"goal [vikt] [s]\",\"sigh\",\"dance\",\"clock freeze|run|step <n>\","
                   "\"reset [frö]\",\"fill <rrggbb> [lj]\",\"px <i> <rrggbb> [lj]\","
                   "\"pixels <hex> [lj]\",\"pattern off\",\"bright <n>\",\"wifi drop <s>\","
                   "\"hog <kB> [ms]\",\"stall <ms>\",\"crash panic|abort|render|restart\"]}");
}

}  // namespace

// ─────────────────────────────────────────────────────────────────────────────
void mark(const char *name) {
    for (uint8_t i = 0; i < gMarkCount; i++)
        if (!strcmp(gMarks[i].name, name)) return;
    if (gMarkCount >= MARK_MAX) return;
    const uint32_t now = millis();
    gMarks[gMarkCount++] = {name, now};
    if (gTest) Logg.printf("#evt {\"ev\":\"mark\",\"m\":\"%s\",\"ms\":%lu}\n",
                             name, (unsigned long)now);
}

void noteFetch(uint32_t ms) {
    gFetches++;
    gFetchLastMs = ms;
    if (ms > gFetchMaxMs) gFetchMaxMs = ms;
}

void noteTelemetry(bool okSent, uint32_t ms) {
    (okSent ? gTeleOk : gTeleFail)++;
    gTeleLastMs = ms;
    if (okSent) mark("fleet");
}

void begin(bool poweredOn) {
    if (poweredOn) rtcTestMark = 0;
    gTest = rtcTestMark == TEST_MARK;
    if (gTest) Logg.println("[test] testläget på sedan förra starten");
    for (int c = 0; c < 2; c++) gIdleTask[c] = xTaskGetIdleTaskHandleForCPU(c);
    esp_register_freertos_tick_hook_for_cpu(tickHook0, 0);
    esp_register_freertos_tick_hook_for_cpu(tickHook1, 1);
    WiFi.onEvent(onWifiDisconnect, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
}

bool testMode() { return gTest; }

bool wifiHeld() { return gWifiHold; }

void handleLine(const String &raw) {
    String line = raw;
    line.trim();
    const String cmd = word(line, 0);

    if (cmd == "ping") {
        JsonDocument d;
        d["fw"] = FW_VERSION;
        d["test"] = gTest;
        ok("ping", d);
        return;
    }
    if (cmd == "help" || cmd == "")  { help(); return; }
    if (cmd == "status")   { cmdStatus(); return; }
    if (cmd == "marks") {
        JsonDocument d;
        for (uint8_t i = 0; i < gMarkCount; i++) d[gMarks[i].name] = gMarks[i].ms;
        ok("marks", d);
        return;
    }
    if (cmd == "settings") { cmdSettings(); return; }
    if (cmd == "frame")    { cmdFrame(); return; }
    if (cmd == "stats") {
        if (word(line, 1) == "reset") Leds::renderStats(true);
        ok("stats");
        return;
    }
    if (cmd == "test") {
        gTest       = word(line, 1) != "off";
        rtcTestMark = gTest ? TEST_MARK : 0;
        if (!gTest) {                                // städa efter sig
            Leds::testFreeze(false);
            Leds::testPatternOff();
            Leds::unlockMode();
            gWifiHold = false;
            while (gHogCount) free(gHog[--gHogCount]);
        }
        Logg.printf("[test] testläget %s\n", gTest ? "på" : "av");
        ok("test");
        return;
    }

    if (!gTest) { err(cmd.c_str(), "kräver #test on"); return; }

    if (cmd == "mode")   { cmdMode(line); return; }
    if (cmd == "mood")   { cmdMood(line); return; }
    if (cmd == "goal") {
        const String imp = word(line, 1);
        Leds::triggerGoal(word(line, 2).toInt() * 1000UL,
                          imp.length() ? (uint8_t)constrain(imp.toInt(), 0, 255)
                                       : GOAL_TEST_IMPORTANCE);
        ok("goal");
        return;
    }
    if (cmd == "sigh")   { Leds::sigh(); ok("sigh"); return; }
    if (cmd == "dance")  { Leds::dance(); ok("dance"); return; }
    if (cmd == "clock")  { cmdClock(line); return; }
    if (cmd == "reset") {
        const String s = word(line, 1);
        Leds::testReset(s.length() ? (uint16_t)s.toInt() : 1337);
        ok("reset");
        return;
    }
    if (cmd == "fill")   { cmdFill(line); return; }
    if (cmd == "px")     { cmdPx(line); return; }
    if (cmd == "pixels") { cmdPixels(line); return; }
    if (cmd == "pattern") { Leds::testPatternOff(); ok("pattern"); return; }
    if (cmd == "bright") {
        Leds::setBrightness((uint8_t)constrain(word(line, 1).toInt(), 0, 255));
        ok("bright");
        return;
    }
    if (cmd == "wifi")   { cmdWifi(line); return; }
    if (cmd == "hog")    { cmdHog(line); return; }
    if (cmd == "stall") {
        const long ms = constrain(word(line, 1).toInt(), 0, 20000);
        ok("stall");
        delay(ms);                    // loopen står; rendertasken ska rita vidare
        return;
    }
    if (cmd == "crash")  { cmdCrash(line); return; }

    err(cmd.c_str(), "okänt kommando, se #help");
}

void loop() {
    // Lasten över senaste sekunden.
    if (millis() - gLoadAt >= 1000) {
        gLoadAt = millis();
        for (int c = 0; c < 2; c++) {
            const uint32_t t = gTicks[c], i = gIdleTicks[c];
            const uint32_t dt = t - gLastTicks[c], di = i - gLastIdle[c];
            if (gLastTicks[c] && dt) gLoad[c] = 100.0f * (dt - di) / dt;
            gLastTicks[c] = t;
            gLastIdle[c]  = i;
        }
    }

    if (gWifiHold && (int32_t)(millis() - gWifiUntil) >= 0) {
        gWifiHold = false;
        Logg.println("[test] WiFi tillbaka");
    }

    if (gHogUntil && (int32_t)(millis() - gHogUntil) >= 0) {
        freeHog();
        Logg.println("[test] minnet från #hog släppt");
    }

    Leds::Event e;
    while (Leds::takeEvent(e)) {
        if (!gTest) continue;
        JsonDocument d;
        d["t"]  = millis();
        d["lt"] = e.at;
        switch (e.type) {
            case Leds::EV_MODE:         d["ev"] = "mode"; d["mode"] = modeKey((LedMode)e.a); break;
            case Leds::EV_GOAL:         d["ev"] = "goal"; d["imp"] = e.a; break;
            case Leds::EV_SIGH:         d["ev"] = "sigh"; break;
            case Leds::EV_SHOW_TIMEOUT: d["ev"] = "show_timeout"; d["ms"] = e.a; break;
        }
        Logg.print("#evt ");
        serializeJson(d, Logg);
        Logg.println();
    }
}

}  // namespace Testrigg
