// ─────────────────────────────────────────────────────────────────────────────
//  LövGlöd
//
//  Standby        långsam gul glöd
//  Vann senast    några glittrande gnistor ovanpå glöden, till nästa match
//  Match pågår    bärnstensglöd; slutspurt ovanpå när det är tajt mot slutet
//  Paus           timglas som rinner ut över pausens antagna längd
//  Övertid        dragkamp mellan lagen, flyttas av skottrycket
//  Mål            stroboskop och kometer, 7–22 s beroende på hur viktigt
//  Motståndarmål  listen suckar
//  Slutsignal     segerdans i en halvtimme, sedan segerläget i tre timmar
//  Inget WiFi     eget nät + captive portal som frågar efter SSID/lösenord
//  Uppdatering    signerad self-update från GitHub Releases, annars USB
//
//  Data: SHL:s eget publika API (www.shl.se/api) + live-SSE från
//        game-broadcaster.s8y.se. Björklöven spelar i SHL från 2026/27.
// ─────────────────────────────────────────────────────────────────────────────
#include <Arduino.h>
#include <WiFi.h>
#include <ESPmDNS.h>
#include <esp_ota_ops.h>
#include <esp_system.h>
#include <soc/rtc_cntl_reg.h>

#include "config.h"
#include "ota_pubkey.h"
#include <lovglod_core.h>
#include "netlog.h"
#include "settings.h"
#include "leds.h"
#include "portal.h"
#include <shl.h>
#include <updater.h>
#include <netcheck.h>
#include <offlinelog.h>
#include <telemetry.h>
#include "testrigg.h"
#include "vakthund.h"

// Skjuter upp OTA-kvittensen. Arduino-kärnan kvitterar annars redan i
// initArduino() (cores/esp32/esp32-hal-misc.c), alltså innan setup() ens körts,
// och då fångar bootloaderns rollback bara en binär som inte startar alls — inte
// den som startar fint och är oanvändbar. Med den här skjuts beslutet till
// serviceOtaValidation() nedan.
//
// extern "C" krävs: den svaga originalfunktionen är definierad i en C-fil.
extern "C" bool verifyRollbackLater() { return true; }

// Loop-tasken får 16 kB i stället för kärnans 8 kB. Allt nätverk körs här, och
// ett TLS-handslag i mbedTLS tar flera kB stack utöver anroparnas ramar.
// 1.3.0-rc1 sprängde de 8 kB vid varje uppdateringskontroll, när en ändrad
// inlining gjorde checkAndApply() 2 kB djupare. Heapen har gott om plats.
SET_LOOP_TASK_STACK_SIZE(16 * 1024);

// ── Tillstånd ───────────────────────────────────────────────────────────────
enum class AppState { Boot, Portal, Connecting, Online };
static AppState  gState = AppState::Boot;

static NextGame  gNext;
static LiveScore gScore;            // senast kända ställning i pågående match
static bool      gInLiveWindow = false;
static bool      gTimeSynced   = false;

static uint32_t  gNextScheduleFetch = 0;
// "Hämta nu". Egen flagga och inte gNextScheduleFetch = 0: jämförelsen
// (int32_t)(millis() - 0) >= 0 är falsk så fort millis() passerat 2^31, så en
// nollad tidsstämpel blev en tyst no-op mellan 24,9 och 49,7 dygns upptid.
static bool      gFetchNow          = true;
static uint32_t  gScheduleRetryMs   = 0;      // backoff efter misslyckad hämtning
static uint32_t  gNextLivePoll      = 0;
static uint32_t  gPortalSince       = 0;
static uint32_t  gConnectStarted    = 0;
static uint32_t  gNextTimeRetry     = 0;

// Kör vi en firmware som ännu inte kvitterat sig frisk? Se serviceOtaValidation().
static bool      gOtaOnTrial        = false;
static bool      gWifiEverUp        = false;

static uint32_t  gPushUntil         = 0;      // push-läget lever tills hit
static bool      gPushReplay        = false;  // pushen bär ramar: matchljuset går som live
static bool      gReplayDanced      = false;  // segerdansen tagen i uppspelningen
static bool      gDataOk            = true;   // false när SHL inte svarar alls
static bool      gFirstFetchPending = false;  // första hämtningen visar förlopp
static bool      gNetCheckOnFail    = false;  // diagnos om första hämtningen faller
static uint32_t  gNextResultPoll    = 0;      // tät koll efter matchens slut

static void resetMood();                      // matchljuset, se nedan

// Flyttar fram förloppet mellan blockerande steg. Rendertasken ritar även
// medan nästa steg blockerar, så här sätts bara steget.
static void showWorkStep(uint8_t done, uint8_t total) {
    Leds::setWorkProgress(done, total);
}

// ── Demoläge ────────────────────────────────────────────────────────────────
// Kortet kräver att BOOT-knappen hålls in vid varje flashning, så animationerna
// måste gå att växla mellan utan att bygga om. Siffertangenterna låser ett
// läge, x släpper det igen. Medan demon är på står app-logiken still, så att
// inget från SHL rör listen — det är animationen vi tittar på.
struct DemoItem {
    char        key;
    const char *name;
    LedMode     mode;
    bool        sparkles;
    int8_t      lead;        // matchljuset: >0 leder, <0 under
    uint8_t     intensity;   // matchljuset: 0–255
    Holiday     holiday;     // helgljuset, i standby
    int32_t     holidayMs;   // nyår: ms i förhållande till tolvslaget när demon börjar
};

static const DemoItem kDemo[] = {
    {'1', "uppstartsflöde",                LED_BOOT,         false, 0, 0},
    {'2', "portal, setup (grön puls)",     LED_PORTAL,       false, 0, 0},
    {'3', "portal, WiFi nekat (röd puls)", LED_PORTAL_RETRY, false, 0, 0},
    {'4', "ansluter (gult jagande ljus)",  LED_CONNECTING,   false, 0, 0},
    {'5', "uppstartsförlopp (stapel)",     LED_WORKING,      false, 0, 0},
    {'6', "standby-glöd",                  LED_STANDBY,      false, 0, 0},
    {'7', "vann sist (gröna kometer)",     LED_STANDBY,      true,  0, 0},
    {'8', "live, match pågår",             LED_LIVE,         false, 0, 0},
    {'9', "OTA-uppdatering (stapel)",      LED_UPDATING,     false, 0, 0},
    {'0', "fel, ingen data (rött)",        LED_ERROR,        false, 0, 0},
    {'v', "seger — 3 h efter vinst",       LED_VICTORY,      false, 0, 0},
    {'h', "slutspurt, lika (hjärtslag)",   LED_LIVE,         false, 0, 230},
    {'l', "slutspurt, Löven leder (guldregn)", LED_LIVE,     false, 1, 230},
    {'u', "slutspurt, Löven under (anfallsvåg)", LED_LIVE,   false, -1, 230},
    {'p', "paus (timglas, en minut)",      LED_INTERMISSION, false, 0, 0},
    {'o', "övertid (dragkamp)",            LED_OVERTIME,     false, 0, 0},
    {'c', "slutsignal, vinst (segerdans)", LED_DANCE,        false, 0, 0},
    {'n', "matchdag, ljusshow (hela dagen på 90 s)", LED_COUNTDOWN, false, 0, 0},
    {'a', "intåg, grönt och gult som byter", LED_WALKON_BLOCKS, false, 0, 0},
    {'m', "intåg, grön linje från mitten", LED_WALKON_LINE,  false, 0, 0},
    {'j', "julafton, snö på rött",         LED_STANDBY,      false, 0, 0, HOLIDAY_XMAS_EVE},
    {'k', "juldagen, rimfrost",            LED_STANDBY,      false, 0, 0, HOLIDAY_XMAS_DAY},
    {'y', "nyårsafton, champagne",         LED_STANDBY,      false, 0, 0, HOLIDAY_NEW_YEAR, -3 * 3600 * 1000},
    {'t', "tolvslaget, nedräkning och fyrverkeri", LED_STANDBY, false, 0, 0, HOLIDAY_NEW_YEAR,
     -(int32_t)DEMO_MIDNIGHT_PRE_MS},
    {'f', "första starten, segerdans och grön puls", LED_WELCOME, false, 0, 0},
};
static const uint8_t kDemoCount = sizeof(kDemo) / sizeof(kDemo[0]);

static int8_t   gDemoIdx   = -1;     // -1 = demoläget av
static uint32_t gDemoTick  = 0;
static uint8_t  gDemoPct   = 0;
static uint32_t gDemoSince = 0;      // senaste tangent — se DEMO_TIMEOUT_MS
static bool     gPortalRetry = false; // portalen startades för att sparat WiFi inte svarade

// ── Rundturen ───────────────────────────────────────────────────────────────
// Provkörningen före leverans: alla lägen i tur och ordning, med mål och suck
// ovanpå, om och om igen. Tangent z, och knappen överst på /ljus — som nås
// från setup-portalen också, så att en lampa kan provköras utan att komma på
// något WiFi. Varje läge får stå tillräckligt länge för att ett hack, en död
// diod eller en färg som saknas ska hinna synas, inte längre.
struct TourStep {
    char     key;        // läget, som i kDemo
    uint8_t  seconds;    // hur länge det står
    char     overlay;    // g, b eller s ovanpå, 0 = inget
    uint8_t  overlayAt;  // sekunder in i läget
};
static const TourStep kTour[] = {
    {'1',  6}, {'2',  8}, {'3',  8}, {'4',  8}, {'5', 12}, {'9', 12}, {'0',  8},
    {'6', 15, 's', 7}, {'7', 15}, {'v', 15},
    {'8', 20, 'g', 4}, {'h', 15}, {'l', 15}, {'u', 30, 'b', 4},
    {'p', 20}, {'o', 15}, {'c', 25}, {'n', 30},
    {'a', 12}, {'m', 12}, {'j', 15}, {'k', 15}, {'y', 15},
    {'t', 95},           // 75 s nedräkning, tolvslaget och en stund fyrverkeri
};
static const uint8_t kTourCount = sizeof(kTour) / sizeof(kTour[0]);

static int8_t   gTourIdx     = -1;   // -1 = rundturen av
static uint32_t gTourStepAt  = 0;
static bool     gTourOverlay = false; // stegets mål/suck redan spelat
static uint16_t gTourLaps    = 0;     // varv som gått runt hela vägen

static void demoList() {
    Logg.println("[demo] animationer — tangent visar, g = mål, b = stort mål, s = suck, x = normalt");
    Logg.println("       z  rundtur: alla lägen i tur och ordning, om och om igen");
    for (uint8_t i = 0; i < kDemoCount; i++)
        Logg.printf("       %c  %s\n", kDemo[i].key, kDemo[i].name);
}

// Matchljuset ritar ur MatchMood, som main.cpp annars räknar fram ur matchen.
// I demoläget sätts den här i stället — pausen på en minut så att hela
// timglaset går att se.
static void demoMood(const DemoItem &d) {
    MatchMood m;
    m.intensity    = d.intensity;
    m.lead         = d.lead;
    m.usAtStart    = true;
    m.pauseStartMs = millis();
    m.pauseEstMs   = 60000;
    m.pressure     = (int8_t)(sinf(millis() / 4000.0f) * 80);
    Leds::setMood(m);
}

static void demoSelect(int8_t idx) {
    if (idx < 0 || idx >= (int8_t)kDemoCount) return;
    gDemoIdx  = idx;
    gDemoPct  = 0;
    gDemoTick = millis();
    Leds::setSparkles(kDemo[idx].sparkles);
    // Standbyknapparna ska visa glöden och kometerna som de är, inte det
    // ljus mellan matcher som råkar vara valt.
    Leds::setIdle(IDLE_GLOW, false, IDLE_SET_ALL, IDLE_DWELL_DEFAULT_MIN);
    Leds::setHoliday(kDemo[idx].holiday, kDemo[idx].holidayMs);
    demoMood(kDemo[idx]);
    Leds::lockMode(kDemo[idx].mode);
    status.demo = kDemo[idx].name;
    if (gTourIdx >= 0)
        status.demo = String("Rundtur, ") + (gTourIdx + 1) + " av " + kTourCount +
                      (gTourLaps ? String(String(" (varv ") + (gTourLaps + 1) + ")") : String()) +
                      " — " + kDemo[idx].name;
    status.state = String("Demo — ") + status.demo;
    Logg.printf("[demo] %c — %s\n", kDemo[idx].key, kDemo[idx].name);
}

static int8_t demoIndex(char key) {
    for (uint8_t i = 0; i < kDemoCount; i++)
        if (kDemo[i].key == key) return i;
    return -1;
}

static void tourStep(int8_t step) {
    if (step >= (int8_t)kTourCount) { step = 0; gTourLaps++; }
    gTourIdx     = step;
    gTourStepAt  = millis();
    gTourOverlay = false;
    demoSelect(demoIndex(kTour[step].key));
}

static void tourStart() {
    gTourLaps = 0;
    Logg.printf("[demo] rundtur — %u lägen i tur och ordning, x avslutar\n", kTourCount);
    tourStep(0);
}

static void demoOff() {
    gTourIdx = -1;
    if (gDemoIdx < 0) return;
    gDemoIdx = -1;
    status.demo = "";
    Leds::setSparkles(false);
    Leds::setIdle(settings.idleFx, settings.idleCycle, settings.idleSet, settings.idleDwellMin);
    Leds::setHoliday(HOLIDAY_NONE);      // loop() räknar fram dagens igen nästa varv
    Leds::unlockMode();
    // Online sätter loopen tillbaka läget själv varje varv. Portalen gör det
    // inte — där skulle listen bli stående på demons sista läge.
    if (gState == AppState::Portal) {
        Leds::setMode(gPortalRetry ? LED_PORTAL_RETRY : LED_PORTAL);
        status.state = gPortalRetry ? "WiFi svarar inte" : "Setup-läge";
    }
    Logg.println("[demo] av — normal drift igen");
}

// Två av lägena har ingen egen rörelse att titta på: uppstartssvepet är en
// engångsanimation, och stapellägena ritar bara det förlopp de matas med.
static void demoLoop() {
    if (gDemoIdx < 0) return;
    const LedMode m = kDemo[gDemoIdx].mode;

    // Rundturen i setup-läget, utan sparat WiFi, får gå tills någon stoppar
    // den: lampan har ingen match att missa och inget nät att prova igen, och
    // en provkörning ska kunna stå en hel kväll.
    if (gTourIdx >= 0 && gState == AppState::Portal && !settings.hasWifi())
        gDemoSince = millis();

    // En lampa i någons vardagsrum får inte bli stående i demoläget för att
    // ingen tryckte "Normal drift" — då missar den nästa match.
    if (millis() - gDemoSince > DEMO_TIMEOUT_MS) {
        Logg.println("[demo] tio minuter utan tangent — tillbaka till normal drift");
        demoOff();
        return;
    }

    if (gTourIdx >= 0) {
        const TourStep &st = kTour[gTourIdx];
        const uint32_t in = millis() - gTourStepAt;
        if (in >= st.seconds * 1000UL) {
            tourStep(gTourIdx + 1);
            return;
        }
        if (st.overlay && !gTourOverlay && in >= st.overlayAt * 1000UL) {
            gTourOverlay = true;
            if (st.overlay == 'g')      Leds::triggerGoal();
            else if (st.overlay == 'b') Leds::triggerGoal(0, 255);
            else if (st.overlay == 's') Leds::sigh();
        }
    }

    if (m == LED_BOOT && millis() - gDemoTick > BOOT_FILL_MS + BOOT_HOLD_MS + 600) {
        gDemoTick = millis();
        Leds::lockMode(LED_BOOT);            // spela om flödet med paus emellan
    }

    // Pausen, segerdansen och välkomstljuset tar slut; spela om dem med en stund emellan.
    if ((m == LED_INTERMISSION && millis() - gDemoTick > 70000) ||
        (m == LED_DANCE && millis() - gDemoTick > DANCE_MS + 8000) ||
        (m == LED_WELCOME && millis() - gDemoTick > WELCOME_MS + 8000)) {
        demoSelect(gDemoIdx);
        return;
    }
    // Tolvslaget: en dryg minut nedräkning och några minuter fyrverkeri, sedan
    // från början igen.
    if (kDemo[gDemoIdx].key == 't' &&
        millis() - gDemoTick > DEMO_MIDNIGHT_PRE_MS + DEMO_MIDNIGHT_POST_MS) {
        demoSelect(gDemoIdx);
        return;
    }
    // Dragkampens gräns vandrar med skottrycket.
    if (m == LED_OVERTIME) {
        MatchMood mm;
        mm.pressure = (int8_t)(sinf(millis() / 4000.0f) * 80);
        Leds::setMood(mm);
    }

    // Nedräkningen: hela matchdagen, från COUNTDOWN_S före till intåget, på
    // COUNTDOWN_DEMO_MS. Börjar om när den nått intåget.
    if (m == LED_COUNTDOWN) {
        const float f = ((millis() - gDemoTick) % COUNTDOWN_DEMO_MS) / (float)COUNTDOWN_DEMO_MS;
        Leds::setCountdown((int32_t)(COUNTDOWN_S - f * (COUNTDOWN_S - WALKON_START_S)));
    }

    if ((m == LED_WORKING || m == LED_UPDATING) && millis() - gDemoTick > 400) {
        gDemoTick = millis();
        gDemoPct  = gDemoPct >= 100 ? 0 : gDemoPct + 4;
        if (m == LED_WORKING) Leds::setWorkProgress(gDemoPct, 100);
        else                  Leds::setUpdateProgress(gDemoPct);
    }
}

// ── Segerläge ───────────────────────────────────────────────────────────────
// Fönstret ligger i NVS eftersom det räknas från när lampan fick veta om
// vinsten. SHL säger att en match är slut, inte när den tog slut, så det finns
// inget att räkna fram på nytt efter en omstart.
static bool victoryActive() {
    if (!settings.victoryUntil || !gTimeSynced) return false;
    if (time(nullptr) < (time_t)settings.victoryUntil) return true;
    settings.clearVictory();
    Logg.println("[seger] fönstret slut — tillbaka till vanlig glöd");
    return false;
}

// Tänder segerläget för en vinst vi inte firat än. Åldersgränsen finns för att
// played-games svarar med senaste matchen hur gammal den än är: utan den firar
// en lampa som startas i juli förra säsongens sista vinst.
static void maybeArmVictory(const LastResult &lr) {
    if (!lr.won || !gTimeSynced) return;
    if ((uint32_t)lr.startUtc == settings.victoryGame) return;   // redan firad

    const time_t now = time(nullptr);
    if (now - lr.startUtc > (time_t)VICTORY_MAX_GAME_AGE_S) {
        // För gammal för att fira, men märk den som avklarad ändå — annars
        // prövas samma match på nytt vid varje hämtning.
        settings.noteVictory((uint32_t)lr.startUtc, 0);
        return;
    }

    settings.noteVictory((uint32_t)lr.startUtc, (uint32_t)(now + VICTORY_DURATION_MS / 1000));
    Logg.printf("[seger] %s — firar i %lu h\n",
                  lr.summary.c_str(), VICTORY_DURATION_MS / 3600000UL);
}

// ── Gnistor ─────────────────────────────────────────────────────────────────
// Gnistorna hör ihop med matchen som kommer, inte med kalenderdygnet: de tänds
// när laget vunnit och lyser ända fram till nästa nedsläpp. Vinsten står kvar
// så länge den är det senaste som hänt — sedan tar nästa match över listen, och
// är den en förlust kommer gnistorna inte tillbaka.
static bool   gWonLast     = false;   // senast spelade matchen var en vinst
static time_t gLastGameUtc = 0;       // ...och dess nedsläpp

static bool winStillGlows() {
    if (!gWonLast || !gTimeSynced) return false;
    const time_t now = time(nullptr);

    // Nästa match har tagit vid. Vi släcker redan när matchfönstret öppnar:
    // därifrån är listen matchens, och att glittra i uppvärmningen vore att
    // fira fel match.
    if (gNext.valid && now >= gNext.startUtc - (time_t)(LIVE_WINDOW_PRE_MS / 1000))
        return false;

    // Ingen nästa match i schemat — sommaruppehåll, eller ett schema som inte
    // gick att hämta. Då är taket det enda som stänger av glittret.
    return now - gLastGameUtc <= (time_t)SPARKLE_MAX_GAME_AGE_S;
}

// Kallas både efter hämtningar och varje varv i loopen: det som släcker
// gnistorna är oftast att klockan passerat nästa nedsläpp, inte att ny data
// kommit in.
static void serviceSparkles() {
    const bool on = winStillGlows();
    if (on != Leds::sparkles())
        Logg.printf("[gnistor] %s\n",
                      on ? "på — vinsten lyser till nästa match" : "av");
    Leds::setSparkles(on);
    status.sparkles = on;
}

// Hämtar senaste resultatet och hanterar båda sakerna det styr: gnistorna
// (vinsten som står kvar) och segerläget (de närmaste timmarna efter en vinst).
static bool refreshLastResult() {
    LastResult lr;
    if (!Shl::fetchLastResult(lr)) {
        Logg.printf("[shl] resultat misslyckades: %s\n", Shl::lastError().c_str());
        return false;
    }
    gWonLast     = lr.won;
    gLastGameUtc = lr.startUtc;
    status.lastResult = lr.summary;
    serviceSparkles();
    maybeArmVictory(lr);
    return true;
}

// ── Seriella kommandon ──────────────────────────────────────────────────────
// Kortet har trasig auto-reset och kräver BOOT-knappen för att flashas. Med
// de här kommandona går det att nollställa WiFi och felsöka utan att flasha.
static void printSerialHelp() {
    Logg.println("  kommandon:  w = glöm WiFi och starta om   n = kör nätverkstest");
    Logg.println("              i = status                    r = starta om");
    Logg.println("              d = lista animationer          x = avsluta demoläget");
    Logg.println("              g = mål   b = stort mål   s = suck   (fler i listan under d)");
}

// Demoläget styrs med samma tangenter från seriemonitorn och från knapparna på
// /ljus. Falskt om tangenten inte betyder något här.
static bool demoKey(char c) {
    c = tolower(c);
    gDemoSince = millis();
    switch (c) {
        case 'x':
            demoOff();
            return true;
        case 'z':
            tourStart();
            return true;
        case 'g':
            Logg.println("[demo] MÅL!");
            Leds::triggerGoal();
            return true;
        case 'b':
            Logg.println("[demo] AVGÖRANDE MÅL!");
            Leds::triggerGoal(0, 255);
            return true;
        case 's':
            Logg.println("[demo] motståndarmål — suck");
            Leds::sigh();
            return true;
    }
    const int8_t i = demoIndex(c);
    if (i < 0) return false;
    gTourIdx = -1;                       // ett eget val avbryter rundturen
    demoSelect(i);
    return true;
}

static void handleSerialKey(char c);

// En rad som börjar med # är testriggens (src/testrigg.cpp) och samlas ihop
// till radslutet. Allt annat är de vanliga entangentskommandona, som verkar
// direkt — seriemonitorn skickar varje tangent för sig, utan radslut.
struct CmdInput {
    String   line;
    bool     inCmd = false;
    uint32_t at    = 0;
};
static CmdInput gSerialIn, gNetIn;

static void handleCommands(Stream &in, CmdInput &st) {
    while (in.available()) {
        const char c = in.read();
        if (st.inCmd) {
            if (c == '\n' || c == '\r') {
                st.inCmd = false;
                Testrigg::handleLine(st.line);
                st.line = "";
                return;                   // en rad per varv, resten nästa
            }
            if (st.line.length() < 1000) st.line += c;
            continue;
        }
        if (c == '#') {
            st.inCmd = true;
            st.line = "";
            st.at = millis();
            continue;
        }
        if (c == '\n' || c == '\r') continue;   // radslut efter en tangent över nätet
        while (in.available() && in.peek() != '#') in.read();  // resten av raden
        handleSerialKey(c);
        return;
    }
    // En halv rad som aldrig fick sitt radslut ska inte äta nästa tangent.
    if (st.inCmd && millis() - st.at > 3000) {
        st.inCmd = false;
        st.line = "";
    }
}

// Seriekabeln och, när den är på, testriggens TCP-kanal (src/netlog.cpp).
static void handleSerialCommands() {
    handleCommands(Serial, gSerialIn);
    if (Stream *net = NetLog::client()) handleCommands(*net, gNetIn);
}

static void handleSerialKey(char c) {
    switch (c) {
        case 'w': case 'W':
            Logg.println("[cmd] glömmer sparat WiFi, startar om i setup-läge");
            settings.clearWifi();
            delay(300);
            ESP.restart();
            break;

        case 'n': case 'N':
            if (WiFi.status() == WL_CONNECTED) NetCheck::run(showWorkStep);
            else Logg.println("[cmd] inte ansluten");
            break;

        case 'r': case 'R':
            Logg.println("[cmd] startar om");
            delay(200);
            ESP.restart();
            break;

        case 'i': case 'I':
            Logg.printf("[cmd] v%s  läge=%s  SSID=\"%s\"  IP=%s  heap=%u kB\n",
                          FW_VERSION, status.state.c_str(), settings.wifiSsid.c_str(),
                          WiFi.localIP().toString().c_str(), ESP.getFreeHeap() / 1024);
            Logg.printf("      LED-list:    %s, %u dioder\n",
                          Leds::stripName(settings.ledStrip), settings.ledCount);
            if (status.pushMode)
                Logg.println("      datakälla:   push från mockservern");
            else
                Logg.printf("      datakälla:   %s\n", Shl::apiBaseUrl().c_str());
            Logg.printf("      nästa match: %s\n", status.nextGame.c_str());
            Logg.printf("      senaste:     %s\n", status.lastResult.c_str());
            Logg.println(OfflineLog::summary());
            break;

        case 'd': case 'D':
            demoList();
            break;

        case '\n': case '\r': break;
        default:
            if (!demoKey(c)) printSerialHelp();
            break;
    }
}

// ─────────────────────────────────────────────────────────────────────────────
static String formatLocal(time_t utc, const char *fmt) {
    struct tm lt;
    localtime_r(&utc, &lt);
    char buf[48];
    strftime(buf, sizeof(buf), fmt, &lt);
    return String(buf);
}

// Nedsläppstid på svenska: "idag 19:00", "imorgon 19:00" eller "tis 29 sep
// 19:00". strftime har ingen svensk locale på ESP32, så namnen står här.
static String formatKickoff(time_t utc) {
    static const char *kDays[]   = {"sön", "mån", "tis", "ons", "tor", "fre", "lör"};
    static const char *kMonths[] = {"jan", "feb", "mar", "apr", "maj", "jun",
                                    "jul", "aug", "sep", "okt", "nov", "dec"};
    struct tm lt, now;
    localtime_r(&utc, &lt);
    const time_t t = time(nullptr);
    localtime_r(&t, &now);
    char hm[8];
    strftime(hm, sizeof(hm), "%H:%M", &lt);
    const int dayDiff = (lt.tm_year - now.tm_year) * 366 + (lt.tm_yday - now.tm_yday);
    String day;
    if      (lt.tm_year == now.tm_year && dayDiff == 0) day = "idag";
    else if (dayDiff == 1 || (lt.tm_year == now.tm_year + 1 && lt.tm_yday == 0 &&
                              now.tm_yday >= 364))     day = "imorgon";
    else day = String(kDays[lt.tm_wday]) + " " + String(lt.tm_mday) + " " + kMonths[lt.tm_mon];
    return day + " " + hm;
}

// 1700000000 = november 2023. Allt under betyder att klockan aldrig blivit
// satt — ESP32:n startar på epoch noll.
static bool clockIsSane() { return time(nullptr) > 1700000000; }

static void markTimeSynced() {
    gTimeSynced        = true;
    status.timeSynced  = true;
    Testrigg::mark("time");
    Logg.printf("[tid] synkad: %s\n",
                  formatLocal(time(nullptr), "%Y-%m-%d %H:%M").c_str());
}

static void syncTime() {
    configTzTime(TZ_STOCKHOLM, NTP_SERVER_1, NTP_SERVER_2);

    // Vänta max 10 s på att klockan blir rimlig — allt annat (matchfönster,
    // gnistor, segerläge) bygger på korrekt tid.
    const uint32_t deadline = millis() + 10000;
    while (!clockIsSane() && millis() < deadline) {
        delay(50);
    }

    if (clockIsSane()) {
        markTimeSynced();
    } else {
        // Inte ett slutgiltigt nej. serviceTimeSync() fortsätter pröva.
        Logg.println("[tid] NTP gick inte fram — prövar vidare i bakgrunden");
        gNextTimeRetry = millis() + TIME_RETRY_MS;
    }
}

// Klockan kan komma i efterhand, och gör den det ska lampan ta emot den.
//
// Utan det här blir tio sekunders otur permanent: syncTime() kördes bara från
// goOnline(), så en enhet som råkade starta när namnuppslaget mot pool.ntp.org
// var trögt stod utan klocka tills WiFi råkade tappa och komma tillbaka. Och
// det syns inte — lampan hämtar schema och resultat som vanligt, men
// insideLiveWindow(), victoryActive() och maybeArmVictory() är alla false för
// alltid. Matchen kommer och går utan att listen reagerar.
//
// SNTP-klienten som configTzTime() startade fortsätter fråga på egen hand, så
// oftast räcker det att titta efter igen. Vi startar ändå om den varje varv:
// gick namnuppslaget i väggen just när WiFi nyss kommit upp hjälper ingen
// väntan, bara ett nytt försök.
static void serviceTimeSync() {
    if (gTimeSynced || (int32_t)(millis() - gNextTimeRetry) < 0) return;
    gNextTimeRetry = millis() + TIME_RETRY_MS;

    if (!clockIsSane()) {
        Logg.println("[tid] klockan står stilla — ber om tiden igen");
        configTzTime(TZ_STOCKHOLM, NTP_SERVER_1, NTP_SERVER_2);
        return;
    }

    markTimeSynced();

    // Det vi hämtade utan klocka är räknat mot 1970: winStillGlows() och
    // maybeArmVictory() gav båda upp direkt. Hämta om.
    gFetchNow = true;
    Logg.println("[tid] hämtar om matchdata som räknades utan klocka");
}

// ── Datahämtning ────────────────────────────────────────────────────────────
// Ligger nedsläppet så att matchfönstret är öppet nu?
static bool insideWindowOf(time_t startUtc) {
    if (!startUtc || !gTimeSynced) return false;
    const time_t now = time(nullptr);
    return now >= startUtc - (time_t)(LIVE_WINDOW_PRE_MS / 1000) &&
           now <= startUtc + (time_t)(LIVE_WINDOW_POST_MS / 1000);
}

// Matchen vi senast öppnade fönstret för, om vi fortfarande är inne i det.
static bool rememberedLiveGame(NextGame &out) {
    if (!settings.liveUuid.length() || !settings.liveStart) return false;
    const time_t start = (time_t)settings.liveStart;
    if (!insideWindowOf(start)) return false;
    out = NextGame();
    out.valid    = true;
    out.uuid     = settings.liveUuid;
    out.startUtc = start;
    out.homeCode = settings.liveHome;
    out.awayCode = settings.liveAway;
    out.homeIsUs = out.homeCode == SHL_TEAM_CODE;
    return true;
}

static void refreshSchedule(bool showProgress) {
    gFetchNow = false;
    if (showProgress) showWorkStep(0, 2);

    const bool resultOk = refreshLastResult();
    if (resultOk) Logg.printf("[shl] senaste: %s\n", status.lastResult.c_str());
    if (showProgress) showWorkStep(1, 2);

    NextGame n;
    bool nextOk = Shl::fetchNextGame(n);

    // En pågående match har försvunnit ur upcoming-games. Har vi en sparad
    // match vars fönster fortfarande är öppet går den före.
    NextGame live;
    if (rememberedLiveGame(live) && (!nextOk || n.uuid != live.uuid)) {
        Logg.printf("[shl] återupptar pågående match %s (%s – %s)\n",
                      live.uuid.c_str(), live.homeCode.c_str(), live.awayCode.c_str());
        n = live;
        nextOk = true;
    } else if (!nextOk || !insideWindowOf(n.startUtc)) {
        // Inget sparat och inget i schemat som är i fönstret. Startade lampan
        // mitt i matchen — nyinflashad, efter en OTA eller efter strömavbrott —
        // är klubbsajtens matchlista enda stället matchen syns.
        if (Shl::fetchOngoingGame(live)) {
            Logg.printf("[shl] pågående match hittad %s (%s – %s)\n",
                          live.uuid.c_str(), live.homeCode.c_str(), live.awayCode.c_str());
            n = live;
            nextOk = true;
        }
    }
    if (nextOk) {
        // Ny match? Nollställ ställningen så att gamla mål inte trigger igen.
        if (n.uuid != gNext.uuid) { gScore = LiveScore(); resetMood(); }
        gNext = n;
        status.nextGame = n.homeCode + " – " + n.awayCode + "  " +
                          formatKickoff(n.startUtc);
        Logg.printf("[shl] nästa: %s\n", status.nextGame.c_str());
    } else {
        gNext = NextGame();
        status.nextGame = "Ingen match hittad";
        Logg.printf("[shl] schema misslyckades: %s\n", Shl::lastError().c_str());
    }
    if (showProgress) showWorkStep(2, 2);

    // Rött andetag först när ingetdera anropet gick fram. Att bara schemat är
    // tomt är normalt under sommaruppehållet och ska inte se ut som ett fel.
    gDataOk = resultOk || nextOk;

    // En enda studs hos SHL ska inte ge sex timmars rött ljus. Misslyckas
    // hämtningen provar vi igen snart, och dubblar väntan för varje miss upp
    // mot det ordinarie intervallet — så ett längre avbrott inte hamrar på API:t.
    if (gDataOk) {
        gScheduleRetryMs   = 0;
        gNextScheduleFetch = millis() + POLL_SCHEDULE_MS;
    } else {
        gScheduleRetryMs   = gScheduleRetryMs ? std::min<uint32_t>(gScheduleRetryMs * 2, POLL_SCHEDULE_MS)
                                              : SCHEDULE_RETRY_MIN_MS;
        gNextScheduleFetch = millis() + gScheduleRetryMs;
        Logg.printf("[shl] ingen kontakt — felläge, nytt försök om %lu min\n",
                      gScheduleRetryMs / 60000UL);
    }
}

// Sant när vi befinner oss i matchfönstret för nästa match.
static bool insideLiveWindow() {
    return gNext.valid && insideWindowOf(gNext.startUtc);
}

// ── Matchljus ───────────────────────────────────────────────────────────────
// Räknar fram MatchMood ur ställningen och live-strömmen, och väljer läge för
// listen under matchfönstret. Se "Matchljus" i config.h.
//
// Allt som kan avslöja något går med tv-fördröjningen. Slog stämningen om från
// hjärtslag till guldregn i samma stund som SHL rapporterade målet, vore målet
// avslöjat femton sekunder innan fyrverkeriet — och innan tv:n.

// Ställningen listen får visa, med tv-fördröjning. Går efter gScore.
struct ShownScore { uint32_t at; int ours; int theirs; };
static ShownScore gShownQueue[GOAL_QUEUE_MAX];
static uint8_t    gShownCount  = 0;
static int        gShownOurs   = 0;
static int        gShownTheirs = 0;

static float      gMoodI       = 0;      // utjämnad intensitet, 0–1
static uint32_t   gMoodAt      = 0;
static GameState  gLastShown   = GameState::Unknown;
static uint32_t   gPauseStart  = 0;

static void resetMood() {
    gShownCount = 0;
    gShownOurs = gShownTheirs = 0;
    gMoodI      = 0;
    gLastShown  = GameState::Unknown;
}

static void queueShownScore(int ours, int theirs, uint32_t delayMs) {
    if (!delayMs || gShownCount >= GOAL_QUEUE_MAX) {
        gShownOurs = ours; gShownTheirs = theirs;
        return;
    }
    gShownQueue[gShownCount++] = {millis() + delayMs, ours, theirs};
}

static void drainShownScore() {
    while (gShownCount && (int32_t)(millis() - gShownQueue[0].at) >= 0) {
        gShownOurs   = gShownQueue[0].ours;
        gShownTheirs = gShownQueue[0].theirs;
        for (uint8_t i = 1; i < gShownCount; i++) gShownQueue[i - 1] = gShownQueue[i];
        gShownCount--;
    }
}

static uint32_t tvDelayMs() { return (uint32_t)settings.goalDelayS * 1000; }

// Hur länge ett mål som just kommit ska vänta. Inställningen är hur långt
// tv-bilden ligger efter arenan, inte en extra väntan efter SHL: målet tänds
// när den tiden gått sedan målet gjordes (realWorldTime). SHL:s egen
// fördröjning dras alltså av — 30 s inställt och 22 s från SHL ger 8 s kvar,
// 45 s från SHL tänder direkt.
//
// Utan tidsstämpel för målet, utan klocka eller med en orimlig fördröjning
// (en uppspelad match är timmar gammal) väntar lampan hela inställningen från
// ankomsten, som förut. Det kan bara bli för sent, aldrig för tidigt.

static uint32_t goalDelayMs(int home, int away) {
    const uint32_t full = tvDelayMs();
    const time_t   at   = Shl::goalUtc(home, away);
    const time_t   now  = time(nullptr);
    if (!at || now < 1700000000) {
        status.shlLag = "okänd — väntade hela fördröjningen";
        return full;
    }
    const long lag = (long)(now - at);
    if (lag < -10 || lag > SHL_LAG_MAX_S) {
        status.shlLag = String(lag) + " s — orimligt, väntade hela fördröjningen";
        return full;
    }
    const long     shl  = max(0L, lag);
    const uint32_t wait = full > (uint32_t)shl * 1000 ? full - (uint32_t)shl * 1000 : 0;
    status.shlLag = String(shl) + " s efter arenan, lampan väntade " + String(wait / 1000) + " s";
    Logg.printf("[mål] SHL %ld s efter arenan, tv-fördröjning %u s → väntar %u s\n",
                  shl, (unsigned)settings.goalDelayS, (unsigned)(wait / 1000));
    return wait;
}

// Matchläget som listen får visa: det nya läget först när tv-fördröjningen
// gått ut sedan det kom, dessförinnan det förra.
static GameState shownState(const LiveInfo &li) {
    return millis() - li.stateRxMs >= tvDelayMs() ? li.state : li.prevState;
}

// Intensiteten, 0–1. Se formeln i config.h.
static float moodIntensity(const LiveInfo &li, int ours, int theirs) {
    const GameState st = shownState(li);
    if (st == GameState::Decided) return 0;     // avgjort — inget kvar att vara spänd på
    if (st == GameState::Overtime || st == GameState::Shootout || li.period >= 4)
        return MOOD_OVERTIME;
    if (st != GameState::Ongoing || !li.hasClock || li.period < 1) return 0;

    const int32_t regLeft = (3 - (int32_t)li.period) * 1200 + max(0, 1200 - (int)li.elapsedS);
    const float   tf = powf(constrain(1.0f - (float)regLeft / MOOD_RAMP_S, 0.0f, 1.0f), MOOD_CURVE);

    const int   d  = ours - theirs, ad = abs(d);
    const float close = ad == 0 ? 1.0f : ad == 1 ? 0.8f : ad == 2 ? 0.35f : 0.08f;
    const float bonus = d == 1 ? MOOD_LEAD_BONUS : d == -1 ? MOOD_TRAIL_BONUS : 0;

    float perMin, balance;
    Shl::shotPressure(perMin, balance);
    const float act  = constrain((perMin - MOOD_SHOTS_CALM) / (MOOD_SHOTS_HOT - MOOD_SHOTS_CALM), 0.0f, 1.0f);
    const float shot = MOOD_SHOT_WEIGHT * act * close * (0.3f + 0.7f * tf);

    return constrain(tf * (close + bonus) + shot, 0.0f, 1.0f);
}

// Hur mycket ett mål betydde, 0–255, räknat på ställningen efter målet.
// Övertidsmål avgör matchen och får alltid det största fyrverkeriet.
static uint8_t goalImportance(int ours, int theirs) {
    const LiveInfo &li = Shl::liveInfo();
    if (li.period >= 4 || li.state == GameState::Overtime) return 255;
    const int   d   = ours - theirs;
    float imp = 0.25f + 0.75f * moodIntensity(li, ours, theirs);
    if (li.period == 3 && (d == 0 || d == 1)) imp += 0.15f;     // kvittering eller ledning i tredje
    return (uint8_t)(constrain(imp, 0.0f, 1.0f) * 255);
}

// ── Intåget ─────────────────────────────────────────────────────────────────
// Blocken och linjen före nedsläpp, på planerad start. Se WALKON_START_S i
// config.h. Intåget slutar när matchläget ändrats sedan det började — inte bara
// när strömmen säger ongoing. Mot FBK 2026-09-26 startades matchklockan åtta
// minuter för tidigt: strömmen sa ongoing långt före intåget, och först när
// klockan gick på riktigt ändrades något.
static time_t    gWalkonGame    = 0;      // matchen intåget gäller (nedsläppet)
static bool      gWalkonArmed   = false;  // matchläget när intåget började är sparat
static bool      gWalkonDone    = false;
static GameState gWalkonState   = GameState::Unknown;
static uint8_t   gWalkonPeriod  = 0;
static uint16_t  gWalkonElapsed = 0;

static bool walkonMode(const LiveInfo &li, LedMode &out) {
    if (!gNext.valid || !gTimeSynced) return false;
    if (gWalkonGame != gNext.startUtc) {
        gWalkonGame  = gNext.startUtc;
        gWalkonArmed = gWalkonDone = false;
    }
    if (gWalkonDone) return false;

    const int32_t toStart = (int32_t)(gNext.startUtc - time(nullptr));
    if (toStart > WALKON_START_S) return false;
    if (toStart < -WALKON_MAX_AFTER_S) { gWalkonDone = true; return false; }

    if (!gWalkonArmed) {
        // Lampan startade mitt i en match som redan är igång: inget intåg.
        if (li.state != GameState::Unknown && li.hasClock && li.elapsedS > 0) {
            gWalkonDone = true;
            return false;
        }
        gWalkonArmed   = true;
        gWalkonState   = li.state;
        gWalkonPeriod  = li.period;
        gWalkonElapsed = li.elapsedS;
        Logg.printf("[intåg] %ld s före nedsläpp\n", (long)toStart);
    } else if (li.state != gWalkonState || li.period != gWalkonPeriod ||
               li.elapsedS != gWalkonElapsed) {
        gWalkonDone = true;
        Logg.printf("[intåg] nedsläpp syns, %ld s efter planerad start\n", (long)-toStart);
        return false;
    }

    out = toStart > WALKON_LINE_S ? LED_WALKON_BLOCKS : LED_WALKON_LINE;
    return true;
}

// ── Nedräkningen ────────────────────────────────────────────────────────────
// Ljusshowen på matchdagen, från COUNTDOWN_S före planerad start fram till
// intåget. Se COUNTDOWN_S i config.h. Sekunder kvar i `left`.
//
// Inne i matchfönstret gäller samma vakt som för intåget: går matchklockan
// redan är matchen igång, oavsett vad tidtabellen säger. Utanför fönstret är
// strömmens matchläge förra matchens och säger ingenting.
static bool pushActive();

static bool countdownActive(int32_t &left) {
    if (!settings.countdown || !gNext.valid || !gTimeSynced || pushActive()) return false;
    left = (int32_t)(gNext.startUtc - time(nullptr));
    if (left <= WALKON_START_S || left > COUNTDOWN_S) return false;
    if (gInLiveWindow) {
        const LiveInfo &li = Shl::liveInfo();
        if (li.hasClock && li.elapsedS > 0) return false;
    }
    return true;
}

static String countdownText(int32_t left) {
    const int32_t h = left / 3600, m = left % 3600 / 60;
    return "Matchdag — " + (h ? String(h) + " h " + String(m) + " min" : String(m) + " min") +
           " kvar till nedsläpp";
}

// Vilket läge listen ska stå i under matchfönstret, och stämningen till det.
static LedMode serviceMood() {
    drainShownScore();
    const LiveInfo &li = Shl::liveInfo();
    const GameState st = shownState(li);

    if (st == GameState::Intermission && gLastShown != GameState::Intermission)
        gPauseStart = millis();
    gLastShown = st;

    // Glid mot målet i stället för att hoppa när en klockram kommer.
    const float    target = moodIntensity(li, gShownOurs, gShownTheirs);
    const uint32_t now    = millis();
    const float    dt     = gMoodAt ? (float)(now - gMoodAt) : 0;
    gMoodAt = now;
    gMoodI += (target - gMoodI) * (1.0f - expf(-dt / MOOD_SMOOTH_MS));

    float perMin, balance;
    Shl::shotPressure(perMin, balance);

    MatchMood m;
    m.intensity    = (uint8_t)(constrain(gMoodI, 0.0f, 1.0f) * 255);
    m.lead         = (int8_t)constrain(gShownOurs - gShownTheirs, -1, 1);
    m.pressure     = (int8_t)(constrain(balance, -1.0f, 1.0f) * 100);
    // Hemmalaget till vänster, som i tv-grafiken — listens början är vänster.
    m.usAtStart    = gNext.homeIsUs;
    m.pauseStartMs = gPauseStart;
    m.pauseEstMs   = 1000UL * (li.period >= 3 ? PAUSE_OT_EST_S : PAUSE_EST_S);
    Leds::setMood(m);

    switch (st) {
        case GameState::Intermission: return LED_INTERMISSION;
        case GameState::Overtime:
        case GameState::Shootout:     return LED_OVERTIME;
        case GameState::Decided:
            // Förlust: tillbaka till vardagsglöden. Vinsten tas om hand av
            // segerdansen och segerläget. Lika betyder straffar vi inte vet
            // utgången av — played-games avgör det.
            if (gShownOurs < gShownTheirs) return LED_STANDBY;
            return LED_LIVE;
        default:                      return LED_LIVE;
    }
}

// Slutsignal och vi leder: segerdans, och segerläget tänds direkt i stället
// för att vänta på played-games. Matchens nedsläpp är identiteten, samma som
// maybeArmVictory() använder, så vinsten firas inte två gånger.
static void maybeDance() {
    if (!gNext.valid || !gTimeSynced) return;
    if (shownState(Shl::liveInfo()) != GameState::Decided) return;
    if (gShownOurs <= gShownTheirs) return;
    if ((uint32_t)gNext.startUtc == settings.victoryGame) return;
    // Låt ett köat eller pågående övertidsmål brinna klart först.
    if (Leds::mode() == LED_GOAL || Leds::pendingGoals()) return;

    settings.noteVictory((uint32_t)gNext.startUtc,
                         (uint32_t)(time(nullptr) + VICTORY_DURATION_MS / 1000));
    Logg.printf("[seger] slutsignal %d–%d — segerdans, sedan firar i %lu h\n",
                  gShownOurs, gShownTheirs, VICTORY_DURATION_MS / 3600000UL);
    Leds::dance();
}

// Segerdansen i en uppspelad match. Samma villkor som maybeDance(), men
// ingenting sparas: en gammal vinst ska inte tända segerläget på riktigt.
static void maybeReplayDance() {
    if (gReplayDanced || shownState(Shl::liveInfo()) != GameState::Decided) return;
    if (gShownOurs <= gShownTheirs) return;
    if (Leds::mode() == LED_GOAL || Leds::pendingGoals()) return;
    gReplayDanced = true;
    Logg.printf("[uppspelning] slutsignal %d–%d — segerdans, sparas inte\n",
                  gShownOurs, gShownTheirs);
    Leds::dance();
}

// ── Lampläge ────────────────────────────────────────────────────────────────
// Ska listen lysa just nu? Allt annat — hämtningar, live-strömmen, segerläget —
// går som vanligt oavsett, så att lampan är i fas den dag läget ändras.
//
// "Bara match" tänds matchLeadMin före nedsläpp och släcks vid slutsignalen,
// med tv-fördröjning som allt annat. Ett mål eller en segerdans som redan
// brinner får brinna klart. Syns slutsignalen aldrig stänger matchfönstret.
// ── Helgljus ────────────────────────────────────────────────────────────────
// Julafton och juldagen hela dygnet, nyår från NEWYEAR_FROM_H på nyårsafton
// till NEWYEAR_UNTIL_H på nyårsdagen, lokal tid. Räknas om varje varv; lampan
// har ingen kalender, bara klockan.
static Holiday gHolidayNow = HOLIDAY_NONE;
static int32_t gNyMs       = 0;          // nyår: ms i förhållande till tolvslaget

static Holiday holidayNow(int32_t &msFromMidnight) {
    msFromMidnight = 0;
    // Testriggens bildrutor ska bli desamma vilken dag natten än kör.
    if (!settings.holidays || !gTimeSynced || Testrigg::testMode()) return HOLIDAY_NONE;
    struct timeval tv;
    gettimeofday(&tv, nullptr);
    struct tm lt;
    localtime_r(&tv.tv_sec, &lt);
    const int mon = lt.tm_mon + 1, day = lt.tm_mday;
    if (mon == 12 && day == 24) return HOLIDAY_XMAS_EVE;
    if (mon == 12 && day == 25) return HOLIDAY_XMAS_DAY;
    const bool eve     = mon == 12 && day == 31 && lt.tm_hour >= NEWYEAR_FROM_H;
    const bool morning = mon == 1 && day == 1 && lt.tm_hour < NEWYEAR_UNTIL_H;
    if (!eve && !morning) return HOLIDAY_NONE;
    // Sekunder in på dygnet i stället för mktime(): ingen sommartid att ta
    // hänsyn till i december, och millisekunderna följer med till tio slagen.
    const int32_t sod = lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec;
    msFromMidnight = (eve ? sod - 86400 : sod) * 1000 + (int32_t)(tv.tv_usec / 1000);
    return HOLIDAY_NEW_YEAR;
}

// Nedräkningen och fyrverkeriet, då även "Bara match" tänds.
static bool midnightShow() {
    return gHolidayNow == HOLIDAY_NEW_YEAR && gNyMs >= -(int32_t)NEWYEAR_SHOW_PRE_S * 1000 &&
           gNyMs < (int32_t)(NEWYEAR_FIREWORKS_S + 20) * 1000;
}

static bool lampAwake() {
    if (settings.lampMode == LAMP_ALWAYS) return true;
    if (settings.lampMode == LAMP_OFF)    return false;
    if (midnightShow() && Leds::mode() == LED_STANDBY) return true;

    const LedMode m = Leds::mode();
    if (m == LED_GOAL || m == LED_DANCE || Leds::pendingGoals()) return true;
    if (gInLiveWindow) return shownState(Shl::liveInfo()) != GameState::Decided;

    if (!gNext.valid || !gTimeSynced) return false;
    const time_t now = time(nullptr);
    return now >= gNext.startUtc - (time_t)settings.matchLeadMin * 60 && now < gNext.startUtc;
}

static const char *moodStateText(LedMode m) {
    switch (m) {
        case LED_INTERMISSION: return "Paus";
        case LED_OVERTIME:     return "Övertid";
        case LED_STANDBY:      return "Matchen slut";
        case LED_WALKON_BLOCKS:
        case LED_WALKON_LINE:  return "Intåg";
        case LED_COUNTDOWN:    return "Matchdag — nedräkning";
        default:               return "Match pågår";
    }
}

// Jämför ny ställning mot den gamla och fyrar av vid mål.
static void applyScore(const LiveScore &fresh) {
    if (!fresh.valid || fresh.home < 0 || fresh.away < 0) return;

    status.liveScore = gNext.homeCode + " " + String(fresh.home) + " – " +
                       String(fresh.away) + " " + gNext.awayCode;

    if (!gScore.valid) {          // första avläsningen: bara kalibrera
        gScore = fresh;
        // Efter en omstart mitt i matchen: ställningen vi redan firat går före
        // en äldre från en server som släpar. Annars tänds samma mål igen.
        if (settings.liveUuid == gNext.uuid && settings.liveScoreHome >= 0) {
            gScore.home = max(gScore.home, (int)settings.liveScoreHome);
            gScore.away = max(gScore.away, (int)settings.liveScoreAway);
        }
        settings.noteLiveScore(gScore.home, gScore.away);
        queueShownScore(gNext.homeIsUs ? gScore.home : gScore.away,
                        gNext.homeIsUs ? gScore.away : gScore.home, 0);
        return;
    }

    const int dHome = fresh.home - gScore.home;
    const int dAway = fresh.away - gScore.away;
    // Ställningen får inte backa. SHL:s servrar ligger olika långt efter, och
    // efter ett serverbyte kan en äldre ställning komma. Sänktes gScore då,
    // tändes samma mål en gång till när servern kom ikapp. Priset: ett bortdömt
    // mål som sedan görs om igen missas.
    gScore.home = max(gScore.home, fresh.home);
    gScore.away = max(gScore.away, fresh.away);
    status.liveScore = gNext.homeCode + " " + String(gScore.home) + " – " +
                       String(gScore.away) + " " + gNext.awayCode;
    if (settings.liveUuid == gNext.uuid) settings.noteLiveScore(gScore.home, gScore.away);

    if (dHome <= 0 && dAway <= 0) return;   // rättelse eller oförändrat

    const int ourGoals   = gNext.homeIsUs ? dHome : dAway;
    const int theirGoals = gNext.homeIsUs ? dAway : dHome;

    // Tv-bilden ligger efter live-datan. Utan fördröjning tänder lampan målet
    // för alla i rummet innan det syns på skärmen.
    const uint32_t delayMs = goalDelayMs(gScore.home, gScore.away);

    const int ours   = gNext.homeIsUs ? gScore.home : gScore.away;
    const int theirs = gNext.homeIsUs ? gScore.away : gScore.home;
    queueShownScore(ours, theirs, delayMs);

    // En reaktion per mål, och båda lagens i samma avläsning. Pollningen kan
    // missa en hel ställning — VLH–IFB 2026-11-19 gick 2–0 → 3–1 i en enda
    // poll — och då ska både målet och sucken med. Sucken väntar själv tills
    // fyrverkeriet tagit slut (Leds::sigh). Deltan räknas mot den högsta
    // ställningen hittills, så en rättelse eller omsändning ger inga nya.
    if (ourGoals > 0) {
        const uint8_t imp = goalImportance(ours, theirs);
        Logg.printf("[MÅL] Björklöven! %d–%d, vikt %u%s%s\n", fresh.home, fresh.away, imp,
                      ourGoals > 1 ? "  (flera mål på en gång)" : "",
                      delayMs ? "  (väntar på tv)" : "");
        for (int i = 0; i < ourGoals; i++) Leds::triggerGoal(delayMs, imp);
    }
    if (theirGoals > 0) {
        Logg.printf("[mål] motståndaren. %d–%d%s%s\n", fresh.home, fresh.away,
                      theirGoals > 1 ? "  (flera mål på en gång)" : "",
                      delayMs ? "  (suck väntar på tv)" : "");
        for (int i = 0; i < theirGoals; i++) Leds::sigh(delayMs);
    }
}

static void serviceLive() {
    const bool inWindow = insideLiveWindow();

    if (inWindow != gInLiveWindow) {
        gInLiveWindow = inWindow;
        status.inWindow = gInLiveWindow;
        if (inWindow) {
            Logg.println("[live] matchfönster öppet — kopplar upp mot live-strömmen");
            settings.noteLiveGame(gNext.uuid, (uint32_t)gNext.startUtc,
                                  gNext.homeCode, gNext.awayCode);
            Shl::sseStart(gNext.uuid, gNext.startUtc);
            gNextLivePoll   = millis();
            // Tidsstämpeln kan vara månader gammal efter sommaruppehållet, och
            // då ser den ut att ligga i framtiden. Se gFetchNow.
            gNextResultPoll = millis();
        } else {
            Logg.println("[live] matchfönster stängt");
            Shl::sseStop();
            gScore = LiveScore();
            resetMood();
            status.liveScore = "—";
            status.shlLag    = "—";
            // Ett mål som fortfarande väntar på tv-fördröjningen när fönstret
            // stänger hör inte hemma i nästa match.
            Leds::clearPendingGoals();
            // Kolla resultatet strax efter matchen: både gnistorna och nästa
            // match ska vara rätt så fort slutsignalen gått.
            gNextScheduleFetch = millis() + 60000;
        }
    }

    if (!inWindow) return;

    LiveScore fresh;
    if (Shl::ssePump(fresh)) applyScore(fresh);

    // Reservpollning ifall SSE-strömmen är tyst eller formatet ändrats.
    if ((int32_t)(millis() - gNextLivePoll) >= 0) {
        gNextLivePoll = millis() + POLL_LIVE_FALLBACK_MS;
        LiveScore polled;
        if (Shl::pollLiveScore(gNext.uuid, polled)) applyScore(polled);
    }

    status.sseLive = Shl::sseConnected();
    if (status.sseLive) Testrigg::mark("sse");

    maybeDance();

    // Nära slutsignalen: fråga played-games ofta, så segerläget tänds i
    // anslutning till matchen och inte vid nästa sexttimmarshämtning. Först
    // efter VICTORY_POLL_AFTER_MS — dessförinnan spelas det fortfarande.
    if (gNext.valid && gTimeSynced && !victoryActive() &&
        time(nullptr) >= gNext.startUtc + (time_t)(VICTORY_POLL_AFTER_MS / 1000) &&
        (int32_t)(millis() - gNextResultPoll) >= 0) {
        gNextResultPoll = millis() + VICTORY_POLL_MS;
        refreshLastResult();
    }
}

// ── Push från mockservern ───────────────────────────────────────────────────
// Så länge leasen lever hämtar lampan ingenting själv — matchläget kommer
// utifrån. Se PUSH_LEASE_MS i config.h.
static bool pushActive() {
    // Felsökningsläget av mitt i en lease avslutar push-läget direkt — alla tre
    // ställena i loopen frågar härigenom, så ingen väg tillbaka missas.
    const bool gate = settings.debugPush;
    return gate && gPushUntil != 0 &&
           (int32_t)(millis() - gPushUntil) < 0;
}

static void applyPush(const PushState &p) {
    if (!pushActive()) {
        Logg.println("[push] mockservern styr — egen hämtning pausad");
        Shl::sseStop();
        status.sseLive = false;
        gScore = LiveScore();          // ny källa: kalibrera om innan mål räknas
        gPushReplay   = false;
        gReplayDanced = false;
        resetMood();
    }
    gPushUntil      = millis() + PUSH_LEASE_MS;
    status.pushMode = true;
    gDataOk         = true;

    if (p.hasNext) {
        // Byte av lag räknas som ny match — annars ser en omställd ställning
        // ut som ett mål.
        if (p.homeCode != gNext.homeCode || p.awayCode != gNext.awayCode) {
            gScore = LiveScore();
            Shl::resetLive();
            resetMood();
            gReplayDanced = false;
        }
        gNext.valid     = true;
        gNext.homeCode  = p.homeCode;
        gNext.awayCode  = p.awayCode;
        gNext.homeIsUs  = p.homeIsUs;
        status.nextGame = p.nextText.length() ? p.nextText
                                              : p.homeCode + " – " + p.awayCode;
    }

    if (p.hasLast) {
        // Mockservern äger gnistorna medan pushen lever — den bestämmer själv
        // om vinsten fortfarande står kvar.
        status.sparkles   = p.wonLast;
        status.lastResult = p.lastResult;
        Leds::setSparkles(p.wonLast);
    }

    if (gInLiveWindow != p.live) {
        gInLiveWindow = p.live;
        status.inWindow = gInLiveWindow;
        Logg.printf("[push] matchfönster %s\n", p.live ? "öppet" : "stängt");
        if (!p.live) {
            gScore = LiveScore();
            status.liveScore = "—";
            Shl::resetLive();
            resetMood();
            gReplayDanced = false;
            Leds::clearPendingGoals();
        }
    }

    if (p.live && p.hasScore) {
        LiveScore fresh;
        fresh.valid = true;
        fresh.home  = p.home;
        fresh.away  = p.away;
        applyScore(fresh);             // härifrån triggas målfyrverkeriet
    }

    // Uppspelning: ramarna går genom samma tolkning som strömmens, och varje
    // ställning genom samma applyScore() — omsändningar och allt. Varje push
    // avgör själv: uppspelningen skickar frames även i hjärtslagen, och tar
    // mockservern över igen ska listen tillbaka till vanlig push.
    gPushReplay = p.hasFrames;
    if (p.hasFrames) {
        JsonDocument doc;
        if (const DeserializationError err = deserializeJson(doc, p.frames)) {
            Logg.printf("[uppspelning] ramarna gick inte att tolka: %s\n", err.c_str());
            return;
        }
        for (JsonVariantConst f : doc.as<JsonArrayConst>()) {
            LiveScore fresh;
            if (Shl::injectFrame(f, fresh) && p.live) applyScore(fresh);
        }
    }
}

// Tystnar mockservern tar lampan över igen istället för att frysa fast i ett
// påhittat matchläge.
static void endPushMode() {
    Logg.println("[push] tyst för länge — tillbaka till egen hämtning");
    status.pushMode    = false;
    gPushUntil         = 0;
    gInLiveWindow = false;
    status.inWindow = gInLiveWindow;
    gScore             = LiveScore();
    status.liveScore   = "—";
    gNext              = NextGame();
    gFetchNow          = true;
    gPushReplay        = false;
    Shl::resetLive();
    resetMood();
    Leds::clearPendingGoals();
}

// ── WiFi ────────────────────────────────────────────────────────────────────
static bool gWifiFaked = false;       // ansluter till testriggens döda nät

static void beginConnect(bool portalRetry = false) {
    Testrigg::mark("wifi_start");
    Logg.printf("[wifi] ansluter till \"%s\"\n", settings.wifiSsid.c_str());
    Portal::stop();

    // Släck innan radion går igång. Uppstartsflödet lämnar hela listen tänd, och
    // den lasten plus WiFi:s första TX-burst tog enheten under brownout-gränsen.
    // Det jagande ljuset bygger upp sig från svart igen direkt efteråt.
    Leds::setMode(LED_CONNECTING);
    Leds::blank();

    WiFi.persistent(false);
    WiFi.mode(WIFI_STA);
    WiFi.setSleep(false);            // WiFi-sleep ger hack i LED-timingen
    WiFi.setHostname(DEVICE_HOSTNAME);
    // Testriggens "#wifi drop": anslut till ett nät som inte finns, precis som
    // när routern är borta. Loopen byter till det riktiga när tiden gått ut.
    gWifiFaked = Testrigg::wifiHeld();
    OfflineLog::beginConnect(settings.wifiSsid, portalRetry);
    if (gWifiFaked) WiFi.begin(Testrigg::kDeadSsid, "testrigg");
    else            WiFi.begin(settings.wifiSsid.c_str(), settings.wifiPass.c_str());

    gConnectStarted = millis();
    gState = AppState::Connecting;
    status.state = "Ansluter";
}

// credentialsFailed skiljer de två fallen åt, både i loggen och på listen:
//   false → inget WiFi sparat, användaren ska ansluta till vårt nät  (grönt)
//   true  → sparat WiFi men det svarar inte                          (rött)
static void enterPortal(bool credentialsFailed) {
    Logg.printf("[wifi] %s — startar portalen\n",
                  credentialsFailed ? "sparat WiFi svarar inte"
                                    : "inget WiFi sparat");

    // Samma skäl som i beginConnect(): softAP() startar radion, och listen står
    // kvar fulltänd från uppstartsflödet när den gör det.
    gPortalRetry = credentialsFailed;
    if (credentialsFailed) OfflineLog::noteSetup();
    // Den som packar upp lampan får segerdansen först, sedan den gröna pulsen.
    // Vid strömpåslag och efter "Glöm WiFi", men inte efter en krasch eller ett
    // spänningsfall, och inte förrän montören valt list: dessförinnan är det
    // listprovet som ska synas. Nätet är öppet hela tiden. Dansen tonas in från
    // svart, så lasten är låg när radion startar.
    const esp_reset_reason_t why = esp_reset_reason();
    const bool welcome = !credentialsFailed && settings.ledStrip != LED_STRIP_UNSET &&
                         (why == ESP_RST_POWERON || why == ESP_RST_SW);
    Leds::setMode(credentialsFailed ? LED_PORTAL_RETRY : welcome ? LED_WELCOME : LED_PORTAL);
    Leds::blank();

    Portal::startAccessPoint();
    gPortalSince = millis();
    gState = AppState::Portal;
    status.state = credentialsFailed ? "WiFi svarar inte" : "Setup-läge";
}

static void goOnline() {
    OfflineLog::noteOnline();
    Testrigg::mark("wifi");
    Logg.printf("[wifi] ansluten, IP %s\n", WiFi.localIP().toString().c_str());
    gWifiEverUp = true;               // halva friskkriteriet, se B5

    syncTime();

    // Nätverksdiagnostiken körs inte här längre. Den tog ~5 s vid varje start
    // (gateway:80 är stängd på många IoT-nät och väntar ut sina 3 s), och under
    // tiden stod loopen still: inga seriekommandon, ingen webbsida, ingen
    // hämtning. Den behövs bara när något faktiskt är fel, så den väntar på
    // första hämtningen och körs om den misslyckas. 'n' och /debug kör den
    // när som helst.
    gNetCheckOnFail = true;

    if (MDNS.begin(DEVICE_HOSTNAME)) MDNS.addService("http", "tcp", 80);
    Portal::startStationServer();

    gState = AppState::Online;
    Leds::setMode(LED_STANDBY);
    status.state = "Standby";

    gFetchNow          = true;                    // hämta direkt
    gFirstFetchPending = true;                    // ...och visa förlopp medan den går
    Updater::scheduleCheckIn(60000);              // men vänta lite med OTA-kollen
    Testrigg::mark("online");
}

// ── Omstartsorsak ───────────────────────────────────────────────────────────
// En lampa som startar om i någons vardagsrum ger annars ingenting att gå på.
// Utan seriekabel gick det inte att skilja en brownout från en krasch, och det
// är precis den skillnaden man behöver när matningen misstänks.
//
// Obs att en brownout på ESP32 syns som SW_CPU_RESET i ROM-loggen — avbrottet
// skriver ut sin varning och gör en mjuk omstart. ESP-IDF lämnar dock en hint
// efter sig, så esp_reset_reason() svarar ändå ESP_RST_BROWNOUT.
// Överlever en mjuk omstart men inte ett strömavbrott: sätts precis före den
// nattliga omstarten, så att statussidan kan säga vilken omstart från koden
// det var. Läses och nollas i setup().
// ── Brownoutgränsen ─────────────────────────────────────────────────────────
// Höjs till BROWNOUT_LEVEL (config.h) först av allt i setup(). Bootloadern och
// den första tredjedels sekunden går fortfarande på kärnans nivå 0.
//
// Skyddet mot en startloop: en nätdel som sjunker under den nya gränsen vid
// varje WiFi-sändning skulle annars ge en lampa som aldrig kommer upp. Efter
// tre brownoutomstarter i rad behålls nivå 0 den starten. Räknaren ligger i
// RTC-minnet, som överlever en brownout men inte ett strömavbrott.
#define BOD_MARK 0x424F4400u                          // "BOD" + antal i rad
static RTC_NOINIT_ATTR uint32_t rtcBodRun;

static uint8_t raiseBrownoutLevel() {
    uint32_t run = 0;
    if (esp_reset_reason() == ESP_RST_BROWNOUT && (rtcBodRun & 0xFFFFFF00u) == BOD_MARK)
        run = (rtcBodRun & 0xFF) + 1;
    else if (esp_reset_reason() == ESP_RST_BROWNOUT)
        run = 1;
    rtcBodRun = BOD_MARK | std::min<uint32_t>(run, 255);
    if (run >= 3) return 0;
    REG_SET_FIELD(RTC_CNTL_BROWN_OUT_REG, RTC_CNTL_DBROWN_OUT_THRES, BROWNOUT_LEVEL);
    return BROWNOUT_LEVEL;
}

#define NIGHTLY_MARK 0x4E415454u                      // "NATT"
static RTC_NOINIT_ATTR uint32_t rtcNightlyMark;
static bool gNightlyBoot = false;

static const char *resetReasonText() {
    switch (esp_reset_reason()) {
        case ESP_RST_POWERON:   return "strömpåslag";
        case ESP_RST_SW:        return gNightlyBoot ? "nattlig omstart" : "omstart från koden";
        case ESP_RST_BROWNOUT:  return "BROWNOUT — matningen sviktade";
        case ESP_RST_PANIC:     return "KRASCH — undantag i koden";
        case ESP_RST_INT_WDT:   return "WATCHDOG — avbrott blockerat";
        case ESP_RST_TASK_WDT:  return "WATCHDOG — task svarade inte";
        case ESP_RST_WDT:       return "WATCHDOG";
        case ESP_RST_EXT:       return "extern reset";
        case ESP_RST_DEEPSLEEP: return "uppvaknad ur djupsömn";
        default:                return "okänd";
    }
}

// Allt utom ett rent strömpåslag eller en omstart vi bad om själva är värt att
// lyfta fram på statussidan.
static bool resetWasAbnormal() {
    const esp_reset_reason_t r = esp_reset_reason();
    return r != ESP_RST_POWERON && r != ESP_RST_SW;
}

// ── OTA-validering ──────────────────────────────────────────────────────────
// Läser av vad bootloadern gjorde med oss vid start.
static void checkRollbackState() {
    const esp_partition_t *running = esp_ota_get_running_partition();
    esp_ota_img_states_t   st;

    if (esp_ota_get_state_partition(running, &st) == ESP_OK &&
        st == ESP_OTA_IMG_PENDING_VERIFY) {
        gOtaOnTrial = true;
        Logg.printf("[ota] ny firmware på prov — kvitteras när WiFi varit uppe "
                      "och %lu min gått\n", OTA_VALIDATE_AFTER_MS / 60000UL);
        return;                       // otaPendingVersion namnger den vi provar
    }

    if (!settings.otaPendingVersion.length()) return;

    if (settings.otaPendingVersion == FW_VERSION) {
        // Vi kör den och den är redan kvitterad. Städa bokföringen.
        settings.clearOtaPending();
        return;
    }

    // Vi kör något annat än det som installerades. Innan det tolkas som en
    // rollback: fanns det verkligen en partition som bootloadern dömde ut?
    // Utan den kontrollen skulle en vanlig USB-flash mitt i ett pågående prov
    // se likadan ut, och versionen svartlistas helt i onödan.
    if (esp_ota_get_last_invalid_partition() == nullptr) {
        Logg.printf("[ota] %s ersattes utan rollback (USB-flash?) — glömmer den\n",
                      settings.otaPendingVersion.c_str());
        settings.clearOtaPending();
        return;
    }

    Logg.printf("[ota] %s rullades tillbaka av bootloadern — kör %s igen\n",
                  settings.otaPendingVersion.c_str(), FW_VERSION);
    Telemetry::event("ota_rollback", settings.otaPendingVersion);
    settings.noteOtaRollback(settings.otaPendingVersion);
}

// Kvitterar, eller startar om så att bootloadern får rulla tillbaka.
static void serviceOtaValidation() {
    if (!gOtaOnTrial) return;

    const bool healthy = gWifiEverUp && millis() >= OTA_VALIDATE_AFTER_MS;
    const bool expired = millis() >= OTA_VALIDATE_DEADLINE_MS;

    // Har någon medvetet glömt WiFi står lampan och väntar på en människa. Det
    // är inte firmwarens fel, och att rulla tillbaka en frisk version för det
    // vore fel svar.
    if (healthy || (expired && !settings.hasWifi())) {
        if (esp_ota_mark_app_valid_cancel_rollback() != ESP_OK) return;
        gOtaOnTrial       = false;
        status.otaOnTrial = false;
        settings.clearOtaPending();
        Telemetry::event("ota_ok", FW_VERSION);
        Testrigg::mark("ota_valid");
        Logg.println(healthy ? "[ota] kvitterad som frisk — rollback avblåst"
                               : "[ota] inget WiFi konfigurerat — kvitterar ändå");
        return;
    }

    if (!expired) return;

    Logg.println("[ota] blev aldrig frisk — startar om så bootloadern kan "
                   "rulla tillbaka");
    delay(200);
    ESP.restart();
}

// ── Nattlig omstart ─────────────────────────────────────────────────────────
// En gång per natt, så att en lampa som stått i veckor börjar om med ren heap
// och färska anslutningar. Se NIGHTLY_* i config.h.

// Lampans egen minut efter midnatt, NIGHTLY_START_MIN till NIGHTLY_END_MIN − 1.
// MAC-adressen blandas först: lampor från samma tillverkningsomgång har nästan
// samma adress, och rest direkt på den låga delen hade samlat dem på ett fåtal
// minuter.
static uint16_t nightlyMinute() {
    uint64_t x = ESP.getEfuseMac();
    x ^= x >> 33;  x *= 0xff51afd7ed558ccdULL;
    x ^= x >> 33;  x *= 0xc4ceb9fe1a85ec53ULL;
    x ^= x >> 33;
    return NIGHTLY_START_MIN + (uint16_t)(x % (NIGHTLY_END_MIN - NIGHTLY_START_MIN));
}

static void serviceNightlyRestart() {
    if (!gTimeSynced || millis() < NIGHTLY_MIN_UPTIME_MS) return;
    // Aldrig mitt i en match, och aldrig medan en ny firmware är på prov — en
    // omstart innan den kvitterats får bootloadern att rulla tillbaka den.
    if (gInLiveWindow || pushActive() || gOtaOnTrial) return;
    if (Leds::mode() == LED_GOAL || Leds::mode() == LED_DANCE ||
        Leds::mode() == LED_UPDATING || Leds::pendingGoals()) return;

    const time_t t = time(nullptr);
    struct tm lt;
    localtime_r(&t, &lt);
    const int min = lt.tm_hour * 60 + lt.tm_min;
    if (min < nightlyMinute() || min >= NIGHTLY_END_MIN) return;

    Logg.printf("[natt] nattlig omstart, %02d:%02d (upptid %lu h)\n", lt.tm_hour,
                  lt.tm_min, (unsigned long)(millis() / 3600000UL));
    Shl::sseStop();
    rtcNightlyMark = NIGHTLY_MARK;
    delay(200);
    ESP.restart();
}

// ── Den gemensamma koden ────────────────────────────────────────────────────
// SHL-datan, uppdateringarna, nätverkskollen, driftstatistiken och WiFi-loggen
// ligger i lovglod-core, som Hejaklack också bygger på. Här får den veta att
// den sitter i en lampa.

// -1 = installationen gav upp.
static void onOtaProgress(int pct) {
    if (pct < 0) Leds::setMode(LED_STANDBY);
    else         Leds::setUpdateProgress((uint8_t)pct);
}

// Lampans egna fält i den utökade rapporten.
static void statsFields(JsonObject r) {
    r["ledStack"]  = Leds::stackFree();
    r["strip"]     = Leds::stripName(settings.ledStrip);
    r["leds"]      = settings.ledCount;
    r["bright"]    = settings.brightness;
    r["mode"]      = (uint8_t)settings.lampMode;
    r["goalDelay"] = settings.goalDelayS;
    r["idleFx"]    = (uint8_t)settings.idleFx;
    r["idleCycle"] = settings.idleCycle;
}

static void beginCore() {
    LovGlodCore::Product p = {};
    p.title        = "LövGlöd";
    p.hostname     = DEVICE_HOSTNAME;
    p.apPrefix     = AP_SSID_PREFIX;
    p.userAgent    = "LovGlod/" FW_VERSION;
    p.version      = FW_VERSION;
    p.otaPublicKey = OTA_PUBLIC_KEY_PEM;
    p.otaAsset     = OTA_ASSET_NAME;
    p.otaManifest  = OTA_MANIFEST_NAME;
    p.statsHost    = TELEMETRY_HOST[0] ? TELEMETRY_HOST : nullptr;
    p.statsKey     = TELEMETRY_KEY;
    p.statsProduct = "lovglod";
    LovGlodCore::Hooks h = {};
    h.otaProgress = onOtaProgress;
    h.flashBegin  = Leds::flashBegin;
    h.flashEnd    = Leds::flashEnd;
    h.statsFields = statsFields;
    h.statsSent   = Testrigg::noteTelemetry;
    LovGlodCore::begin(p, h, settings, Logg);
}

// ─────────────────────────────────────────────────────────────────────────────
void setup() {
    const uint8_t bod = raiseBrownoutLevel();
    // Testriggens #pixels-rad är upp till ~920 tecken, och loopen kan stå i
    // ett TLS-handslag i en sekund. Kärnans 256 byte räcker inte till det.
    Serial.setRxBufferSize(1024);
    Serial.begin(115200);
    NetLog::begin();
    delay(200);
    Testrigg::begin(esp_reset_reason() == ESP_RST_POWERON);
    Testrigg::mark("setup");
    Logg.println("\n\n== LövGlöd v" FW_VERSION " ==");
    printSerialHelp();

    gNightlyBoot   = esp_reset_reason() == ESP_RST_SW && rtcNightlyMark == NIGHTLY_MARK;
    rtcNightlyMark = 0;
    status.resetReason   = resetReasonText();
    {
        char hm[6];
        const uint16_t nm = nightlyMinute();
        snprintf(hm, sizeof(hm), "%02u:%02u", nm / 60, nm % 60);
        status.nightlyAt = hm;
    }
    status.resetAbnormal = resetWasAbnormal();
    Logg.printf("[boot] föregående omstart: %s\n", status.resetReason.c_str());
    Vakthund::begin(esp_reset_reason() == ESP_RST_TASK_WDT);
    if (Vakthund::last().length())
        Logg.printf("[boot] vakthunden: %s\n", Vakthund::last().c_str());
    status.brownoutLevel = bod;
    if (bod == BROWNOUT_LEVEL)
        Logg.printf("[boot] brownoutgräns nivå %u\n", bod);
    else
        Logg.printf("[boot] tre brownouts i rad — brownoutgränsen kvar på nivå %u\n", bod);

    settings.load();
    beginCore();
    settings.noteBoot(esp_reset_reason() == ESP_RST_POWERON, status.resetAbnormal);
    OfflineLog::begin(settings.bootCount, esp_reset_reason(), gNightlyBoot);
    Logg.printf("[boot] start nr %lu, %lu onormala omstarter sedan strömpåslag\n",
                  (unsigned long)settings.bootCount, (unsigned long)settings.abnormalBoots);
    Logg.printf("[boot] lampans kod: %s\n", settings.supportCode().c_str());
    Telemetry::event("boot");
    Telemetry::checkCrashedInSend();
    checkRollbackState();
    status.otaOnTrial = gOtaOnTrial;
    Leds::begin(settings.ledStrip, settings.ledCount);
    Leds::setBrightness(settings.brightness);
    Leds::setIdle(settings.idleFx, settings.idleCycle, settings.idleSet, settings.idleDwellMin);
    // En släckt lampa startar släckt. Uppstartsflödet syns ändå när någon
    // kopplat in den — men inte när den startar om av sig själv (OTA mitt i
    // natten), då ska den förbli mörk.
    Leds::setDark(settings.lampMode != LAMP_ALWAYS, /*instant=*/true);
    Leds::setShowSetup(esp_reset_reason() != ESP_RST_SW);
    Leds::setMode(LED_BOOT);

    // Kort uppstartsflöde så man ser att listen lever. Rendertasken ritar
    // svepet; här väntar vi bara ut det innan nätet tar över.
    VAKT_AT("setup:leds");
    Leds::start();
    Testrigg::mark("leds");
    delay(BOOT_FILL_MS + BOOT_HOLD_MS);

    VAKT_AT("setup:wifi");
    if (settings.hasWifi()) beginConnect();
    else                    enterPortal(false);
}

void loop() {
    VAKT_AT("portal");
    Portal::loop();
    VAKT_AT("ota-validering");
    serviceOtaValidation();
    VAKT_AT("netlog");
    NetLog::loop();
    VAKT_AT("seriell");
    handleSerialCommands();
    VAKT_AT("testrigg");
    Testrigg::loop();
    VAKT_AT("loop");
    if (Portal::demoPending()) demoKey(Portal::takeDemo());
    demoLoop();

    // Demoläget äger listen helt — inga hämtningar, inga lägesbyten bakom ryggen.
    // Utom när någon sparar sitt WiFi i portalen mitt i en provkörning: då är
    // det anslutningen hen väntar på.
    if (gDemoIdx >= 0) {
        if (gState == AppState::Portal && Portal::credentialsSubmitted()) demoOff();
        else {
            OfflineLog::loop(gInLiveWindow || insideLiveWindow());
            return;
        }
    }

    switch (gState) {
        case AppState::Connecting:
            VAKT_AT("ansluter");
            if (gWifiFaked && !Testrigg::wifiHeld()) {
                // "Routern" är tillbaka. Byt nät utan att börja om tidsgränsen.
                gWifiFaked = false;
                WiFi.disconnect(false, false);
                OfflineLog::beginConnect(settings.wifiSsid, false);
                WiFi.begin(settings.wifiSsid.c_str(), settings.wifiPass.c_str());
            }
            if (WiFi.status() == WL_CONNECTED) {
                goOnline();
            } else if (millis() - gConnectStarted > WIFI_CONNECT_TIMEOUT_MS) {
                OfflineLog::connectTimedOut();
                WiFi.disconnect(true);
                // Vi kom hit med sparade uppgifter som inte gick igenom.
                enterPortal(true);
            }
            break;

        case AppState::Portal:
            // Nya uppgifter sparade → prova dem direkt.
            if (Portal::credentialsSubmitted()) {
                delay(400);                    // låt kvittenssidan nå webbläsaren
                beginConnect();
            }
            // Annars: prova sparade uppgifter igen med jämna mellanrum. Routern
            // kan ha varit nere när lampan startade.
            else if (settings.hasWifi() && millis() - gPortalSince > PORTAL_RETRY_MS) {
                beginConnect(gPortalRetry);
            }
            break;

        case AppState::Online: {
            VAKT_AT("online");
            if (WiFi.status() != WL_CONNECTED) {
                Logg.println("[wifi] tappade anslutningen");
                Shl::sseStop();
                status.sseLive = false;
                beginConnect();
                break;
            }

            serviceTimeSync();
            serviceNightlyRestart();

            if (Portal::pushPending()) {
                applyPush(Portal::takePush());
            }

            // Portalen kan ha bytt datakälla eller bett om en ny hämtning. Släpp
            // matchen vi följde — uuid:t betyder inget på den nya servern.
            if (Portal::refreshRequested()) {
                Portal::clearRefresh();
                Shl::sseStop();
                gInLiveWindow = false;
                status.inWindow = gInLiveWindow;
                gNext              = NextGame();
                gScore             = LiveScore();
                status.liveScore   = "—";
                status.sseLive     = false;
                gFetchNow          = true;
                Logg.printf("[shl] hämtar om från %s\n", Shl::apiBaseUrl().c_str());
            }

            if (!pushActive() && (gFetchNow || (int32_t)(millis() - gNextScheduleFetch) >= 0)) {
                const uint32_t f0 = millis();
                VAKT_AT("hämtar schemat");
                refreshSchedule(gFirstFetchPending);
                Testrigg::noteFetch(millis() - f0);
                Testrigg::mark(gDataOk ? "schedule" : "schedule_fail");
                // Första hämtningen efter uppkoppling föll: nu är diagnosen värd
                // sina sekunder. Skiljer DNS, routing och portblockering från
                // TLS- och appfel. En gång per uppkoppling, inte vid varje nytt
                // försök. Före setShowSetup(false), så att förloppet syns.
                if (gNetCheckOnFail) {
                    gNetCheckOnFail = false;
                    if (!gDataOk) {
                        Logg.println("[net] första hämtningen misslyckades — kör nätverksdiagnostiken");
                        NetCheck::run(showWorkStep);
                    }
                }
                if (gFirstFetchPending) Leds::setShowSetup(false);
                gFirstFetchPending = false;
            }

            if (pushActive()) {
                // Allt kommer via POST /push — ingen SSE, ingen pollning.
                if (gPushReplay && gInLiveWindow) maybeReplayDance();
            } else {
                if (status.pushMode) endPushMode();
                serviceLive();
                // Efter serviceLive(): har matchfönstret precis öppnat ska
                // gnistorna vara borta i samma varv som listen blir matchens.
                serviceSparkles();
            }

            {
                const bool manual = Updater::checkRequested();
#ifdef NO_AUTO_OTA
                // Ett lokalt bygge med -DNO_AUTO_OTA som provas på en lampa över
                // seriekabeln får inte ersätta sig självt med senaste release.
                const bool due    = false;
#else
                const bool due    = Updater::checkDue();
#endif

                if (gOtaOnTrial && (manual || due)) {
                    // esp_ota_set_boot_partition() vägrar ändå så länge
                    // nuvarande image står i PENDING_VERIFY.
                    if (manual) Updater::clearRequest();
                    Updater::scheduleCheckIn(60000);
                } else if (settings.otaSource.length() && (manual || due)) {
                    Updater::scheduleCheckIn(settings.otaBeta ? OTA_CHECK_BETA_MS
                                                              : OTA_CHECK_MS);
                    Updater::clearRequest();
                    // Aldrig automatiskt mitt i en match — en omstart i tredje
                    // perioden vore synd. Manuell begäran får gå igenom ändå.
                    if (manual || !gInLiveWindow) {
                        Updater::checkAndApply(settings.otaSource);
                        Testrigg::mark("ota_check");
                    }
                } else if (manual) {
                    Updater::clearRequest();
                }
            }

            // Håll LED-läget i synk med tillståndet (målfyrverkeriet får styra själv).
            // Kör efter refreshSchedule() i samma varv, så förloppsstapeln ersätts
            // av rätt läge så fort hämtningen är klar och kan inte fastna.
            // Förkontrollen här är bara för att slippa räkna; själva bytet går
            // via setModeIfIdle(), som gör kontrollen igen under listens lås —
            // rendertasken kan ha tänt ett köat mål sedan vi frågade.
            gHolidayNow = holidayNow(gNyMs);
            Leds::setHoliday(gHolidayNow, gNyMs);

            if (Leds::mode() != LED_GOAL && Leds::mode() != LED_UPDATING &&
                Leds::mode() != LED_DANCE) {
                if (victoryActive()) {
                    // Går före felläget med flit: segern är redan känd och
                    // sparad, så ett tillfälligt SHL-avbrott ska inte avbryta
                    // firandet.
                    Leds::setModeIfIdle(LED_VICTORY);
                    status.state = "Seger — firar";
                } else if (!gDataOk && !pushActive()) {
                    Leds::setModeIfIdle(LED_ERROR);
                    status.state = "Ingen kontakt med SHL";
                } else if (gInLiveWindow) {
                    // Vanlig push styr bara ställningen; en uppspelning bär
                    // matchläget också och får hela matchljuset.
                    LedMode m = pushActive() && !gPushReplay ? LED_LIVE : serviceMood();
                    // Före nedsläpp: nedräkningen fram till intåget. Bara i
                    // stället för matchglöden — paus och övertid betyder att
                    // matchen redan går.
                    int32_t left = 0;
                    const bool countdown = m == LED_LIVE && countdownActive(left);
                    if (countdown) {
                        m = LED_COUNTDOWN;
                        Leds::setCountdown(left);
                    }
                    // Intåget hör till riktiga matcher, inte till en uppspelning
                    // eller mockserverns push.
                    if (!pushActive()) walkonMode(Shl::liveInfo(), m);
                    Leds::setModeIfIdle(m);
                    status.state = m == LED_COUNTDOWN ? countdownText(left) : String(moodStateText(m));
                    if (m == LED_LIVE && gMoodI >= MOOD_THRESHOLD)
                        status.state += " · slutspurt " + String((int)(gMoodI * 100)) + " %";
                } else {
                    int32_t left = 0;
                    if (countdownActive(left)) {
                        Leds::setCountdown(left);
                        Leds::setModeIfIdle(LED_COUNTDOWN);
                        status.state = countdownText(left);
                    } else {
                        Leds::setModeIfIdle(LED_STANDBY);
                        status.state = gHolidayNow ? String("Helgljus: ") + Leds::holidayName(gHolidayNow)
                                                   : String("Standby");
                    }
                }
            }

            // Sist i varvet, och aldrig under en match: ett TLS-anrop tar
            // en sekund och ett tjugotal kB heap som live-strömmen behöver.
            Telemetry::loop(gInLiveWindow);

            status.dark = !lampAwake();
            Leds::setDark(status.dark);
            break;
        }

        case AppState::Boot:
        default:
            break;
    }
    OfflineLog::loop(insideLiveWindow() || (gInLiveWindow && (gState == AppState::Online || pushActive())));
}
