#include "settings.h"
#include <telemetry.h>
#include "config.h"

Settings settings;

Settings::Settings() : CoreSettings("lovenled", "lampname", OTA_DEFAULT_SOURCE) {}

bool Settings::loadOwn(Preferences &p) {
    brightness      = p.getUChar("bright", LED_DEFAULT_BRIGHTNESS);
    lampMode        = (LampMode)p.getUChar("lampmode", LAMP_ALWAYS);
    matchLeadMin    = p.getUChar("leadmin", MATCH_LEAD_DEFAULT_MIN);
    idleFx          = (IdleFx)p.getUChar("idlefx", IDLE_GLOW);
    idleCycle       = p.getBool("idlecyc", false);
    idleSet         = p.getUChar("idleset", IDLE_SET_ALL);
    idleDwellMin    = p.getUChar("idledwell", IDLE_DWELL_DEFAULT_MIN);
    // Nedräkningen och helgljuset är alltid på sedan v1.9.0-rc9 — inställningarna
    // togs bort från statussidan. En lampa som slagit av dem förut får dem
    // tillbaka. Nycklarna ligger kvar i NVS så att äldre firmware kan läsa dem.
    countdown       = true;
    holidays        = true;
    victoryUntil    = p.getULong("victuntil", 0);
    victoryGame     = p.getULong("victgame", 0);
    ledStrip        = (LedStrip)p.getUChar("ledstrip", LED_STRIP_UNSET);
    ledCount        = p.getUShort("ledcount", LED_COUNT_DEFAULT);

    if (ledStrip > LED_STRIP_SK6812)   ledStrip = LED_STRIP_UNSET;
    if (lampMode > LAMP_OFF)           lampMode = LAMP_ALWAYS;
    if (!matchLeadMin)                 matchLeadMin = MATCH_LEAD_DEFAULT_MIN;
    if (idleFx >= IDLE_FX_COUNT)       idleFx = IDLE_GLOW;
    idleSet &= IDLE_SET_ALL;
    if (!idleSet)                      idleSet = IDLE_SET_ALL;
    if (!idleDwellMin)                 idleDwellMin = IDLE_DWELL_DEFAULT_MIN;
    ledCount = constrain(ledCount, LED_COUNT_MIN, LED_COUNT_MAX);

    // Lampor från före listvalet har WiFi men ingen listnyckel. De sitter alla
    // med WS2812B — det var den enda list firmwaren kunde driva — och utan det
    // här skulle varje lampa ute i fält börja driva båda utgångarna efter OTA.
    const bool legacy = !p.isKey("ledstrip") && hasWifi();
    if (legacy) ledStrip = LED_STRIP_WS2812;
    return legacy;
}

void Settings::saveOwn(Preferences &p) {
    p.putUChar("bright", brightness);
    p.putUChar("lampmode", lampMode);
    p.putUChar("leadmin", matchLeadMin);
    p.putUChar("idlefx", idleFx);
    p.putBool("idlecyc", idleCycle);
    p.putUChar("idleset", idleSet);
    p.putUChar("idledwell", idleDwellMin);
    p.putBool("cntdown", countdown);
    p.putBool("helg", holidays);
    p.putULong("victuntil", victoryUntil);
    p.putULong("victgame", victoryGame);
    p.putUChar("ledstrip", ledStrip);
    p.putUShort("ledcount", ledCount);
}

String Settings::supportCode() const { return Telemetry::supportCode(deviceId); }

void Settings::noteVictory(uint32_t gameStartUtc, uint32_t untilUtc) {
    victoryGame  = gameStartUtc;
    victoryUntil = untilUtc;
    save();
}

// Nollar bara sluttiden. victoryGame ligger kvar — den är kvittot på att
// matchen redan är firad, och utan den skulle nästa hämtning tända om läget.
void Settings::clearVictory() {
    if (!victoryUntil) return;
    victoryUntil = 0;
    save();
}
