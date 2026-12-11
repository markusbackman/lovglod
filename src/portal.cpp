#include "portal.h"
#include "netlog.h"
#include "config.h"
#include "settings.h"
#include "shl.h"
#include "updater.h"
#include "netcheck.h"
#include "telemetry.h"
#include "leds.h"
#include "logo_svg.h"
#include <WiFi.h>
#include <WebServer.h>
#include <DNSServer.h>
#include <esp_wifi.h>
#include <ArduinoJson.h>

StatusInfo status;

namespace {

// Måltaket ska stå både som tal och som text i formulärets max-attribut.
// Två nivåer krävs för att argumentet ska expanderas innan det blir sträng.
#define STRINGIFY_(x) #x
#define STRINGIFY(x)  STRINGIFY_(x)
#define GOAL_DELAY_MAX_STR STRINGIFY(GOAL_DELAY_MAX_S)
#define LED_COUNT_MIN_STR  STRINGIFY(LED_COUNT_MIN)
#define LED_COUNT_MAX_STR  STRINGIFY(LED_COUNT_MAX)

WebServer  server(80);
DNSServer  dns;
bool       gApMode     = false;
bool       gRunning    = false;

// Rutterna registreras en enda gång. WebServer kan inte ta bort en handler —
// server.stop() stänger bara lyssnaren — och _addRequestHandler lägger nya sist
// i listan medan Parsing.cpp väljer den *första* träffen. Ett andra
// registerRoutes() lämnade därför de gamla raderna kvar överst: "/" fastnade på
// setup-formuläret så fort enheten passerat portalen, och varje
// återanslutning läckte ytterligare åtta handler-objekt. Vilket läge vi är i
// avgörs numera inne i handlern i stället för vid registreringen.
bool       gRoutesRegistered = false;
bool       gSubmitted  = false;
bool       gRefresh    = false;
bool       gSupportSent = false;      // "Skicka till support" just tryckt
PushState  gPush;
bool       gPushPending = false;
char       gDemoKey    = 0;          // knapp på /ljus som väntar på loop()
String     gScanCache;
uint32_t   gScanAt     = 0;

// IF Björklövens formspråk (bjorkloven-design): skogsgrönt som yta och
// handling, guld bara som accent, rött enbart för LIVE, raka hörn överallt.
// Antonio och Barlow bäddas inte in — portalen har inget internet och
// typsnitten väger mer än sidorna — så rubrikerna faller tillbaka på
// systemets smala sans-serif.
const char PAGE_CSS[] PROGMEM = R"CSS(
:root{--g9:#071912;--g8:#0C2A1F;--g7:#124734;--g5:#1C5F45;--gold:#FFD000;
--bg:#F7F7F7;--line:#E8E8E8;--edge:#B5B5B5;--mut:#484848;
--disp:Antonio,"Avenir Next Condensed","Roboto Condensed","Arial Narrow",sans-serif-condensed,Impact,sans-serif;
--body:Barlow,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:#000;font:16px/1.5 var(--body)}
.in{max-width:560px;margin:0 auto;padding:0 16px}
.bar{position:sticky;top:0;z-index:2;background:var(--g8);color:#fff}
.bar .in{display:flex;align-items:center;gap:10px;height:50px}
.bar img{height:26px;width:auto;display:block}
.bar small{margin-left:auto;font-size:12px;font-weight:600;letter-spacing:.1em;
 text-transform:uppercase;color:rgba(255,255,255,.7)}
.hero{background:var(--g7);color:#fff;padding:28px 0 32px}
.eye{margin:0 0 8px;font-size:13px;font-weight:700;letter-spacing:.12em;
 text-transform:uppercase;color:var(--gold)}
h1{margin:0;font:700 44px/.95 var(--disp);text-transform:uppercase;overflow-wrap:anywhere}
h1 .mark{display:block;height:72px;width:auto;margin-left:-3px}
h1 .mark:not(:first-child){margin-top:10px}
.lead{margin:12px 0 0;font-size:17px;color:rgba(255,255,255,.88)}
.lead b{color:#fff}
main.in{padding-top:24px;padding-bottom:48px}
h2{display:flex;align-items:center;gap:10px;margin:32px 0 12px;
 font:700 26px/1 var(--disp);text-transform:uppercase}
h2:before{content:"";flex:none;width:7px;height:26px;background:var(--g7)}
main>h2:first-child{margin-top:0}
.card{background:#fff;padding:20px;margin-bottom:16px}
label{display:block;margin:18px 0 6px;font-size:13px;font-weight:600;
 letter-spacing:.04em;text-transform:uppercase;color:var(--mut)}
form>label:first-child{margin-top:0}
[hidden]{display:none!important}
.warn{margin:12px 0 0;padding:16px;background:var(--gold);color:#000;font-size:15px;line-height:1.45}
.warn b{display:block;margin-bottom:6px;font:700 22px/1 var(--disp);text-transform:uppercase}
.warn a{color:#000}
input,select{width:100%;min-height:48px;padding:10px 12px;border:1px solid var(--edge);
 border-radius:0;background:#fff;color:#000;font:16px var(--body)}
input{-webkit-appearance:none;appearance:none}
label.check{display:flex;gap:12px;align-items:flex-start;margin-top:22px;font-size:15px;
 font-weight:400;letter-spacing:0;text-transform:none;color:#000}
input[type=checkbox]{flex:none;width:22px;min-height:22px;height:22px;margin:0;padding:0;
 -webkit-appearance:auto;appearance:auto;accent-color:var(--g7)}
input[type=range]{padding:0;border:0;-webkit-appearance:auto;appearance:auto;accent-color:var(--g7)}
label output{color:#000}
input:focus,select:focus{outline:2px solid var(--g7);outline-offset:0;border-color:var(--g7)}
button{width:100%;min-height:48px;margin-top:22px;padding:12px 20px;border:2px solid var(--g7);
 border-radius:0;background:var(--g7);color:#fff;font:700 15px var(--body);
 letter-spacing:.06em;text-transform:uppercase;cursor:pointer}
button:hover{filter:brightness(1.25)}
button:focus-visible,a:focus-visible{outline:2px solid var(--g7);outline-offset:2px}
button.ghost,a.btn{margin-top:10px;background:#fff;color:var(--g7)}
a.btn{display:flex;align-items:center;justify-content:center;width:100%;min-height:48px;
 padding:12px 20px;border:2px solid var(--g7);font:700 15px var(--body);letter-spacing:.06em;
 text-transform:uppercase;text-decoration:none}
.card>a.btn:first-child{margin-top:0}
button.ghost:hover,a.btn:hover{filter:none;background:var(--g7);color:#fff}
table{width:100%;border-collapse:collapse;font-size:15px}
td{padding:10px 0;vertical-align:top;overflow-wrap:anywhere}
tr+tr td{border-top:1px solid var(--line)}
td:first-child{width:40%;padding-right:12px;font-size:13px;font-weight:600;
 letter-spacing:.03em;text-transform:uppercase;color:var(--mut)}
.ok{font-weight:700;color:var(--g7)}
.note{margin:12px 0 0;font-size:14px;color:var(--mut)}
.card>.note:first-child{margin-top:0}
.card>p:first-child{margin-top:0}
.code{margin:4px 0 14px;font:700 34px/1.1 var(--disp);letter-spacing:.06em;color:var(--g7);
 font-variant-numeric:tabular-nums;user-select:all}
.foot{margin:32px 0 0;text-align:center;font-size:14px;font-style:italic;color:var(--mut)}
pre{margin:0 0 4px;white-space:pre-wrap;word-break:break-all;font:12px/1.45 ui-monospace,Menlo,monospace;
 background:var(--g9);color:#D8E3DD;padding:12px;max-height:260px;overflow:auto}
a{color:var(--g7);font-weight:700}
.back{display:inline-flex;align-items:center;min-height:44px;text-transform:uppercase;
 letter-spacing:.06em;font-size:14px;text-decoration:none}
details.adv{margin-top:32px}
details.adv summary{list-style:none;cursor:pointer;display:flex;align-items:center;gap:10px;
 min-height:48px;padding:0 16px;border:2px solid var(--g7);background:#fff;color:var(--g7);
 font:700 15px var(--body);letter-spacing:.06em;text-transform:uppercase}
details.adv summary::-webkit-details-marker{display:none}
details.adv summary:after{content:"\25BE";margin-left:auto;font-size:18px}
details.adv[open] summary:after{content:"\25B4"}
details.adv summary:hover{background:var(--g7);color:#fff}
details.adv summary:focus-visible{outline:2px solid var(--g7);outline-offset:2px}
details.adv>.note{margin:12px 0 0}
details.adv>h2{margin-top:24px}
)CSS";

String formatNow(const char *fmt) {
    const time_t now = time(nullptr);
    struct tm lt;
    localtime_r(&now, &lt);
    char buf[48];
    strftime(buf, sizeof(buf), fmt, &lt);
    return String(buf);
}

String htmlEscape(const String &s) {
    String o;
    o.reserve(s.length() + 8);
    for (size_t i = 0; i < s.length(); i++) {
        const char c = s[i];
        switch (c) {
            case '&': o += F("&amp;");  break;
            case '<': o += F("&lt;");   break;
            case '>': o += F("&gt;");   break;
            case '"': o += F("&quot;"); break;
            case '\'': o += F("&#39;"); break;
            default:  o += c;
        }
    }
    return o;
}

// För mailto-länkar: allt utom bokstäver, siffror och -._~ procentkodas, så
// att radbrytningar och åäö kommer fram i mejlprogrammet.
static String urlEncode(const String &s) {
    static const char hex[] = "0123456789ABCDEF";
    String out;
    out.reserve(s.length() * 3);
    for (size_t i = 0; i < s.length(); i++) {
        const uint8_t c = (uint8_t)s[i];
        if (isalnum(c) || c == '-' || c == '.' || c == '_' || c == '~') {
            out += (char)c;
        } else {
            out += '%';
            out += hex[c >> 4];
            out += hex[c & 15];
        }
    }
    return out;
}

// Sidhuvud: mörkgrön list med klubbmärket, grön hero med rubrik, sedan <main>.
// eyebrow och lead är färdig HTML — anroparen escapar det som kommer utifrån.
String head(const char *title, const char *eyebrow, const String &heading,
            const String &lead = String()) {
    String h = F("<!doctype html><html lang=sv><head><meta charset=utf-8>"
                 "<meta name=viewport content='width=device-width,initial-scale=1'>"
                 "<meta name=theme-color content='#0C2A1F'>"
                 "<link rel=icon href=/icon.svg><title>");
    h += title;
    h += F("</title><style>");
    h += FPSTR(PAGE_CSS);
    h += F("</style></head><body><header class=bar><div class=in>"
           "<img src=/logo.svg alt='LövGlöd'><small>");
    h += gApMode ? F("Setup") : F("Admin");
    h += F("</small></div></header><section class=hero><div class=in><p class=eye>");
    h += eyebrow;
    h += F("</p><h1>");
    h += heading;
    h += F("</h1>");
    if (lead.length()) h += "<p class=lead>" + lead + "</p>";
    h += F("</div></section><main class=in>");
    return h;
}

const char PAGE_END[] PROGMEM = "</main></body></html>";

String humanMs(int32_t ms) {
    const int32_t min = (ms + 59999) / 60000;
    if (min < 60) return String(min) + " min";
    return String((min + 30) / 60) + " h";
}

// Raden "Uppdatering". "Ingen kontroll gjord än" sa inget om varför eller
// när, och en lampa som nyss uppdaterat sig såg ut att aldrig ha kollat.
String updateStatus() {
    if (!settings.otaSource.length()) return String(F("Av — ingen uppdateringskälla"));
    String s;
    if (Updater::lastResult().length()) {
        s = Updater::lastResult();
        if (Updater::checkedAt()) {
            struct tm lt;
            const time_t at = Updater::checkedAt();
            localtime_r(&at, &lt);
            char buf[16];
            strftime(buf, sizeof(buf), "%H:%M", &lt);
            s += " · kollade " + String(buf);
        }
    } else if (status.otaOnTrial) {
        s = F("Nyss uppdaterad till " FW_VERSION " — provkörs");
    } else {
        s = F("Inte kollat sedan starten");
    }
    if (status.otaOnTrial)                s += F(" · kollar igen när den är kvitterad");
    else if (Updater::msUntilCheck() > 0) s += " · nästa om " + humanMs(Updater::msUntilCheck());
    else                                  s += F(" · kollar strax");
    return s;
}

void handleLogo() {
    server.sendHeader("Cache-Control", "public, max-age=604800");
    server.send_P(200, "image/svg+xml", LOGO_SVG);
}

void handleIcon() {
    server.sendHeader("Cache-Control", "public, max-age=604800");
    server.send_P(200, "image/svg+xml", LOGO_ICON_SVG);
}

// Nätverksscan cachas — en scan tar ~2 s och blockerar webbservern.
String scanNetworks() {
    if (gScanCache.length() && millis() - gScanAt < 30000) return gScanCache;

    const int n = WiFi.scanNetworks(/*async=*/false, /*hidden=*/false);
    String opts = F("<option value=''>— välj nätverk —</option>");
    for (int i = 0; i < n && i < 20; i++) {
        const String ssid = WiFi.SSID(i);
        if (!ssid.length()) continue;
        opts += "<option value='" + htmlEscape(ssid) + "'>" + htmlEscape(ssid) +
                "  (" + String(WiFi.RSSI(i)) + " dBm)</option>";
    }
    WiFi.scanDelete();
    gScanCache = opts;
    gScanAt    = millis();
    return opts;
}

// Rutter som bara hör hemma i ett av lägena. När allt registreras en gång måste
// de säga ifrån själva — förut föll det ut av att de inte ens var registrerade.
bool stationOnly() {
    if (!gApMode) return false;
    server.send(404, "text/plain", "404");
    return true;
}

bool apOnly() {
    if (gApMode) return false;
    server.send(404, "text/plain", "404");
    return true;
}

// Listval och antal dioder. Samma fält i setup-formuläret och på statussidan.
// Så länge ingen list är vald finns ett tomt förval, och required gör att
// setup inte går att skicka utan att man tagit ställning.
String stripFields() {
    const auto opt = [](LedStrip s, const char *text) -> String {
        return String("<option value=") + String((int)s) +
               (settings.ledStrip == s ? " selected>" : ">") + text + "</option>";
    };
    String f = F("<label>LED-list</label><select name=strip required>");
    if (settings.ledStrip == LED_STRIP_UNSET)
        f += F("<option value='' selected>— välj list —</option>");
    f += opt(LED_STRIP_WS2812, "WS2812B / NeoPixel — 3 trådar: 5V, GND, DIN");
    f += opt(LED_STRIP_SK6812, "SK6812 RGBW — 3 trådar: 5V, GND, DIN, med vit diod");
    f += opt(LED_STRIP_APA102, "APA102 / DotStar — 4 trådar: 5V, GND, DI, CI");
    f += F("</select><label>Antal dioder</label><input name=count type=number required "
           "min=" LED_COUNT_MIN_STR " max=" LED_COUNT_MAX_STR " value='");
    f += String(settings.ledCount);
    f += F("'>");
    return f;
}

// Läser listval och antal ur formuläret och byter drivrutin direkt om något
// ändrats. Anroparen sparar. false = ingen giltig list vald.
bool takeStripArgs() {
    const long strip = server.arg("strip").toInt();
    if (strip != LED_STRIP_WS2812 && strip != LED_STRIP_APA102 && strip != LED_STRIP_SK6812)
        return false;

    const uint16_t count =
        server.hasArg("count")
            ? (uint16_t)constrain(server.arg("count").toInt(), LED_COUNT_MIN, LED_COUNT_MAX)
            : settings.ledCount;

    if ((LedStrip)strip == settings.ledStrip && count == settings.ledCount) return true;
    settings.ledStrip = (LedStrip)strip;
    settings.ledCount = count;
    Leds::configure(settings.ledStrip, settings.ledCount);
    return true;
}

// Listvalet är administratörens steg, inte kundens. Den som monterar lampan vet
// vilken list som sitter i; den som packar upp den hemma vet det inte, och ska
// bara behöva sitt eget WiFi. Därför sparas listen på en egen sida, utan WiFi,
// och portalen visar den i stället för WiFi-formuläret så länge ingen list är
// vald. Nås även på statussidan via Felsökning.
void handleStripPage() {
    String p = head("LövGlöd — LED-list", gApMode ? "Steg 1 · För montören" : "Admin",
                    F("Välj LED-list"),
                    F("Välj vilken list som sitter i. Valet sparas i lampan och ligger "
                      "kvar när den sedan kopplas till ett WiFi."));
    p += F("<div class=card><form method=POST action=/strip>");
    p += stripFields();
    p += F("<button type=submit>Spara list</button></form>");
    if (settings.ledStrip == LED_STRIP_UNSET)
        p += F("<p class=note>Vet du inte vilken list det är? Titta på den en stund: "
               "lampan provar typerna i tur och ordning, tre sekunder var. Den som "
               "lyser jämnt över hela listen är din.<br>"
               "<b>Grönt</b> — WS2812B · <b>Vitt</b> — SK6812 RGBW · "
               "<b>Blått</b> — APA102<br>"
               "Brokiga färger eller mörka dioder betyder fel typ.</p>");
    p += F("<p class=note>Listen byter direkt — den gröna pulsen flyttar till den "
           "valda listen. Syns den inte är valet fel.</p></div>");
    if (settings.ledStrip != LED_STRIP_UNSET)
        p += F("<a class=back href=/>← Tillbaka</a>");
    p += FPSTR(PAGE_END);
    server.send(200, "text/html; charset=utf-8", p);
}

void handleStripSave() {
    if (!takeStripArgs()) { server.send(400, "text/plain", "välj LED-list"); return; }
    settings.save();
    server.sendHeader("Location", "/");
    server.send(303);
}

void handleSetup() {
    if (settings.ledStrip == LED_STRIP_UNSET) { handleStripPage(); return; }

    String p = head("LövGlöd — WiFi", "Välkommen hem", F("Anslut din<img class=mark src=/logo.svg alt='LövGlöd'>"),
                    F("Välj ditt WiFi så börjar lampan följa Björklöven."));
    p += F("<div class=card><form method=POST action=/save>"
           "<label>Nätverk</label><select name=ssid_pick "
           "onchange=\"document.getElementById('ssid').value=this.value\">");
    p += scanNetworks();
    p += F("</select>"
           "<label>Nätverksnamn (SSID)</label><input id=ssid name=ssid required value='");
    p += htmlEscape(settings.wifiSsid);
    p += F("'><label>Lösenord</label><input name=pass type=password value=''>");
    // Förkryssad. Det dolda fältet skiljer "urkryssad" från ett formulär som
    // inte hade rutan alls — en okryssad checkbox skickar ingenting.
    if (Telemetry::available()) {
        p += F("<input type=hidden name=telef value=1><label class=check>"
               "<input type=checkbox name=tele value=1");
        if (settings.telemetryExtended) p += F(" checked");
        p += F("><span>Skicka utökad driftstatistik till den som byggt lampan — "
               "WiFi-signal, minne och inställningar. Inget om ditt nät eller hem.</span></label>");
    }
    p += F("<button type=submit>Spara och anslut</button></form>"
           "<p class=note>Lampan startar om och ansluter. Lyckas det inte dyker "
           "det här nätverket upp igen.</p></div>");
    p += FPSTR(PAGE_END);
    server.send(200, "text/html; charset=utf-8", p);
}

void handleSave() {
    if (!server.hasArg("ssid")) { server.send(400, "text/plain", "ssid saknas"); return; }
    // Portalen visar inte WiFi-formuläret förrän listen är vald; det här fångar
    // en gammal cachad sida.
    if (settings.ledStrip == LED_STRIP_UNSET) {
        server.send(400, "text/plain", "LED-list inte vald");
        return;
    }

    settings.wifiSsid = server.arg("ssid");
    settings.wifiPass = server.arg("pass");
    if (server.hasArg("telef")) settings.telemetryExtended = server.hasArg("tele");
    settings.save();
    gSubmitted = true;

    String p = head("LövGlöd — Sparat", "Sparat", F("Nu ansluter vi"),
                    "Lampan ansluter till <b>" + htmlEscape(settings.wifiSsid) +
                    "</b> och startar om.");
    p += F("<h2>Så ser du hur det gick</h2><div class=card><table>"
           "<tr><td>Gul glöd</td><td>Anslutningen lyckades</td></tr>"
           "<tr><td>Röd puls</td><td>Det gick inte — kontrollera lösenordet och "
           "anslut till setup-nätet igen</td></tr></table></div>");
    p += FPSTR(PAGE_END);
    server.send(200, "text/html; charset=utf-8", p);
}

// Statussidan har två lager. Det översta är för den som har lampan hemma:
// hur den mår, nästa match, ljusstyrka och måldröjning. Uppdateringskälla,
// driftstatistik, felsökningsläge, minne och omstarter ligger under
// "Avancerat" — hopfällt tills man klickar. Formulären därinne skickar med
// adv=1, och sidan öppnas utfälld igen (?avancerat=1) efter sparningen så
// att man ser att det tog.
const char *backTo() { return server.hasArg("adv") ? "/?avancerat=1" : "/"; }

void handleStatus() {
    const bool adv = server.hasArg("avancerat");
    String eyebrow = "v" FW_VERSION " · " + WiFi.localIP().toString();
    if (settings.lampName.length()) eyebrow = htmlEscape(settings.lampName) + " · " + eyebrow;
    String p = head("LövGlöd — Admin", eyebrow.c_str(),
                    F("<img class=mark src=/logo.svg alt='LövGlöd'>"), "Läge: <b>" + htmlEscape(status.state) + "</b>");
    p += F("<h2>Status</h2><div class=card><table>");

    auto row = [&](const char *k, const String &v, bool hi = false) {
        p += "<tr><td>" + String(k) + "</td><td" + (hi ? " class=ok" : "") + ">" +
             htmlEscape(v) + "</td></tr>";
    };

    row("Läge",             status.state, true);
    row("Lampans kod",      settings.supportCode());
    if (status.demo.length())
        row("Demoläge",     status.demo + "  — avsluta på /ljus", true);
    {
        String lamp = settings.lampMode == LAMP_OFF   ? String("Av")
                    : settings.lampMode == LAMP_MATCH ? "Bara match — tänds " +
                                                        String(settings.matchLeadMin) +
                                                        " min före nedsläpp"
                                                      : String("Alltid på");
        if (status.dark) lamp += "  · släckt nu";
        row("Lampa", lamp, !status.dark);
    }
    if (settings.lampMode == LAMP_ALWAYS) {
        String idle;
        if (settings.idleCycle) {
            idle = "Växlar var " + String(settings.idleDwellMin) + " min — visar nu " +
                   Leds::idleName(Leds::idleNow());
        } else {
            idle = Leds::idleName(settings.idleFx);
        }
        row("Mellan matcher", idle);
    }
    if (Leds::holiday() && settings.lampMode != LAMP_OFF)
        row("Helgljus", Leds::holidayName(Leds::holiday()), true);
    // Påslaget felsökningsläge betyder att lampan inte följer SHL. Det ska
    // synas även för den som aldrig fäller ut Avancerat.
    if (settings.debugPush)
        row("Felsökningsläge", "På — tar emot push på /push", true);
    // Under matchen är den spårade matchen den som pågår, inte nästa.
    row(status.inWindow ? "Pågående match" : "Nästa match", status.nextGame, status.inWindow);
    row("Senaste resultat", status.lastResult);
    row("Ställning nu",     status.liveScore);
    if (status.shlLag != "—") row("Senaste målet", status.shlLag);
    if (Leds::pendingGoals()) {
        row("Mål på gång",  String(Leds::pendingGoals()) + " st — tänder om " +
                            String((Leds::pendingGoalInMs() + 999) / 1000) + " s", true);
    }
    // Osynkad klocka är annars helt tyst utåt, och stänger ändå av matchläget,
    // målen och segerläget. Den ska gå att se utan att koppla in seriekabeln —
    // synkad klocka är däremot bara brus här och står under Avancerat.
    if (!status.timeSynced)
        row("Klocka",       "INTE synkad — matchläge, mål och seger är avstängda");

    p += F("</table></div>"
           "<h2>Inställningar</h2><div class=card><form method=POST action=/settings>"
           "<label>Lampa</label><select name=lampmode>");
    const auto opt = [&](const char *v, bool sel, const char *text) {
        p += String("<option value=") + v + (sel ? " selected>" : ">") + text + "</option>";
    };
    opt("0", settings.lampMode == LAMP_ALWAYS, "Alltid på — glöder dygnet runt");
    opt("1", settings.lampMode == LAMP_MATCH,  "Bara match — släckt mellan matcherna");
    opt("2", settings.lampMode == LAMP_OFF,    "Av — helt släckt");
    // Nedsläppsvalet hör bara ihop med "Bara match". Det ligger kvar i
    // formuläret men göms tills det läget är valt; utan JavaScript syns det
    // som förut.
    p += F("</select><div id=lead><label>Bara match: tänd före nedsläpp</label><select name=leadmin>");
    opt("15", settings.matchLeadMin != 30, "15 minuter");
    opt("30", settings.matchLeadMin == 30, "30 minuter");
    // Ljuset mellan matcher. Bara meningsfullt när lampan lyser mellan
    // matcherna, så det göms för de andra lamplägena — som nedsläppsvalet.
    p += F("</select></div><div id=idlebox><label>Ljus mellan matcher</label>"
           "<input type=hidden name=idleform value=1><select name=idle>");
    for (uint8_t f = 0; f < IDLE_FX_COUNT; f++) {
        const String v(f);
        opt(v.c_str(), !settings.idleCycle && settings.idleFx == f, Leds::idleName((IdleFx)f));
    }
    opt("c", settings.idleCycle, "Växla mellan flera");
    p += F("</select><div id=idlecyc><label>Växla mellan</label>");
    for (uint8_t f = 0; f < IDLE_FX_COUNT; f++) {
        p += "<label class=check><input type=checkbox name=idleset value=" + String(f) +
             ((settings.idleSet >> f) & 1 ? " checked> " : "> ") + Leds::idleName((IdleFx)f) +
             "</label>";
    }
    p += F("<label>Byt effekt efter</label><select name=idledwell>");
    {
        const uint8_t dwell[] = {5, 15, 60, 240};
        bool any = false;
        for (uint8_t d : dwell) any |= settings.idleDwellMin == d;
        for (uint8_t d : dwell) {
            const String v(d);
            const String text = d < 60 ? v + " minuter" : String(d / 60) + (d == 60 ? " timme" : " timmar");
            opt(v.c_str(), settings.idleDwellMin == d || (!any && d == IDLE_DWELL_DEFAULT_MIN),
                text.c_str());
        }
    }
    p += F("</select></div><p class=note>Matchen, målen och segerläget går alltid före. "
           "Se hur effekterna ser ut under <a href=/ljus>Testa ljuset</a>.</p></div>"
           "<label for=bright>Ljusstyrka <output id=bv>");
    p += String(settings.brightness);
    p += F("</output> av 255</label>"
           "<input id=bright name=bright type=range min=0 max=255 oninput='bv.value=value' value='");
    p += String(settings.brightness);
    p += F("'><label>Tv-fördröjning (sekunder som din tv ligger efter arenan — SHL:s egen fördröjning dras av)</label>"
           "<input name=goaldly type=number min=0 max=" GOAL_DELAY_MAX_STR " value='");
    p += String(settings.goalDelayS);
    p += F("'><label>Lampans namn (valfritt — står överst här och i driftstatistiken)</label>"
           "<input name=lampname maxlength=32 placeholder='LövGlöd i vardagsrummet' value='");
    p += htmlEscape(settings.lampName);
    p += F("'><button type=submit>Spara inställningar</button></form></div>"
           "<script>(function(){var m=document.querySelector('[name=lampmode]'),"
           "l=document.getElementById('lead'),f=function(){l.hidden=m.value!='1'};"
           "m.addEventListener('change',f);f()})()</script>"
           "<script>(function(){var m=document.querySelector('[name=lampmode]'),"
           "i=document.querySelector('[name=idle]'),b=document.getElementById('idlebox'),"
           "c=document.getElementById('idlecyc'),"
           "f=function(){b.hidden=m.value!='0';c.hidden=i.value!='c'};"
           "m.addEventListener('change',f);i.addEventListener('change',f);f()})()</script>"
           "<h2>Åtgärder</h2><div class=card>"
           "<a class='btn ghost' href=/ljus>Testa ljuset — alla lägen</a>"
           "<form method=POST action=/forget onsubmit=\"return confirm('Glöm WiFi och starta setup-portalen?')\">"
           "<button class=ghost type=submit>Glöm WiFi</button></form>"
           "</div>");

    // ---- Hjälp -------------------------------------------------------------
    // Koden är det som pekar ut lampan i driftstatistiken. Den ska gå att läsa
    // upp i telefon, och mejlet fyller i den själv tillsammans med det som
    // brukar behövas för att felsöka — men inte SSID eller IP-adress.
    {
        const String code = settings.supportCode();
        String body = "Hej!\n\n(Beskriv vad som händer här.)\n\n---\n"
                      "Lampans kod: " + code + "\n";
        if (settings.lampName.length()) body += "Namn: " + settings.lampName + "\n";
        body += "Firmware: v" FW_VERSION "\n"
                "Läge: " + status.state + "\n"
                "Senaste omstart: " + status.resetReason + "\n"
                "Upptid: " + String(millis() / 60000) + " min\n"
                "Signal: " + String(WiFi.RSSI()) + " dBm\n";
        // Adressen går baklänges i två delar och sätts ihop av skriptet nedan,
        // se SUPPORT_MAIL_USER i config.h. Utan JavaScript öppnas mejlet utan
        // mottagare, men med koden och statusen ifyllda.
        const auto rev = [](String s) {
            for (size_t i = 0, j = s.length(); i + 1 < j; i++, j--) {
                const char c = s[i]; s.setCharAt(i, s[j - 1]); s.setCharAt(j - 1, c);
            }
            return s;
        };
        const String q = "?subject=" + urlEncode("LövGlöd " + code) + "&body=" + urlEncode(body);
        p += "<h2>Hjälp</h2><div class=card><p>Behöver du hjälp med lampan? Uppge "
             "lampans kod, så vet vi vilken lampa det gäller.</p>"
             "<p class=code>" + code + "</p>"
             "<a class='btn ghost' href='" GUIDE_URL "' target=_blank rel=noopener>"
             "Kom igång och felsökning</a>"
             "<a class='btn ghost' id=mail href='mailto:" + q + "' data-u='" +
             htmlEscape(rev(SUPPORT_MAIL_USER)) + "' data-h='" + htmlEscape(rev(SUPPORT_MAIL_HOST)) +
             "'>Mejla support</a><p class=note id=mailto></p>";
        // Ett ja till just den här rapporten, för den som ringer support och
        // inte har den utökade statistiken på.
        if (Telemetry::available()) {
            p += gSupportSent
                     ? F("<p class=note>Rapporten skickas nu. Uppge lampans kod, så "
                         "hittar support den.</p>")
                     : F("<form method=POST action=/telemetri><input type=hidden name=support value=1>"
                         "<button class=ghost type=submit>Skicka lampans status till support</button>"
                         "</form><p class=note>En hel hälsorapport, en gång: version, "
                         "omstarter, WiFi-signal, minne och inställningar. Inget om ditt "
                         "nät eller hem.</p>");
        }
        gSupportSent = false;              // kvittot visas en gång
        p += F("</div>"
             "<script>(function(){var a=document.getElementById('mail'),"
             "r=function(s){return s.split('').reverse().join('')},"
             "u=r(a.dataset.u||''),h=r(a.dataset.h||'');if(!u||!h)return;"
             "var m=u+String.fromCharCode(64)+h;"
             "a.href='mailto:'+m+a.getAttribute('href').slice(7);"
             "document.getElementById('mailto').textContent='Eller mejla '+m}())</script>");
    }

    // ---- Avancerat ---------------------------------------------------------
    p += adv ? F("<details class=adv open>") : F("<details class=adv>");
    p += F("<summary>Avancerat</summary><p class=note>För den som byggt lampan: "
           "uppdateringar, driftstatistik, felsökningsläge och teknisk status.</p>"
           "<h2>Teknisk status</h2><div class=card><table>");
    row("Datakälla",        status.pushMode ? String("push från mockservern")
                                          : String("shl.se  (skarp)"),
                            status.pushMode);
    row("Klocka",           status.timeSynced
                                ? formatNow("%Y-%m-%d %H:%M")
                                : String("INTE synkad"),
                            status.timeSynced);
    {
        // Det listen faktiskt ritar just nu, med namnen från GLODEN.md.
        String led = Leds::modeName(Leds::mode());
        if (status.sparkles) led += "  · vann senaste matchen (gnistor)";
        if (status.dark)     led += "  · nedtonad av lampläget";
        row("Listen visar", led);
    }
    row("Live-ström",       status.sseLive ? "Ansluten" : "Av");
    row("LED-list",         String(Leds::stripName(settings.ledStrip)) + ", " +
                            String(settings.ledCount) + " dioder");
    row("WiFi-nät",         WiFi.SSID() + "  (" + WiFi.localIP().toString() + ")");
    row("Signal",           String(WiFi.RSSI()) + " dBm");
    row("Ledigt minne",     String(ESP.getFreeHeap() / 1024) + " kB");
    row("LED-taskens stack", String(Leds::stackFree()) + " B kvar som minst");
    row("Upptid",           String(millis() / 60000) + " min");
    row("Senaste omstart",  status.resetReason, status.resetAbnormal);
    row("Nattlig omstart",  "varje natt " + status.nightlyAt);
    row("Omstarter",        String(settings.abnormalBoots) +
                            " onormala sedan strömpåslag  (" +
                            String(settings.bootCount) + " starter totalt)",
                            settings.abnormalBoots > 0);
    row("Firmware",         status.otaOnTrial
                                ? String(FW_VERSION) + "  — på prov, inte kvitterad"
                                : String(FW_VERSION),
                            status.otaOnTrial);
    row("Uppdatering",      updateStatus());
    row("Kanal",            String(settings.otaBeta ? "Beta" : "Stabil"));
    if (Telemetry::available())
        row("Driftstatistik", !settings.telemetryBasic   ? "Av"
                              : settings.telemetryExtended ? "Utökad" : "Grund");

    p += F("</table></div>"
           "<h2>Fler inställningar</h2><div class=card><form method=POST action=/settings>"
           "<input type=hidden name=adv value=1>"
           "<label>Uppdateringskälla (tom = av)</label>"
           "<input name=otasrc placeholder='markusbackman/lovglod' value='");
    p += htmlEscape(settings.otaSource);
    p += F("'><label>Uppdateringskanal</label><select name=otabeta>");
    p += settings.otaBeta
             ? F("<option value=0>Stabil</option>"
                 "<option value=1 selected>Beta — pre-releases, kollar var 3:e timme</option>")
             : F("<option value=0 selected>Stabil</option>"
                 "<option value=1>Beta — pre-releases, kollar var 3:e timme</option>");
    p += F("</select>" "<div id=betawarn class=warn hidden><b>Varning — betakanalen</b>Betaversioner är otestade. En beta kan göra lampan obrukbar: den kan sluta svara, tappa WiFi eller fastna vid start. Händer det är det du själv som ansvarar för att flasha om lampan via USB — den kan inte räddas över nätet. Hur du gör står i <a href=\"https://github.com/markusbackman/lovglod/blob/main/docs/INSTALLERA.md#flasha-över-usb\" target=_blank rel=noopener>installationsguiden på GitHub</a>.</div>");
    if (Telemetry::available()) {
        p += F("<label>Driftstatistik — vad som skickas syns under Felsökning</label>"
               "<select name=tele>");
        const bool b = settings.telemetryBasic, x = settings.telemetryExtended;
        opt("2", b && x,  "Utökad — hela hälsorapporten var 6:e timme");
        opt("1", b && !x, "Grund — version, omstarter och uppdateringar en gång per dygn");
        opt("0", !b,      "Av — skickar ingenting");
        p += F("</select>");
    }
    p += F("<label>Felsökningsläge — ta emot matchläge på /push</label>"
           "<select name=dbgpush>");
    p += settings.debugPush
             ? F("<option value=1 selected>På — mockservern får styra</option>"
                 "<option value=0>Av</option>")
             : F("<option value=1>På — mockservern får styra</option>"
                 "<option value=0 selected>Av</option>");
    p += F("</select><button type=submit>Spara inställningar</button></form></div>"
           "<script>(function(){var b=document.querySelector('[name=otabeta]'),"
           "w=document.getElementById('betawarn'),f=function(){w.hidden=b.value!='1'};"
           "b.addEventListener('change',f);f()})()</script>"
           "<h2>Fler åtgärder</h2><div class=card>"
           "<form method=POST action=/refresh><input type=hidden name=adv value=1>"
           "<button class=ghost type=submit>Hämta matchdata nu</button></form>"
           "<form method=POST action=/update><input type=hidden name=adv value=1>"
           "<button class=ghost type=submit>Sök efter uppdatering nu</button></form>"
           "</div><a class=back href=/debug>Felsökning →</a></details>"
           "<p class=foot>Vad som än händer står vi här.</p>");
    p += FPSTR(PAGE_END);

    server.send(200, "text/html; charset=utf-8", p);
}

void handleSettings() {
    if (stationOnly()) return;
    if (server.hasArg("bright"))
        settings.brightness = (uint8_t)constrain(server.arg("bright").toInt(), 0, 255);
    if (server.hasArg("otasrc")) {
        const String next = server.arg("otasrc");
        // Ny källa → nollställ backoff-räknaren.
        if (next != settings.otaSource) settings.clearOtaFailures();
        settings.otaSource = next;
    }
    if (server.hasArg("otabeta")) {
        const bool next = server.arg("otabeta") == "1";
        // Kolla direkt i nya kanalen i stället för att vänta ut det gamla
        // intervallet. Lämnar man betan betyder det att lampan går tillbaka
        // till senaste stabila — versionen skiljer sig, och det räcker.
        if (next != settings.otaBeta) Updater::requestCheck();
        settings.otaBeta = next;
    }
    if (server.hasArg("dbgpush")) {
        const bool next = server.arg("dbgpush") == "1";
        // Slår man av mitt i en pågående push ska lampan hämta från SHL igen
        // direkt, inte stå kvar på det påhittade läget tills leasen tar slut.
        if (!next && settings.debugPush) gRefresh = true;
        settings.debugPush = next;
    }
    if (server.hasArg("lampmode")) {
        const long m = server.arg("lampmode").toInt();
        if (m >= LAMP_ALWAYS && m <= LAMP_OFF) settings.lampMode = (LampMode)m;
    }
    if (server.hasArg("idle")) {
        const String v = server.arg("idle");
        settings.idleCycle = v == "c";
        if (!settings.idleCycle) {
            const long f = v.toInt();
            if (f >= 0 && f < IDLE_FX_COUNT) settings.idleFx = (IdleFx)f;
        }
    }
    // Kryssrutor som inte är ikryssade skickas inte alls, så urvalet byggs om
    // från noll varje gång formuläret med dem skickas. Tomt urval blir alla —
    // en växling mellan ingenting vore bara standby-glöden under ett annat namn.
    if (server.hasArg("idleform")) {
        uint8_t set = 0;
        for (int i = 0; i < server.args(); i++) {
            if (server.argName(i) != "idleset") continue;
            const long f = server.arg(i).toInt();
            if (f >= 0 && f < IDLE_FX_COUNT) set |= 1 << f;
        }
        settings.idleSet = set ? set : IDLE_SET_ALL;
    }
    if (server.hasArg("idledwell")) {
        const long d = server.arg("idledwell").toInt();
        settings.idleDwellMin = (uint8_t)constrain(d, 1, 240);
    }
    if (server.hasArg("leadmin"))
        settings.matchLeadMin = server.arg("leadmin").toInt() == 30 ? 30 : 15;
    if (server.hasArg("goaldly"))
        settings.goalDelayS =
            (uint8_t)constrain(server.arg("goaldly").toInt(), 0, GOAL_DELAY_MAX_S);
    if (server.hasArg("tele")) {
        const long lvl = server.arg("tele").toInt();
        settings.telemetryBasic    = lvl >= 1;
        settings.telemetryExtended = lvl >= 2;
    }
    if (server.hasArg("lampname")) {
        String n = server.arg("lampname");
        n.trim();
        settings.lampName = n.substring(0, 32);
    }
    settings.save();
    Leds::setBrightness(settings.brightness);
    Leds::setIdle(settings.idleFx, settings.idleCycle, settings.idleSet, settings.idleDwellMin);
    server.sendHeader("Location", backTo());
    server.send(303);
}

void handleNetTest() {
    if (stationOnly()) return;
    // Testet blockerar i upp till en halv minut på ett trasigt nät. Samma
    // förloppsstapel som vid uppstart, som stegar fram mellan proberna, annars
    // ser det ut som att lampan hängt sig så länge.
    NetCheck::run(Leds::setWorkProgress);
    server.sendHeader("Location", "/debug");
    server.send(303);
}

// Testriggen över nätet (src/netlog.cpp). Av som standard: kanalen kan slå på
// testläget och krascha lampan, så den slås bara på för en lampa i en rigg.
void handleNetLog() {
    if (stationOnly()) return;
    NetLog::setEnabled(server.arg("on") == "1");
    server.sendHeader("Location", "/debug");
    server.send(303);
}

void handleTelemetrySend() {
    if (stationOnly()) return;
    // TLS-anropet tar en sekund eller mer — loopen skickar, sidan laddas om.
    // "Skicka till support" på statussidan skickar hela rapporten en gång,
    // vad inställningen än säger; knappen på /debug följer inställningen.
    const bool support = server.hasArg("support");
    Telemetry::requestSend(support);
    if (support) gSupportSent = true;
    server.sendHeader("Location", support ? "/" : "/debug");
    server.send(303);
}

void handleRefresh() {
    if (stationOnly()) return;
    // Hämtningen blockerar i flera sekunder — låt loopen göra jobbet.
    gRefresh = true;
    server.sendHeader("Location", backTo());
    server.send(303);
}

void handleUpdate() {
    if (stationOnly()) return;
    // Kontrollen tar upp till 30 s och laddar ner ~1 MB. Kör den i loopen
    // istället för här, annars timeoutar webbläsaren mitt i.
    Updater::requestCheck();
    server.sendHeader("Location", backTo());
    server.send(303);
}

void handleForget() {
    settings.clearWifi();
    server.send(200, "text/html; charset=utf-8",
                head("LövGlöd — Nollställt", "Nollställt", F("WiFi glömt"),
                     F("Lampan startar om i setup-läge. Anslut till nätet "
                       "LövGlöd-Setup för att välja ett nytt WiFi. Vi ska upp igen.")) +
                    FPSTR(PAGE_END));
    delay(600);
    ESP.restart();
}

// Matchljusets lägen går inte att se utan en match, och lampan sitter ihop med
// skruvar — seriemonitorn är ingen väg. Samma tangenter som där, som knappar.
struct DemoButton { char key; const char *label; };
const DemoButton kLightButtons[] = {
    {'6', "Standby — långsam gul glöd"},
    {'7', "Vann senast — gröna kometer"},
    {'8', "Matchglöd — som vanligt"},
    {'h', "Slutspurt, lika — hjärtslag"},
    {'l', "Slutspurt, Löven leder — guldregn"},
    {'u', "Slutspurt, Löven under — anfallsvåg"},
    {'p', "Paus — timglas på en minut"},
    {'o', "Övertid — dragkamp"},
    {'c', "Slutsignal, vinst — segerdans"},
    {'v', "Segerläget"},
    {'n', "Matchdag — ljusshow som räknar ner (hela dagen på 90 s)"},
    {'a', "Intåg — grönt och gult som byter"},
    {'m', "Intåg — grön linje från mitten"},
    {'j', "Julafton — snö på rött"},
    {'k', "Juldagen — rimfrost"},
    {'y', "Nyårsafton — champagne"},
    {'t', "Tolvslaget — nedräkning och fyrverkeri (75 s före till 2,5 min efter)"},
};
const DemoButton kLightOverlays[] = {
    {'g', "Mål — vanligt (12 s)"},
    {'b', "Mål — avgörande (22 s)"},
    {'s', "Motståndarmål — suck"},
};

void handleLight() {
    if (stationOnly()) return;
    String p = head("LövGlöd — Testa ljuset", "Admin", F("Testa ljuset"),
                    status.demo.length() ? "Visar: <b>" + htmlEscape(status.demo) + "</b>"
                                         : String(F("Normal drift")));
    p += F("<h2>Lägen</h2><div class=card><p class=note>Låser listen i läget tills "
           "du väljer ett annat, trycker Normal drift eller tio minuter gått. "
           "Under tiden hämtar lampan ingen matchdata.</p>");
    auto button = [&](const DemoButton &b) {
        p += "<form method=POST action=/ljus><input type=hidden name=k value='";
        p += b.key;
        p += "'><button class=ghost type=submit>";
        p += b.label;
        p += "</button></form>";
    };
    for (const DemoButton &b : kLightButtons) button(b);
    p += F("</div><h2>Ovanpå</h2><div class=card><p class=note>Spelas över det som "
           "visas just nu — välj till exempel hjärtslag först och sedan ett "
           "avgörande mål. Sucken syns över de lugna lägena.</p>");
    for (const DemoButton &b : kLightOverlays) button(b);
    p += F("</div><form method=POST action=/ljus><input type=hidden name=k value=x>"
           "<button type=submit>Normal drift</button></form>"
           "<a class=back href=/>← Tillbaka</a>");
    p += FPSTR(PAGE_END);
    server.send(200, "text/html; charset=utf-8", p);
}

void handleLightPost() {
    if (stationOnly()) return;
    const String k = server.arg("k");
    if (k.length() == 1) gDemoKey = k[0];
    server.sendHeader("Location", "/ljus");
    server.send(303);
}

void handleDebug() {
    if (stationOnly()) return;
    String p = head("LövGlöd — Felsökning", "Admin", F("Felsökning"));
    p += F("<h2>Senaste live-ram</h2><div class=card><p class=note>Från "
           SHL_LIVE_HOST "</p><pre>");
    p += htmlEscape(Shl::lastRawFrame().length() ? Shl::lastRawFrame()
                                                 : String("(ingen ram mottagen ännu)"));
    p += F("</pre></div><h2>Källor</h2><div class=card><table>");
    p += "<tr><td>Senaste fel</td><td>" +
         htmlEscape(Shl::lastError().length() ? Shl::lastError() : String("—")) + "</td></tr>";
    p += "<tr><td>Team-UUID</td><td>" SHL_TEAM_UUID "</td></tr>";
    p += "<tr><td>API-URL</td><td>" + htmlEscape(Shl::apiBaseUrl()) + "</td></tr>";
    p += "<tr><td>Live-URL</td><td>" + htmlEscape(Shl::liveBaseUrl()) + "</td></tr>";
    p += "<tr><td>OTA-URL</td><td>" +
         htmlEscape(Updater::resolveSourceUrl(settings.otaSource, settings.otaBeta)) + "</td></tr>";
    p += "<tr><td>OTA-status</td><td>" + htmlEscape(updateStatus()) + "</td></tr>";
    if (settings.otaBadCount)
        p += "<tr><td>Misslyckad version</td><td>" + htmlEscape(settings.otaBadVersion) +
             " (" + String(settings.otaBadCount) + " försök)</td></tr>";
    p += F("</table></div>");
    p += F("<h2>Nätverk</h2><div class=card><pre>");
    p += htmlEscape(NetCheck::report().length() ? NetCheck::report()
                                                : String("(inte körd — körs av sig själv bara om första hämtningen\n"
                                                       " misslyckas, annars med knappen nedan)"));
    p += F("</pre><form method=POST action=/nettest>"
           "<button class=ghost type=submit>Kör om nätverkstestet</button></form></div>");
    if (Telemetry::available()) {
        p += F("<h2>Driftstatistik</h2><div class=card><p class=note>");
        p += htmlEscape(Telemetry::statusText());
        p += F("</p>");
        if (Telemetry::lastTrace().length()) {
            p += F("<p class=note>Senaste försöket: ");
            p += htmlEscape(Telemetry::lastTrace());
            p += F("</p>");
        }
        if (Telemetry::lastCrash().length()) {
            p += F("<p class=note>Senaste krasch i en rapport: ");
            p += htmlEscape(Telemetry::lastCrash());
            p += F("</p>");
        }
        p += F("<p class=note>Så här ser nästa rapport ut, tecken för tecken:</p><pre>");
        p += htmlEscape(Telemetry::preview());
        p += F("</pre><form method=POST action=/telemetri>"
               "<button class=ghost type=submit>Skicka rapport nu</button></form></div>");
    }
    p += F("<h2>Testriggen</h2><div class=card><p class=note>");
    if (NetLog::enabled()) {
        p += F("Testriggen når lampan över nätet, på port ");
        p += String(NETLOG_PORT);
        p += F(". Den kan slå på testläget och krascha lampan med flit — "
               "stäng av när lampan inte sitter i en rigg.</p>"
               "<form method=POST action=/testrigg><input type=hidden name=on value=0>"
               "<button class=ghost type=submit>Stäng testriggen över nätet</button></form></div>");
    } else {
        p += F("Av. Slå på bara för en lampa i testriggen: den får då styra "
               "lampan över nätet, utan USB-kabel.</p>"
               "<form method=POST action=/testrigg><input type=hidden name=on value=1>"
               "<button class=ghost type=submit>Slå på testriggen över nätet</button></form></div>");
    }
    p += F("<h2>LED-list</h2><div class=card><p class=note>");
    p += htmlEscape(String(Leds::stripName(settings.ledStrip)) + ", " +
                    String(settings.ledCount) + " dioder");
    p += F("</p><a class=back href=/strip>Ändra LED-list →</a></div>"
           "<a class=back href=/>← Tillbaka</a>");
    p += FPSTR(PAGE_END);
    server.send(200, "text/html; charset=utf-8", p);
}

// Tolkar en push från POST /push. Falskt vid trasig JSON, med felet i err.
bool parsePush(const String &body, PushState &p, String &err) {
    JsonDocument doc;
    const DeserializationError de = deserializeJson(doc, body);
    if (de) {
        err = de.c_str();
        return false;
    }

    const JsonObjectConst n = doc["next"].as<JsonObjectConst>();
    if (!n.isNull()) {
        p.hasNext  = true;
        p.homeCode = n["home"].as<const char *>()     ? n["home"].as<const char *>() : "";
        p.awayCode = n["away"].as<const char *>()     ? n["away"].as<const char *>() : "";
        p.nextText = n["text"].as<const char *>()     ? n["text"].as<const char *>() : "";
        p.homeIsUs = n["homeIsUs"] | false;
    }

    p.live = doc["live"] | false;

    const JsonObjectConst sc = doc["score"].as<JsonObjectConst>();
    if (!sc.isNull()) {
        p.hasScore = true;
        p.home     = sc["home"] | -1;
        p.away     = sc["away"] | -1;
    }

    const JsonObjectConst la = doc["last"].as<JsonObjectConst>();
    if (!la.isNull()) {
        p.hasLast      = true;
        p.wonLast      = la["won"] | false;
        p.lastResult   = la["text"].as<const char *>() ? la["text"].as<const char *>() : "";
    }

    const JsonArrayConst fr = doc["frames"].as<JsonArrayConst>();
    if (!fr.isNull()) {
        p.hasFrames = true;
        serializeJson(fr, p.frames);
    }
    return true;
}

void handlePush() {
    if (stationOnly()) return;
    // Felsökningsläget är porten. Är det av finns endpointen inte — lampan ska
    // inte gå att styra från nätet bara för att någon känner till adressen.
    if (!settings.debugPush) {
        server.send(404, "text/plain", "404");
        return;
    }

    PushState p;
    String    err;
    if (!parsePush(server.arg("plain"), p, err)) {
        server.send(400, "text/plain", String("json: ") + err);
        return;
    }

    // Målfyrverkeriet får inte starta här inne — loopen plockar upp det.
    gPush        = p;
    gPushPending = true;
    server.send(200, "application/json", "{\"ok\":true}");
}

void handleNotFound() {
    if (gApMode) {
        server.sendHeader("Location", "http://" + WiFi.softAPIP().toString() + "/", true);
        server.send(302, "text/plain", "");
        return;
    }
    server.send(404, "text/plain", "404");
}

// Samma adress, olika sida beroende på läge. Det är den här förgreningen som
// ersätter de två uppsättningarna rutter.
void handleRoot() {
    if (gApMode) handleSetup();
    else         handleStatus();
}

// Operativsystemens kontroll-URL:er för "finns internet?". Svarar vi inte som
// förväntat här öppnas aldrig inloggningsrutan. Utanför portalläget betyder de
// ingenting.
void handleCaptiveProbe() {
    if (apOnly()) return;
    handleSetup();
}

void registerRoutes() {
    if (gRoutesRegistered) return;
    gRoutesRegistered = true;

    server.on("/", HTTP_GET, handleRoot);
    server.on("/logo.svg", HTTP_GET, handleLogo);
    server.on("/icon.svg", HTTP_GET, handleIcon);

    for (const char *probe : {"/hotspot-detect.html",       // iOS/macOS
                              "/library/test/success.html",
                              "/generate_204",              // Android
                              "/gen_204",
                              "/ncsi.txt",                  // Windows
                              "/connecttest.txt",
                              "/redirect",
                              "/canonical.html"})
        server.on(probe, HTTP_GET, handleCaptiveProbe);

    server.on("/settings", HTTP_POST, handleSettings);
    server.on("/debug",    HTTP_GET,  handleDebug);
    server.on("/update",   HTTP_POST, handleUpdate);
    server.on("/refresh",  HTTP_POST, handleRefresh);
    server.on("/nettest",  HTTP_POST, handleNetTest);
    server.on("/telemetri", HTTP_POST, handleTelemetrySend);
    server.on("/testrigg", HTTP_POST, handleNetLog);
    server.on("/push",     HTTP_POST, handlePush);
    server.on("/ljus",     HTTP_GET,  handleLight);
    server.on("/ljus",     HTTP_POST, handleLightPost);

    // Listvalet i båda lägena: i portalen före WiFi, på statussidan i efterhand.
    server.on("/strip",  HTTP_GET,  handleStripPage);
    server.on("/strip",  HTTP_POST, handleStripSave);

    server.on("/save",   HTTP_POST, handleSave);
    server.on("/forget", HTTP_POST, handleForget);
    server.onNotFound(handleNotFound);
}

}  // namespace

namespace Portal {

void startAccessPoint() {
    stop();
    gApMode    = true;
    gSubmitted = false;

    // AP+STA krävs för att kunna scanna efter nätverk medan portalen är uppe.
    WiFi.mode(WIFI_AP_STA);

    uint8_t mac[6];
    esp_wifi_get_mac(WIFI_IF_AP, mac);
    char ssid[40];
    snprintf(ssid, sizeof(ssid), "%s-%02X%02X", AP_SSID_PREFIX, mac[4], mac[5]);

    WiFi.softAPConfig(IPAddress(192, 168, 4, 1), IPAddress(192, 168, 4, 1),
                      IPAddress(255, 255, 255, 0));
    WiFi.softAP(ssid, strlen(AP_PASSWORD) ? AP_PASSWORD : nullptr);

    // Wildcard-DNS: varje uppslag pekar tillbaka på oss.
    dns.setErrorReplyCode(DNSReplyCode::NoError);
    dns.start(53, "*", WiFi.softAPIP());

    registerRoutes();
    server.begin();
    gRunning = true;

    Logg.printf("[portal] AP igång: %s → http://%s/\n", ssid,
                  WiFi.softAPIP().toString().c_str());
}

void startStationServer() {
    stop();
    gApMode = false;
    registerRoutes();
    server.begin();
    gRunning = true;
    Logg.printf("[portal] Statussida: http://%s/\n", WiFi.localIP().toString().c_str());
}

void stop() {
    if (!gRunning) return;
    server.stop();
    dns.stop();
    gRunning = false;
}

void loop() {
    if (!gRunning) return;
    if (gApMode) dns.processNextRequest();
    server.handleClient();
}

bool credentialsSubmitted()   { return gSubmitted; }
bool refreshRequested()       { return gRefresh; }
void clearRefresh()           { gRefresh = false; }
bool pushPending()            { return gPushPending; }
PushState takePush()          { gPushPending = false; return gPush; }

bool demoPending()            { return gDemoKey != 0; }
char takeDemo()               { const char k = gDemoKey; gDemoKey = 0; return k; }

}  // namespace Portal
