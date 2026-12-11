#pragma once
// Vakthundens minneslapp. När task-vakthunden slår till skrivs några spår till
// RTC-minnet strax före omstarten: vilken task som körde på varje kärna, hur
// länge sedan rendertasken och kärna 0:s idle-task hörde av sig, och vad
// rendertasken och loopen höll på med. Nästa start läser lappen.
//
// Utan seriekabel syns vakthundens egen utskrift ingenstans; den går bara till
// UART:en. Lappen når loggen, #status och därmed testriggen över nätet.
#include <Arduino.h>

namespace Vakthund {

// Rendertaskens läge — sätts av leds.cpp.
enum LedStage : uint8_t { LED_SLEEP = 0, LED_LOCK = 1, LED_DRAW = 2, LED_SHOW = 3 };
extern volatile uint8_t  ledStage;
extern volatile uint32_t ledFedMs;     // senaste esp_task_wdt_reset() i rendertasken

// Var loopen (eller setup()) är, som en stränglitteral. AT("wifi") sätter den.
extern const char *volatile loopAt;
#define VAKT_AT(s) (Vakthund::loopAt = (s))

// Anropas tidigt i setup(): registrerar idle-kroken för kärna 0 och läser en
// lapp från förra starten, om den slutade i task-vakthunden.
void begin(bool taskWdtReset);

// Förra startens lapp som en rad, tom om det inte fanns någon.
const String &last();

}  // namespace Vakthund
