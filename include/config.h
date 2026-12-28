#pragma once
#include <Arduino.h>

// ─────────────────────────────────────────────────────────────
//  Firmware
// ─────────────────────────────────────────────────────────────
// Sätts av CI vid release (-DFW_VERSION='"1.2.3"'). Lokala byggen får -dev,
// vilket alltid skiljer sig från en publicerad version och därför alltid
// uppdaterar vid första OTA-kollen.
#ifndef FW_VERSION
#define FW_VERSION      "1.0.0-dev"
#endif
#define DEVICE_HOSTNAME "lovglod"

// Mottagare för "Mejla support" på statussidan, i två delar: det före och det
// efter snabel-a:t. Adressen står aldrig hel, varken här, i binären eller på
// sidan — statussidan skickar delarna baklänges och sätter ihop dem i
// webbläsaren, så att ingen skrapa hittar den som text. "+lovglod" är Gmails
// plusadressering: mejlet hamnar i samma inkorg men går att filtrera på
// mottagaren. Tomma: mejlet öppnas utan mottagare.
// Kom igång-sidan på webbplatsen: anslutning, statussidan, ljuset och
// felsökning. Statussidan länkar dit från rutan Hjälp.
#define GUIDE_URL "https://markusbackman.github.io/lovglod/anvand.html"

#ifndef SUPPORT_MAIL_USER
#define SUPPORT_MAIL_USER  "markus.b.backman+lovglod"
#define SUPPORT_MAIL_HOST  "gmail.com"
#endif

// ─────────────────────────────────────────────────────────────
//  LED-hårdvara
// ─────────────────────────────────────────────────────────────
// Samma binär driver två sorters list: WS2812B (en datatråd) och APA102/DotStar
// (data + klocka). Vilken som sitter på väljs i setup-portalen och sparas i NVS
// tillsammans med antalet dioder — därför kan en och samma firmware.bin gå ut
// över OTA till lampor med vilken list som helst.
//
// Pinnarna ligger fast i binären och krockar inte, så båda utgångarna går att
// driva samtidigt. Det görs så länge ingen list är vald: portalens gröna puls
// ska synas oavsett vad som är inkopplat.
#define LED_WS2812_PIN   13          // DIN på WS2812B och SK6812 (via 330–470 Ω)
#define LED_WS2812_ORDER GRB
#define LED_APA102_DATA  23          // DI på APA102 — VSPI MOSI
#define LED_APA102_CLOCK 18          // CI på APA102 — VSPI SCK
#define LED_APA102_ORDER BGR         // DotStar-listor är nästan alltid BGR
// Klockfrekvens till APA102. FastLED kör mjukvaru-SPI här, så det är ett tak;
// 4 MHz tål några decimeter kabel utan nivåomvandlare.
#define LED_APA102_MHZ   4

// Antal dioder. Standardvärdet gäller lampor som uppgraderas från en firmware
// som inte sparade det. Taket bestämmer buffertarnas storlek, golvet finns för
// att förloppsstaplarna (BAR_MIN_LIT) ska ha något att fylla.
#define LED_COUNT_DEFAULT 30          // 50 cm vid 60/m, som i MONTERA.md

// Så länge ingen list är vald turas listtyperna om så här länge var, i sin egen
// färg: WS2812B grönt, SK6812 RGBW vitt, APA102 blått. Se showProbe() i leds.cpp.
#define STRIP_PROBE_MS    3000
#define LED_COUNT_MIN     8
#define LED_COUNT_MAX     150

// Ingen färgkorrigering. FastLEDs TypicalLEDStrip (255,176,240) drar ner grönt
// med 30 % och rubbar därmed blandningen i YELLOW_R/YELLOW_G nedan — gulen blir
// orange. Vill man ha varmare vitt görs det i färgerna, inte här.
#define LED_COLOR_CORRECTION UncorrectedColor

// Temporal dithering. Glöden rör sig i ett smalt band längst ner i skalan —
// ett tjugotal räkningssteg — och utan dither syns varje steg som ett hopp i
// andetaget. Dithern växlar mellan två närliggande nivåer mellan bildrutorna
// och ger i praktiken några bitar till, vilket är det som gör tonandet mjukt.
// Den flimrade synligt förr, men bara för att glöden gick ner till 1–2 steg;
// med GLOW_MIN_VAL som golv finns inte det läget längre. Byt till
// DISABLE_DITHER om du ändå ser flimmer.
#define LED_DITHER      BINARY_DITHER

// Strömbudget. FastLED dimmar automatiskt så att detta tak hålls.
// 60 LEDs på full vit ≈ 3.6 A. 3000 mA ger marginal på ett 5 V/4 A-nät.
#define LED_MAX_MILLIAMPS 3000
#define LED_PSU_VOLTS     5

// Global ljusstyrka (0–255). Kan ändras i webbportalen.
#define LED_DEFAULT_BRIGHTNESS 160

// Stack för rendertasken, i byte. Tilltagen i överkant till att börja med:
// ett stackspill här blir en omstart mitt i en animation. Mät med
// Leds::stackFree() (statussidan, telemetrin, [stat]-raden) genom alla lägen
// innan den sänks.
#define LED_TASK_STACK 6144

// Uppstart. Ljuset flödar in på BOOT_FILL_MS och står sedan kvar tills
// setup() går vidare — pausen på slutet är det som gör floden till en egen
// gest och inte bara början på nästa animation.
#define BOOT_FILL_MS        700
#define BOOT_HOLD_MS        300
#define BOOT_EDGE_SOFTNESS  768   // 8.8-fixpunkt: 3 dioder mjuk kant

// De två förloppsstaplarna: uppstartsarbetet (LED_WORKING) och OTA
// (LED_UPDATING).
//
// Kroppens ljusstyrka. WORK_BODY_VAL låg tidigare på GLOW_MIN_VAL (20), alltså
// den svagaste nivå som fortfarande är gul — mot ett huvud på 255 gav det 12:1
// och lästes inte som en stapel med ljust huvud, utan som en ensam ljus punkt
// med en suddig skugga bakom sig. Kvoten mellan kropp och huvud är det som gör
// formen läsbar, inte de absoluta nivåerna.
//
// OTA-stapeln låg tidigare ljusast av de två, med motiveringen att det är
// enhetens mest ingripande ögonblick. Den avsikten är riktig men fick ge sig
// för strömmen: en OTA-nedladdning är ihållande WiFi-mottagning och
// flashskrivning i tiotals sekunder, och ovanpå det växte stapeln mot ~0,9 A
// över listen. Enheten brownoutade mitt i nedladdningen, två försök av två, och
// gick i loop eftersom en död nedladdning inte hinner bokföra något.
//
// Ljus är billigare att offra än en uppdatering som aldrig går fram — samma
// avvägning som Leds::blank() före radiostart. Kroppen ligger nu på 40, vilket
// vid full stapel är ~0,22 A i stället för ~0,87 A. Kvoten mot huvudet hålls
// runt 3:1, alltså samma som uppstartsstapelns 75:255, så formen läses likadant.
#define WORK_BODY_VAL   75
#define UPDATE_BODY_VAL 40
#define UPDATE_HEAD_VAL 120

// Golv i antal dioder, gemensamt för båda staplarna. Utan det står stapeln på
// noll under just den längsta väntan i respektive förlopp — första
// HTTPS-hämtningen (done=0 av 2) respektive TLS-handskakningen mot GitHub innan
// första byten kommit — och en nästan släckt list med en ensam tänd diod ser ut
// som ett fel, inte som arbete som pågår. Det är dessutom precis då man tittar
// som mest: lampan håller på att skriva om sin egen firmware.
#define BAR_MIN_LIT     4

// ─────────────────────────────────────────────────────────────
//  Färger
// ─────────────────────────────────────────────────────────────
// Björklövens gult, angivet som en fast RGB-blandning i stället för en
// HSV-nyans. Det är hela poängen: gold() skalar bara ner de här två kanalerna
// tillsammans, så färgen är exakt densamma vid 5 % som vid 100 % — det enda
// som andas är styrkan. Med en HSV-nyans trunkeras grönkanalen till noll före
// den röda på vägen ner, och glöden slår om till orange och sedan rött.
//
// Lägre YELLOW_G = varmare gult. Under ~180 börjar det dra åt bärnsten igen,
// och då kommer rödskiftet i utfadningen tillbaka.
#define YELLOW_R        255
#define YELLOW_G        224         // 255 = citrongult, 224 = varmt gult
#define YELLOW_B        0

// Standby-glöd: andningen pendlar mellan dessa nivåer, och nivån är direkt
// ljusstyrka på gulen (ingen kurva emellan — gold() är linjär).
//
// GLOW_FLOOR_VAL och GLOW_MIN_VAL är två olika saker, och det är själva
// poängen med uppdelningen:
//
//   GLOW_FLOOR_VAL  hårdvarugolvet. Under en handfull räkningssteg har en
//                   WS2812 ingenting kvar att arbeta med: den röda dioden styr
//                   ensam, gulen slår om till rött och varje steg i andetaget
//                   blir ett synligt hopp. Vid standardljusstyrkan motsvarar 15
//                   omkring 9 räkningssteg på listen. Sänker du
//                   LED_DEFAULT_BRIGHTNESS mycket bör golvet upp. Det här är en
//                   ren skyddsklämma.
//
//   GLOW_MIN_VAL    andetagets nedre vändpunkt. Ligger med flit ovanför golvet,
//                   så att Perlin-bruset har plats att dra enskilda dioder
//                   nedåt utan att klippas. Låg de två på samma värde — som de
//                   gjorde förut — klipptes varje negativ avvikelse bort i
//                   vändningen: halva listen las sig platt på exakt samma nivå,
//                   strukturen blev ensidig och medelljuset lyftes tyst över
//                   det golv man trodde man hade ställt in. Just i vändningen
//                   är listen som lugnast och tittas på som mest, så det var
//                   där glöden slutade leva.
//
// Marginalen mellan de två behöver vara minst 18 % av GLOW_MIN_VAL, som är
// brusets amplitud. Vill du sänka botten måste därför golvet med: sänks bara
// GLOW_MIN_VAL äter bruset upp marginalen och klippningen är tillbaka.
//
// Golvet ligger under de 20 som en gång mättes upp som "lägsta otvetydigt
// gula", och det är medvetet. Då satt hela listen kvar på golvet i varje
// vändning; nu är det bara enskilda dioder som dyker ner och studsar upp igen.
// En kort dipp på en diod syns inte som färgskifte, det gör en hel list som
// ligger still.
//
// Spannet mellan botten och toppen är brett med flit. Ögat svarar ungefär
// logaritmiskt på ljus, så ett andetag som bara fördubblar styrkan läses på
// håll knappt som en förändring alls; man ser en list som lyser jämnt. Det som
// gör andetaget synligt tvärs över ett rum är kvoten mellan botten och topp —
// här drygt sex gånger — inte antalet steg. Därför ligger taket högt medan
// botten står kvar nere.
#define GLOW_FLOOR_VAL  15          // hårt golv — ingen enskild diod går under
#define GLOW_MIN_VAL    22          // andetagets botten, med plats för brus
#define GLOW_MAX_VAL    140         // toppen — drygt 6x botten, syns på håll
#define GLOW_BPM        9           // ~6,7 s per andetag

// Under match ligger både golv och tak högre — listen "väntar".
#define GLOW_LIVE_FLOOR_LIFT 8
#define GLOW_LIVE_LIFT       16

// Under match dras gulen dessutom åt bärnsten. Det är färgen och inte styrkan
// som skiljer live från standby: lyften ovanför är kvar från ett smalare
// andetag och betyder numera bara ett par procent på toppen, medan ett skifte
// från gult till orange syns direkt även i ögonvrån.
//
// Samma trick som YELLOW_G: bara grönkanalen sänks, röd står kvar på 255, och
// gold() skalar båda med samma faktor så nyansen är exakt densamma i hela
// andetaget. 165 är rakt av CSS-orange (255,165,0).
//
// Obs att det ligger under de ~180 där YELLOW_G-kommentaren varnar för att
// rödskiftet i utfadningen kommer tillbaka. Live-glöden bottnar på
// GLOW_MIN_VAL + GLOW_LIVE_FLOOR_LIFT och kommer aldrig lika långt ner som
// standby, så marginalen finns — men sänker du LED_DEFAULT_BRIGHTNESS mycket
// är det här värdet det första som börjar slå om mot rött.
#define LIVE_YELLOW_G   165

// Gnistor (när laget vann sin senaste match)
#define SPARKLE_MEAN_INTERVAL_MS 700  // ungefär en gnista var 0,7 s
#define SPARKLE_DECAY            14   // högre = kortare gnista

// Hur länge en vinst får glittra utan att det finns en nästa match att sluta
// vid. Normalt slocknar gnistorna när nästa matchfönster öppnar, men i
// sommaruppehållet finns ingen sådan match: played-games svarar med säsongens
// sista match hur länge som helst. Fjorton dygn täcker landslagsuppehållen —
// det längsta glappet mitt i en säsong — utan att vinsten i mars lyser i juli.
#define SPARKLE_MAX_GAME_AGE_S (14UL * 24 * 60 * 60)

// Kall vit topp — kallare än gulen, och det är temperaturskillnaden som gör
// att det läses som ett glitter och inte bara som en ljus fläck.
//
// Gnistan adderas till glöden, den blandas inte in i den. Med blend() blev
// gnistan lika ljus som glöden råkade vara just då: mot ett andetag som toppar
// på GLOW_MAX_VAL var en gnista knappt dubbelt så ljus som ytan den låg på och
// försvann i den, medan samma gnista i vändningen var tiofalt ljusare. Glittret
// tonade alltså in och ut i takt med andetaget. Adderat mättar gnistan mot vitt
// oavsett var i andetaget den hamnar, och syns lika mycket hela cykeln igenom.
#define SPARKLE_R       255
#define SPARKLE_G       250
#define SPARKLE_B       225

// Vann senast: gröna kometer från segerläget fram till nästa match (leds.cpp,
// drawWinComets). Läget står i dagar och ska vara lugnt: 1,5 s per resa var
// för snabbt att leva med. Helt grönt, utan gnistor.
// Kometerna i segerläget och vann senast tonar in under den här andelen av
// resan, så att toppen inte blir vit där salvans två kometer föds.
#define COMET_FADE_IN     0.25f
#define WIN_TRAVEL_MS     5000
#define WIN_VOLLEYS       3
#define WIN_GLOW_MAX      110     // bäddens topp, lite över segerlägets
#define WIN_GLOW_BPM      5       // bäddens andetag, lugnare än segerlägets

// ─────────────────────────────────────────────────────────────
//  Segerläge — tre timmar efter en vinst
// ─────────────────────────────────────────────────────────────
// Släkt med målfyrverkeriet men byggt för att stå på i timmar, inte sekunder:
// inget stroboskop, långsamma kometer, och en glöd under som listen vilar på
// så att den aldrig ser släckt ut mellan salvorna.
//
// Fönstret räknas från det ögonblick lampan *får veta* om vinsten, inte från
// nedsläpp — SHL:s played-games säger att matchen är slut men inte när den tog
// slut. Sluttiden sparas därför i NVS och överlever omstart och OTA.
#define VICTORY_DURATION_MS (3UL * 60 * 60 * 1000)

// En komet tar så här lång tid från mitten ut till kanten. Målfyrverkeriets
// kometer gör samma resa på 110 ms — här är den drygt femton gånger lugnare.
#define VICTORY_TRAVEL_MS   1800
// Samtidiga salvor, jämnt utspridda i tiden. Fler = tätare ström av kometer.
#define VICTORY_VOLLEYS     3
#define VICTORY_HEAD_VAL    170     // kometens kärna
#define VICTORY_TAIL_VAL    60      // dioden bakom kärnan

// Grundglöden under kometerna. Ljusare än standby, dämpad mot live — det ska
// gå att sitta i rummet i tre timmar.
#define VICTORY_GLOW_MIN    26
#define VICTORY_GLOW_MAX    90
#define VICTORY_GLOW_BPM    7

// Hur ofta lampan frågar played-games när matchen kan ha tagit slut. Startar
// först VICTORY_POLL_AFTER_MS efter nedsläpp: dessförinnan spelas det
// fortfarande, och ingen hämtning kan hitta ett resultat som inte finns än.
#define VICTORY_POLL_AFTER_MS (2UL * 60 * 60 * 1000)
#define VICTORY_POLL_MS       (5UL * 60 * 1000)

// Hur gammal en vinst får vara för att fortfarande tändas. Utan taket firar en
// lampa som startas efter ett strömavbrott i juli förra säsongens sista vinst:
// played-games svarar med den matchen oavsett hur länge sedan den spelades.
// Fem timmar från nedsläpp är drygt två timmar efter slutsignalen.
#define VICTORY_MAX_GAME_AGE_S (5UL * 60 * 60)

// Målfyrverkeri. Skalar med hur mycket målet betydde (0–255, se
// goalImportance() i main.cpp): ett tidigt mål i en utklassning får den korta
// varianten, en sen kvittering eller ett övertidsmål den långa. Mitt emellan
// ligger demomålet på /ljus, GOAL_TEST_IMPORTANCE, som ger den gamla längden på 12 s.
#define GOAL_MIN_MS          7000   // vikt 0
#define GOAL_MAX_MS          22000  // vikt 255
#define GOAL_STROBE_MIN_MS   1200
#define GOAL_STROBE_MAX_MS   4000
#define GOAL_VOLLEY_SLOW_MS  200    // tid mellan kometsalvorna vid vikt 0
#define GOAL_VOLLEY_FAST_MS  60     // ...och vid vikt 255
#define GOAL_TEAM_COLORS_AT  204    // från den här vikten skjuts varannan salva i grönt
#define GOAL_TEST_IMPORTANCE 85     // ≈ 12 s, samma som fyrverkeriet alltid varit

// ─────────────────────────────────────────────────────────────
//  Matchljus — det lampan visar under matchen
// ─────────────────────────────────────────────────────────────
// Allt nedan bygger på det SHL:s live-ström faktiskt skickar, uppmätt i
// inspelningen av ÖRE–IFB (mock/recordings/2026-09-24-OHK-IFB):
//
//   liveState  ongoing / intermission / overtime / decided, en gång per byte,
//              10–31 s efter att det hänt i hallen
//   gameTime   speltid i perioden, var 20–60:e sekund och bara när klockan
//              rört sig. Säger aldrig om klockan står. De sista sekunderna av
//              en period rapporteras oftast inte alls.
//   shot       varje skott, med lag, ~36 s efter skottet
//
// Därför räknar ingenting här sekunder mot en slutsignal. Klockan duger till
// "ungefär åtta minuter kvar", inte till "tio sekunder kvar".
//
// Intensiteten, 0–1, är hur spännande lampan tycker att det är:
//
//   tid × (tajthet + läge) + skottryck
//
// tid      0 fram till MOOD_RAMP_S före slutet av tredje, sedan upp mot 1
//          längs kurvan MOOD_CURVE (över 1: det mesta händer på slutet)
// tajthet  lika 1, ett måls skillnad 0,8, två 0,35, mer 0,08
// läge     tillägg när Löven leder eller ligger under med exakt ett mål
// skott    MOOD_SHOT_WEIGHT × tempot i skotten × tajtheten
#define MOOD_RAMP_S         (8 * 60)
#define MOOD_CURVE          1.6f
#define MOOD_LEAD_BONUS     0.20f
#define MOOD_TRAIL_BONUS    0.10f
#define MOOD_SHOT_WEIGHT    0.30f
#define MOOD_OVERTIME       1.0f    // övertiden står alltid på helspänn

// Slutspurten tonas in över matchglöden när intensiteten passerar tröskeln,
// och är helt framme ~25 procentenheter senare.
#define MOOD_THRESHOLD      0.20f
#define MOOD_FADE           0.25f

// Intensiteten glider mot sitt nya värde i stället för att hoppa när en
// klockram kommer — mellan två ramar kan det ha gått en minut i matchen.
#define MOOD_SMOOTH_MS      10000

// Skottrycket är en avklingande summa per lag, i väggklocktid. Halveringstiden
// avgör hur snabbt det glömmer. Tempot räknas mot ett normalt flöde på ~1,3
// skott per minut väggtid (125 skott på ÖRE–IFB:s ~95 minuter i perioderna);
// MOOD_SHOTS_HOT per minut är fullt ös.
#define MOOD_SHOT_HALF_LIFE_S 180
#define MOOD_SHOTS_CALM     1.0f
#define MOOD_SHOTS_HOT      2.5f
// Skott äldre än så här när de kommer räknas inte. Efter en återanslutning
// skickar servern om hela matchens historik, och den ska inte se ut som ett
// anfall.
#define MOOD_SHOT_MAX_AGE_S 180

// Hjärtslaget (slutspurt vid jämnt läge)
#define HEART_REST_BPM      55
#define HEART_MAX_BPM       140
// Hur långt mot rött färgen drar vid full intensitet, 0–1.
#define MOOD_HEAT           0.75f

// Pausen. Längden står inte i datan — ÖRE–IFB hade 17:39 och 18:26, och 81 s
// före övertiden. Timglaset rinner ut på den antagna tiden och andas sedan
// "snart igång" tills nästa period faktiskt rapporteras.
#define PAUSE_EST_S         (17 * 60)
#define PAUSE_OT_EST_S      90

// Motståndarens färg i dragkampen under övertid. Kall blåvit — lampan hejar
// inte på fel lag, den visar bara var gränsen går.
#define OPP_R 168
#define OPP_G 196
#define OPP_B 255

// Segerdansen vid slutsignalen, innan segerläget tar vid. En halvtimme, så
// att firandet håller i sig medan man fortfarande njuter av vinsten.
#define DANCE_MS            (30UL * 60 * 1000)
// Suck vid motståndarmål: listen faller ihop och hämtar sig.
#define SIGH_MS             4000

// Intåget, som sargen och LED-skärmarna i arenan innan Löven kommer in.
// Visas före varje match, räknat från planerad start: blocken från
// WALKON_START_S före, linjen de sista WALKON_LINE_S. Ingen källa säger något
// före nedsläpp, så tiden är det enda att gå på. Nedsläppet syns 9–20 s efter
// att pucken släppts och avslutar intåget; uteblir det slutar intåget
// WALKON_MAX_AFTER_S efter planerad start. Nedsläppet låg 44 s före till 64 s
// efter planerad start i de inspelade matcherna.
#define WALKON_START_S      150
#define WALKON_LINE_S       30
#define WALKON_MAX_AFTER_S  180
// Blocken: WALKON_BLOCK dioder i följd har samma färg, grönt och gult
// omväxlande, och alla byter färg varje WALKON_SWAP_MS.
#define WALKON_BLOCK        3
#define WALKON_SWAP_MS      2000
// Linjen: grönt växer ut från mitten mot båda ändar på WALKON_LINE_MS, står
// tänd WALKON_LINE_HOLD_MS, tonar ut och börjar om efter en kort mörk paus.
#define WALKON_LINE_MS      1500
#define WALKON_LINE_HOLD_MS 600
#define WALKON_LINE_FADE_MS 500
#define WALKON_LINE_GAP_MS  400

// Nedräkningen på matchdagen — ljusshowen. Från COUNTDOWN_S före planerad
// start fram till intåget: läktaren fylls från spetsen upp längs båda
// kanterna, så det som är tänt är tiden som gått och det mörka tiden kvar. På
// 30 dioder är det 24 minuter per diod och sida. Ovanpå sveper strålkastare,
// en guld till att börja med och en grön till när det drar ihop sig, långsamt
// och allt lite fortare. Sista kvarten andas hela listen mjukt mot guld, allt
// tätare — en uppladdning, inget stroboskop. Alltid på.
// Intensiteten följer en kurva i tre raka steg: 0 vid COUNTDOWN_S, 45 % en
// timme före, 75 % en kvart före och full vid intåget.
#define COUNTDOWN_S         (6L * 60 * 60)
#define COUNTDOWN_BEAMS     2
#define COUNTDOWN_SWEEP_MIN 0.03f        // svep per sekund, lugnast
#define COUNTDOWN_SWEEP_MAX 0.12f        // och fortast, vid intåget
#define COUNTDOWN_FLASH_S   900          // andningen börjar en kvart före
#define COUNTDOWN_FLASH_BPM_MIN 8        // andetag per minut, först
#define COUNTDOWN_FLASH_BPM_MAX 24       // och vid intåget
#define COUNTDOWN_FLASH_MAX 70           // hur långt mot guld, av 255
// I demoläget spelas hela dagen upp på så här lång tid, om och om igen.
#define COUNTDOWN_DEMO_MS   90000UL

// Demoläget (seriemonitorn och /ljus) släpper av sig självt efter så här lång
// tid utan ny tangent. Medan det står på hämtar lampan ingen matchdata.
#define DEMO_TIMEOUT_MS     (10UL * 60 * 1000)

// Demon av tolvslaget börjar så här långt före och spelar fyrverkeriet så
// länge efter, sedan börjar den om.
#define DEMO_MIDNIGHT_PRE_MS  75000UL
#define DEMO_MIDNIGHT_POST_MS 150000UL

// Ljuset mellan matcher (setIdle() i leds.h). Växlingen byter effekt var
// IDLE_DWELL_DEFAULT_MIN:e minut om inget annat valts, och tonar över från den
// gamla till den nya på IDLE_XFADE_MS.
#define IDLE_DWELL_DEFAULT_MIN 15
#define IDLE_XFADE_MS          2500

// Helgljuset (setHoliday() i leds.h). Julafton och juldagen hela dygnet.
// Nyår från NEWYEAR_FROM_H på nyårsafton till NEWYEAR_UNTIL_H på nyårsdagen,
// lokal tid. Fyrverkeriet efter tolvslaget glesnar ut över
// NEWYEAR_FIREWORKS_S, sedan tar champagnen vid igen.
//
// "Bara match" tänds för tolvslaget: från NEWYEAR_SHOW_PRE_S före till
// fyrverkeriets slut. Champagnen runt omkring syns bara med "Alltid på".
#define NEWYEAR_FROM_H       18
#define NEWYEAR_UNTIL_H      3
#define NEWYEAR_FIREWORKS_S  600
#define NEWYEAR_SHOW_PRE_S   60

// TV-fördröjning. Live-datan från SHL kommer före tv-bilden — utan fördröjning
// skulle lampan avslöja målet för alla i rummet innan det syns på skärmen.
// Sekunder som tv:n ligger efter arenan, räknat från målets realWorldTime —
// SHL:s egen fördröjning dras av (goalDelayMs() i main.cpp). 0 = av. Ställs
// om på statussidan; det här är startvärdet, och lampor som uppgraderas från
// den gamla räkningen lyfts hit en gång (Settings::load()).
#define GOAL_DELAY_DEFAULT_S 35
#define GOAL_DELAY_MAX_S     180    // taket i formuläret och vid inläsning
#define GOAL_QUEUE_MAX       6      // köade mål som väntar på att tändas

// ─────────────────────────────────────────────────────────────
//  Björklöven / SHL-API
// ─────────────────────────────────────────────────────────────
// Team-UUID för IF Björklöven i SHL:s eget API (verifierat 2026-08-24).
#define SHL_TEAM_UUID   "4519-4519Rdei6"
#define SHL_TEAM_CODE   "IFB"

#define SHL_API_HOST    "www.shl.se"
#define SHL_LIVE_HOST   "game-broadcaster.s8y.se"

// Klubbsajten ligger på samma plattform som shl.se men har en matchlista som
// tar med matchen som pågår just nu — den finns varken i upcoming-games eller
// played-games. Enda vägen för en lampa som startar mitt i en match utan att
// veta om den. Svaret är ~6 kB och listar bara Björklövens matcher.
#define SHL_CLUB_HOST   "www.bjorkloven.com"

// ─────────────────────────────────────────────────────────────
//  Pollningsintervall
// ─────────────────────────────────────────────────────────────
#define POLL_SCHEDULE_MS   (6UL * 60 * 60 * 1000)  // spelschema + gårdagens resultat
#define SCHEDULE_RETRY_MIN_MS (5UL * 60 * 1000)   // första återförsöket när SHL inte svarar,
                                                  // dubblas sedan upp mot POLL_SCHEDULE_MS
#define POLL_LIVE_FALLBACK_MS (45UL * 1000)        // reserv-poll under pågående match

#define OTA_CHECK_MS       (12UL * 60 * 60 * 1000) // kolla efter ny firmware
#define OTA_CHECK_BETA_MS  (3UL * 60 * 60 * 1000)  // samma, för lampor i betaprogrammet

// ─────────────────────────────────────────────────────────────
//  OTA-källa
// ─────────────────────────────────────────────────────────────
// Skrivs in i webbportalen. Två format stöds:
//   "markusbackman/lovglod"     → GitHub Releases (rekommenderat)
//   "https://.../firmware.json"        → eget manifest, valfri webbserver
// Allt hämtas anonymt — källan måste vara publik.
#define OTA_DEFAULT_SOURCE "markusbackman/lovglod"

// Brownoutgränsen från setup() och framåt, ESP32-nivå 0–7 (0 ≈ 2,43 V,
// 5 ≈ 2,70 V, 7 ≈ 2,80 V). Kärnans förval är 0, men flashen slutar fungera
// runt 2,7 V: en kort svacka mellan de två hängde lampan tills en vakthund
// startade om den (uppmätt med en Shelly, 0,5 s avbrott under uppstarten).
// Vid 5 går brownoutvakten före flashen och startar om rent.
#define BROWNOUT_LEVEL 5

// Filnamnet på .bin-filen i releasen som ska installeras.
#define OTA_ASSET_NAME  "firmware.bin"

// Manifestet intill binären. Bär sha256 och signatur — det som binären inte kan
// bära om sig själv. Saknas det installerar enheten ingenting: en release utan
// manifest är inte "osignerad men okej", den är en release vi inte kan avgöra
// något om. Se ota_pubkey.h och tools/generate-ota-key.sh.
#define OTA_MANIFEST_NAME "firmware.json"

// Ge upp efter så här många misslyckade försök på samma version, så att en
// trasig release inte får lampan att ladda ner 1 MB var 12:e timme för alltid.
#define OTA_MAX_FAILURES 3

// ── Rollback: när en ny firmware får kvittera sig som frisk ─────────────────
// Bootloadern sätter en nyss installerad binär i PENDING_VERIFY. Kvitteras den
// inte innan nästa omstart rullas den tillbaka och väljs aldrig mer.
//
// Arduino-kärnan kvitterar annars redan i initArduino(), innan setup() ens
// körts — då fångar rollback bara en binär som inte startar alls, inte den som
// startar fint och är oanvändbar. Vi skjuter upp kvittensen med
// verifyRollbackLater() och sätter kriteriet själva.
//
// Frisk = WiFi har varit uppe OCH enheten har kört så här länge utan omstart.
// Nätverksberoende kriterier (t.ex. lyckad SHL-hämtning) är medvetet valda
// bort: då rullar en fungerande firmware tillbaka bara för att routern var
// nere, och den gamla klarar sig inte bättre.
#define OTA_VALIDATE_AFTER_MS    (3UL * 60 * 1000)

// Blir den aldrig frisk startar vi om med flit — utan omstart kommer
// bootloadern aldrig åt att rulla tillbaka. Fönstret är kort med flit: en
// oväntad reset här inne ser ut som ett misslyckat första försök, och under
// tiden går det inte att installera någon ny uppdatering
// (ESP_ERR_OTA_ROLLBACK_INVALID_STATE).
#define OTA_VALIDATE_DEADLINE_MS (10UL * 60 * 1000)

// Nattlig omstart: en gång per natt, mellan 00:00 och 05:00 svensk tid. Varje
// lampa får sin egen minut ur MAC-adressen, så att inte alla lampor startar
// om och hämtar spelschemat från SHL i samma ögonblick. Samma lampa får samma
// minut varje natt.
//
// Kräver att lampan gått minst NIGHTLY_MIN_UPTIME_MS. Spärren är lika lång som
// hela fönstret, så den kan aldrig starta om två gånger samma natt, och en
// lampa som nyss kopplats in får vara. Hindras omstarten (matchfönster,
// firmware på prov) görs den när hindret är borta, men bara före 05:00.
#define NIGHTLY_START_MIN      0                      // 00:00
#define NIGHTLY_END_MIN        (5 * 60)               // 05:00, ingen omstart efter
#define NIGHTLY_MIN_UPTIME_MS  (5UL * 60 * 60 * 1000)

// Matchfönster: när enheten anses vara "på matchdag/live".
#define LIVE_WINDOW_PRE_MS  (15UL * 60 * 1000)     // öppna 15 min före nedsläpp
#define LIVE_WINDOW_POST_MS (4UL * 60 * 60 * 1000) // stäng 4 h efter start

// Lampläget "Bara match": listen är släckt och tänds så här många minuter före
// nedsläpp. Släcks igen vid slutsignalen, eller när matchfönstret stänger om
// slutsignalen aldrig syns. Val i formuläret — se handleSettings().
#define MATCH_LEAD_DEFAULT_MIN 15
// Hur länge listen tonar när den släcks eller tänds av lampläget.
#define LAMP_FADE_MS           2000

// ─────────────────────────────────────────────────────────────
//  Testserver (mock)
// ─────────────────────────────────────────────────────────────
// Lampan hämtar alltid från riktiga SHL. Testservern styr den i stället genom
// att POSTa hela matchläget till lampans egen /push — se mock/server.py.
//
// Riktningen är vald med flit. Hämtar lampan själv måste den nå datorn, och
// där står brandväggen i macOS/Windows i vägen på ett sätt man inte rår över
// från lampan. Push går åt andra hållet, som en vanlig utgående anslutning
// från datorn, och fungerar därför utan att något behöver öppnas.
//
// Varje push förlänger leasen nedan. Slutar mockservern trycka går lampan
// tillbaka till SHL av sig själv — ingen inställning att komma ihåg att slå av.
#define PUSH_LEASE_MS (5UL * 60 * 1000)

// ─────────────────────────────────────────────────────────────
//  Nätverk
// ─────────────────────────────────────────────────────────────
#define AP_SSID_PREFIX  "LövGlöd-Setup"
#define AP_PASSWORD     ""          // tomt = öppet nät (enklast för captive portal)

// Inget OTA_PASSWORD här: ArduinoOTA-push finns inte längre. Den vägen gick
// förbi signaturkontrollen och skyddades bara av ett lösenord som låg i
// klartext i källkoden och i varje binär. Uppdateringar går numera antingen som
// signerad self-update eller över USB — och har någon fysisk access är varje
// mjukvaruspärr ändå passerad.

// Hur länge vi försöker ansluta till sparat WiFi innan portalen startar.
#define WIFI_CONNECT_TIMEOUT_MS 25000
// Hur länge portalen står öppen innan enheten försöker igen med sparade uppgifter.
#define PORTAL_RETRY_MS (5UL * 60 * 1000)

// Setup-nätet är öppet, så det startar aldrig av sig självt när ett sparat nät
// som har fungerat försvinner — då räcker det att störa ut WiFi i 25 s för att
// vem som helst inom räckhåll ska kunna ge lampan ett annat nät. Den som byter
// router öppnar det i stället med sladden: SETUP_POWER_CYCLES strömpåslag i
// rad, där lampan var tänd kortare än SETUP_POWER_WINDOW_MS de första gångerna.
#define SETUP_POWER_CYCLES    3
#define SETUP_POWER_WINDOW_MS 10000

// Tidszon Stockholm med automatisk sommartid.
#define TZ_STOCKHOLM "CET-1CEST,M3.5.0,M10.5.0/3"
#define NTP_SERVER_1 "pool.ntp.org"
#define NTP_SERVER_2 "time.google.com"

// Hur ofta lampan prövar klockan igen när NTP inte gick fram vid uppkoppling.
// Utan omprövning blir ett tillfälligt fel permanent, och det syns inte: utan
// klocka är matchfönstret, målen och segerläget alla tyst avstängda.
#define TIME_RETRY_MS (5UL * 60 * 1000)

// ─────────────────────────────────────────────────────────────
//  Driftstatistik
// ─────────────────────────────────────────────────────────────
// Lampan skickar en liten hälsorapport till en Cloudflare Worker
// (tools/telemetri/). Vad som skickas syns på lampans /debug-sida.
//
// Tom URL = ingen mottagare inbyggd, och då skickas ingenting oavsett vad
// inställningen säger. Nyckeln är inte hemlig — den ligger i varje binär. Den
// finns för att sortera bort slumpmässigt skräp, inte för att stänga ute någon
// som vill; Worker:n validerar och begränsar ändå varje anrop.
#ifndef TELEMETRY_HOST
#define TELEMETRY_HOST "lovglod-telemetri.lovglod.workers.dev"
#endif
#ifndef TELEMETRY_URL
#define TELEMETRY_URL "https://" TELEMETRY_HOST "/v1/rapport"
#endif
#ifndef TELEMETRY_KEY
#define TELEMETRY_KEY "lovglod-telemetri-1"
#endif

// Första rapporten skickas fem minuter efter uppkoppling: efter startens
// SHL-hämtning, och efter att en ny firmware hunnit kvitteras (OTA_VALIDATE_
// AFTER_MS), så att "ota_ok" följer med redan i den. Sedan var sjätte timme.
// Worker:n kan svara med ett eget intervall, som då gäller tills nästa omstart.
#define TELEMETRY_FIRST_MS    (5UL * 60 * 1000)
#define TELEMETRY_INTERVAL_MS (6UL * 60 * 60 * 1000)
#define TELEMETRY_BASIC_INTERVAL_MS (24UL * 60 * 60 * 1000)  // bara grunden
#define TELEMETRY_RETRY_MS    (30UL * 60 * 1000)   // efter ett misslyckat försök
#define TELEMETRY_MIN_S       (60UL * 60)          // golv för serverns intervall
#define TELEMETRY_MAX_S       (48UL * 60 * 60)     // ...och tak

// Händelser köas i RAM tills nästa rapport. Blir kön full slängs den äldsta —
// statistiken får aldrig kosta lampan minne den behöver till annat.
#define TELEMETRY_QUEUE_MAX   16
