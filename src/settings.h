#pragma once
#include <Arduino.h>
#include "leds.h"

// När listen får lysa. Värdet sparas i NVS — numrera aldrig om, lägg bara till.
enum LampMode : uint8_t {
    LAMP_ALWAYS = 0,   // som förut: glöd dygnet runt
    LAMP_MATCH  = 1,   // släckt, tänds matchLeadMin före nedsläpp, släcks vid slutsignal
    LAMP_OFF    = 2,   // helt släckt
};

// Persistent konfiguration i NVS. Överlever omstart och OTA-uppdatering.
struct Settings {
    String  wifiSsid;
    String  wifiPass;
    // Det sparade nätet har fungerat minst en gång. Då startar lampan inte
    // setup-nätet när det försvinner, utan provar igen tills det är tillbaka.
    bool    wifiVerified;

    // Vilken list som är inkopplad och hur lång den är. Väljs i setup-portalen
    // och går att ändra på statussidan. Rörs inte av "Glöm WiFi" — listen sitter
    // kvar även när nätet byts.
    LedStrip ledStrip;
    uint16_t ledCount;

    String  otaSource;        // "owner/repo" eller manifest-URL. Tom = av.
    bool    otaBeta;          // Betaprogrammet: tar även pre-releases, och kollar
                              // oftare (OTA_CHECK_BETA_MS). Av = bara stabila.
    uint8_t brightness;
    bool    debugPush;        // Ta emot matchläge på POST /push. Av = lampan
                              // hämtar bara från SHL och ignorerar nätet.
    uint8_t goalDelayS;       // TV-fördröjning i sekunder. 0 = tänd direkt.
    LampMode lampMode;
    uint8_t matchLeadMin;     // LAMP_MATCH: minuter före nedsläpp som listen tänds

    // Ljuset mellan matcher — se setIdle() i leds.h.
    IdleFx  idleFx;           // effekten när växlingen är av
    bool    idleCycle;        // växla mellan effekterna i idleSet
    uint8_t idleSet;          // bitar ur IdleFx
    uint8_t idleDwellMin;     // minuter per effekt i växlingen

    // Ljusshowen som räknar ner på matchdagen, se COUNTDOWN_S i config.h.
    // Alltid på sedan v1.9.0-rc9: load() sätter den, statussidan har ingen ruta.
    bool    countdown;

    // Helgljuset: julafton, juldagen och nyår, se setHoliday() i leds.h.
    // Alltid på sedan v1.9.0-rc9, som countdown.
    bool    holidays;

    // Backoff: räknare för en version som inte går att installera.
    String  otaBadVersion;
    uint8_t otaBadCount;

    // Versionen som installerades och som enheten nu startar om i. Ligger kvar
    // tills den kvitterat sig frisk. Kör vi något annat vid nästa start har
    // bootloadern rullat tillbaka den, och då är det den här strängen som säger
    // oss vilken version som ska svartlistas — annars hämtas samma trasiga
    // release om igen var tolfte timme.
    String  otaPendingVersion;

    // Segerläget. Fönstret räknas från när lampan fick veta om vinsten, så det
    // går inte att räkna fram på nytt efter en omstart — sluttiden måste ligga
    // kvar i NVS. victoryGame är matchens nedsläppstid och används som identitet
    // så att samma vinst inte firas två gånger; den ligger kvar när fönstret
    // löpt ut, annars skulle nästa hämtning tända om det direkt.
    uint32_t victoryUntil;    // UTC epoch, 0 = ingen seger att fira
    uint32_t victoryGame;     // startUtc för matchen vi redan firat

    // Omstartsräknare. Omstartsorsaken ensam säger inte hur ofta: en lampa som
    // brownoutar var tionde minut såg likadan ut som en som gjort det en gång.
    // abnormalBoots nollas vid strömpåslag, så den räknar omstarter i följd sedan
    // lampan senast kopplades in — tillsammans med upptiden ger det frekvensen.
    // Matchen som pågår. En match som startat finns varken i upcoming-games
    // eller played-games, så en omstart mitt i matchen tappade den helt och
    // lampan stod i standby resten av kvällen. Sparas när matchfönstret öppnar.
    String   liveUuid;
    uint32_t liveStart;       // UTC epoch, 0 = ingen
    String   liveHome;
    String   liveAway;
    int8_t   liveScoreHome;   // högsta ställning vi sett, -1 = ingen
    int8_t   liveScoreAway;

    // Driftstatistik (telemetry.cpp), i två nivåer. Grunden — version, upptid,
    // omstarter och uppdateringar, en gång per dygn — ingår i användarvillkoren
    // och är på från start; den går bara att slå av under Avancerat. Den
    // utökade rapporten var 6:e timme är förkryssad i setup-portalen och går
    // att slå av där och på admin-sidan. NVS-nyckeln "tele" är densamma som
    // förr, så en lampa som hade statistiken på får den utökade och en som
    // slog av den får bara grunden. lampId slumpas vid första starten och är
    // det enda som identifierar lampan utåt — inte MAC, inte SSID. Det rörs
    // inte av "Glöm WiFi", så en lampa som byter nät är fortfarande samma lampa.
    bool    telemetryBasic;
    bool    telemetryExtended;
    String  lampId;           // 16 hex-tecken
    String  lampName;         // valfritt smeknamn, t.ex. "Mamma"

    // Lampans kod för support, "4821-3907": lampId som tal, modulo 10^8.
    // Bara siffror, så att den går att läsa upp i telefon. Räknas fram ur
    // lampId och sparas inte; driftstatistikens sida räknar fram samma kod.
    String  supportCode() const;

    uint32_t bootCount;       // alla starter, sedan lampan först flashades
    uint32_t abnormalBoots;   // onormala omstarter sedan senaste strömpåslag
    // Strömpåslag i rad där lampan inte hann vara tänd SETUP_POWER_WINDOW_MS.
    // Når den SETUP_POWER_CYCLES öppnar lampan setup-nätet, se setup() i main.cpp.
    uint8_t  quickPowerOns;

    void load();
    void noteBoot(bool poweredOn, bool abnormal);
    void save();
    // Hur många gånger inställningarna öppnats för skrivning sedan start.
    // Flashen tål ett begränsat antal raderingar; testriggen håller koll.
    static uint32_t nvsWrites();
    void clearWifi();
    void noteWifiVerified();
    void clearQuickPowerOns();
    void noteLiveGame(const String &uuid, uint32_t startUtc,
                      const String &home, const String &away);
    void noteLiveScore(int home, int away);
    void noteVictory(uint32_t gameStartUtc, uint32_t untilUtc);
    void clearVictory();
    void noteOtaFailure(const String &version);
    void noteOtaRollback(const String &version);
    void noteOtaPending(const String &version);
    void clearOtaPending();
    void clearOtaFailures();
    bool otaBlocked(const String &version) const;
    bool hasWifi() const { return wifiSsid.length() > 0; }
};

extern Settings settings;
