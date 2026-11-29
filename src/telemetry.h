#pragma once
#include <Arduino.h>

// Driftstatistik. Lampan skickar en liten hälsorapport till en Cloudflare
// Worker (tools/telemetri/) en stund efter uppkoppling och sedan regelbundet,
// med de händelser som köats sedan förra gången. Två nivåer: grunden en gång
// per dygn (version, upptid, omstarter, uppdateringar) och den utökade var
// sjätte timme (allt), se build() och Settings::telemetryExtended.
//
// Tre regler styr allt här:
//   · Aldrig under en match. Allt köas och går iväg efter slutsignalen.
//   · Misslyckas det ger vi upp tyst och försöker igen senare.
//   · Inget som pekar ut hushållet: inte SSID, inte IP, inte MAC. Lampan
//     identifieras av ett slumpat ID och ett smeknamn som ägaren själv sätter.
namespace Telemetry {

// Köar en händelse till nästa rapport. type är kort och maskinläsbar
// ("boot", "ota_ok", "ota_fail", "ota_rollback"), detail fritt men kort.
void event(const char *type, const String &detail = "");

// Körs varje varv i Online-läget. Skickar när det är dags och ingen match pågår.
void loop(bool inLiveWindow);

// Anropas en gång i setup(). Ser efter om förra starten dog mitt i en rapport
// och stänger i så fall av rapporterna till nästa strömpåslag.
void checkCrashedInSend();

// Skicka en rapport i nästa varv, oavsett tid, match eller tidigare krasch.
// full = hela rapporten, en gång, även om ägaren bara har grunden eller
// statistiken avslagen — det är knappen "Skicka till support" på statussidan.
void requestSend(bool full = false);

// Stegen i senaste försöket med tider ("dns 12 ms, tcp 30 ms, ..."), och den
// senaste kraschen i en rapport. Tomma om inget finns att visa.
const String &lastTrace();
const String &lastCrash();

// Rapporten som den skulle se ut just nu. Visas på /debug så att ägaren kan se
// exakt vad som lämnar huset.
String preview();

// Text för /debug: senaste försöket och hur det gick.
const String &statusText();

// Sant om det finns en inbyggd mottagare. Utan den är inställningen verkningslös.
bool available();

}  // namespace Telemetry
