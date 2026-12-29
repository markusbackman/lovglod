#include "shl.h"
#include "config.h"
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>

namespace {

String gLastRaw;
String gLastError;

// Nätet bakom shl.se ligger på Cloudflare och roterar certifikatkedja.
// Vi kör därför utan certifikatvalidering — enheten läser bara publik
// matchdata och skickar aldrig något känsligt. Vill man ha validering:
// hämta rot-CA:t och byt setInsecure() mot setCACert().
void configureTls(WiFiClientSecure &c) {
    c.setInsecure();
    c.setTimeout(12);
}

// ── Datakälla ───────────────────────────────────────────────────────────────
// Alltid riktiga SHL över HTTPS. Under labbtest matas matchläget in utifrån
// med POST /push mot lampans egen webbserver — se PUSH_LEASE_MS i config.h —
// så det finns ingen andra datakälla att peka om hämtningen mot.
constexpr const char *API_BASE  = "https://" SHL_API_HOST;
constexpr const char *CLUB_BASE = "https://" SHL_CLUB_HOST;
constexpr const char *LIVE_BASE = "https://" SHL_LIVE_HOST;

// ── GET mot SHL ─────────────────────────────────────────────────────────────
uint32_t gHttpErrors = 0;             // misslyckade GET sedan start, för driftstatistiken

bool httpGetOnce(const char *base, const String &path, String &body, size_t maxBytes) {
    if (WiFi.status() != WL_CONNECTED) { gLastError = "WiFi nere"; return false; }

    WiFiClientSecure secure;
    configureTls(secure);

    HTTPClient http;
    http.setTimeout(12000);
    http.setConnectTimeout(8000);
    http.setReuse(false);

    const String url = String(base) + path;
    if (!http.begin(secure, url)) { gLastError = "http.begin misslyckades"; return false; }

    // shl.se svarar med 403 på tomma/okända user agents.
    http.addHeader("User-Agent", "Mozilla/5.0 (compatible; LovGlod/" FW_VERSION ")");
    http.addHeader("Accept", "application/json");

    const int code = http.GET();
    if (code != HTTP_CODE_OK) {
        gLastError = "HTTP " + String(code) + " " + path;
        http.end();
        return false;
    }

    body = http.getString();
    http.end();

    if (body.length() > maxBytes) body.remove(maxBytes);
    return true;
}

bool httpGet(const char *base, const String &path, String &body, size_t maxBytes = 24000) {
    if (httpGetOnce(base, path, body, maxBytes)) return true;
    gHttpErrors++;
    return false;
}

bool apiGet(const String &path, String &body, size_t maxBytes = 24000) {
    return httpGet(API_BASE, path, body, maxBytes);
}

// Klubbsajten skriver ut lagkoden med sajtens eget påhäng: "IFB Herr".
String plainCode(const char *code) {
    String c = code ? code : "";
    const int space = c.indexOf(' ');
    return space > 0 ? c.substring(0, space) : c;
}

// ── Datum/tid ───────────────────────────────────────────────────────────────
// Howard Hinnants days_from_civil — undviker att vi behöver timegm/mktime i UTC.
long daysFromCivil(int y, unsigned m, unsigned d) {
    y -= m <= 2;
    const int      era = (y >= 0 ? y : y - 399) / 400;
    const unsigned yoe = (unsigned)(y - era * 400);
    const unsigned doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return (long)era * 146097 + (long)doe - 719468;
}

// Läser ett heltal vid p och sedan avgränsaren sep (0: ingen), och flyttar p
// förbi båda. strtol i stället för sscanf: sscanf drar in newlibs två
// scanf-motorer, 19 KiB i firmwaren för tre anrop.
bool readInt(const char *&p, int &out, char sep) {
    char *end;
    const long v = strtol(p, &end, 10);
    if (end == p) return false;
    out = (int)v;
    p   = end;
    if (sep) {
        if (*p != sep) return false;
        ++p;
    }
    return true;
}

// "2026-09-19T16:00:00.000Z" → UTC epoch. 0 vid parsfel. Sekunderna får fattas.
time_t parseIso8601Utc(const char *s) {
    if (!s) return 0;
    int Y, M, D, h, mi, se = 0;
    if (!readInt(s, Y, '-') || !readInt(s, M, '-') || !readInt(s, D, 'T') ||
        !readInt(s, h, ':') || !readInt(s, mi, 0))
        return 0;
    if (*s == ':') readInt(++s, se, 0);
    return (time_t)(daysFromCivil(Y, M, D) * 86400L + h * 3600L + mi * 60L + se);
}

// "2026-12-03T20:36:58.369908" i svensk lokaltid → UTC epoch. 0 vid parsfel.
// realWorldTime på live-händelserna saknar tidszon och är lokaltid: 19:00:57
// på ett mål med updatedTime 18:01:33 (UTC). Står det ändå ett Z sist tas den
// som UTC. Sommartiden avgörs av lampans egen tidszon (TZ_STOCKHOLM).
time_t parseIsoStockholm(const char *s) {
    time_t t = parseIso8601Utc(s);
    if (!t) return 0;
    if (s[strlen(s) - 1] == 'Z') return t;
    t -= 3600;                       // CET
    struct tm lt;
    localtime_r(&t, &lt);
    if (lt.tm_isdst > 0) t -= 3600;  // CEST
    return t;
}

// Lokalt (Stockholm) datum för en UTC-tidpunkt, som YYYYMMDD.
long localDateKey(time_t utc) {
    struct tm lt;
    localtime_r(&utc, &lt);
    return (lt.tm_year + 1900) * 10000L + (lt.tm_mon + 1) * 100L + lt.tm_mday;
}

// ── Tolerant poängutvinning ─────────────────────────────────────────────────
// Live-ramens exakta fältnamn är inte dokumenterade och kunde inte observeras
// utanför säsong. Vi letar därför brett efter kända varianter i hela trädet.
bool readScoreField(JsonVariantConst v, int &out) {
    if (v.is<int>())   { out = v.as<int>(); return true; }
    if (v.is<const char *>()) {
        const char *s = v.as<const char *>();
        if (s && isdigit((unsigned char)s[0])) { out = atoi(s); return true; }
    }
    return false;
}

bool findScorePair(JsonVariantConst v, int &home, int &away, uint8_t depth = 0) {
    if (depth > 8) return false;

    if (v.is<JsonObjectConst>()) {
        JsonObjectConst o = v.as<JsonObjectConst>();

        // Variant A: platta fält på samma objekt
        static const char *hKeys[] = {"homeScore", "homeGoals", "homeTeamScore", "homeResult"};
        static const char *aKeys[] = {"awayScore", "awayGoals", "awayTeamScore", "awayResult"};
        for (uint8_t i = 0; i < 4; i++) {
            int h, a;
            if (o[hKeys[i]].is<JsonVariantConst>() && o[aKeys[i]].is<JsonVariantConst>() &&
                readScoreField(o[hKeys[i]], h) && readScoreField(o[aKeys[i]], a)) {
                home = h; away = a; return true;
            }
        }

        // Variant B: nästlade lagobjekt
        static const char *hObj[] = {"homeTeam", "homeTeamInfo", "home"};
        static const char *aObj[] = {"awayTeam", "awayTeamInfo", "away"};
        static const char *sKeys[] = {"score", "result", "goals"};
        for (uint8_t i = 0; i < 3; i++) {
            JsonVariantConst ho = o[hObj[i]], ao = o[aObj[i]];
            if (ho.isNull() || ao.isNull()) continue;
            for (uint8_t k = 0; k < 3; k++) {
                int h, a;
                if (readScoreField(ho[sKeys[k]], h) && readScoreField(ao[sKeys[k]], a)) {
                    home = h; away = a; return true;
                }
            }
        }

        for (JsonPairConst kv : o)
            if (findScorePair(kv.value(), home, away, depth + 1)) return true;

    } else if (v.is<JsonArrayConst>()) {
        for (JsonVariantConst e : v.as<JsonArrayConst>())
            if (findScorePair(e, home, away, depth + 1)) return true;
    }
    return false;
}

// ── SSE-klient ──────────────────────────────────────────────────────────────
// Live-strömmen går över TLS mot game-broadcaster.s8y.se.
//
// Servern svarar HTTP/1.1 med Transfer-Encoding: chunked. Chunk-ramarna måste
// packas upp innan SSE-raderna tolkas: skickar servern en händelse i flera
// skrivningar hamnar storleksraden annars mitt i JSON:en och ramen går förlorad.
WiFiClientSecure gSse;
bool     gSseActive   = false;
bool     gSseHeaders  = false;    // true när HTTP-headers är avklarade
bool     gSseStatusOk = false;    // statusraden var 200
bool     gSseChunked  = false;
uint16_t gSseHeaderLines = 0;
String   gSseGameUuid;
time_t   gSseGameStart = 0;
uint32_t gSseConnectedAt = 0;
bool     gSseGood      = false;   // servern har skickat något annat än "unknown"
uint8_t  gSseLagStrikes = 0;      // händelser i följd som kommit för sent
time_t   gSseNewestUpd = 0;       // nyaste updatedTime på den här anslutningen
String   gSseLine;
String   gSseData;
String   gSseEvent;
uint32_t gSseLastRx   = 0;
uint32_t gSseRetryAt  = 0;

enum class ChunkState : uint8_t { Size, Data, Trailer };
ChunkState gChunkState = ChunkState::Size;
String     gChunkHdr;
uint32_t   gChunkLeft  = 0;

uint32_t gSseReconnects = 0;

constexpr size_t SSE_MAX = 8192;

// ── Matchläge ur strömmen ───────────────────────────────────────────────────
LiveInfo gInfo;

// Skottryck: avklingande summor per lag, se MOOD_SHOT_HALF_LIFE_S.
float    gShotsUs   = 0;
float    gShotsThem = 0;
uint32_t gShotsAtMs = 0;

// När målen faktiskt gjordes, per ställning efter målet: realWorldTime på
// målhändelsen. main.cpp räknar tv-fördröjningen från den i stället för från
// när händelsen kom fram — SHL:s egen fördröjning var 20–48 s på IFB–DIF
// 2026-12-03, och en fast väntan efter ankomst tände 2–3 före tv:n.
struct GoalAt { int8_t home, away; time_t utc; };
constexpr uint8_t GOAL_AT_MAX = 24;
GoalAt  gGoalAt[GOAL_AT_MAX];
uint8_t gGoalAtCount = 0;

void noteGoalTime(int home, int away, time_t utc) {
    if (home < 0 || away < 0 || home > 127 || away > 127 || !utc) return;
    for (uint8_t i = 0; i < gGoalAtCount; i++)
        if (gGoalAt[i].home == home && gGoalAt[i].away == away) {
            // Omsändningar och rättelser: den tidigaste tiden gäller, så att
            // en sen revision aldrig får lampan att tända före tv:n.
            if (utc < gGoalAt[i].utc) gGoalAt[i].utc = utc;
            return;
        }
    if (gGoalAtCount == GOAL_AT_MAX) {          // äldsta ut
        memmove(gGoalAt, gGoalAt + 1, sizeof(GoalAt) * (GOAL_AT_MAX - 1));
        gGoalAtCount--;
    }
    gGoalAt[gGoalAtCount++] = {(int8_t)home, (int8_t)away, utc};
}

// Skott vi redan räknat, per eventId. Servern skickar om gamla händelser hela
// tiden — 45 omsändningar av 7 mål på ÖRE–IFB — och skotten är inga undantag.
// En match har ett par hundra händelser; bortom taket räknas skotten ändå,
// bara utan dubblettskydd.
constexpr uint16_t EVENT_ID_MAX = 1024;
uint8_t  gSeenShot[EVENT_ID_MAX / 8];

void resetLiveInfo() {
    gInfo      = LiveInfo();
    gShotsUs   = gShotsThem = 0;
    gShotsAtMs = millis();
    memset(gSeenShot, 0, sizeof(gSeenShot));
    gGoalAtCount = 0;
}

void decayShots() {
    const uint32_t now = millis();
    const float k = expf(-(float)(now - gShotsAtMs) / 1000.0f * 0.693147f / MOOD_SHOT_HALF_LIFE_S);
    gShotsUs   *= k;
    gShotsThem *= k;
    gShotsAtMs  = now;
}

GameState parseGameState(const char *s) {
    if (!s) return GameState::Unknown;
    if (!strcmp(s, "ongoing"))      return GameState::Ongoing;
    if (!strcmp(s, "intermission")) return GameState::Intermission;
    if (!strcmp(s, "overtime"))     return GameState::Overtime;
    if (!strcmp(s, "decided"))      return GameState::Decided;
    // Inte observerat än, men straffar måste heta något.
    if (strstr(s, "shoot") || strstr(s, "penalt")) return GameState::Shootout;
    return GameState::Unknown;
}

// Läser det matchljuset behöver ur en ram. Ställningen tas separat.
void readLiveInfo(JsonVariantConst doc, time_t eventUtc) {
    // liveState: en ram per byte, sedan samma värde om och om igen.
    if (const char *ls = doc["liveState"]["liveState"] | (const char *)nullptr) {
        const GameState st = parseGameState(ls);
        // Avgjord är slutgiltigt. En server som släpar kan annars kasta
        // tillbaka lampan till övertid mitt i segerdansen.
        if (st != GameState::Unknown && st != gInfo.state && gInfo.state != GameState::Decided) {
            gInfo.prevState = gInfo.state;
            gInfo.state     = st;
            gInfo.stateRxMs = millis();
        }
    }

    // gameTime: speltid i perioden, "mm:ss". Får inte gå bakåt inom en period
    // — i övertiden på ÖRE–IFB kom 03:00 och sedan 02:35.
    JsonVariantConst gt = doc["gameTime"];
    if (!gt.isNull()) {
        const int period = gt["period"] | 0;
        int m = 0, sec = 0;
        const char *pt = gt["periodTime"] | "";
        if (period > 0 && readInt(pt, m, ':') && readInt(pt, sec, 0)) {
            const uint16_t el = (uint16_t)(m * 60 + sec);
            if (period > gInfo.period || (period == gInfo.period && el >= gInfo.elapsedS)) {
                gInfo.period   = (uint8_t)period;
                gInfo.elapsedS = el;
                gInfo.hasClock = true;
            }
        }
    }

    JsonVariantConst ev = doc["liveEvent"];

    // Mål: när det gjordes, för tv-fördröjningen.
    if (!ev.isNull() && strcmp(ev["type"] | "", "goal") == 0)
        noteGoalTime(ev["homeGoals"] | -1, ev["awayGoals"] | -1,
                     parseIsoStockholm(ev["realWorldTime"] | (const char *)nullptr));

    // Skott, för skottrycket.
    if (!ev.isNull() && strcmp(ev["type"] | "", "shot") == 0) {
        const int id = ev["eventId"] | -1;
        if (id >= 0 && id < EVENT_ID_MAX) {
            if (gSeenShot[id / 8] & (1 << (id % 8))) return;
            gSeenShot[id / 8] |= 1 << (id % 8);
        }
        const time_t now = time(nullptr);
        if (eventUtc && now > 1700000000 && now - eventUtc > MOOD_SHOT_MAX_AGE_S) return;
        const bool us = strcmp(ev["eventTeam"]["teamCode"] | "", SHL_TEAM_CODE) == 0;
        decayShots();
        (us ? gShotsUs : gShotsThem) += 1.0f;
    }
}

bool sseConnect() {
    gSse.stop();
    configureTls(gSse);

    if (!gSse.connect(SHL_LIVE_HOST, 443)) {
        gLastError = "SSE: kunde inte ansluta till " SHL_LIVE_HOST ":443";
        gSseRetryAt = millis() + 15000;
        return false;
    }

    String req = "GET /live/game";
    if (gSseGameUuid.length()) req += "?gameUuid=" + gSseGameUuid;
    req += " HTTP/1.1\r\n";
    req += "Host: " SHL_LIVE_HOST "\r\n";
    req += "Accept: text/event-stream\r\n"
           "Cache-Control: no-cache\r\n"
           "User-Agent: LovGlod/" FW_VERSION "\r\n"
           "Connection: keep-alive\r\n\r\n";
    gSse.print(req);

    gSseHeaders  = false;
    gSseStatusOk = false;
    gSseChunked  = false;
    gSseHeaderLines = 0;
    gChunkState  = ChunkState::Size;
    gChunkHdr    = "";
    gChunkLeft   = 0;
    gSseLine     = "";
    gSseData     = "";
    gSseEvent    = "";
    gSseLastRx   = millis();
    gSseConnectedAt = millis();
    gSseGood     = false;
    gSseLagStrikes = 0;
    gSseNewestUpd  = 0;
    return true;
}

// En header-rad. Första raden är statusraden.
void sseHeaderLine(const String &line, bool first) {
    if (first) {
        gSseStatusOk = line.startsWith("HTTP/1.1 200") || line.startsWith("HTTP/1.0 200");
        if (!gSseStatusOk) gLastError = "SSE: " + line;
        return;
    }
    String l = line;
    l.toLowerCase();
    if (l.startsWith("transfer-encoding:") && l.indexOf("chunked") >= 0) gSseChunked = true;
}

// Tolkar en komplett SSE-händelse. Sant om den bar en ställning.
bool sseDispatch(LiveScore &out) {
    gLastRaw = gSseData.substring(0, 900);
    if (gSseData.indexOf("\"liveState\":\"unknown\"") < 0) gSseGood = true;

    bool got = false;
    JsonDocument doc;
    const DeserializationError err = deserializeJson(doc, gSseData);
    if (!err) {
        // Eftersläpning: updatedTime (UTC) på nya händelser mot klockan. En
        // frisk server ligger på ~20 s; de som hängt sig glider iväg i minuter
        // och skickar samma händelser om och om igen.
        //
        // Bara händelser som är nyare än allt servern skickat förut räknas.
        // Även friska servrar skickar om gamla händelser — målvaktsbytet från
        // före nedsläpp kom tillbaka 52 minuter senare — och de säger inget om
        // hur långt efter servern ligger. Den första händelsen på anslutningen
        // sätter bara referensen, av samma skäl.
        const char *upd = doc["liveEvent"]["updatedTime"] | (const char *)nullptr;
        const time_t now = time(nullptr);
        const time_t ut  = upd ? parseIso8601Utc(upd) : 0;
        if (ut && now > 1700000000 && ut > gSseNewestUpd) {
            const bool first = gSseNewestUpd == 0;
            gSseNewestUpd = ut;
            const long lag = (long)(now - ut);
            if (!first) {
                if (lag > 90) gSseLagStrikes++; else gSseLagStrikes = 0;
            }
        }

        readLiveInfo(doc.as<JsonVariantConst>(), ut);

        int h = -1, a = -1;
        if (findScorePair(doc.as<JsonVariantConst>(), h, a)) {
            out.valid = true; out.home = h; out.away = a;
            got = true;
        }
    }
    gSseData  = "";
    gSseEvent = "";
    return got;
}

// Ett uppackat byte ur kroppen. Sant när en ställning lästs in.
bool sseBodyByte(char c, LiveScore &out) {
    if (c == '\r') return false;
    if (c != '\n') {
        if (gSseLine.length() < SSE_MAX) gSseLine += c;
        else if (gSseLine.length() == SSE_MAX) gSseLine += c;
        return false;
    }

    bool got = false;
    if (gSseLine.length() == 0) {
        // Tom rad = händelsen är komplett
        if (gSseData.length()) got = sseDispatch(out);
    } else if (gSseLine.startsWith("data:")) {
        String chunk = gSseLine.substring(5);
        if (chunk.startsWith(" ")) chunk.remove(0, 1);
        if (gSseData.length() + chunk.length() <= SSE_MAX) gSseData += chunk;
    } else if (gSseLine.startsWith("event:")) {
        gSseEvent = gSseLine.substring(6);
        gSseEvent.trim();
    }
    gSseLine = "";
    return got;
}

}  // namespace

// ─────────────────────────────────────────────────────────────────────────────
namespace Shl {

bool fetchNextGame(NextGame &out) {
    String body;
    const String path = "/api/sports-v2/upcoming-games/" SHL_TEAM_UUID "?gamePlace=";
    if (!apiGet(path, body)) return false;

    // Filtret håller nere minnesåtgången — vi behöver bara ett fåtal fält.
    JsonDocument filter;
    JsonObject g = filter["upcomingGames"].add<JsonObject>();
    g["uuid"] = true;
    g["startDateTime"] = true;
    g["state"] = true;
    g["homeTeamInfo"]["code"] = true;
    g["awayTeamInfo"]["code"] = true;

    JsonDocument doc;
    const DeserializationError err =
        deserializeJson(doc, body, DeserializationOption::Filter(filter));
    if (err) { gLastError = String("JSON upcoming: ") + err.c_str(); return false; }

    JsonArrayConst games = doc["upcomingGames"].as<JsonArrayConst>();
    if (games.isNull() || games.size() == 0) { gLastError = "Inga kommande matcher"; return false; }

    // Listan kommer sorterad, men vi tar första matchen som inte redan är över.
    const time_t now = time(nullptr);
    for (JsonVariantConst gv : games) {
        const time_t start = parseIso8601Utc(gv["startDateTime"]);
        if (!start) continue;
        if (now > start + (time_t)(LIVE_WINDOW_POST_MS / 1000)) continue;

        out.valid    = true;
        out.uuid     = gv["uuid"].as<const char *>();
        out.homeCode = gv["homeTeamInfo"]["code"].as<const char *>();
        out.awayCode = gv["awayTeamInfo"]["code"].as<const char *>();
        out.startUtc = start;
        out.homeIsUs = out.homeCode == SHL_TEAM_CODE;
        return true;
    }

    gLastError = "Alla kommande matcher passerade";
    return false;
}

// Matchen som pågår just nu, hämtad från klubbsajten. Används när lampan
// startar mitt i en match: då har den ingenting sparat, och SHL:s egna listor
// har tappat matchen — upcoming-games släpper den vid nedsläpp och
// played-games tar upp den först när den är slut.
bool fetchOngoingGame(NextGame &out) {
    const time_t now = time(nullptr);
    if (now < 1700000000) { gLastError = "Klockan inte synkad"; return false; }

    String body;
    if (!httpGet(CLUB_BASE, "/api/gameday/gameheader", body, 16000)) return false;

    // Svaret är ett objekt med ett datum per nyckel och en matchlista i varje.
    JsonDocument filter;
    JsonObject g = filter["*"][0].to<JsonObject>();
    g["uuid"] = true;
    g["startDateTime"] = true;
    g["seriesCode"] = true;
    g["played"] = true;
    g["homeTeam"]["code"] = true;
    g["awayTeam"]["code"] = true;

    JsonDocument doc;
    const DeserializationError err =
        deserializeJson(doc, body, DeserializationOption::Filter(filter));
    if (err) { gLastError = String("JSON gameheader: ") + err.c_str(); return false; }

    for (JsonPairConst day : doc.as<JsonObjectConst>()) {
        for (JsonVariantConst gv : day.value().as<JsonArrayConst>()) {
            // Bara A-laget. Listan har U20 och damlaget också.
            if (strcmp(gv["seriesCode"] | "", "SHL") != 0) continue;
            if (gv["played"] | false) continue;

            const time_t start = parseIso8601Utc(gv["startDateTime"]);
            if (!start) continue;
            if (now < start - (time_t)(LIVE_WINDOW_PRE_MS / 1000)) continue;
            if (now > start + (time_t)(LIVE_WINDOW_POST_MS / 1000)) continue;

            out = NextGame();
            out.valid    = true;
            out.uuid     = gv["uuid"].as<const char *>();
            out.homeCode = plainCode(gv["homeTeam"]["code"]);
            out.awayCode = plainCode(gv["awayTeam"]["code"]);
            out.startUtc = start;
            out.homeIsUs = out.homeCode == SHL_TEAM_CODE;
            return true;
        }
    }

    // Ingen pågående match är det normala utanför matchfönstret, inget fel.
    // gLastError lämnas orört, så ett riktigt schemafel inte skrivs över.
    return false;
}

bool fetchLastResult(LastResult &out) {
    out = LastResult();

    String body;
    if (!apiGet("/api/sports-v2/played-games/" SHL_TEAM_UUID, body)) return false;

    JsonDocument filter;
    JsonObject g = filter["playedGames"].add<JsonObject>();
    g["startDateTime"] = true;
    g["state"] = true;
    for (const char *side : {"homeTeamInfo", "awayTeamInfo"}) {
        g[side]["code"]   = true;
        g[side]["score"]  = true;
        g[side]["status"] = true;
    }

    JsonDocument doc;
    const DeserializationError err =
        deserializeJson(doc, body, DeserializationOption::Filter(filter));
    if (err) { gLastError = String("JSON played: ") + err.c_str(); return false; }

    JsonArrayConst games = doc["playedGames"].as<JsonArrayConst>();
    if (games.isNull() || games.size() == 0) {
        out.valid   = true;
        out.summary = "Inga spelade matcher";
        return true;
    }

    JsonVariantConst last = games[0];
    const time_t start = parseIso8601Utc(last["startDateTime"]);
    if (!start) { gLastError = "Kunde inte tolka matchdatum"; return false; }

    JsonVariantConst home = last["homeTeamInfo"];
    JsonVariantConst away = last["awayTeamInfo"];
    const bool weAreHome  = String(home["code"].as<const char *>()) == SHL_TEAM_CODE;
    JsonVariantConst us   = weAreHome ? home : away;

    const char *status = us["status"] | "";
    const bool  won    = strcasecmp(status, "WIN") == 0;

    // Bara till sammanfattningen: "igår" enligt lokal kalender i Stockholm,
    // inte 24 h bakåt. Gnistorna räknas inte på datum längre — de lyser från
    // vinsten fram till nästa match, se winStillGlows() i main.cpp.
    const time_t now = time(nullptr);
    const long   yesterdayKey = localDateKey(now - 86400L);
    const bool   wasYesterday = localDateKey(start) == yesterdayKey;

    out.valid        = true;
    out.won          = won;
    out.startUtc     = start;

    out.summary = String(home["code"].as<const char *>()) + " " +
                  String(home["score"].as<int>()) + "-" + String(away["score"].as<int>()) + " " +
                  String(away["code"].as<const char *>()) + "  (" + (won ? "vinst" : "förlust") +
                  (wasYesterday ? ", igår" : "") + ")";
    return true;
}

bool pollLiveScore(const String &gameUuid, LiveScore &out) {
    // Klubbsajtens game-overview. today-games, som stod här förut, svarade 200
    // med noll byte hela matchdagen — reservvägen fanns bara på pappret.
    String body;
    if (!httpGet(CLUB_BASE, "/api/gameday/game-overview/" + gameUuid, body, 4000)) return false;

    JsonDocument doc;
    if (const DeserializationError err = deserializeJson(doc, body)) {
        gLastError = "JSON game-overview";
        return false;
    }

    // Svaret är matchen själv, ibland inlindad i "gameOverview".
    JsonVariantConst g = doc["gameOverview"].as<JsonVariantConst>();
    if (g.isNull()) g = doc.as<JsonVariantConst>();
    if (gameUuid != (g["gameUuid"] | "")) {
        return false;
    }

    int h = -1, a = -1;
    if (!findScorePair(g, h, a)) {
        return false;
    }
    out.valid = true; out.home = h; out.away = a;
    return true;
}

void sseStart(const String &gameUuid, time_t startUtc) {
    if (gSseActive && gSseGameUuid == gameUuid) return;
    if (gSseGameUuid != gameUuid) resetLiveInfo();
    gSseGameUuid = gameUuid;
    gSseGameStart = startUtc;
    gSseActive   = true;
    // Inte 0: en nollad tidsstämpel ser ut att ligga i framtiden efter 24,9
    // dygns upptid, och då återansluter strömmen aldrig.
    gSseRetryAt  = millis();
    sseConnect();
}

void sseStop() {
    gSseActive = false;
    gSse.stop();
    gSseGameUuid = "";
    gSseLine = static_cast<const char *>(nullptr);
    gSseData = static_cast<const char *>(nullptr);
    resetLiveInfo();
}

const LiveInfo &liveInfo() { return gInfo; }

time_t goalUtc(int home, int away) {
    for (uint8_t i = 0; i < gGoalAtCount; i++)
        if (gGoalAt[i].home == home && gGoalAt[i].away == away) return gGoalAt[i].utc;
    return 0;
}

bool injectFrame(JsonVariantConst frame, LiveScore &out) {
    // Ingen tidsstämpel: en uppspelad match är timmar gammal, och skotten
    // skulle annars sorteras bort som för gamla för skottrycket.
    readLiveInfo(frame, 0);
    int h = -1, a = -1;
    if (!findScorePair(frame, h, a)) return false;
    out.valid = true; out.home = h; out.away = a;
    return true;
}

void resetLive() { resetLiveInfo(); }

void shotPressure(float &perMin, float &balance) {
    decayShots();
    const float sum = gShotsUs + gShotsThem;
    // Summan av avklingande vikter delat med medellivslängden ger takten.
    perMin  = sum / (MOOD_SHOT_HALF_LIFE_S / 0.693147f / 60.0f);
    balance = (gShotsUs - gShotsThem) / (sum > 1.5f ? sum : 1.5f);
}

bool sseConnected() { return gSseActive && gSse.connected(); }

bool ssePump(LiveScore &out) {
    if (!gSseActive) return false;

    // Byt server. Bakom game-broadcaster.s8y.se står flera, och alla är inte
    // friska: ungefär var tredje anslutning har hamnat på en som bara svarar
    // "unknown" hela matchen, och andra har legat minuter efter. Lampan ser
    // ansluten ut i båda fallen men missar målen.
    if (gSse.connected() && gSseHeaders) {
        const time_t now = time(nullptr);
        const bool   started = gSseGameStart && now > 1700000000 && now > gSseGameStart;
        const char  *why = nullptr;
        if (started && !gSseGood && millis() - gSseConnectedAt > 45000)
            why = "bara unknown efter nedsläpp";
        else if (gSseLagStrikes >= 2)
            why = "servern släpar";
        if (why) {
            gSseReconnects++;
            gSseRetryAt = millis() + 15000;
            sseConnect();
            return false;
        }
    }

    // Återanslut vid tappad ström eller 180 s tystnad. SHL:s flöde har stått
    // helt still i 100 s mitt i en period, och varje onödig återanslutning är
    // ett nytt lotteri om vilken server man hamnar på.
    if (!gSse.connected() || (millis() - gSseLastRx > 180000)) {
        if ((int32_t)(millis() - gSseRetryAt) < 0) return false;
        gSseReconnects++;
        gSseRetryAt = millis() + 15000;
        if (!sseConnect()) return false;
    }

    bool got = false;

    // Läs allt som ligger i bufferten, men släpp loopen efter en rimlig mängd
    // så att resten av loop() — portalen och kommandona — får köra.
    for (uint16_t guard = 0; guard < 4096 && gSse.available(); guard++) {
        const char c = (char)gSse.read();
        gSseLastRx = millis();

        if (!gSseHeaders) {
            if (c == '\r') continue;
            if (c != '\n') { if (gSseLine.length() < 512) gSseLine += c; continue; }
            if (gSseLine.length() == 0) {           // tom rad = slut på headers
                gSseHeaders = true;
                if (!gSseStatusOk) { gSse.stop(); gSseRetryAt = millis() + 15000; return false; }
            } else {
                sseHeaderLine(gSseLine, gSseHeaderLines++ == 0);
            }
            gSseLine = "";
            continue;
        }

        if (!gSseChunked) {
            got = sseBodyByte(c, out);
        } else switch (gChunkState) {
            case ChunkState::Size:
                if (c == '\n') {
                    gChunkLeft = strtoul(gChunkHdr.c_str(), nullptr, 16);   // stannar vid \r eller ;
                    gChunkHdr  = "";
                    if (gChunkLeft == 0) {
                        gSse.stop();
                        return got;
                    }
                    gChunkState = ChunkState::Data;
                } else if (gChunkHdr.length() < 16) {
                    gChunkHdr += c;
                }
                break;
            case ChunkState::Data:
                got = sseBodyByte(c, out);
                if (--gChunkLeft == 0) gChunkState = ChunkState::Trailer;
                break;
            case ChunkState::Trailer:                  // \r\n efter varje chunk
                if (c == '\n') gChunkState = ChunkState::Size;
                break;
        }
        if (got) break;
    }

    return got;
}

uint32_t sseReconnects() { return gSseReconnects; }
uint32_t httpErrors()    { return gHttpErrors; }

String apiBaseUrl()  { return API_BASE; }
String liveBaseUrl() { return LIVE_BASE; }

const String &lastRawFrame() { return gLastRaw; }
const String &lastError()    { return gLastError; }

}  // namespace Shl
