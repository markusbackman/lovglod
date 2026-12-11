#pragma once
#include <Arduino.h>

// Testriggen över nätet: samma #-protokoll och samma logg som på seriekabeln,
// på TCP-port NETLOG_PORT. Riggen behöver då ingen USB-kabel till lampan.
//
// All utskrift går genom Logg i stället för Serial. Logg skriver till Serial
// som förut och, när kanalen är på, även till en ringbuffert. En ansluten
// klient får bufferten från där den slutade, så att uppstartsraderna och allt
// som skrevs medan den var bortkopplad (omstart, tappat WiFi) kommer fram.
//
// Kanalen är av som standard: den kan slå på testläget och krascha lampan, så
// den ska aldrig stå öppen på en vanlig lampa. Den slås på från /debug och
// minns det över omstarter (egen NVS-nyckel, så att den finns före bannern).
//
// Klienten börjar med en rad "@<start> <offset>", där start är startens id
// från förra anslutningen (0 första gången) och offset antalet byte den fått.
// Lampan svarar "@<start> <offset>" med sitt eget id och var strömmen börjar,
// och skickar sedan loggen därifrån. Id 0 får bara det som skrivs från och med
// nu; ett annat id än lampans betyder en ny start, och då börjar strömmen från
// buffertens början.

#define NETLOG_PORT 2323

class LogTee : public Print {
public:
    size_t write(uint8_t c) override { return write(&c, 1); }
    size_t write(const uint8_t *buf, size_t n) override;
    using Print::write;
};

extern LogTee Logg;

namespace NetLog {

// Före första utskriften: läser om kanalen är på och tar fram bufferten.
void begin();

// Varje varv i loop(): tar emot klienten och skickar det som väntar.
void loop();

bool enabled();
void setEnabled(bool on);       // sparas i NVS

// Ansluten klient att läsa kommandon från, eller nullptr.
Stream *client();

// Före en avsiktlig krasch: skicka allt som väntar, högst ms millisekunder.
void flush(uint32_t ms = 500);

}  // namespace NetLog
