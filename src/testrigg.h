#pragma once
#include <Arduino.h>

// Testriggens kommandon över seriekabeln. tools/testrigg driver lampan med dem
// och läser svaren; se docs/TESTA.md för hela protokollet.
//
// Varje kommando är en rad som börjar med #, t.ex. "#status". Svaret är en rad
// "#ok <kommando> <json>" eller "#err <kommando> <text>". Händelser kommer som
// "#evt <json>" när testläget är på. Allt annat på serieporten är den vanliga,
// läsbara loggen och rörs inte.
//
// Läsande kommandon (#status, #frame, #settings) fungerar alltid. Det som
// ändrar listen eller ställer till fel (#mode, #fill, #wifi, #crash ...) kräver
// "#test on" först, så att brus på en kabel aldrig kan tända eller krascha en
// lampa. Testläget överlever en mjuk omstart men inte ett strömavbrott.
namespace Testrigg {

// En hel rad, utan # och radslut. Anropas från loop().
void handleLine(const String &line);

// Varje varv i loop(), även i demoläget: tömmer listens händelsekö och sköter
// felinjektionernas tider.
void loop();

// Anropas en gång tidigt i setup(): läser testläget ur RTC-minnet.
void begin(bool poweredOn);

bool testMode();

// Milstolpe i uppstarten ("wifi", "online", "time" ...). Bara första gången
// per start sparas, med millis(). #marks läser dem; i testläget kommer de också
// som #evt. Billig nog att alltid vara på — riggen kan inte slå på testläget
// förrän uppstarten redan är förbi.
void mark(const char *name);

// Räknare för #status.
void noteFetch(uint32_t ms);       // en schemahämtning, och hur lång tid den tog
void noteTelemetry(bool ok, uint32_t ms);

// "#wifi drop <s>": så länge det här är sant ska beginConnect() ansluta till ett
// nät som inte finns, så att lampan beter sig som när routern är borta.
bool wifiHeld();
extern const char *const kDeadSsid;

}  // namespace Testrigg
