#include <FastLED.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <freertos/task.h>
#include <esp_task_wdt.h>
#include "vakthund.h"
#include "leds.h"
#include "netlog.h"
#include "config.h"

namespace {

// ── Klockan ─────────────────────────────────────────────────────────────────
// All tid här inne går genom clk(), även FastLEDs beatsin8() och vänner (via
// USE_GET_MILLISECOND_TIMER i platformio.ini och get_millisecond_timer()
// längst ner). I vanlig drift är det millis() rakt av. Testriggen kan frysa den
// och stega bildruta för bildruta, så att samma läge från samma start alltid
// ger samma bildrutor — det är vad referensbilderna i tools/testrigg vilar på.
bool     gClockFrozen = false;
uint32_t gClockNow    = 0;
inline uint32_t clk() { return gClockFrozen ? gClockNow : millis(); }

CRGB      leds[LED_COUNT_MAX];
CRGB      fx[LED_COUNT_MAX];             // slutspurten ritas här och blandas in över glöden
uint8_t   sparkleLevel[LED_COUNT_MAX];   // separat lager så gnistor kan tona ut ovanpå glöden
uint16_t  gCount = LED_COUNT_DEFAULT;    // dioder på den inkopplade listen

CLEDController *gWs2812 = nullptr;
CLEDController *gApa102 = nullptr;

// ── SK6812 RGBW ─────────────────────────────────────────────────────────────
// Samma datatråd och takt som WS2812B, men fyra byte per diod: G R B W.
// FastLED 3.10.3:s setRgbw() verkar inte på RMT-drivrutinen — uppmätt med en
// sond som tände en byte i taget — så byten packas här i rgbwRaw, och
// WS2812-drivrutinen pekas om dit och skickar dem som om de vore RGB.
// Vitt tas ur den gemensamma botten av R, G och B; Lövens gula har inget blått
// och lyser därför helt med de färgade dioderna, precis som på en WS2812B.
CRGB rgbwRaw[(LED_COUNT_MAX * 4 + 2) / 3];
bool gRgbw = false;
inline uint16_t rgbwRawLen(uint16_t n) { return (n * 4 + 2) / 3; }

// Drivrutinen skriver ut varje CRGB i LED_WS2812_ORDER, så byte nummer j i
// strömmen måste läggas i den kanal som ordningen skickar på plats j % 3.
static_assert(LED_WS2812_ORDER == GRB, "packRgbw() förutsätter GRB");
void packRgbw(const CRGB *src) {
    uint16_t j = 0;
    const auto put = [&j](uint8_t v) {
        CRGB &c = rgbwRaw[j / 3];
        switch (j++ % 3) {
            case 0: c.g = v; break;
            case 1: c.r = v; break;
            default: c.b = v; break;
        }
    };
    for (uint16_t i = 0; i < gCount; i++) {
        const CRGB    c = src[i];
        const uint8_t w = min(c.r, min(c.g, c.b));
        put(c.g - w); put(c.r - w); put(c.b - w); put(w);
    }
    while (j % 3) put(0);
}

// ── Listprovet ──────────────────────────────────────────────────────────────
// Så länge ingen list är vald turas de tre listtyperna om, STRIP_PROBE_MS var,
// med var sin färg: WS2812B grönt, SK6812 RGBW rent vitt från den vita dioden,
// APA102 blått. Bara rätt tolkning blir en jämn färg längs hela listen — fel
// typ ger ett brokigt mönster eller ingenting — så montören ser vilken list
// det är innan den väljs. Ljusstyrkan tas från det läget ritar, så pulsen
// finns kvar. De andra utgångarna får svart, så ingen fryser på sin bildruta.
LedStrip gStrip = LED_STRIP_UNSET;
CRGB     probeWs[LED_COUNT_MAX];
CRGB     probeApa[LED_COUNT_MAX];

uint8_t probePhase() { return clk() / STRIP_PROBE_MS % 3; }

void showProbe(uint8_t brightness) {
    const uint8_t phase = probePhase();
    for (uint16_t i = 0; i < gCount; i++) {
        const uint8_t v = max(leds[i].r, max(leds[i].g, leds[i].b));
        probeWs[i]  = phase == 0 ? CRGB(0, v, 0) : phase == 1 ? CRGB(v, v, v) : CRGB::Black;
        probeApa[i] = phase == 2 ? CRGB(0, 0, v) : CRGB::Black;
    }
    if (phase == 1) {
        packRgbw(probeWs);
        gWs2812->setLeds(rgbwRaw, rgbwRawLen(gCount));
    } else {
        gWs2812->setLeds(probeWs, gCount);
    }
    gApa102->setLeds(probeApa, gCount);
    FastLED.show(brightness);
}

// ── Testriggen ──────────────────────────────────────────────────────────────
// Händelser som rendertasken ser först: lägesbyten, mål och suckar som faktiskt
// tändes (efter tv-fördröjningen) och utskrifter som fick ge upp. Rendertasken
// skriver aldrig till Serial själv — en full UART-buffert skulle hacka i
// bilden — utan lägger dem här, och loopTask tömmer kön (Leds::takeEvent).
// Full kö: den äldsta skrivs över och räknas i gEvLost.
constexpr uint8_t EV_QUEUE = 16;
Leds::Event gEv[EV_QUEUE];
uint8_t     gEvHead = 0, gEvLen = 0;
uint32_t    gEvLost = 0;

void pushEvent(Leds::EventType type, uint8_t a) {
    if (gEvLen == EV_QUEUE) { gEvHead = (gEvHead + 1) % EV_QUEUE; gEvLen--; gEvLost++; }
    gEv[(gEvHead + gEvLen) % EV_QUEUE] = {type, a, clk()};
    gEvLen++;
}

Leds::RenderStats gStats;

// Testmönster: ersätter effekterna helt så länge det är på — kamerans
// kalibrering och färgordningstestet behöver veta exakt vad som lyser.
bool    gPatternOn  = false;
uint8_t gPatternBri = 0;
CRGB    gPattern[LED_COUNT_MAX];

// Alla utskrifter går här, så att RGBW-packningen inte kan glömmas.
void show(uint8_t brightness) {
    const uint32_t t0 = micros();
    if (gStrip == LED_STRIP_UNSET) {
        showProbe(brightness);
    } else {
        if (gRgbw) packRgbw(leds);
        Vakthund::ledStage = Vakthund::LED_SHOW;
        FastLED.show(brightness);
        Vakthund::ledStage = Vakthund::LED_DRAW;
    }
    // FASTLED_RMT_MAX_TICKS_FOR_GTX_SEM ger upp efter 100 ms. En vanlig
    // utskrift av 150 dioder tar under 5 ms, så över 50 ms är en som gav upp.
    const uint32_t us = micros() - t0;
    gStats.showLastUs = us;
    if (us > gStats.showMaxUs) gStats.showMaxUs = us;
    if (us > 50000) {
        gStats.showTimeouts++;
        pushEvent(Leds::EV_SHOW_TIMEOUT, (uint8_t)std::min<uint32_t>(us / 1000, 255));
    }
}
void show() { show(FastLED.getBrightness()); }

LedMode   gMode          = LED_BOOT;
bool      gSparkles      = false;
uint32_t  gGoalUntil     = 0;        // clk() då fyrverkeriet ska sluta
uint32_t  gGoalStart     = 0;
uint8_t   gGoalImp       = GOAL_TEST_IMPORTANCE;  // pågående fyrverkeris vikt
uint8_t   gUpdatePercent = 0;
uint32_t  gModeSince     = 0;
uint32_t  gLastSparkle   = 0;
uint16_t  gSparkleGap    = 0;
uint16_t  gWorkLit       = 0;        // antal tända LEDs i uppstartsstapeln

// Mål som väntar på tv-fördröjningen, i tidsordning (tidigast först).
uint32_t  gPendingAt[GOAL_QUEUE_MAX];
uint8_t   gPendingImp[GOAL_QUEUE_MAX];
uint8_t   gPendingCount = 0;

// Matchljuset
MatchMood gMood;
uint32_t  gPrevFrame     = 0;        // för fasackumulatorerna nedan
float     gHeartPhase    = 0;        // varv, bara bråkdelen används
float     gWavePhase     = 0;
uint32_t  gSighStart     = 0;        // 0 = ingen suck
// Suckar som väntar, i tidsordning: på tv-fördröjningen, på att ett
// målfyrverkeri tar slut eller på att förra sucken klingat av. En kö och inte
// en flagga — två motståndarmål inom fördröjningen är två suckar, inte en.
uint32_t  gSighAt[GOAL_QUEUE_MAX];
uint8_t   gSighCount     = 0;

bool      gLocked     = false;      // demoläge: app-logiken får inte byta läge
LedMode   gLockedMode = LED_STANDBY;

bool      gDark       = false;      // lampläget vill ha listen släckt
bool      gShowSetup  = true;       // uppstart och anslutning syns ändå
float     gFade       = 1.0f;       // 0 = släckt, 1 = full, glider mot målet

SemaphoreHandle_t gLock = nullptr;
TaskHandle_t      gTask = nullptr;

// Satt av flashEnd(): nästa bildruta kom efter ett flashfönster.
bool     gFlashWaited = false;
uint32_t gFlashT0     = 0;

// Listens lås. Varje publik funktion i Leds tar det, och rendertasken håller
// det genom hela bildrutan — även FastLED.show(), som tar 1–2 ms. Det går inte
// att släppa före utskriften: RMT-drivrutinens statiska räknare tål inte två
// show() samtidigt, så blank() och configure() måste vänta ut bildrutan.
//
// Ett vanligt mutex, inte rekursivt. Tar samma task det två gånger står den
// och väntar på sig själv för alltid, och FreeRTOS säger ingenting. Därför går
// alla interna vägar via de olåsta funktionerna (setModeImpl() med flera) och
// aldrig via det publika API:t.
struct Guard {
    Guard()  { xSemaphoreTake(gLock, portMAX_DELAY); }
    ~Guard() { xSemaphoreGive(gLock); }
    Guard(const Guard &)            = delete;
    Guard &operator=(const Guard &) = delete;
};

// Lägesbyte förbi demolåset (gLocked). Används internt av demoläget och av
// målfyrverkeriet, som ska få tända även när ett läge står låst.
inline void forceMode(LedMode m) {
    if (m == gMode) return;
    gMode      = m;
    gModeSince = clk();
    pushEvent(Leds::EV_MODE, m);
}

const uint8_t FPS = 120;

// Grundfärgen: en och samma gula, i vald styrka.
//
// Röd och grön skalas med samma faktor och samma avrundning, så nyansen ligger
// still hela vägen från full styrka ner till nästan släckt — bara ljuset
// ändras. Det är därför färgen sitter i YELLOW_R/YELLOW_G och inte i en
// HSV-nyans: CHSV skalar visserligen också kanalerna, men grönkanalen ligger
// lägre och trunkeras till noll medan den röda fortfarande lyser, så varje
// utfadning slutar i orange och till sist rent rött.
// `level` är ljusstyrkan rakt av, 0-255. Ingen gammakurva här inne: den satt
// tidigare i gold() och åt upp upplösningen i botten, där glöden bor — ett
// femtiotal olika `val` mappade till samma utnivå. Kurvan ligger nu i
// drawGlow(), som räknar i 16 bitar och rundar av först på slutet.
// `green` gör det möjligt att dra nyansen åt bärnsten utan att tappa det som
// gör gold() värd besväret: röd och grön skalas fortfarande med samma faktor,
// så vilken nyans man än väljer står den still hela vägen ner.
inline CRGB gold(uint8_t level, uint8_t green = YELLOW_G) {
    return CRGB(scale8_video(YELLOW_R, level),
                scale8_video(green, level),
                scale8_video(YELLOW_B, level));
}

// ── Långsam glöd ────────────────────────────────────────────────────────────
// Andetaget är en sinus, Perlin-bruset ovanpå gör att listen "lever" istället
// för att pulsera som en enda platt yta.
//
// Hela räkningen görs i 16 bitar. Det är gammakurvan nedan som kräver det, inte
// spannets bredd: `eased` är fasen i kvadrat, och kring vändningen rör den sig
// knappt alls. Där mappas många bildrutor i rad till samma utnivå med
// beatsin8:s 8-bitarsupplösning, och andetaget hoppar sedan ett helt steg —
// precis det man ser som ryck, och precis i den nedre delen av kurvan där
// glöden tillbringar mest tid. beatsin16 med avrundning först på slutet ger en
// jämn ramp, och dithern (LED_DITHER) fyller i mellanlägena.
//
// Funktionen ritar alla glödlägen, och spannen skiljer sig kraftigt åt:
// standby 22-140, live 30-156, segerlägets bädd 26-90.
void drawGlow(uint8_t minVal, uint8_t maxVal, uint8_t bpm, uint8_t green = YELLOW_G,
              CRGB *out = leds) {
    // Gammakurvan läggs på sinusen, inte på utnivån. Ögat ser små
    // ljusskillnader i botten mycket tydligare än i toppen, så en rå sinus
    // känns som om den rusar genom den mörka halvan och dröjer i den ljusa.
    const uint16_t phase = beatsin16(bpm, 0, 65535);
    const uint16_t eased = ((uint32_t)phase * phase) >> 16;

    const uint16_t span   = maxVal - minVal;
    const uint8_t  breath = minVal + (uint8_t)(((uint32_t)eased * span + 32768) >> 16);
    const uint16_t t      = clk() / 24;

    for (uint16_t i = 0; i < gCount; i++) {
        // ±18 % variation per LED, långsamt vandrande längs listen
        const uint8_t n     = inoise8(i * 26, t);
        const int16_t delta = ((int16_t)n - 128) * breath / 700;
        int16_t       val   = (int16_t)breath + delta;

        // Skyddsklämma mot hårdvarugolvet, inte mot andetagets botten. Bruset
        // får sänka enskilda dioder under minVal — det är det som håller
        // strukturen levande i den nedre vändningen — men aldrig ner i det
        // område där gulen bryts upp i rött. Se GLOW_FLOOR_VAL i config.h.
        val = constrain(val, (int16_t)GLOW_FLOOR_VAL, 255);

        out[i] = gold((uint8_t)val, green);
    }
}

// ── Gnistor ─────────────────────────────────────────────────────────────────
// `force` tänder gnistorna oavsett gSparkles. Segerläget vill alltid glittra —
// det vet redan att laget vann, medan gSparkles står för vinsten som ligger
// kvar fram till nästa match.
void updateSparkles(bool force = false) {
    // Förfluten tid och inte en tidsstämpel framåt: gnistorna kan ha stått av i
    // månader, och en så gammal deadline ser ut att ligga i framtiden så fort
    // clk() passerat 2^31. Då uteblev glittret i upp till 25 dygn.
    if ((gSparkles || force) && clk() - gLastSparkle >= gSparkleGap) {
        sparkleLevel[random16(gCount)] = 255;
        // Slumpad väntan runt medelvärdet ger ett oregelbundet, naturligt glitter
        gLastSparkle = clk();
        gSparkleGap  = random16(SPARKLE_MEAN_INTERVAL_MS / 2,
                                SPARKLE_MEAN_INTERVAL_MS * 3 / 2);
    }

    for (uint16_t i = 0; i < gCount; i++) {
        if (!sparkleLevel[i]) continue;
        // Adderas ovanpå glöden, blandas inte in i den — se SPARKLE_R i
        // config.h. CRGB::operator+= mättar vid 255, så en gnista på full
        // styrka slår igenom mot vitt var i andetaget den än landar.
        leds[i] += CRGB(SPARKLE_R, SPARKLE_G, SPARKLE_B).nscale8(sparkleLevel[i]);
        sparkleLevel[i] = qsub8(sparkleLevel[i], SPARKLE_DECAY);
    }
}

// ── Målfyrverkeri ───────────────────────────────────────────────────────────
// Två faser: hårt stroboskop först, sedan "eldgivning" — kometer som skjuter
// ut från mitten åt båda håll med vitglödande kärna.
uint32_t goalDurationMs(uint8_t imp) {
    return GOAL_MIN_MS + (uint32_t)(GOAL_MAX_MS - GOAL_MIN_MS) * imp / 255;
}

void drawGoal() {
    const uint32_t elapsed = clk() - gGoalStart;
    const uint32_t strobe  = GOAL_STROBE_MIN_MS +
                             (uint32_t)(GOAL_STROBE_MAX_MS - GOAL_STROBE_MIN_MS) * gGoalImp / 255;
    const uint32_t volley  = GOAL_VOLLEY_SLOW_MS -
                             (uint32_t)(GOAL_VOLLEY_SLOW_MS - GOAL_VOLLEY_FAST_MS) * gGoalImp / 255;

    if (elapsed < strobe) {
        // ~14 Hz. Varannan blixt vit, varannan mättat gul.
        const uint16_t phase = (clk() / 36) % 2;
        const bool     white = ((clk() / 72) % 2) == 0;
        if (phase) {
            fill_solid(leds, gCount, white ? CRGB(255, 244, 210) : gold(255));
        } else {
            fill_solid(leds, gCount, gold(7));
        }
        return;
    }

    fadeToBlackBy(leds, gCount, 48);

    // Kometer: en ny salva skjuts ut från mitten varje `volley` ms — tätare
    // ju viktigare målet. De viktigaste skjuter varannan salva i lagets gröna.
    const uint16_t center = gCount / 2;
    const uint16_t travel = (elapsed % volley) * center / volley;
    const bool     green  = gGoalImp >= GOAL_TEAM_COLORS_AT && (elapsed / volley) % 2;
    const CRGB     head   = green ? CRGB(170, 255, 170) : CRGB(255, 248, 220);
    const CRGB     tail1  = green ? CRGB(0, 190, 20) : gold(190);
    const CRGB     tail2  = green ? CRGB(0, 32, 4)   : gold(32);

    for (int8_t dir = -1; dir <= 1; dir += 2) {
        const int16_t pos = center + dir * (int16_t)travel;
        if (pos < 0 || pos >= gCount) continue;
        leds[pos] = head;                                      // vitglödande kärna
        if (pos - dir >= 0 && pos - dir < gCount) leds[pos - dir] += tail1;
        if (pos - 2 * dir >= 0 && pos - 2 * dir < gCount) leds[pos - 2 * dir] += tail2;
    }

    // Slumpade "gnistregn" ovanpå så det inte blir mekaniskt
    for (uint8_t k = 0; k < 3; k++) {
        if (random8() < 90) leds[random16(gCount)] += gold(random8(101, 255));
    }

    // Sista sekunden tonar ner mot standby istället för att slockna tvärt
    const int32_t left = (int32_t)(gGoalUntil - clk());
    if (left < 1200 && left > 0) {
        nscale8(leds, gCount, (uint8_t)map(left, 0, 1200, 60, 255));
    }
}

// Kometens styrka längs resan, p = 0–1, som 0–255. Tonar in under första
// COMET_FADE_IN av resan och ut resten av vägen. Båda kometerna i en salva föds
// i samma punkt mitt på listen, i lövets topp, och adderas där. Utan
// intoningen blev toppen vit en stund vid varje ny salva.
inline uint8_t cometLife(float p) {
    float in = p < COMET_FADE_IN ? p / COMET_FADE_IN : 1.0f;
    in = in * in * (3 - 2 * in);
    return (uint8_t)(255 * in * (1 - p));
}

// ── Segerläge ───────────────────────────────────────────────────────────────
// Målfyrverkeriets gest, uttänjd så att den går att leva med. Skillnaden mot
// drawGoal() är inte bara tempot: här ligger en glöd under kometerna, så listen
// vilar på något i stället för att falla mot svart mellan salvorna, och
// kometerna tonar ut på vägen ut i stället för att slå i kanten.
void drawVictory() {
    // Botten först — kometerna adderas ovanpå.
    drawGlow(VICTORY_GLOW_MIN, VICTORY_GLOW_MAX, VICTORY_GLOW_BPM, LIVE_YELLOW_G);

    const uint16_t center = gCount / 2;

    for (uint8_t v = 0; v < VICTORY_VOLLEYS; v++) {
        // Salvorna är samma resa förskjuten i tid, så strömmen aldrig tar slut.
        const uint32_t phase =
            (clk() + (uint32_t)v * VICTORY_TRAVEL_MS / VICTORY_VOLLEYS) % VICTORY_TRAVEL_MS;
        const uint16_t travel = (uint32_t)phase * center / VICTORY_TRAVEL_MS;

        // Kometen tonar ut längs resan i stället för att slockna vid kanten.
        const uint8_t life = cometLife(phase / (float)VICTORY_TRAVEL_MS);

        for (int8_t dir = -1; dir <= 1; dir += 2) {
            const int16_t pos = center + dir * (int16_t)travel;
            if (pos < 0 || pos >= gCount) continue;
            leds[pos] += gold(scale8(VICTORY_HEAD_VAL, life), LIVE_YELLOW_G);
            const int16_t tail = pos - dir;
            if (tail >= 0 && tail < gCount)
                leds[tail] += gold(scale8(VICTORY_TAIL_VAL, life), LIVE_YELLOW_G);
        }
    }

    updateSparkles(/*force=*/true);
}

// ── Matchljus ───────────────────────────────────────────────────────────────
// Lägena nedan drivs av gMood, som main.cpp räknar fram ur ställningen och
// live-strömmen. Inget av dem räknar sekunder mot en slutsignal — se
// "Matchljus" i config.h för varför det inte går.
//
// Flyttal rakt igenom. Det här är inte glöden, som bor i botten av skalan och
// behöver varje bit; här rör sig allt i övre halvan och ESP32:n har FPU.
inline float clampf(float x, float lo = 0, float hi = 1) { return x < lo ? lo : x > hi ? hi : x; }
inline float lerpf(float a, float b, float t) { return a + (b - a) * t; }
inline float smoothf(float x) { x = clampf(x); return x * x * (3 - 2 * x); }
inline float sqf(float x) { return x * x; }

// En färg i vald styrka, samma princip som gold(): alla kanaler skalas lika.
inline CRGB level(CRGB c, float v) {
    return c.nscale8_video((uint8_t)clampf(v, 0, 255));
}

// Guld → orange → rött. Bara grönkanalen sänks, så nyansen står still i
// utfadningen av samma skäl som i gold().
CRGB heatColor(float h) {
    h = clampf(h);
    const float g = h < 0.5f ? lerpf(200, 110, h * 2) : lerpf(110, 22, (h - 0.5f) * 2);
    return CRGB(255, (uint8_t)g, 0);
}

// Mjuk ljusfläck på en position mellan dioderna, adderad.
void splat(CRGB *out, float x, CRGB c, float v, float w) {
    const int a = (int)floorf(x - 3 * w), b = (int)ceilf(x + 3 * w);
    for (int i = a; i <= b; i++) {
        if (i < 0 || i >= gCount) continue;
        out[i] += level(c, v * expf(-sqf((i - x) / w)));
    }
}

// Som splat(), men fläcken målas över det som ligger under i stället för att
// läggas till. Grönt ovanpå gult blir då grönt, inte limegrönt.
void splatOver(CRGB *out, float x, CRGB c, float v, float w) {
    const CRGB top = level(c, v);
    const int a = (int)floorf(x - 3 * w), b = (int)ceilf(x + 3 * w);
    for (int i = a; i <= b; i++) {
        if (i < 0 || i >= gCount) continue;
        out[i] = blend(out[i], top, (uint8_t)(255 * expf(-sqf((i - x) / w))));
    }
}

// Gnistor med vald täthet, i samma lager som vinstgnistorna. updateSparkles()
// ritar och tonar ut dem.
void spawnSparkles(float perSecond, float dt) {
    if (perSecond <= 0) return;
    if (random16() < (uint16_t)clampf(perSecond * dt * 65535, 0, 65535))
        sparkleLevel[random16(gCount)] = 255;
}

// Slutspurt vid jämnt läge: dubbelslag som sprider sig från mitten. Pulsen går
// från vilopuls mot HEART_MAX_BPM och färgen värms mot rött.
void drawHeart(CRGB *out, float I, float dt) {
    gHeartPhase += lerpf(HEART_REST_BPM, HEART_MAX_BPM, I) / 60.0f * dt;
    gHeartPhase -= floorf(gHeartPhase);
    const CRGB  col  = heatColor(lerpf(0.1f, MOOD_HEAT, I));
    const float c    = (gCount - 1) / 2.0f;
    const float base = lerpf(22, 34, I), peak = lerpf(110, 240, I);
    for (uint16_t i = 0; i < gCount; i++) {
        const float d = fabsf(i - c) / (gCount / 2.0f);
        float f = gHeartPhase - d * 0.15f;
        f -= floorf(f);
        const float pulse = expf(-sqf((f - 0.03f) / 0.035f)) + 0.55f * expf(-sqf((f - 0.2f) / 0.045f));
        out[i] = level(col, base + pulse * peak * (1 - 0.35f * d));
    }
}

// Slutspurt när Löven leder: guldglöd där gnistorna tätnar med intensiteten.
// Gnistorna läggs i sparkleLevel och syns därför ovanpå blandningen.
void drawGoldRain(CRGB *out, float I, float w, float dt) {
    drawGlow(40, (uint8_t)lerpf(110, 150, I), 20, 190, out);
    spawnSparkles(lerpf(1, 40, I) * w, dt);
}

// Slutspurt i underläge: vågor rullar från Lövens ände mot motståndarens,
// snabbare med intensiteten och ännu snabbare när Löven skjuter mest.
void drawAttack(CRGB *out, float I, float dt) {
    const float push = gMood.pressure > 0 ? gMood.pressure / 100.0f : 0;
    gWavePhase += lerpf(0.4f, 2.2f, I) * (1 + 0.8f * push) * dt;
    gWavePhase -= floorf(gWavePhase);
    const CRGB col = heatColor(lerpf(0.3f, MOOD_HEAT, I));
    for (uint16_t i = 0; i < gCount; i++) {
        float x = gCount > 1 ? (float)i / (gCount - 1) : 0;
        if (!gMood.usAtStart) x = 1 - x;
        const float s = (sinf(2 * PI * (x * 2.5f - gWavePhase)) + 1) / 2;
        out[i] = level(col, 18 + powf(s, 5) * lerpf(120, 240, I));
    }
}

void drawLive(float dt) {
    // Grunden är samma glöd som alltid: kortare andetag och högre botten än
    // standby, dragen åt bärnsten — listen "väntar".
    drawGlow(GLOW_MIN_VAL + GLOW_LIVE_FLOOR_LIFT, GLOW_MAX_VAL + GLOW_LIVE_LIFT,
             GLOW_BPM * 2, LIVE_YELLOW_G);

    const float I = gMood.intensity / 255.0f;
    const float w = smoothf((I - MOOD_THRESHOLD) / MOOD_FADE);
    if (w > 0.004f) {
        if      (gMood.lead > 0) drawGoldRain(fx, I, w, dt);
        else if (gMood.lead < 0) drawAttack(fx, I, dt);
        else                     drawHeart(fx, I, dt);
        const uint8_t amount = (uint8_t)(w * 255);
        for (uint16_t i = 0; i < gCount; i++) nblend(leds[i], fx[i], amount);
    }
    updateSparkles();
}

// Paus: en bärnstensstapel krymper mot mitten över pausens antagna längd, och
// korn faller ut mot kanterna. Längden står inte i datan, så när glaset runnit
// ut andas listen lugnt tills nästa period faktiskt rapporteras.
void drawIntermission() {
    const uint32_t now  = clk();
    const float    est  = gMood.pauseEstMs ? (float)gMood.pauseEstMs : 1000.0f * PAUSE_EST_S;
    const float    left = est - (float)(now - gMood.pauseStartMs);
    const float    c    = (gCount - 1) / 2.0f;

    if (left <= 0) {
        const float s = (sinf(2 * PI * now / 3000.0f) + 1) / 2;
        fill_solid(leds, gCount, gold((uint8_t)(25 + 45 * s * s), LIVE_YELLOW_G));
        return;
    }

    // Sista minuten pulserar stapeln — dags att hämta chipsen.
    const bool  soon  = left < 60000;
    const float pulse = soon ? (sinf(2 * PI * now / 1500.0f) + 1) / 2
                             : (sinf(2 * PI * now / 10000.0f) + 1) / 2 * 0.3f;
    const float v     = soon ? 55 + 70 * pulse : 45 + 25 * pulse;
    const float half  = left / est * gCount / 2;
    for (uint16_t i = 0; i < gCount; i++) {
        const float d = fabsf(i - c);
        const float val = d < half ? v : d < half + 1 ? lerpf(GLOW_FLOOR_VAL, v, half + 1 - d)
                                                      : GLOW_FLOOR_VAL;
        leds[i] = gold((uint8_t)val, LIVE_YELLOW_G);
    }

    const float age = (now % 1400) / 900.0f;
    if (age < 1 && half < gCount / 2.0f - 1) {
        const float x = half + age * age * (gCount / 2.0f - half);
        const CRGB  w(SPARKLE_R, SPARKLE_G, SPARKLE_B);
        splat(leds, c + x, w, 200 * (1 - age * 0.5f), 0.7f);
        splat(leds, c - x, w, 200 * (1 - age * 0.5f), 0.7f);
    }
}

// Övertid och straffar: guld från Lövens sida, motståndarens färg från den
// andra. Skottrycket flyttar gränsen — skjuter Löven mest tar guldet mark — och
// den darrar och gnistrar.
void drawOvertime() {
    const uint32_t now = clk();
    const float n1  = inoise8((uint16_t)(now * 0.0896f)) / 255.0f;
    const float n2  = inoise8((uint16_t)(now * 0.5376f) + 9000) / 255.0f;
    const float dir = gMood.usAtStart ? 1 : -1;
    const float bd  = gCount / 2.0f + dir * gMood.pressure / 100.0f * gCount * 0.32f +
                      (n1 - 0.5f) * gCount * 0.25f + (n2 - 0.5f) * gCount * 0.08f;
    const CRGB us(255, 190, 0), them(OPP_R, OPP_G, OPP_B);
    const CRGB first = gMood.usAtStart ? us : them, last = gMood.usAtStart ? them : us;
    for (uint16_t i = 0; i < gCount; i++) {
        const float s = clampf((i - bd) / 1.5f + 0.5f);
        leds[i] = level(blend(first, last, (uint8_t)(s * 255)), 100);
    }
    splat(leds, bd, CRGB(255, 250, 235), 230, 0.9f);
}

// ── Vann senast ─────────────────────────────────────────────────────────────
// Från segerläget fram till nästa match. Samma gest som segerläget, men i
// lagets grönt: kometer med ljusgröna kärnor glider ut från mitten över en
// grön glöd. Inga utrop och inga gnistor — läget står i dagar och ska kännas,
// inte påkalla uppmärksamhet.
inline CRGB lovGreen(uint8_t v) { return CHSV(104, 255, v); }

// Mjuk ljusfläck kring en position mellan dioderna, så kometerna glider i
// stället för att hoppa diod för diod — med 30 dioder syns varje steg.
void addSplat(float pos, CRGB col, float radius) {
    for (uint16_t i = 0; i < gCount; i++) {
        const float g = expf(-sqf((i - pos) / radius));
        if (g > 0.01f) leds[i] += CRGB(col).nscale8((uint8_t)(g * 255));
    }
}

void drawWinComets() {
    // Bädden är segerlägets andetag, omfärgat till grönt. Rödkanalen i gold()
    // är ljusstyrkan rakt av, så den bär andetaget och bruset över.
    drawGlow(VICTORY_GLOW_MIN, WIN_GLOW_MAX, WIN_GLOW_BPM, LIVE_YELLOW_G);
    for (uint16_t i = 0; i < gCount; i++) leds[i] = lovGreen(leds[i].r);

    const float c = (gCount - 1) / 2.0f;
    for (uint8_t v = 0; v < WIN_VOLLEYS; v++) {
        const float   p    = ((clk() + (uint32_t)v * WIN_TRAVEL_MS / WIN_VOLLEYS) %
                              WIN_TRAVEL_MS) / (float)WIN_TRAVEL_MS;
        const uint8_t life = cometLife(p);
        for (int8_t dir = -1; dir <= 1; dir += 2) {
            const float pos = c + dir * p * (c + 1);
            addSplat(pos,              CRGB(110, 255, 90).nscale8(life), 0.7f);
            addSplat(pos - dir * 1.5f, lovGreen(scale8(230, life)), 1.0f);
            addSplat(pos - dir * 3.2f, lovGreen(scale8(90, life)), 1.2f);
        }
    }
}

// Segerdansens block, i fx: guld och grönt som jagar utåt från mitten.
void danceBlocks(uint32_t age) {
    const float    c   = (gCount - 1) / 2.0f;
    const CRGB     green = CHSV(104, 255, 170);
    for (uint16_t i = 0; i < gCount; i++) {
        const int ph = (int)floorf((fabsf(i - c) - age / 1000.0f * 12) / 4);
        fx[i] = (ph & 1) ? gold(170, 190) : green;
    }
}

// Segerdansen: guld- och gröna block jagar utåt från mitten medan laget tackar
// publiken, och de sista sekunderna tonar över i segerläget.
void drawDance(float dt) {
    const uint32_t age = clk() - gModeSince;
    danceBlocks(age);
    spawnSparkles(20, dt);

    const uint32_t blendFrom = DANCE_MS - 5000;
    if (age < blendFrom) {
        memcpy(leds, fx, gCount * sizeof(CRGB));
        updateSparkles(/*force=*/true);
        return;
    }
    drawVictory();
    const uint8_t keep = 255 - (uint8_t)clampf((age - blendFrom) / 5000.0f * 255, 0, 255);
    for (uint16_t i = 0; i < gCount; i++) nblend(leds[i], fx[i], keep);
}

// ── Intåget ─────────────────────────────────────────────────────────────────
// Det sargen och LED-skärmarna i arenan kör innan Löven kommer in på isen.
// Blocken: grönt och gult i block om WALKON_BLOCK dioder, som alla byter färg
// samtidigt. Hårda byten, som på sargen — ingen toning.
// `since` är effektens nolltid: lägesbytet i intåget, effektbytet när samma
// mönster står som ljus mellan matcher.
void drawWalkonBlocks(uint32_t since) {
    const uint32_t age  = clk() - since;
    const bool     flip = (age / WALKON_SWAP_MS) & 1;
    for (uint16_t i = 0; i < gCount; i++) {
        const bool green = ((i / WALKON_BLOCK) & 1) ^ flip;
        leds[i] = green ? lovGreen(200) : gold(200, 190);
    }
}

// Linjen: grönt växer ut från mitten mot båda ändar med en ljus front, står
// tänd en stund och tonar ut. Fronten räknas mellan dioderna, så den glider.
void drawWalkonLine(uint32_t since) {
    const uint32_t cycle = WALKON_LINE_MS + WALKON_LINE_HOLD_MS + WALKON_LINE_FADE_MS +
                           WALKON_LINE_GAP_MS;
    const uint32_t t     = (clk() - since) % cycle;
    const float    c     = (gCount - 1) / 2.0f;

    // Halva linjens längd, från mitten. Ett steg förbi änden så att de yttersta
    // dioderna hinner upp i full styrka.
    const float reach = t < WALKON_LINE_MS ? smoothf(t / (float)WALKON_LINE_MS) * (c + 1.5f)
                                           : c + 1.5f;
    float fade = 1;
    if (t >= WALKON_LINE_MS + WALKON_LINE_HOLD_MS)
        fade = 1 - clampf((t - WALKON_LINE_MS - WALKON_LINE_HOLD_MS) / (float)WALKON_LINE_FADE_MS);

    for (uint16_t i = 0; i < gCount; i++) {
        const float d = reach - fabsf(i - c);      // hur långt innanför fronten
        const float v = clampf(d);                  // mjuk kant, en diod bred
        leds[i] = lovGreen((uint8_t)(200 * v * fade));
        // Fronten lyser vitgrönt medan linjen växer.
        if (t < WALKON_LINE_MS && d > -1 && d < 1.5f)
            leds[i] += CRGB(150, 255, 130).nscale8((uint8_t)(255 * (1 - fabsf(d - 0.25f) / 1.25f) * v));
    }
}

// ── Nedräkningen på matchdagen — ljusshowen ─────────────────────────────────
// Se COUNTDOWN_S i config.h. Listen börjar och slutar vid lövets spets, så
// läktaren fylls från båda ändarna mot mitten — upp längs båda kanterna mot
// toppen. Det tända är tiden som gått, det mörka tiden kvar. Strålkastarna
// sveper lugnt fram och tillbaka över hela lövet, och sista kvarten andas allt
// mot guld. Svepen och andningen går på fasackumulatorer, så takten kan öka utan
// att strålkastarna hoppar.
float    gCdLeft  = COUNTDOWN_S;     // sekunder kvar när gCdAt sattes
uint32_t gCdAt    = 0;
float    gCdBeam[COUNTDOWN_BEAMS];   // varje strålkastares fas, radianer
float    gCdFlash = 0;               // blixtarnas fas, varv

// Med fryst klocka (testriggen) börjar nedräkningen alltid här i stället för
// på den verkliga tiden kvar till matchen: den går på väggklockan och skulle
// ge olika bildrutor från gång till gång. Tio minuter före, så att svepen,
// blixtarna och gnistorna kommer med allihop.
constexpr float COUNTDOWN_TEST_LEFT_S = 600;

// 0 långt före, 1 vid intåget. Tre raka steg, se config.h.
float countdownHeat(float left) {
    if (left >= 3600) return 0.45f * clampf(1 - (left - 3600) / (COUNTDOWN_S - 3600.0f));
    if (left >= 900)  return lerpf(0.75f, 0.45f, (left - 900) / 2700.0f);
    return lerpf(1.0f, 0.75f, clampf((left - WALKON_START_S) / (900.0f - WALKON_START_S)));
}

void drawCountdown(float dt) {
    const float left = gCdLeft - (clk() - gCdAt) / 1000.0f;
    const float h    = countdownHeat(left);
    const float done = clampf(1 - (left - WALKON_START_S) / (float)(COUNTDOWN_S - WALKON_START_S));

    // Läktaren: halva listen per kanal, räknat från spetsen.
    const float side = gCount / 2.0f;
    const float L    = done * side;
    const float base = 55 + 50 * h;
    const CRGB  green = lovGreen(255), yellow = gold(255);
    for (uint16_t i = 0; i < gCount; i++) {
        const float k = (float)std::min<uint16_t>(i, gCount - 1 - i);
        const CRGB  c = blend(green, yellow, (uint8_t)(clampf(k / std::max(1.0f, side - 1)) * 255));
        const float lit = clampf(L - k);            // 1 tänd, 0 mörk, däremellan fronten
        leds[i] = lit > 0 ? level(c, base * lit) : lovGreen(7);
        if (lit > 0 && lit < 1) leds[i] += lovGreen((uint8_t)(7 * (1 - lit)));
    }

    // Strålkastarna. Bredden är räknad för 30 dioder och skalas med listen.
    const uint8_t beams = 1 + (uint8_t)(h * (COUNTDOWN_BEAMS - 0.01f));
    const float   hz    = lerpf(COUNTDOWN_SWEEP_MIN, COUNTDOWN_SWEEP_MAX, powf(h, 0.9f));
    const float   c     = (gCount - 1) / 2.0f;
    const float   reach = gCount / 2.0f + 2;
    const float   w     = lerpf(3.6f, 2.8f, h) * gCount / 30.0f;
    const float   v     = lerpf(100, 170, h);
    for (uint8_t b = 0; b < COUNTDOWN_BEAMS; b++) {
        gCdBeam[b] += hz * (1 + b * 0.23f) * dt * 2 * PI;
        if (gCdBeam[b] > 2 * PI) gCdBeam[b] -= 2 * PI;
        if (b >= beams) continue;
        const float pos = c + sinf(gCdBeam[b] + b * 2.1f) * reach * (b & 1 ? -1 : 1);
        // Bara klubbens färger, guld först: den enda strålkastaren de första
        // timmarna ska vara guld, inte vit.
        const CRGB col = b & 1 ? green : yellow;
        splatOver(leds, pos, col, v, w);
    }

    // Sista kvarten: hela listen andas mjukt mot guld, allt tätare och lite
    // djupare. En sinus, inga hårda kanter — det ska ladda upp, inte blixtra.
    if (left < COUNTDOWN_FLASH_S) {
        const float t   = clampf((COUNTDOWN_FLASH_S - left) / (COUNTDOWN_FLASH_S - WALKON_START_S));
        const float bpm = lerpf(COUNTDOWN_FLASH_BPM_MIN, COUNTDOWN_FLASH_BPM_MAX, t);
        gCdFlash += bpm / 60.0f * dt;
        gCdFlash -= floorf(gCdFlash);
        const float   s = 0.5f - 0.5f * cosf(gCdFlash * 2 * PI);   // 0…1…0
        const uint8_t a = (uint8_t)(COUNTDOWN_FLASH_MAX * lerpf(0.5f, 1.0f, t) * s * clampf(t * 20));
        for (uint16_t i = 0; i < gCount; i++) leds[i] = blend(leds[i], yellow, a);
    }

    // Gnistor de sista timmarna, tätare mot slutet.
    spawnSparkles(h < 0.4f ? 0 : (h - 0.4f) * 5, dt);
    updateSparkles();
}

// ── Helgljuset ──────────────────────────────────────────────────────────────
// Julafton, juldagen och nyår. Allt räknas på kanterna: listen börjar vid
// spetsen, går upp längs ena kanten och ner längs den andra, så k = 0 är
// spetsen och k = edgeLen() - 1 toppen, där kanterna möts. Avstånd och
// hastigheter är satta för 30 dioder (15 per kant) och skalas med listen.
//
// Inget här bygger på förra bildrutan, så övertoningen i drawIdle() kan rita
// två effekter i samma bildruta. Rörelserna räknas i heltals-ms rakt ur
// klockan: clk() / 1000.0f tappar upplösning efter några dagars drift (en
// float har 24 bitar), och då skulle flingorna börja hacka.
//
// Prototypen, där effekterna valdes, ligger i tools/helg-prototyp.
Holiday  gHoliday  = HOLIDAY_NONE;
int32_t  gNyRelMs  = 0;              // ms i förhållande till tolvslaget när gNyAt sattes
uint32_t gNyAt     = 0;

const CRGB HOL_RED   = CRGB(255, 8, 6);       // julrött, djupare än listens rena röda
const CRGB HOL_SNOW  = CRGB(235, 240, 255);   // kallt vitt, snö och frost
const CRGB HOL_WHITE = CRGB(255, 245, 215);   // varmt vitt, blixtar och gnistor
const CRGB HOL_EMBER = CRGB(200, 60, 0);
// Fyrverkeriet i alla färger. Med bara guld och grönt skulle det gå att ta
// för målfyrverkeriet, och de två ska aldrig kunna förväxlas.
const CRGB HOL_ROCKET[] = {
    CRGB(255, 20, 8), CRGB(40, 90, 255), CRGB(255, 224, 0), CRGB(0, 200, 40),
    CRGB(255, 245, 215), CRGB(230, 40, 200), CRGB(140, 190, 255),
};
constexpr uint8_t HOL_ROCKET_N = sizeof(HOL_ROCKET) / sizeof(HOL_ROCKET[0]);
constexpr float   TAU_F        = 6.2831853f;

// Deterministiskt brus, 0–1. Samma frö ger samma värde på alla lampor, så
// alla skjuter samma raketer vid tolvslaget.
inline float hashf(uint32_t n) {
    n = (n << 13) ^ n;
    n = n * (n * n * 15731u + 789221u) + 1376312589u;
    return (n & 0x7fffffffu) / 2147483648.0f;
}

// Sinus med period i ms. Exakt över hela millis()-varvet.
inline float wave(uint32_t now, uint32_t periodMs, float phase = 0) {
    return sinf(TAU_F * (now % periodMs) / (float)periodMs + phase);
}

// Ett återkommande förlopp: vilket varv, och hur långt in i det (0–1).
struct Cycle { uint32_t n; float f; };
inline Cycle cycleOf(uint32_t now, uint32_t periodMs, uint32_t offsetMs) {
    const uint32_t x = now + offsetMs;
    return {x / periodMs, (x % periodMs) / (float)periodMs};
}

inline float edgeLen()                 { return gCount / 2.0f; }
inline float edgeK(uint16_t i)         { return (float)std::min<uint16_t>(i, gCount - 1 - i); }
inline float edgePos(bool right, float k) { return right ? gCount - 1 - k : k; }
inline uint8_t edgeCount(uint8_t at30) { return std::max<uint8_t>(3, (uint8_t)(at30 * gCount / 30.0f + 0.5f)); }

// Som splat(), men runt hela listen: spetsen är listens båda ändar, så en
// fläck där ska synas på båda sidor om den.
void splatRing(CRGB *out, float x, CRGB c, float v, float w) {
    for (uint16_t i = 0; i < gCount; i++) {
        float d = fabsf(i - x);
        d = std::min(d, gCount - d);
        const float g = expf(-sqf(d / w));
        if (g > 0.01f) out[i] += level(c, v * g);
    }
}

// Julafton: djuprött som andas, och snöflingor som singlar ner längs kanterna
// från toppen och smälter vid spetsen.
void drawRedSnow(uint32_t now) {
    const float E = edgeLen(), sc = E / 15;
    for (uint16_t i = 0; i < gCount; i++)
        leds[i] = level(HOL_RED, 70 + 18 * wave(now, 12566, edgeK(i) * 0.3f / sc));
    const uint8_t n = edgeCount(10);
    for (uint8_t j = 0; j < n; j++) {
        const uint32_t P = 7000 + (uint32_t)(hashf(j * 3 + 1) * 5000);
        const Cycle    c = cycleOf(now, P, (uint32_t)(hashf(j * 5 + 2) * P));
        const float    k = E + 0.5f - c.f * (E + 2) + 0.3f * sc * wave(now, 3696, j);
        const bool     right = hashf(c.n * 11 + j) > 0.5f;
        const float    v = (0.75f + 0.25f * wave(now, 698, j * 2.0f)) * clampf((k + 1) / 2.5f);
        splat(leds, edgePos(right, k), HOL_SNOW, 210 * v, 0.55f);
    }
}

// Juldagen: blankt julkulerött, och vita iskristaller som glimtar till och
// falnar här och där.
void drawFrost(uint32_t now) {
    for (uint16_t i = 0; i < gCount; i++) {
        CRGB c = level(HOL_RED, 120 + 25 * wave(now, 15708, i * 0.5f));
        const uint32_t P = 2200 + (uint32_t)(hashf(i * 19 + 3) * 2500);
        const Cycle    y = cycleOf(now, P, (uint32_t)(hashf(i * 23 + 4) * P));
        if (hashf(y.n * 29 + i * 7) > 0.55f) {
            const float g = y.f < 0.08f ? y.f / 0.08f : expf(-(y.f - 0.08f) * 7);
            c.nscale8_video((uint8_t)(255 * (1 - 0.6f * g)));
            c += level(HOL_SNOW, 230 * g);
        }
        leds[i] = c;
    }
}

// Nyårsafton: svagt guld, och bubblor som stiger längs kanterna, fortare
// uppåt, och spricker i en vit gnista i toppen.
void drawChampagne(uint32_t now) {
    const float E = edgeLen();
    const CRGB  bubble = blend(gold(255), HOL_WHITE, 140);
    fill_solid(leds, gCount, gold(18));
    const uint8_t n = edgeCount(10);
    for (uint8_t j = 0; j < n; j++) {
        const uint32_t P = 3000 + (uint32_t)(hashf(j * 9 + 5) * 2500);
        const Cycle    c = cycleOf(now, P, (uint32_t)(hashf(j * 4 + 6) * P));
        const bool     right = hashf(c.n * 13 + j) > 0.5f;
        if (c.f < 0.93f)
            splat(leds, edgePos(right, powf(c.f / 0.93f, 1.5f) * (E - 0.5f) - 0.3f), bubble,
                  110 + 70 * c.f, 0.5f);
        else
            splat(leds, edgePos(right, E - 1), HOL_WHITE, 200 * (1 - (c.f - 0.93f) / 0.07f), 0.9f);
    }
}

// En raket: stiger i UP sekunder längs en kant till kb, slår ut, och
// gnistorna sprider sig åt båda håll och sjunker mot spetsen.
void drawRocket(float s, uint32_t id, float t0, bool right, float kb, float ci, bool crackle) {
    const float a = s - t0, UP = 0.7f, sc = edgeLen() / 15;
    if (a < 0 || a > 4) return;
    if (a < UP) {
        const float k = kb * (1 - sqf(1 - a / UP));
        splat(leds, edgePos(right, k), HOL_WHITE, 130, 0.45f);
        splat(leds, edgePos(right, k - 1.2f * sc), HOL_EMBER, 70, 0.7f);
        return;
    }
    const float b = a - UP;
    const CRGB  col = HOL_ROCKET[std::min<uint8_t>(HOL_ROCKET_N - 1, (uint8_t)(ci * HOL_ROCKET_N))];
    const float c = edgePos(right, kb - b * 1.1f * sc);
    const float spread = 5 * sc * b / (1 + b), v = expf(-b * 1.5f);
    if (b < 0.15f) splatRing(leds, c, HOL_WHITE, 255 * (1 - b / 0.15f), 1.6f);
    splatRing(leds, c, col, 140 * v, 1 + spread * 0.5f);
    splatRing(leds, c - spread, col, 230 * v, 0.8f);
    splatRing(leds, c + spread, col, 230 * v, 0.8f);
    if (crackle && b > 1) {
        const uint32_t tick = (uint32_t)(s * 18);
        for (uint8_t m = 0; m < 4; m++) {
            if (hashf(tick * 7 + m * 31 + id) > 0.5f) continue;
            splatRing(leds, c + (hashf(id * 7 + m) - 0.5f) * spread * 2.6f, HOL_WHITE,
                      190 * expf(-(b - 1) * 1.1f), 0.4f);
        }
    }
}

// Fyrverkeriet efter tolvslaget, s sekunder in. Raketerna räknas fram ur
// bruset varje bildruta i stället för att ligga i en tabell: några hundra
// varv med hashf() är billigare än minnet. Tätt första minuten, glesare efter
// hand, de sista runt NEWYEAR_FIREWORKS_S.
void drawFireworks(float s) {
    const float top = edgeLen() - 1;
    drawRocket(s, 900, 0, false, top - 0.5f, 0.3f, true);   // första salvan, från båda kanterna
    drawRocket(s, 901, 0, true,  top - 0.5f, 0.3f, true);
    float tt = 0.1f;
    for (uint32_t id = 0; tt < NEWYEAR_FIREWORKS_S && tt <= s; id++) {
        const float gap = tt < 45 ? 0.35f : tt < 180 ? 0.35f + (tt - 45) / 135 * 1.8f
                                                     : 2.15f + (tt - 180) / 420 * 7;
        if (s - tt <= 4)
            drawRocket(s, id, tt, hashf(id * 3 + 1) > 0.5f, (0.5f + hashf(id * 5 + 2) * 0.5f) * top,
                       hashf(id * 7 + 3), hashf(id * 11 + 4) > 0.6f);
        tt += gap * (0.5f + hashf(id * 13 + 5));
    }
}

// Nyår. Champagne hela kvällen, och kring tolvslaget:
//   −60 s  guld fyller kanterna nerifrån, en svag puls varje sekund
//   −10 s  tio slag: varje sekund blixtrar lampan och en bit släcks uppifrån
//     0    vit blixt, sedan fyrverkeriet, och champagnen tonar tillbaka
void drawNewYear(uint32_t now) {
    const float s = (gNyRelMs + (int32_t)(now - gNyAt)) / 1000.0f;
    const float E = edgeLen();
    if (s < -60 || s >= NEWYEAR_FIREWORKS_S + 40) { drawChampagne(now); return; }

    if (s < -10) {
        drawChampagne(now);
        nscale8(leds, gCount, (uint8_t)(255 * (1 - clampf((s + 60) / 6))));
        const float lvl  = (s + 60) / 50 * E;
        const float tick = expf(-(s - floorf(s)) * 6);
        for (uint16_t i = 0; i < gCount; i++) {
            const float k = edgeK(i), head = expf(-sqf((k - lvl) / 0.9f));
            leds[i] += level(blend(gold(255), HOL_WHITE, (uint8_t)(head * 0.7f * 255)),
                             (120 + 40 * tick) * clampf(lvl - k) + 90 * head);
        }
        return;
    }

    if (s < 0) {
        const int   rem   = (int)ceilf(-s);                 // 10 … 1
        const float frac  = s - floorf(s), flash = expf(-frac * 5);
        const float lvl   = E * rem / 10, prev = E * (rem + 1) / 10;
        const CRGB  col   = blend(gold(255), HOL_WHITE, (uint8_t)(flash * 0.6f * 255));
        for (uint16_t i = 0; i < gCount; i++) {
            const float k = edgeK(i);
            leds[i] = level(col, (140 + 110 * flash) * clampf(lvl - k));
            if (rem < 10 && k >= lvl - 0.01f && k < prev)   // biten som just slocknade falnar
                leds[i] += level(HOL_EMBER, 170 * sqf(1 - frac));
        }
        return;
    }

    if (s > NEWYEAR_FIREWORKS_S) {
        drawChampagne(now);
        nscale8(leds, gCount, (uint8_t)(255 * clampf((s - NEWYEAR_FIREWORKS_S) / 20)));
    } else {
        fill_solid(leds, gCount, CRGB::Black);
    }
    if (s < 1.5f) {
        const CRGB f = level(HOL_WHITE, 255 * expf(-s * 2.5f));
        for (uint16_t i = 0; i < gCount; i++) leds[i] += f;
    }
    drawFireworks(s);
}

void drawHoliday(Holiday h, uint32_t now) {
    switch (h) {
        case HOLIDAY_XMAS_EVE: drawRedSnow(now);  break;
        case HOLIDAY_XMAS_DAY: drawFrost(now);    break;
        case HOLIDAY_NEW_YEAR: drawNewYear(now);  break;
        default:               fill_solid(leds, gCount, CRGB::Black); break;
    }
}

// ── Ljuset mellan matcher ───────────────────────────────────────────────────
// Det standby ritar. Antingen en vald effekt, eller en växling mellan flera där
// den gamla tonas över i den nya i stället för att klippas. Övertoningen ritar
// båda en bildruta i taget: den gamla i idleFrom, den nya i leds, och blandar.
// Det går för att ingen av effekterna här bygger på förra bildrutan.
IdleFx   gIdleFx        = IDLE_GLOW;
bool     gIdleCycle     = false;
uint8_t  gIdleSet       = IDLE_SET_ALL;
uint32_t gIdleDwellMs   = IDLE_DWELL_DEFAULT_MIN * 60000UL;
// Det som visas och det som tonas ut: ett IdleFx, eller HOLIDAY_FX + en
// Holiday när helgljuset står på. Övertoningen behandlar båda lika.
constexpr uint8_t HOLIDAY_FX = 16;
uint8_t  gIdleShown     = IDLE_GLOW;
uint8_t  gIdlePrev      = IDLE_GLOW;
uint32_t gIdleSince     = 0;         // när gIdleShown tändes — effektens nolltid
uint32_t gIdlePrevSince = 0;
uint32_t gIdleSwitchAt  = 0;         // 0 = ingen övertoning pågår
CRGB     idleFrom[LED_COUNT_MAX];

// Effekten som ska synas nu. Växlingen räknar på clk() rakt av och inte på
// tiden i standby, så att en match eller ett mål emellan inte nollar
// turordningen — annars skulle första effekten i urvalet visas om och om igen.
IdleFx idleWanted(uint32_t now) {
    if (!gIdleCycle) return gIdleFx;
    uint8_t n = 0;
    for (uint8_t b = 0; b < IDLE_FX_COUNT; b++) n += (gIdleSet >> b) & 1;
    if (!n) return IDLE_GLOW;
    uint8_t slot = (now / gIdleDwellMs) % n;
    for (uint8_t b = 0; b < IDLE_FX_COUNT; b++)
        if (((gIdleSet >> b) & 1) && slot-- == 0) return (IdleFx)b;
    return IDLE_GLOW;
}

void drawIdleFx(uint8_t fx, uint32_t since) {
    if (fx >= HOLIDAY_FX) { drawHoliday((Holiday)(fx - HOLIDAY_FX), clk()); return; }
    switch (fx) {
        case IDLE_COMETS: drawWinComets();         break;
        case IDLE_BLOCKS: drawWalkonBlocks(since); break;
        case IDLE_LINE:   drawWalkonLine(since);   break;
        case IDLE_GLOW:
        default:
            // Vann laget senast blir glöden kometer, som den alltid blivit.
            if (gSparkles) {
                drawWinComets();
            } else {
                drawGlow(GLOW_MIN_VAL, GLOW_MAX_VAL, GLOW_BPM);
                updateSparkles();
            }
            break;
    }
}

void drawIdle() {
    const uint32_t now  = clk();
    const uint8_t  want = gHoliday ? HOLIDAY_FX + gHoliday : (uint8_t)idleWanted(now);
    if (want != gIdleShown) {
        gIdlePrev      = gIdleShown;
        gIdlePrevSince = gIdleSince;
        gIdleShown     = want;
        gIdleSince     = now;
        gIdleSwitchAt  = now | 1;
    }

    const uint32_t into = now - gIdleSwitchAt;
    if (gIdleSwitchAt && into < IDLE_XFADE_MS) {
        drawIdleFx(gIdlePrev, gIdlePrevSince);
        memcpy(idleFrom, leds, gCount * sizeof(CRGB));
        drawIdleFx(gIdleShown, gIdleSince);
        const uint8_t keep = 255 - (uint8_t)(smoothf(into / (float)IDLE_XFADE_MS) * 255);
        for (uint16_t i = 0; i < gCount; i++) nblend(leds[i], idleFrom[i], keep);
        return;
    }
    gIdleSwitchAt = 0;
    drawIdleFx(gIdleShown, gIdleSince);
}

// Suck vid motståndarmål: allt faller ihop mot mörker och hämtar sig.
void applySigh() {
    if (!gSighStart) return;
    const uint32_t a = clk() - gSighStart;
    if (a >= SIGH_MS) { gSighStart = 0; return; }
    const float m = a < 400 ? lerpf(1, 0.05f, a / 400.0f)
                            : lerpf(0.05f, 1, smoothf((a - 400) / (float)(SIGH_MS - 400)));
    nscale8(leds, gCount, (uint8_t)(m * 255));
}

// ── Övriga lägen ────────────────────────────────────────────────────────────
// Samma rytm och samma amplitud i båda portallägena — det är färgen som
// skiljer dem åt.
//   grön = "anslut till mitt nät"     röd = "ditt WiFi svarar inte"
//
// Mättnaden skiljer sig också, och inte av slarv: grönt måste köras på full
// mättnad, för den gnutta vitt som gör rött mjukare gör grönt mintfärgat och
// därmed omöjligt att läsa som lagets färg. Rött tål 235 och blir mindre platt
// av det.
constexpr uint8_t PORTAL_HUE = 104;          // Björklövens gröna

void drawPortal(uint8_t hue, uint8_t sat) {
    const uint8_t v = beatsin8(20, 25, 190);
    fill_solid(leds, gCount, CHSV(hue, sat, v));
}

// Uppackningen: segerdansen, som tonar över i den gröna pulsen. Pulsen går på
// klockan och inte på lägets ålder, så bytet till LED_PORTAL efteråt syns inte.
void drawWelcome(float dt) {
    const uint32_t age = clk() - gModeSince;
    drawPortal(PORTAL_HUE, 255);
    if (age >= WELCOME_MS) return;

    danceBlocks(age);
    const uint32_t left = WELCOME_MS - age;
    if (left > WELCOME_OUT_MS) {
        memcpy(leds, fx, gCount * sizeof(CRGB));
        spawnSparkles(20, dt);
    } else {
        const uint8_t keep = (uint8_t)(255 * smoothf(left / (float)WELCOME_OUT_MS));
        for (uint16_t i = 0; i < gCount; i++) nblend(leds[i], fx[i], keep);
    }
    updateSparkles();
    if (age < WELCOME_IN_MS)
        nscale8(leds, gCount, (uint8_t)(255 * smoothf(age / (float)WELCOME_IN_MS)));
}

void drawConnecting() {
    fadeToBlackBy(leds, gCount, 28);
    const uint16_t pos = (clk() / 18) % gCount;
    leds[pos] = gold(255);
}

// Ljuset flödar in från ena änden och blir stående. Vid 700 ms lyser hela
// listen, och det är det enda tillfället då varje diod syns tänd samtidigt —
// bättre diagnostik än ett svep, där en död diod bara ser ut som en lucka i
// efterglöden.
//
// Medvetet en flod och inte en stapel: förloppsstapeln (LED_WORKING) fyller
// också från noll, men med mörk kropp och ett ensamt ljust huvud. Här är
// kroppen full styrka och kanten mjuk, så de två går inte att förväxla. Och
// inte heller ett jagande ljus — LED_CONNECTING tar vid direkt efteråt, och
// två gula punkter med svans efter varandra läses som en enda animation.
//
// Kanten räknas i 8.8-fixpunkt (256 steg per diod) så att den kan tona mellan
// dioderna i stället för att hoppa en hel diod i taget.
void drawBoot() {
    const uint32_t e = clk() - gModeSince;

    // Kanten går 3 dioder förbi listens slut, annars hinner de sista aldrig
    // upp i full styrka innan tiden är ute.
    const int32_t edge = map(constrain(e, 0, BOOT_FILL_MS), 0, BOOT_FILL_MS,
                             0, gCount * 256 + BOOT_EDGE_SOFTNESS);

    for (uint16_t i = 0; i < gCount; i++) {
        const int32_t d = edge - (int32_t)i * 256;      // hur långt bakom kanten
        uint8_t level;
        if      (d <= 0)                    level = 0;
        else if (d >= BOOT_EDGE_SOFTNESS)   level = 255;
        else                                level = (uint8_t)(d * 255 / BOOT_EDGE_SOFTNESS);
        leds[i] = gold(level);
    }
}

// ── Uppstartsförlopp ────────────────────────────────────────────────────────
// Huvudet markerar steget som pågår just nu. Medvetet en stapel utan egen
// rörelse: stegen är få och långa, och mellan dem väntar lampan på ett svar.
// Det som står stilla ska se ut att stå stilla med flit.
void drawWorking() {
    fill_solid(leds, gCount, CRGB::Black);
    for (uint16_t i = 0; i < gWorkLit && i < gCount; i++) leds[i] = gold(WORK_BODY_VAL);
    if (gWorkLit < gCount) leds[gWorkLit] = gold(255);
}

// Till skillnad från drawWorking() får den här röra sig: en OTA-nedladdning är
// en ström, förloppet uppdateras kontinuerligt och processorn är ledig. Ett
// pulserande huvud betyder "data flödar"; ett stillastående betyder "väntar".
//
// Medvetet dämpad. Det här är den enda animationen som ritas medan radion tar
// emot kontinuerligt och flashen skrivs, och den växer dessutom mot full list
// just som nedladdningen är som längst gången. Se UPDATE_BODY_VAL i config.h.
void drawUpdating() {
    // Samma golv som uppstartsstapeln — se BAR_MIN_LIT i config.h.
    const uint16_t lit = BAR_MIN_LIT +
                         (uint16_t)((uint32_t)gUpdatePercent * (gCount - BAR_MIN_LIT) / 100);
    fill_solid(leds, gCount, CRGB::Black);
    for (uint16_t i = 0; i < lit && i < gCount; i++) leds[i] = gold(UPDATE_BODY_VAL);
    if (lit < gCount) leds[lit] = gold(beatsin8(120, 4, UPDATE_HEAD_VAL));
}

void drawError() {
    const uint8_t v = beatsin8(12, 6, 70);
    fill_solid(leds, gCount, CHSV(0, 230, v));
}

// ── Olåsta interna ──────────────────────────────────────────────────────────
// Det publika API:ts kroppar, för anrop inifrån där låset redan hålls. Se Guard.
void setModeImpl(LedMode m) {
    if (gLocked) return;
    forceMode(m);
}

// Nytt mål under pågående fyrverkeri: förläng istället för att starta om,
// annars tappar man stroboskopet vid snabba 2-mål. Vikten får bara växa —
// en kvittering direkt efter ett vanligt mål ska få den stora varianten.
void fireGoal(uint32_t now, uint8_t importance) {
    const uint32_t until = now + goalDurationMs(importance);
    if (gMode != LED_GOAL) {
        gGoalStart = now;
        gGoalImp   = importance;
        gGoalUntil = until;
    } else {
        if (importance > gGoalImp) gGoalImp = importance;
        if ((int32_t)(until - gGoalUntil) > 0) gGoalUntil = until;
    }
    pushEvent(Leds::EV_GOAL, importance);
    forceMode(LED_GOAL);
}

void startSigh() {
    gSighStart = clk() | 1;       // 0 betyder "ingen suck"
    pushEvent(Leds::EV_SIGH, 0);
}

// ── Bildrutan ───────────────────────────────────────────────────────────────
// Anropas bara av rendertasken, med låset taget.
void renderFrame() {
    gStats.frames++;
    if (gPatternOn) {
        memcpy(leds, gPattern, sizeof(CRGB) * gCount);
        show(gPatternBri);
        return;
    }
    const uint32_t now = clk();
    // Klämman gör en stall — flashskrivning, en tappad takt — osynlig för
    // fasackumulatorerna: de tar ett normalt steg i stället för ett språng.
    const float dt = gPrevFrame ? std::min(now - gPrevFrame, 100u) / 1000.0f : 0;
    gPrevFrame = now;

    // Målfyrverkeriet och segerdansen tar slut av sig själva
    if (gMode == LED_GOAL && (int32_t)(now - gGoalUntil) >= 0)
        forceMode(gLocked ? gLockedMode : LED_STANDBY);
    if (gMode == LED_DANCE && now - gModeSince >= DANCE_MS)
        forceMode(gLocked ? gLockedMode : LED_VICTORY);
    if (gMode == LED_WELCOME && now - gModeSince >= WELCOME_MS)
        forceMode(gLocked ? gLockedMode : LED_PORTAL);

    // Köade mål vars tv-fördröjning gått ut. Flera kan förfalla samma bildruta;
    // fireGoal() staplar dem då precis som två snabba mål i realtid.
    while (gPendingCount && (int32_t)(now - gPendingAt[0]) >= 0) {
        const uint8_t imp = gPendingImp[0];
        for (uint8_t i = 1; i < gPendingCount; i++) {
            gPendingAt[i - 1]  = gPendingAt[i];
            gPendingImp[i - 1] = gPendingImp[i];
        }
        gPendingCount--;
        fireGoal(now, imp);
    }

    // Köade suckar, efter målen ovan. Sucken syns aldrig över ett fyrverkeri
    // (se applySigh nedan), och en ny suck ovanpå en pågående blir en. Kommer
    // båda lagens mål i samma ställning (2–0 → 3–1) tänds målet först och
    // sucken när fyrverkeriet är slut — en reaktion per mål, båda synliga.
    if (gSighCount && (int32_t)(now - gSighAt[0]) >= 0 && gMode != LED_GOAL &&
        (!gSighStart || now - gSighStart >= SIGH_MS)) {
        for (uint8_t i = 1; i < gSighCount; i++) gSighAt[i - 1] = gSighAt[i];
        gSighCount--;
        startSigh();
    }

    switch (gMode) {
        case LED_BOOT:       drawBoot();       break;
        case LED_PORTAL:       drawPortal(PORTAL_HUE, 255); break;
        case LED_PORTAL_RETRY: drawPortal(0, 235);   break;   // röd
        case LED_CONNECTING: drawConnecting(); break;
        case LED_WORKING:    drawWorking();    break;
        case LED_UPDATING:   drawUpdating();   break;
        case LED_ERROR:      drawError();      break;
        case LED_GOAL:       drawGoal();       break;
        case LED_VICTORY:    drawVictory();    break;
        case LED_LIVE:       drawLive(dt);     break;
        case LED_INTERMISSION: drawIntermission(); break;
        case LED_OVERTIME:   drawOvertime();   break;
        case LED_DANCE:      drawDance(dt);    break;
        case LED_WALKON_BLOCKS: drawWalkonBlocks(gModeSince); break;
        case LED_WALKON_LINE:   drawWalkonLine(gModeSince);   break;
        case LED_COUNTDOWN:     drawCountdown(dt);            break;
        case LED_WELCOME:       drawWelcome(dt);              break;

        case LED_STANDBY:
        default:
            drawIdle();
            break;
    }

    // Sucken läggs över de lugna lägena, aldrig över ett fyrverkeri.
    if (gMode == LED_LIVE || gMode == LED_INTERMISSION || gMode == LED_OVERTIME ||
        gMode == LED_STANDBY)
        applySigh();

    // Lampläget skalar bara det som skickas ut — leds[] lämnas orört, flera
    // effekter bygger vidare på förra bildrutan.
    const bool setup = gMode == LED_PORTAL || gMode == LED_PORTAL_RETRY ||
                       gMode == LED_WELCOME ||
                       (gShowSetup && (gMode == LED_BOOT || gMode == LED_CONNECTING ||
                                       gMode == LED_WORKING));
    const float target = gDark && !gLocked && !setup ? 0.0f : 1.0f;
    const float step   = dt * 1000.0f / LAMP_FADE_MS;
    gFade = target > gFade ? std::min(target, gFade + step) : std::max(target, gFade - step);

    show(scale8(FastLED.getBrightness(), (uint8_t)(gFade * 255)));
}

// Rendertasken. Takten hålls av vTaskDelayUntil, inte av clk()-jämförelser,
// så bildrutorna ligger jämnt oavsett hur länge ritandet tog.
void renderTask(void *) {
    TickType_t last = xTaskGetTickCount();
    TickType_t prev = last;
    for (;;) {
        {
            Vakthund::ledStage = Vakthund::LED_LOCK;
            Guard g;
            Vakthund::ledStage = Vakthund::LED_DRAW;
            const TickType_t t = xTaskGetTickCount();
            // Mer än dubbla takten sedan förra bildrutan: en tappad bildruta.
            // Efter ett flashfönster är förseningen planerad och räknas för sig.
            if ((t - prev) > 2 * pdMS_TO_TICKS(1000 / FPS)) {
                if (gFlashWaited) gStats.flashLate++;
                else              gStats.late++;
            }
            gFlashWaited = false;
            prev = t;
            const uint32_t t0 = micros();
            // Fryst klocka: tasken håller takten men ritar ingenting. Det gör
            // Leds::testStep(), som driver klockan själv.
            if (!gClockFrozen) renderFrame();
            const uint32_t us = micros() - t0;
            if (us > gStats.frameMaxUs) gStats.frameMaxUs = us;
        }
        Vakthund::ledStage = Vakthund::LED_SLEEP;
        esp_task_wdt_reset();
        Vakthund::ledFedMs = millis();
        // Efter en stall (flashskrivning, ett show() som fick ge upp) ligger
        // `last` långt efter. vTaskDelayUntil skulle då rita ikapp med en skur
        // bildrutor rygg mot rygg — det som gått förlorat är ändå förlorat.
        const TickType_t now = xTaskGetTickCount();
        if ((int32_t)(now - last) > (int32_t)pdMS_TO_TICKS(50)) last = now;
        vTaskDelayUntil(&last, pdMS_TO_TICKS(1000 / FPS));
    }
}

}  // namespace

// ─────────────────────────────────────────────────────────────────────────────
namespace Leds {

// Båda drivrutinerna är registrerade hela tiden; det är den här som avgör vilken
// som skriver ut. FastLED kan inte ta bort en drivrutin, så att byta list utan
// omstart går bara till så här.
//
// Den avstängda får dessutom längden noll. show() hoppar över avstängda, men
// strömtaket räknar ihop varje registrerad drivrutins buffert oavsett — med
// full längd på båda skulle budgeten i praktiken halveras. Så är det medan
// ingen list är vald, och det är ett rimligt pris för att portalen syns.
void applyStrip(LedStrip strip, uint16_t count) {
    const bool ws  = strip != LED_STRIP_APA102;
    const bool apa = strip == LED_STRIP_APA102 || strip == LED_STRIP_UNSET;
    // Samma utgång för WS2812B och SK6812; RGBW skickar den packade bufferten.
    gRgbw  = strip == LED_STRIP_SK6812;
    gStrip = strip;
    if (gRgbw) {
        memset(rgbwRaw, 0, sizeof(rgbwRaw));
        gWs2812->setLeds(rgbwRaw, rgbwRawLen(count));
    } else {
        gWs2812->setLeds(leds, ws ? count : 0);
    }
    gWs2812->setEnabled(ws);
    gApa102->setLeds(leds, apa ? count : 0);
    gApa102->setEnabled(apa);
    gCount = count;
}

void begin(LedStrip strip, uint16_t count) {
    if (!gLock) gLock = xSemaphoreCreateMutex();

    gWs2812 = &FastLED.addLeds<WS2812B, LED_WS2812_PIN, LED_WS2812_ORDER>(leds, LED_COUNT_MAX);
    gApa102 = &FastLED.addLeds<APA102, LED_APA102_DATA, LED_APA102_CLOCK, LED_APA102_ORDER,
                               DATA_RATE_MHZ(LED_APA102_MHZ)>(leds, LED_COUNT_MAX);
    gWs2812->setCorrection(LED_COLOR_CORRECTION);
    gApa102->setCorrection(LED_COLOR_CORRECTION);
    applyStrip(strip, constrain(count, LED_COUNT_MIN, LED_COUNT_MAX));

    FastLED.setMaxPowerInVoltsAndMilliamps(LED_PSU_VOLTS, LED_MAX_MILLIAMPS);
    FastLED.setDither(LED_DITHER);       // mjukar upp glödens smala nivåband
    // Den första show() avgör var RMT-avbrottet allokeras, och den sker här i
    // loopTask — alltså på kärna 1, samma kärna som rendertasken sedan ritar på.
    FastLED.clear(true);
    memset(sparkleLevel, 0, sizeof(sparkleLevel));
    gModeSince = clk();
    Logg.printf("[led] %s, %u dioder\n", stripName(strip), gCount);
}

// Kärna 1 är loopTasks, och det är där RMT-avbrottet ligger; WiFi och lwIP har
// kärna 0 för sig själva. Prio 2, ett steg över loopTask, så att bildrutan går
// före även mitt i ett CPU-bundet TLS-handslag — den tar bara någon millisekund
// och lämnar sedan tillbaka kärnan i vTaskDelayUntil.
//
// Tasken prenumererar på vakthunden. Hänger show() trots tidsgränsen i
// platformio.ini blir det en task_wdt-omstart som syns i telemetrin, i stället
// för en lampa som står still och en loop() som tyst väntar på låset.
void start() {
    if (gTask) return;
    xTaskCreatePinnedToCore(renderTask, "leds", LED_TASK_STACK, nullptr, 2, &gTask, 1);
    if (esp_task_wdt_add(gTask) != ESP_OK)
        Logg.println("[led] rendertasken står utan vakthund");
}

// Utan lås: läser bara taskens egen bokföring.
uint32_t stackFree() {
    return gTask ? uxTaskGetStackHighWaterMark(gTask) : 0;
}

const char *modeName(LedMode m) {
    switch (m) {
        case LED_BOOT:         return "Uppstart — gult flödar in";
        case LED_PORTAL:       return "Setup — grön puls";
        case LED_PORTAL_RETRY: return "WiFi svarar inte — röd puls";
        case LED_CONNECTING:   return "Ansluter — gul punkt som jagar";
        case LED_WORKING:      return "Arbetar — gul stapel";
        case LED_STANDBY:      return "Standby — långsam gul glöd";
        case LED_LIVE:         return "Match pågår — bärnstensglöd";
        case LED_GOAL:         return "Mål! — fyrverkeri";
        case LED_VICTORY:      return "Vann senaste matchen — lugna kometer";
        case LED_UPDATING:     return "Uppdaterar — gul stapel som fylls";
        case LED_ERROR:        return "Ingen data — rött andetag";
        case LED_INTERMISSION: return "Paus — timglas";
        case LED_OVERTIME:     return "Övertid — dragkamp";
        case LED_DANCE:        return "Segerdans — slutsignal, vi vann";
        case LED_WALKON_BLOCKS: return "Intåg — grönt och gult som byter";
        case LED_WALKON_LINE:   return "Intåg — grön linje från mitten";
        case LED_COUNTDOWN:     return "Matchdag — ljusshow som räknar ner";
        case LED_WELCOME:       return "Första starten — segerdans, sedan grön puls";
    }
    return "?";
}

void configure(LedStrip strip, uint16_t count) {
    count = constrain(count, LED_COUNT_MIN, LED_COUNT_MAX);

    {
        Guard g;
        // Släck med den gamla uppsättningen innan bytet: en list som kopplas bort
        // fryser annars på sista bildrutan, och en list som kortas behåller svansen
        // tänd bortom det nya slutet.
        fill_solid(leds, LED_COUNT_MAX, CRGB::Black);
        show();

        applyStrip(strip, count);
        memset(sparkleLevel, 0, sizeof(sparkleLevel));
    }
    Logg.printf("[led] byter till %s, %u dioder\n", stripName(strip), gCount);
}

const char *stripName(LedStrip strip) {
    switch (strip) {
        case LED_STRIP_WS2812: return "WS2812B";
        case LED_STRIP_APA102: return "APA102/DotStar";
        case LED_STRIP_SK6812: return "SK6812 RGBW";
        default:               return "inte vald";
    }
}

void setMode(LedMode m) { Guard g; setModeImpl(m); }

bool setModeIfIdle(LedMode m) {
    Guard g;
    if (gMode == LED_GOAL || gMode == LED_DANCE || gMode == LED_UPDATING) return false;
    setModeImpl(m);
    return true;
}

void lockMode(LedMode m) {
    Guard g;
    gLocked     = true;
    gLockedMode = m;
    gMode       = m;
    gModeSince  = clk();          // alltid om från början, även samma läge
    pushEvent(Leds::EV_MODE, m);
}

void unlockMode() { Guard g; gLocked = false; }

LedMode mode() { Guard g; return gMode; }

void setSparkles(bool on) { Guard g; gSparkles = on; }

void setIdle(IdleFx fx, bool cycle, uint8_t set, uint8_t dwellMin) {
    Guard g;
    gIdleFx      = fx < IDLE_FX_COUNT ? fx : IDLE_GLOW;
    gIdleCycle   = cycle;
    gIdleSet     = set & IDLE_SET_ALL;
    gIdleDwellMs = (dwellMin ? dwellMin : IDLE_DWELL_DEFAULT_MIN) * 60000UL;
}

IdleFx idleNow() {
    Guard g;
    return gIdleShown < IDLE_FX_COUNT ? (IdleFx)gIdleShown : idleWanted(clk());
}

void setHoliday(Holiday h, int32_t msFromMidnight) {
    Guard g;
    gHoliday = h <= HOLIDAY_NEW_YEAR ? h : HOLIDAY_NONE;
    gNyRelMs = msFromMidnight;
    gNyAt    = clk();
}

Holiday holiday() { Guard g; return gHoliday; }

const char *holidayName(Holiday h) {
    switch (h) {
        case HOLIDAY_XMAS_EVE: return "Julafton — snö på rött";
        case HOLIDAY_XMAS_DAY: return "Juldagen — rimfrost";
        case HOLIDAY_NEW_YEAR: return "Nyår — champagne och tolvslaget";
        default:               return "—";
    }
}

const char *idleName(IdleFx fx) {
    switch (fx) {
        case IDLE_GLOW:   return "Standby-glöd";
        case IDLE_COMETS: return "Gröna kometer";
        case IDLE_BLOCKS: return "Grönt och gult som byter";
        case IDLE_LINE:   return "Grön linje från mitten";
        default:          return "?";
    }
}
bool sparkles() { Guard g; return gSparkles; }

void triggerGoal(uint32_t delayMs, uint8_t importance) {
    Guard g;
    const uint32_t now = clk();

    if (delayMs) {
        if (gPendingCount >= GOAL_QUEUE_MAX) {
            // Sex obesvarade mål inom fördröjningen händer inte i en hockeymatch.
            // Skulle det ändå ske är det bättre att tappa ett än att tappa kön.
            Logg.println("[led] målkön full — hoppar över fördröjningen");
            delayMs = 0;
        } else {
            const uint32_t at = now + delayMs;
            // Insättning i tidsordning. Fördröjningen kan ha ändrats mellan två
            // mål, så ankomstordningen är inte nödvändigtvis tidsordningen.
            uint8_t i = gPendingCount;
            while (i && (int32_t)(gPendingAt[i - 1] - at) > 0) {
                gPendingAt[i]  = gPendingAt[i - 1];
                gPendingImp[i] = gPendingImp[i - 1];
                i--;
            }
            gPendingAt[i]  = at;
            gPendingImp[i] = importance;
            gPendingCount++;
            return;
        }
    }

    fireGoal(now, importance);
}

void sigh(uint32_t delayMs) {
    Guard g;
    // Även utan fördröjning går sucken via kön: rendertasken tänder den när
    // inget fyrverkeri pågår och förra sucken är slut, oftast nästa bildruta.
    if (gSighCount >= GOAL_QUEUE_MAX) {
        // Som målkön: hellre en suck för mycket i otid än att tappa kön.
        Logg.println("[led] suckkön full — suckar direkt");
        startSigh();
        return;
    }
    const uint32_t at = clk() + delayMs;
    // Insättning i tidsordning, fördröjningen kan ha ändrats mellan två mål.
    uint8_t i = gSighCount;
    while (i && (int32_t)(gSighAt[i - 1] - at) > 0) {
        gSighAt[i] = gSighAt[i - 1];
        i--;
    }
    gSighAt[i] = at;
    gSighCount++;
}

void setMood(const MatchMood &m) { Guard g; gMood = m; }

void setCountdown(int32_t secondsLeft) {
    Guard g;
    // Fryst klocka: tiden kvar sattes av testReset() och går på listens
    // klocka därifrån. Den verkliga tiden till matchen får inte rubba den.
    if (gClockFrozen) return;
    gCdLeft = secondsLeft;
    gCdAt   = clk();
}

void dance() { Guard g; forceMode(LED_DANCE); }

uint8_t pendingGoals() { Guard g; return gPendingCount; }

uint32_t pendingGoalInMs() {
    Guard g;
    if (!gPendingCount) return 0;
    const int32_t left = (int32_t)(gPendingAt[0] - clk());
    return left > 0 ? (uint32_t)left : 0;
}

void clearPendingGoals() { Guard g; gPendingCount = 0; gSighCount = 0; }

void setDark(bool dark, bool instant) {
    Guard g;
    gDark = dark;
    if (instant) gFade = dark ? 0.0f : 1.0f;
}
void setShowSetup(bool on)   { Guard g; gShowSetup = on; }

void setBrightness(uint8_t b) { Guard g; FastLED.setBrightness(b); }

void flashBegin() {
    // Vänta in en färdig bildruta, så att skrivningen får hela perioden fram
    // till nästa. En sektorskrivning (~12 ms) ryms då utan att någon bildruta
    // kommer sent; en blockradering (~150 ms) gör det inte, men avbryter
    // aldrig en utskrift. Står rendertasken (fryst klocka, ej startad) väntar
    // vi högst två perioder.
    if (gTask) {
        const uint32_t n  = gStats.frames;
        const uint32_t t0 = millis();
        while (gStats.frames == n && millis() - t0 < 2 * 1000 / FPS) vTaskDelay(1);
    }
    xSemaphoreTake(gLock, portMAX_DELAY);
    gFlashT0 = micros();
}

void flashEnd() {
    const uint32_t us = micros() - gFlashT0;
    gStats.flashOps++;
    if (us > gStats.flashMaxUs) gStats.flashMaxUs = us;
    gFlashWaited = true;
    xSemaphoreGive(gLock);
}

void setUpdateProgress(uint8_t percent) {
    Guard g;
    gUpdatePercent = percent > 100 ? 100 : percent;
    setModeImpl(LED_UPDATING);
}

void setWorkProgress(uint8_t done, uint8_t total) {
    Guard g;
    if (done > total) done = total;
    // Förloppet skalas in i intervallet [WORK_MIN_LIT, gCount] i stället för
    // [0, gCount]. Nollförloppet ska synas som en stapel som just startat,
    // inte som en släckt list.
    gWorkLit = total
        ? BAR_MIN_LIT + (uint16_t)((uint32_t)done * (gCount - BAR_MIN_LIT) / total)
        : BAR_MIN_LIT;
    setModeImpl(LED_WORKING);
}

void blank() {
    Guard g;
    fill_solid(leds, gCount, CRGB::Black);
    show();
}

// ── Testriggen ──────────────────────────────────────────────────────────────
bool takeEvent(Event &e) {
    Guard g;
    if (!gEvLen) return false;
    e = gEv[gEvHead];
    gEvHead = (gEvHead + 1) % EV_QUEUE;
    gEvLen--;
    return true;
}

uint32_t eventsLost() { Guard g; return gEvLost; }

RenderStats renderStats(bool reset) {
    Guard g;
    const RenderStats s = gStats;
    if (reset) {
        gStats.late = gStats.showMaxUs = gStats.frameMaxUs = 0;   // räknarna står kvar
        gStats.flashLate = gStats.flashMaxUs = 0;
    }
    return s;
}

Frame frame() {
    Guard g;
    Frame f;
    f.count      = gCount;
    for (uint16_t i = 0; i < gCount; i++) {
        f.rgb[i * 3]     = leds[i].r;
        f.rgb[i * 3 + 1] = leds[i].g;
        f.rgb[i * 3 + 2] = leds[i].b;
    }
    f.brightness = gPatternOn ? gPatternBri : FastLED.getBrightness();
    f.fade       = gPatternOn ? 255 : (uint8_t)(gFade * 255);
    const uint8_t eff = scale8(f.brightness, f.fade);
    // Det strömtaket gör av bildrutan: FastLED räknar fram samma tal i show().
    f.limited = calculate_max_brightness_for_power_vmA(leds, gCount, eff, LED_PSU_VOLTS,
                                                       LED_MAX_MILLIAMPS);
    f.mode = gMode;
    f.at   = clk();
    return f;
}

uint32_t clock() { Guard g; return clk(); }

void testFreeze(bool frozen) {
    Guard g;
    if (frozen && !gClockFrozen) gClockNow = millis();
    // Tillbaka till millis(): nedräkningen fortsätter där den frusna klockan
    // lämnade den, i stället för att hoppa så långt som klockorna skiljer.
    if (!frozen && gClockFrozen) gCdAt = millis() - (gClockNow - gCdAt);
    gClockFrozen = frozen;
    if (!frozen) gPrevFrame = 0;     // inget språng i fasackumulatorerna
}

bool testFrozen() { Guard g; return gClockFrozen; }

void testReset(uint16_t seed) {
    Guard g;
    // Med fryst klocka börjar allt på samma klockslag, så att även effekter
    // som räknar på klockan rakt av (glöden, beatsin8) ritar likadant.
    if (gClockFrozen) gClockNow = 1000000;
    memset(leds, 0, sizeof(leds));
    memset(fx, 0, sizeof(fx));
    memset(sparkleLevel, 0, sizeof(sparkleLevel));
    random16_set_seed(seed);
    gPrevFrame    = 0;
    gHeartPhase   = gWavePhase = 0;
    gSighStart    = 0;
    gSighCount    = 0;
    gPendingCount = 0;
    gLastSparkle  = clk();
    gSparkleGap   = 0;
    gCdFlash      = 0;
    memset(gCdBeam, 0, sizeof(gCdBeam));   // strålkastarnas faser, som blixtarnas
    if (gClockFrozen) gCdLeft = COUNTDOWN_TEST_LEFT_S;
    gFade         = gDark && !gLocked ? 0.0f : 1.0f;
    gModeSince    = clk();
    gIdleShown    = gIdlePrev = gIdleFx;
    gIdleSince    = gIdlePrevSince = clk();
    gIdleSwitchAt = 0;
    gCdAt         = clk();
    gGoalImp      = GOAL_TEST_IMPORTANCE;
    gGoalStart    = clk();
    gGoalUntil    = clk() + goalDurationMs(gGoalImp);
}

void testStep(uint16_t frames) {
    for (uint16_t i = 0; i < frames; i++) {
        Guard g;
        if (!gClockFrozen) return;
        gClockNow += 1000 / FPS;
        renderFrame();
    }
}

void testPattern(const uint8_t *rgb, uint16_t n, uint8_t brightness) {
    Guard g;
    memset(gPattern, 0, sizeof(gPattern));
    for (uint16_t i = 0; i < n && i < gCount; i++)
        gPattern[i] = CRGB(rgb[i * 3], rgb[i * 3 + 1], rgb[i * 3 + 2]);
    gPatternBri = brightness;
    gPatternOn  = true;
}

void testPatternOff() {
    Guard g;
    if (!gPatternOn) return;
    gPatternOn = false;
    memset(leds, 0, sizeof(leds));   // effekterna bygger vidare från svart
}

void testHoldLock(uint32_t ms) {
    Guard g;
    delay(ms);
}

}  // namespace Leds

// FastLEDs tidtagning (beatsin8() med flera) går också genom testklockan.
// Deklarerad i lib8tion.h när USE_GET_MILLISECOND_TIMER är satt.
uint32_t get_millisecond_timer() { return clk(); }
