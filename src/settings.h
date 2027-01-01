#pragma once
#include <Arduino.h>
#include <core_settings.h>
#include "leds.h"

// När listen får lysa. Värdet sparas i NVS — numrera aldrig om, lägg bara till.
enum LampMode : uint8_t {
    LAMP_ALWAYS = 0,   // som förut: glöd dygnet runt
    LAMP_MATCH  = 1,   // släckt, tänds matchLeadMin före nedsläpp, släcks vid slutsignal
    LAMP_OFF    = 2,   // helt släckt
};

// Inställningarna i NVS. WiFi, namn, tv-fördröjning, uppdateringar, statistik och
// matchen som pågår ligger i CoreSettings, som delas med Hejaklack. Här finns
// bara det som är lampans eget. Byt aldrig namn på en nyckel: de ligger på
// lampor ute i fält.
struct Settings : CoreSettings {
    Settings();

    // Vilken list som är inkopplad och hur lång den är. Väljs i setup-portalen
    // och går att ändra på statussidan. Rörs inte av "Glöm WiFi" — listen sitter
    // kvar även när nätet byts.
    LedStrip ledStrip;
    uint16_t ledCount;

    uint8_t brightness;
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

    // Segerläget. Fönstret räknas från när lampan fick veta om vinsten, så det
    // går inte att räkna fram på nytt efter en omstart — sluttiden måste ligga
    // kvar i NVS. victoryGame är matchens nedsläppstid och används som identitet
    // så att samma vinst inte firas två gånger; den ligger kvar när fönstret
    // löpt ut, annars skulle nästa hämtning tända om det direkt.
    uint32_t victoryUntil;    // UTC epoch, 0 = ingen seger att fira
    uint32_t victoryGame;     // startUtc för matchen vi redan firat

    void noteVictory(uint32_t gameStartUtc, uint32_t untilUtc);
    void clearVictory();

    // Lampans kod för support, "4821-3907", räknad ur deviceId.
    String supportCode() const;

protected:
    bool loadOwn(Preferences &p) override;
    void saveOwn(Preferences &p) override;
};

extern Settings settings;
