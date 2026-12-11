#include "vakthund.h"
#include <esp_attr.h>
#include <esp_freertos_hooks.h>
#include <esp_timer.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

namespace Vakthund {

volatile uint8_t  ledStage = LED_SLEEP;
volatile uint32_t ledFedMs = 0;
const char *volatile loopAt = "start";

namespace {

constexpr uint32_t MAGIC = 0x56414B54u;   // "VAKT"

struct Note {
    uint32_t magic;
    uint32_t upMs;
    uint32_t ledAgoMs;
    uint32_t idle0AgoMs;
    uint8_t  ledStage;
    char     cpu0[16];
    char     cpu1[16];
    char     loopAt[20];
};
RTC_NOINIT_ATTR Note rtcNote;

volatile uint32_t gIdle0Ms = 0;
String gLast;

bool idle0Hook() {
    gIdle0Ms = (uint32_t)(esp_timer_get_time() / 1000);
    return true;
}

void copyName(char *dst, size_t n, TaskHandle_t t) {
    const char *s = t ? pcTaskGetTaskName(t) : "?";
    size_t i = 0;
    for (; s && s[i] && i + 1 < n; i++) dst[i] = s[i];
    dst[i] = 0;
}

const char *stageName(uint8_t s) {
    switch (s) {
        case LED_SLEEP: return "väntar på nästa bildruta";
        case LED_LOCK:  return "väntar på låset";
        case LED_DRAW:  return "ritar";
        case LED_SHOW:  return "i show()";
        default:        return "?";
    }
}

}  // namespace

void begin(bool taskWdtReset) {
    if (taskWdtReset && rtcNote.magic == MAGIC) {
        rtcNote.cpu0[sizeof(rtcNote.cpu0) - 1]     = 0;
        rtcNote.cpu1[sizeof(rtcNote.cpu1) - 1]     = 0;
        rtcNote.loopAt[sizeof(rtcNote.loopAt) - 1] = 0;
        char line[200];
        snprintf(line, sizeof(line),
                 "efter %lu ms: kärna 0 körde %s, kärna 1 %s; idle 0 tyst %lu ms, "
                 "rendertasken tyst %lu ms (%s); loopen vid %s",
                 (unsigned long)rtcNote.upMs, rtcNote.cpu0, rtcNote.cpu1,
                 (unsigned long)rtcNote.idle0AgoMs, (unsigned long)rtcNote.ledAgoMs,
                 stageName(rtcNote.ledStage), rtcNote.loopAt);
        gLast = line;
    }
    rtcNote.magic = 0;
    esp_register_freertos_idle_hook_for_cpu(idle0Hook, 0);
}

const String &last() { return gLast; }

}  // namespace Vakthund

// Svag i ESP-IDF; anropas från task-vakthundens avbrott efter dess egen
// utskrift och före panikomstarten. Bara läsning och RTC-skrivningar här.
extern "C" void esp_task_wdt_isr_user_handler(void) {
    using namespace Vakthund;
    const uint32_t now = (uint32_t)(esp_timer_get_time() / 1000);
    rtcNote.upMs       = now;
    rtcNote.ledAgoMs   = ledFedMs ? now - ledFedMs : now;
    rtcNote.idle0AgoMs = gIdle0Ms ? now - gIdle0Ms : now;
    rtcNote.ledStage   = ledStage;
    copyName(rtcNote.cpu0, sizeof(rtcNote.cpu0), xTaskGetCurrentTaskHandleForCPU(0));
    copyName(rtcNote.cpu1, sizeof(rtcNote.cpu1), xTaskGetCurrentTaskHandleForCPU(1));
    const char *at = loopAt;
    size_t i = 0;
    for (; at && at[i] && i + 1 < sizeof(rtcNote.loopAt); i++) rtcNote.loopAt[i] = at[i];
    rtcNote.loopAt[i] = 0;
    rtcNote.magic = MAGIC;
}
