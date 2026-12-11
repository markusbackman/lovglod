#include "netlog.h"
#include <WiFi.h>
#include <Preferences.h>
#include <esp_random.h>

LogTee Logg;

namespace {

// 12 kB räcker till uppstarten och en halv minuts tappat WiFi. Tas bara fram
// när kanalen är på, så att en vanlig lampa inte betalar för den.
constexpr size_t kBufSize = 12 * 1024;

uint8_t     *gBuf     = nullptr;
uint32_t     gTotal   = 0;          // byte skrivna sedan start
uint32_t     gBootId  = 0;
bool         gOn      = false;
portMUX_TYPE gMux     = portMUX_INITIALIZER_UNLOCKED;

WiFiServer  *gServer  = nullptr;
WiFiClient   gClient;
bool         gHello   = false;      // fått klientens @-rad
String       gHelloLine;
uint32_t     gSent    = 0;          // nästa byte att skicka till klienten
uint32_t     gHelloAt = 0;

void allocate() {
    if (gBuf) return;
    gBuf = (uint8_t *)malloc(kBufSize);
}

uint32_t oldest() { return gTotal > kBufSize ? gTotal - kBufSize : 0; }

// Skickar upp till max byte ur bufferten. Falskt om klienten inte tog emot.
bool pump(size_t max) {
    while (max && gSent < gTotal) {
        uint8_t chunk[512];
        size_t n;
        portENTER_CRITICAL(&gMux);
        if (gSent < oldest()) gSent = oldest();
        n = min((size_t)(gTotal - gSent), sizeof(chunk));
        n = min(n, max);
        for (size_t i = 0; i < n; i++) chunk[i] = gBuf[(gSent + i) % kBufSize];
        portEXIT_CRITICAL(&gMux);
        if (!n) break;
        const size_t w = gClient.write(chunk, n);
        if (w == 0) return false;
        gSent += w;
        max -= w;
    }
    return true;
}

void startStream(const String &hello) {
    // "@<start> <offset>"
    const char *p = hello.c_str() + 1;
    char *end;
    const uint32_t id  = strtoul(p, &end, 10);
    const uint32_t off = end != p ? strtoul(end, nullptr, 10) : 0;
    // 0: en ny lyssnare, som bara vill ha det som kommer. Samma start: fortsätt
    // där den slutade. Ett annat id: lampan har startat om sedan dess, och
    // klienten ska få hela den nya starten från bannern.
    uint32_t from = id == 0 ? gTotal : id == gBootId ? off : 0;
    bool lost = false;
    portENTER_CRITICAL(&gMux);
    if (from > gTotal) from = gTotal;
    if (from < oldest()) { lost = from != 0 || oldest() != 0; from = oldest(); }
    portEXIT_CRITICAL(&gMux);
    gSent = from;
    gClient.printf("@%u %u\n", gBootId, from);
    if (lost) gClient.printf("[nät] loggen före byte %u är borta\n", from);
    gHello = true;
}

}  // namespace

size_t LogTee::write(const uint8_t *buf, size_t n) {
    Serial.write(buf, n);
    if (gOn && gBuf) {
        portENTER_CRITICAL(&gMux);
        for (size_t i = 0; i < n; i++) gBuf[(gTotal + i) % kBufSize] = buf[i];
        gTotal += n;
        portEXIT_CRITICAL(&gMux);
    }
    return n;
}

namespace NetLog {

void begin() {
    Preferences p;
    p.begin("netlog", true);
    gOn = p.getBool("on", false);
    p.end();
    gBootId = esp_random() | 1;          // aldrig 0, som betyder "ingen"
    if (gOn) allocate();
}

bool enabled() { return gOn; }

void setEnabled(bool on) {
    Preferences p;
    p.begin("netlog", false);
    p.putBool("on", on);
    p.end();
    if (on) allocate();
    gOn = on && gBuf;
    if (!gOn && gClient) gClient.stop();
}

Stream *client() {
    return (gOn && gHello && gClient.connected()) ? &gClient : nullptr;
}

void loop() {
    if (!gOn || WiFi.status() != WL_CONNECTED) {
        if (gClient) gClient.stop();
        return;
    }
    if (!gServer) {
        gServer = new WiFiServer(NETLOG_PORT);
        gServer->begin();
        gServer->setNoDelay(true);
    }
    // En klient i taget. En ny tar över: riggen som kommer tillbaka efter en
    // omstart ska inte behöva vänta ut en död anslutning.
    WiFiClient fresh = gServer->available();
    if (fresh) {
        if (gClient) gClient.stop();
        gClient = fresh;
        gClient.setNoDelay(true);
        gHello = false;
        gHelloLine = "";
        gHelloAt = millis();
    }
    if (!gClient) return;
    if (!gClient.connected()) { gClient.stop(); return; }

    if (!gHello) {
        while (gClient.available() && !gHello) {
            const char c = gClient.read();
            if (c == '\n' || c == '\r') {
                if (gHelloLine.startsWith("@")) startStream(gHelloLine);
                gHelloLine = "";
            } else if (gHelloLine.length() < 40) {
                gHelloLine += c;
            }
        }
        if (!gHello && millis() - gHelloAt > 3000) startStream("@0 0");
        if (!gHello) return;
    }
    if (!pump(4096)) gClient.stop();
}

void flush(uint32_t ms) {
    if (!client()) return;
    const uint32_t t0 = millis();
    while (gSent < gTotal && millis() - t0 < ms)
        if (!pump(4096)) break;
    // write() lämnar bara byten till lwIP. Ge den en stund att skicka dem
    // innan en omstart eller ett tappat WiFi tar anslutningen.
    delay(150);
}

}  // namespace NetLog
