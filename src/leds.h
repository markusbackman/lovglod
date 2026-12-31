#pragma once
#include <Arduino.h>
#include "config.h"

enum LedMode : uint8_t {
    LED_BOOT,        // gult ljus som flödar in och blir stående
    LED_PORTAL,      // grön puls — inget WiFi sparat, eget nät uppe
    LED_PORTAL_RETRY,// röd puls — sparat WiFi men anslutningen misslyckades
    LED_CONNECTING,  // gult jagande ljus
    LED_WORKING,     // förloppsstapel under blockerande uppstartsarbete
    LED_STANDBY,     // långsam gul glöd (grundläget)
    LED_LIVE,        // matchen pågår: bärnstensglöd, slutspurt ovanpå när det är spännande
    LED_GOAL,        // MÅL! stroboskop och kometer, längre ju viktigare mål
    LED_VICTORY,     // vi vann: lugna kometer i timmar efteråt
    LED_UPDATING,    // förloppsindikator vid OTA
    LED_ERROR,       // rött andetag — ingen data
    LED_INTERMISSION,// paus: timglas som rinner ut över pausens antagna längd
    LED_OVERTIME,    // övertid och straffar: dragkamp mellan lagen
    LED_DANCE,       // slutsignal, vi vann: segerdans, sedan segerläget
    LED_WALKON_BLOCKS,// intåg: block i grönt och gult som byter färg, som sargen
    LED_WALKON_LINE, // intåg: grön linje som växer ut från mitten
    LED_COUNTDOWN,   // matchdag: läktaren fylls och strålkastare sveper, fram till intåget
    LED_WELCOME      // uppackningen: segerdansen en stund, sedan LED_PORTAL
};

// Det listen behöver veta om matchen för att rita matchljuset. main.cpp räknar
// fram det ur ställningen och live-strömmen och lämnar över det varje varv.
struct MatchMood {
    uint8_t  intensity   = 0;     // 0–255, redan utjämnad — se MOOD_SMOOTH_MS
    int8_t   lead        = 0;     // >0 Björklöven leder, <0 ligger under
    int8_t   pressure    = 0;     // skottbalans -100–100, + = Björklöven trycker
    bool     usAtStart   = true;  // Björklövens sida är listens början (index 0)
    uint32_t pauseStartMs = 0;    // millis() när pausen började synas
    uint32_t pauseEstMs  = 0;     // pausens antagna längd
};

// Ljuset mellan matcher: vad standby ritar. Bara lugna effekter som kan stå i
// timmar utan att betyda något — felets röda andetag, portalen och
// fyrverkeriet hör inte hit, de säger något. Värdet sparas i NVS och används
// som bit i växlingens urval — numrera aldrig om, lägg bara till (högst 8).
enum IdleFx : uint8_t {
    IDLE_GLOW   = 0,   // standby-glöden, som förut
    IDLE_COMETS = 1,   // gröna kometer
    IDLE_BLOCKS = 2,   // intåget: grönt och gult som byter
    IDLE_LINE   = 3,   // intåget: grön linje från mitten
    IDLE_FX_COUNT
};
// Alla effekter i växlingen — förvalet när urvalet är tomt.
#define IDLE_SET_ALL ((uint8_t)((1u << IDLE_FX_COUNT) - 1))

// Helgljuset: tar över ljuset mellan matcher vissa dagar. Sparas inte —
// main.cpp räknar fram det ur datumet varje varv, se holidayNow().
enum Holiday : uint8_t {
    HOLIDAY_NONE     = 0,
    HOLIDAY_XMAS_EVE = 1,   // julafton: snö på rött
    HOLIDAY_XMAS_DAY = 2,   // juldagen: rimfrost
    HOLIDAY_NEW_YEAR = 3,   // nyårsafton till nyårsnatten: champagne, tolvslaget
};

// Vilken list som sitter på. Värdet sparas i NVS — numrera aldrig om, lägg
// bara till.
enum LedStrip : uint8_t {
    LED_STRIP_UNSET  = 0,   // inte vald än: båda utgångarna drivs samtidigt
    LED_STRIP_WS2812 = 1,   // WS2812B/NeoPixel, en datatråd
    LED_STRIP_APA102 = 2,   // APA102/DotStar, data + klocka
    LED_STRIP_SK6812 = 3,   // SK6812 RGBW, en datatråd som WS2812B men fyra byte per diod
};

// Listen ritas av en egen FreeRTOS-task, så att ett blockerande nätanrop i
// loop() inte längre fryser bilden. Allt nedan får anropas från loopTask som
// vanligt: rendertasken och funktionerna här delar ett och samma mutex, som
// varje funktion tar själv. Det är inte rekursivt — ingen funktion i
// namnrymden får därför anropa en annan publik funktion härifrån, den skulle
// låsa sig själv för gott.
namespace Leds {
// Registrerar drivrutiner för båda listorna och slår på den som hör till strip.
// Ritar ingenting — det gör tasken, och den startas först av start().
void begin(LedStrip strip, uint16_t count);

// Startar rendertasken. Skild från begin() för att setup() sätter ljusstyrka,
// mörkerläge och startläge först efter begin(). En task som redan ritade
// skulle hinna visa en bildruta på ljusstyrka 255 på en lampa som ska vara
// släckt — och det är just den strömlasten blank() nedan varnar för. Anropas
// en gång när listen är färdigställd; fler anrop gör ingenting.
void start();

// Minsta lediga stack rendertasken haft sedan start, i byte (0 innan
// start()). Finns för att LED_TASK_STACK ska kunna sänkas på mätdata i
// stället för på gissning — se config.h.
uint32_t stackFree();

// Byter list eller antal under drift, utan omstart. Omstart vore enklare men
// inte ofarligt: står en nyinstallerad OTA på prov rullar bootloadern tillbaka
// den vid nästa reset. Listen släcks först, så den som kopplas bort inte blir
// stående på sista bildrutan.
void configure(LedStrip strip, uint16_t count);
const char *stripName(LedStrip strip);

void setMode(LedMode m);
LedMode mode();
// Lägets namn som det står i docs/GLODEN.md, för statussidan.
const char *modeName(LedMode m);

// Lägessynken i loop(): byter läge bara om listen inte är upptagen med något
// som styr sig självt — målfyrverkeri, segerdans eller OTA-stapel. Kontroll
// och byte sker i ett och samma tag i låset. Att loopen först frågar mode()
// och sedan anropar setMode() räcker inte: rendertasken kan tända ett köat
// mål mellan de två anropen, och nästa varvs standby skulle släcka det.
// Sant om läget sattes.
bool setModeIfIdle(LedMode m);

// Laget vann sin senaste match; main.cpp håller flaggan på fram till nästa
// nedsläpp. Standby ritar då gröna kometer i stället för den gula glöden.
// Segerläget glittrar alltid, oavsett den här flaggan — det vet redan att
// laget vann.
void setSparkles(bool on);
bool sparkles();

// Ljuset mellan matcher — det standby ritar. fx är effekten när cycle är av.
// Med cycle på turas effekterna i set (bitar ur IdleFx) om, dwellMin minuter
// var, i tur och ordning med en mjuk övertoning. Bytet räknas på en löpande
// klocka, så en match emellan startar inte om turordningen.
// Gnistflaggan ovan går före glöden: har laget vunnit senast blir glöden
// kometer, precis som förut. De andra effekterna står kvar som valda.
void setIdle(IdleFx fx, bool cycle, uint8_t set, uint8_t dwellMin);
const char *idleName(IdleFx fx);
// Effekten standby visar just nu (den som växlingen står på).
IdleFx idleNow();

// Helgljuset går före ljuset mellan matcher, gnistflaggan inräknad, men bara
// i standby: matchen, målen och segerläget ritar som vanligt. Byten tonas
// över som växlingen gör.
// msFromMidnight gäller nyårsafton: millisekunder i förhållande till
// tolvslaget, negativt före. Rendertasken räknar vidare själv mellan anropen,
// så nedräkningens tio slag ligger på sekundskiftena så länge main.cpp säger
// till med jämna mellanrum.
void setHoliday(Holiday h, int32_t msFromMidnight = 0);
Holiday holiday();
const char *holidayName(Holiday h);

// Startar/förlänger målfyrverkeriet. Flera mål i rad staplar på varandra.
// delayMs > 0 köar målet istället för att tända direkt — tv-sändningen ligger
// efter SHL:s live-data, och lampan ska inte avslöja målet innan det syns på
// skärmen. Kön hålls i tidsordning och töms av rendertasken.
//
// importance, 0–255, avgör hur stort fyrverkeriet blir: längd, stroboskop och
// täthet i salvorna. Se GOAL_MIN_MS och goalImportance() i main.cpp.
void triggerGoal(uint32_t delayMs = 0, uint8_t importance = GOAL_TEST_IMPORTANCE);

// Motståndarmål: listen suckar — faller ihop mot mörker och hämtar sig. Köas
// med samma tv-fördröjning som våra mål, så att den inte avslöjar något heller.
// En suck per anrop: den väntar tills inget målfyrverkeri pågår och förra
// sucken klingat av, så att varje motståndarmål syns för sig.
void sigh(uint32_t delayMs = 0);

// Matchläget för LED_LIVE, LED_INTERMISSION och LED_OVERTIME.
void setMood(const MatchMood &m);

// Nedräkningen (LED_COUNTDOWN): sekunder kvar till planerad start just nu.
// Rendertasken räknar vidare själv mellan anropen, så det räcker att main.cpp
// säger till en gång per varv.
void setCountdown(int32_t secondsLeft);

// Segerdansen. Tar över som målfyrverkeriet och lämnar till segerläget.
void dance();

// Köade mål som ännu inte tänts, och tiden kvar till det första (0 om kön är
// tom). Statussidan visar dem så att en tyst list under match går att förklara.
uint8_t  pendingGoals();
uint32_t pendingGoalInMs();

// Slänger kön utan att tända. Används när matchfönstret stängs — ett mål som
// aldrig hann visas hör inte hemma i nästa match.
void clearPendingGoals();

// Demoläge. Låser läget så att app-logiken inte skriver över det som visas —
// annars återställer loop() valt läge till standby/live inom en bildruta.
// Målfyrverkeriet får fortfarande spelas, och faller tillbaka till det låsta
// läget när det tar slut. lockMode() startar alltid om läget från början, så
// ett anrop till redan låst läge spelar upp t.ex. uppstartssvepet igen.
void lockMode(LedMode m);
void unlockMode();

// Lampläget (Av / Bara match): tonar ner listen till svart över LAMP_FADE_MS,
// och upp igen. Effekterna fortsätter ritas under, så listen tänds mitt i det
// som pågår i stället för att börja om. Undantag som alltid syns: demoläget
// (någon tryckte på en knapp) och portalen (lampan behöver en människa).
// instant hoppar över toningen — vid start, innan första bildrutan.
void setDark(bool dark, bool instant = false);

// Uppstart, anslutning och förloppsstapeln syns trots setDark() så länge det
// här är på. main.cpp slår av det efter första hämtningen — en omstart eller
// ett WiFi-tapp mitt i natten ska inte tända en släckt lampa.
void setShowSetup(bool on);

void setBrightness(uint8_t b);
void setUpdateProgress(uint8_t percent);

// Flashfönster för OTA-skrivningen. Medan flashen skrivs eller raderas är
// cachen av på båda kärnorna, så rendertasken står still — mitt i en show()
// blir det en halvskickad bildruta (RMT ger upp). flashBegin() väntar in nästa
// färdiga bildruta och håller sedan listens lås, så att skrivningen hamnar
// mellan två bildrutor. Inget anrop till Leds mellan begin och end: låset är
// inte rekursivt.
void flashBegin();
void flashEnd();

// Förlopp under uppstartsarbete som blockerar (nätverkstest, första
// datahämtningen). Stapeln har ingen egen rörelse: stegen är få och långa, och
// ett huvud som står still mellan dem säger ärligt att vi väntar på ett svar —
// en animation skulle lova ett flöde som inte finns.
void setWorkProgress(uint8_t done, uint8_t total);

// Släcker listen och skriver ut den direkt från anroparens task, under listens
// lås, så ingen bildruta kan hamna emellan.
//
// Finns för ett enda syfte: strömlasten precis innan WiFi-radion startar. Vid
// det laget står listen kvar på uppstartsflödets sista bildruta — 60 dioder på
// gold(255), ~1,4 A vid standardljusstyrkan — och det är exakt den lasten som
// ligger på när radion drar sin första TX-burst. Enheten brownoutade på den.
//
// Att bara byta läge räcker inte: drawConnecting() inleder med
// fadeToBlackBy(28), vilket sänker en fulltänd list med ~11 % per bildruta. Den
// måste släckas, inte tonas.
void blank();

// ── Testriggen (tools/testrigg, src/testrigg.cpp) ──────────────────────────
// Inget här ändrar något i vanlig drift. Händelserna köas alltid men läses
// bara av testriggen; resten verkar först när testriggen ber om det.
enum EventType : uint8_t {
    EV_MODE         = 1,   // a = nytt LedMode
    EV_GOAL         = 2,   // ett mål tändes (efter tv-fördröjningen), a = vikt
    EV_SIGH         = 3,   // en suck tändes
    EV_SHOW_TIMEOUT = 4,   // en utskrift gav upp, a = ms
};
struct Event {
    EventType type;
    uint8_t   a;
    uint32_t  at;          // listens klocka
};
// Nästa händelse ur kön, falskt när den är tom. Bara en läsare.
bool     takeEvent(Event &e);
uint32_t eventsLost();

struct RenderStats {
    uint32_t frames       = 0;   // bildrutor ritade sedan start
    uint32_t late         = 0;   // varv med mer än dubbla takten emellan
    uint32_t showLastUs   = 0;
    uint32_t showMaxUs    = 0;   // längsta FastLED.show()
    uint32_t frameMaxUs   = 0;   // längsta bildruta, ritning + utskrift
    uint32_t showTimeouts = 0;   // utskrifter som gav upp (RMT-felet)
    // Flashskrivningar (OTA) i ett flashfönster, se flashBegin(). Bildrutor
    // som väntade ut ett fönster räknas här och inte i late: pausen är planerad.
    uint32_t flashOps     = 0;
    uint32_t flashLate    = 0;
    uint32_t flashMaxUs   = 0;   // längsta fönster — en blockradering är ~150 ms
};
// reset nollar toppvärdena (late, max), inte räknarna.
RenderStats renderStats(bool reset = false);

// Det listen just nu skickar ut.
struct Frame {
    uint16_t count;
    uint8_t  rgb[LED_COUNT_MAX * 3];  // R,G,B per diod, före ljusstyrka och strömtak
    uint8_t  brightness;         // inställd ljusstyrka
    uint8_t  fade;               // lamplägets toning, 255 = full
    uint8_t  limited;            // det strömtaket sänker ljusstyrka×toning till
    LedMode  mode;
    uint32_t at;
};
Frame frame();

// Fryst klocka: rendertasken ritar inget själv, testStep() ritar ett givet
// antal bildrutor med exakt 1000/FPS ms emellan. Med testReset() först blir
// bildrutorna desamma varje gång för samma läge och frö.
// Listens klocka: millis(), eller testklockan när den är fryst.
uint32_t clock();
void testFreeze(bool frozen);
bool testFrozen();
void testReset(uint16_t seed);
void testStep(uint16_t frames);

// Testmönster som ersätter effekterna tills testPatternOff().
void testPattern(const uint8_t *rgb, uint16_t n, uint8_t brightness);
void testPatternOff();

// Håller listens lås i ms millisekunder från anroparens task. Med mer än
// vakthundens tid blir det en task_wdt-omstart — samma väg som ett show()
// som hänger.
void testHoldLock(uint32_t ms);
}
