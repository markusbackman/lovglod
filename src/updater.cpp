#include "updater.h"
#include "netlog.h"
#include "config.h"
#include "settings.h"
#include "leds.h"
#include "telemetry.h"
#include "ota_pubkey.h"
#include <ota_policy.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <Update.h>
#include <ArduinoJson.h>
#include <mbedtls/sha256.h>
#include <mbedtls/pk.h>
#include <mbedtls/base64.h>

namespace {

bool   gRequested = false;
String   gStatus;                 // tom tills första kontrollen är gjord
time_t   gCheckedAt  = 0;
uint32_t gNextCheck  = 0;

// Klockan är synkad när den pekar in i vår egen tid, inte 1970.
void noteChecked() {
    const time_t now = time(nullptr);
    gCheckedAt = now > 1600000000 ? now : 0;
}

// Sätter bara procenten — rendertasken ritar stapeln medan nedladdningen och
// flashskrivningen blockerar här.
void showProgress(unsigned int done, unsigned int total) {
    if (!total) return;
    Leds::setUpdateProgress((uint8_t)((uint64_t)done * 100 / total));
}

// GitHub-taggar heter oftast "v1.2.3" men FW_VERSION är "1.2.3".
String normalizeVersion(String v) {
    v.trim();
    if (v.length() && (v[0] == 'v' || v[0] == 'V')) v.remove(0, 1);
    return v;
}

// Certifikatkedjan för release-nedladdningar hoppar mellan github.com och
// release-assets.githubusercontent.com och byts ut med jämna mellanrum, så en
// hårdkodad rot-CA gör bara enheten tyst en dag den roterar.
//
// Det är därför signaturkontrollen nedan finns. Med den spelar transporten
// ingen roll: en angripare som kan byta ut svaret kan ändå inte producera en
// binär som går igenom mbedtls_pk_verify() utan den privata nyckeln.
void configureTls(WiFiClientSecure &c) {
    c.setInsecure();
    c.setTimeout(20);
}

// ── Integritet och äkthet ───────────────────────────────────────────────────
// Två oberoende kontroller, båda *före* Update.end():
//
//   sha256    fångar en trasig eller avbruten nedladdning och ger den ett eget
//             felmeddelande, så att "nätet strulade" inte ser likadant ut som
//             "någon försöker lura in firmware".
//   signatur  fångar allt annat, och är den som gör transporten irrelevant.
//
// Ordningen är hela poängen. Update.end() sätter boot-partitionen, så allt som
// ska kunna säga nej måste säga det innan dess. Update.abort() lämnar den
// gamla partitionen orörd och enheten fortsätter på nuvarande firmware.
//
// Signaturen över binären säger inte vilken version den är. Den som kan byta
// ut release-JSON:en kan annars erbjuda en äldre, äkta signerad binär under ett
// påhittat versionsnummer. Därför finns en tredje kontroll, *före* nedladdningen:
//
//   manifest_sig  signatur över version, sha256 och storlek tillsammans
//                 (OtaPolicy::manifestMessage). Först när den håller litar vi på
//                 versionen, och då installeras bara en version som är nyare
//                 än den som körs. sha256-kontrollen binder sedan binären till
//                 den versionen.
//
// Det finns ingen andra väg in. ArduinoOTA-push togs bort med flit: den gick
// förbi hela den här kontrollen och skyddades bara av ett hårdkodat lösenord.
// Uppdateringar sker antingen härifrån — signerade — eller över USB, och den
// som står vid USB-porten är ändå förbi varje mjukvaruspärr.
bool hexEquals(const uint8_t digest[32], const String &hex) {
    if (hex.length() != 64) return false;
    for (uint8_t i = 0; i < 32; i++) {
        char buf[3];
        snprintf(buf, sizeof(buf), "%02x", digest[i]);
        if (tolower(hex[i * 2]) != buf[0] || tolower(hex[i * 2 + 1]) != buf[1])
            return false;
    }
    return true;
}

bool verifySignature(const uint8_t digest[32], const String &sigB64) {
    // RSA-2048 ger 256 byte. Taket rymmer RSA-4096 om nyckeln byts upp.
    uint8_t sig[512];
    size_t  sigLen = 0;
    if (mbedtls_base64_decode(sig, sizeof(sig), &sigLen,
                              (const uint8_t *)sigB64.c_str(), sigB64.length()) != 0) {
        gStatus = "Signaturen gick inte att avkoda";
        return false;
    }

    mbedtls_pk_context pk;
    mbedtls_pk_init(&pk);

    // Nyckeln måste vara nullterminerad — därav +1 på längden.
    const char *pem = OTA_PUBLIC_KEY_PEM;
    if (mbedtls_pk_parse_public_key(&pk, (const uint8_t *)pem, strlen(pem) + 1) != 0) {
        // Fail closed. Utan giltig nyckel installerar vi ingenting alls; att
        // falla tillbaka på osignerat vore att göra hela kontrollen valfri för
        // den som kan ta bort headern.
        gStatus = "Ingen giltig publik nyckel i firmwaren — self-update avstängt";
        mbedtls_pk_free(&pk);
        return false;
    }

    const int rc = mbedtls_pk_verify(&pk, MBEDTLS_MD_SHA256, digest, 32, sig, sigLen);
    mbedtls_pk_free(&pk);

    if (rc != 0) {
        gStatus = "Signaturen stämmer inte — installationen avbruten";
        return false;
    }
    return true;
}

// Versionen räknas som känd först när det här gått igenom. Allt före det kan
// komma från vem som helst på vägen och får därför varken installeras eller
// räknas som ett misslyckande för versionen.
bool verifyManifest(const Updater::ReleaseInfo &rel) {
    if (!rel.sha256Hex.length() || !rel.sigB64.length() || !rel.manifestSigB64.length()) {
        gStatus = "Releasen saknar sha256 eller signatur — installerar inte";
        return false;
    }
    if (rel.sha256Hex.length() != 64 || !rel.size) {
        gStatus = "Manifestet saknar giltig sha256 eller storlek — installerar inte";
        return false;
    }

    const std::string msg = OtaPolicy::manifestMessage(rel.version.c_str(),
                                                       rel.sha256Hex.c_str(), rel.size);
    uint8_t digest[32];
    mbedtls_sha256_ret((const uint8_t *)msg.data(), msg.size(), digest, /*is224=*/0);

    if (!verifySignature(digest, rel.manifestSigB64)) {
        if (gStatus.startsWith("Signaturen stämmer inte"))
            gStatus = "Manifestets signatur stämmer inte — installerar inte";
        return false;
    }
    return true;
}

}  // namespace

namespace Updater {

// ─────────────────────────────────────────────────────────────────────────────
String resolveSourceUrl(const String &source, bool beta) {
    String s = source;
    s.trim();
    if (!s.length()) return "";
    if (s.startsWith("http://") || s.startsWith("https://")) {
        // Eget manifest: betan ligger intill som firmware-beta.json. En URL
        // som inte slutar på .json lämnas orörd — då finns ingen konvention
        // att gissa efter, och båda kanalerna läser samma manifest.
        if (beta && s.endsWith(".json")) s = s.substring(0, s.length() - 5) + "-beta.json";
        return s;
    }

    // Kortform "owner/repo"
    const int slash = s.indexOf('/');
    if (slash > 0 && slash < (int)s.length() - 1 && s.indexOf('/', slash + 1) < 0)
        return "https://api.github.com/repos/" + s +
               (beta ? "/releases?per_page=5" : "/releases/latest");

    return s;
}

// Strömmande GET som tolkar JSON genom ett filter. Filtret är inte kosmetiskt:
// en GitHub-release med många assets är flera hundra kB och heapen tar slut
// utan det.
// Ett enskilt anrop med egen klient. code är HTTP-status, eller negativ om
// anslutningen inte ens kom igång.
static bool requestJson(const String &url, JsonDocument &doc, const JsonDocument &filter,
                        const char *accept, int &code) {
    WiFiClientSecure client;
    configureTls(client);

    HTTPClient http;
    http.setTimeout(15000);
    http.setConnectTimeout(10000);
    http.setReuse(false);
    http.setFollowRedirects(HTTPC_STRICT_FOLLOW_REDIRECTS);
    // HTTP/1.0: då kan svaret inte komma chunkat. getStream() nedan ger råa
    // bytes från socketen — HTTPClient avkodar chunkar bara i writeToStream() —
    // och GitHub chunkar betalistan (fem releaser, ~50 kB) när den inte ligger i
    // deras cache. Kroppen börjar då med en chunkstorlek i hex i stället för "[",
    // och ArduinoJson svarar Ok med ett tomt dokument. Det såg ut som
    // "Manifestet saknar version eller url" i 1.3.0-rc3.
    http.useHTTP10(true);

    code = -1;
    if (!http.begin(client, url)) { gStatus = "Kunde inte nå uppdateringskällan"; return false; }

    // GitHub svarar 403 utan User-Agent.
    http.addHeader("User-Agent", "LovGlod/" FW_VERSION);
    http.addHeader("Accept", accept);

    code = http.GET();
    if (code != HTTP_CODE_OK) {
        gStatus = (code == 404) ? "Ingen release hittad"
                : (code == 403) ? "GitHub API: nekad eller för många anrop (403)"
                                : "HTTP " + String(code) + " från uppdateringskällan";
        http.end();
        return false;
    }

    const DeserializationError err =
        deserializeJson(doc, http.getStream(), DeserializationOption::Filter(filter));
    http.end();

    if (err) { gStatus = String("Kunde inte tolka svaret: ") + err.c_str(); return false; }
    return true;
}

static bool getJson(const String &url, JsonDocument &doc, const JsonDocument &filter,
                    const char *accept) {
    if (WiFi.status() != WL_CONNECTED) { gStatus = "WiFi nere"; return false; }

    // Repot är publikt: alla anrop går anonymt.
    int code;
    return requestJson(url, doc, filter, accept, code);
}

// Manifestet bär det som binären inte kan bära själv: summan och signaturen.
static bool fetchManifest(const String &url, ReleaseInfo &out) {
    JsonDocument filter;
    filter["version"] = true;
    filter["sha256"]  = true;
    filter["sig"]     = true;
    filter["size"]    = true;
    filter["url"]     = true;
    filter["manifest_sig"] = true;

    JsonDocument doc;
    if (!getJson(url, doc, filter, "application/json")) return false;

    // Det är manifestets version som är signerad, inte taggen. CI skriver
    // samma värde i båda; skiljer de sig är något fel och vi tar ingen av dem.
    const String version = normalizeVersion(doc["version"] | "");
    if (version != out.version) {
        gStatus = "Releasen " + out.version + " har ett manifest för " +
                  (version.length() ? version : String("okänd version"));
        return false;
    }

    out.sha256Hex      = doc["sha256"] | "";
    out.sigB64         = doc["sig"]    | "";
    out.manifestSigB64 = doc["manifest_sig"] | "";
    out.size           = doc["size"]   | 0UL;
    return true;
}

bool queryLatest(const String &source, ReleaseInfo &out) {
    out = ReleaseInfo();

    const String url = resolveSourceUrl(source, settings.otaBeta);
    if (url.length() < 8) return false;

    // Samma filter tjänar ett objekt (latest, eget manifest) och en lista
    // (betakanalen). I listläget gäller filter[0] för varje element.
    JsonDocument relFilter;
    relFilter["tag_name"] = true;                    // GitHub Releases
    relFilter["draft"]    = true;
    relFilter["prerelease"] = true;
    JsonObject asset = relFilter["assets"].add<JsonObject>();
    asset["name"] = true;
    asset["browser_download_url"] = true;
    relFilter["version"] = true;                     // eget manifest
    relFilter["url"]     = true;
    relFilter["sha256"]  = true;
    relFilter["sig"]     = true;
    relFilter["size"]    = true;
    relFilter["manifest_sig"] = true;
    // Obs: GitHub-svaret har också ett "url" på toppnivå (länken till releasen
    // i API:t). Därför avgörs formatet av "tag_name" nedan, inte av "url".

    JsonDocument filter;
    if (url.indexOf("/releases?") >= 0) filter.add(relFilter);
    else                                filter.set(relFilter);

    JsonDocument doc;
    if (!getJson(url, doc, filter, "application/vnd.github+json")) return false;

    // Betakanalen: listan är sorterad nyast först. Ett utkast är per definition
    // inte publicerat — hoppa över dem. Det är också vägen att dra tillbaka en
    // trasig beta: gör den till utkast.
    JsonVariantConst rel = doc.as<JsonVariantConst>();
    if (doc.is<JsonArray>()) {
        rel = JsonVariantConst();
        for (JsonVariantConst r : doc.as<JsonArrayConst>()) {
            if (!(r["draft"] | false)) { rel = r; break; }
        }
        if (rel.isNull()) { gStatus = "Ingen publicerad release hittad"; return false; }
    }

    if (!rel["tag_name"].is<const char *>()) {
        // ── Eget manifest: allt står redan här ──
        out.version   = normalizeVersion(rel["version"] | "");
        out.binUrl    = rel["url"]    | "";
        out.sha256Hex = rel["sha256"] | "";
        out.sigB64    = rel["sig"]    | "";
        out.manifestSigB64 = rel["manifest_sig"] | "";
        out.size      = rel["size"]   | 0UL;
        if (!out.version.length() || !out.binUrl.length()) {
            gStatus = "Manifestet saknar \"version\" eller \"url\"";
            return false;
        }
        return true;
    }

    // ── GitHub Releases: binär och manifest ligger som var sin asset ──
    out.version = normalizeVersion(rel["tag_name"].as<const char *>());

    String manifestUrl;
    for (JsonVariantConst a : rel["assets"].as<JsonArrayConst>()) {
        const String name = a["name"] | "";
        if (name == OTA_ASSET_NAME)          out.binUrl  = a["browser_download_url"] | "";
        else if (name == OTA_MANIFEST_NAME)  manifestUrl = a["browser_download_url"] | "";
    }

    if (!out.binUrl.length()) {
        gStatus = "Releasen " + out.version + " saknar " OTA_ASSET_NAME;
        return false;
    }
    if (!manifestUrl.length()) {
        gStatus = "Releasen " + out.version + " saknar " OTA_MANIFEST_NAME
                  " — utan manifest finns ingen signatur att kontrollera";
        return false;
    }

    return fetchManifest(manifestUrl, out);
}

// ─────────────────────────────────────────────────────────────────────────────
// Nedladdningen drivs för hand i stället för med httpUpdate. Skälet är
// kontrollordningen: httpUpdate anropar Update.end() själv och startar om, och
// då är boot-partitionen redan satt. Vi behöver kunna säga nej mellan sista
// byten och commit.
//
// noinline: ramen är över 2 kB (nedladdningsbufferten). I 1.3.0-rc1 valde
// kompilatorn att lägga in den i checkAndApply(), och då låg de 2 kB kvar på
// stacken redan under TLS-handslaget mot GitHubs API i queryLatest(). Det
// räckte för att spränga loop-taskens stack vid varje uppdateringskontroll.
//
// releaseFault sätts när felet sitter i releasen eller i lampan och inte i
// nätet: Update.begin() med den signerade storleken, eller Update.end() efter
// att signaturen hållit. Bara sådana fel räknas mot versionen: en
// avbruten eller manipulerad nedladdning kan vem som helst på vägen ordna, och
// fick den räknas kunde en äkta release svartlistas på distans.
static bool __attribute__((noinline)) downloadAndInstall(const String &url,
                                                         const ReleaseInfo &rel,
                                                         bool &releaseFault) {
    releaseFault = false;
    WiFiClientSecure client;
    configureTls(client);

    HTTPClient http;
    http.setTimeout(20000);
    http.setConnectTimeout(10000);
    http.setReuse(false);
    // github.com svarar 302 vidare till release-assets.githubusercontent.com.
    http.setFollowRedirects(HTTPC_STRICT_FOLLOW_REDIRECTS);

    if (!http.begin(client, url)) { gStatus = "Kunde inte nå firmware-filen"; return false; }
    http.addHeader("User-Agent", "LovGlod/" FW_VERSION);

    const int code = http.GET();
    if (code != HTTP_CODE_OK) {
        gStatus = "HTTP " + String(code) + " vid nedladdning";
        http.end();
        return false;
    }

    const int len = http.getSize();
    if (len <= 0) {
        gStatus = "Servern uppgav ingen storlek på firmware-filen";
        http.end();
        return false;
    }
    if (rel.size && (uint32_t)len != rel.size) {
        gStatus = "Storleken avviker från manifestet (" + String(len) + " mot " +
                  String(rel.size) + ")";
        http.end();
        return false;
    }

    if (!Update.begin((size_t)len, U_FLASH)) {
        gStatus = String("Update.begin misslyckades: ") + Update.errorString();
        releaseFault = true;
        http.end();
        return false;
    }

    mbedtls_sha256_context sha;
    mbedtls_sha256_init(&sha);
    mbedtls_sha256_starts_ret(&sha, /*is224=*/0);

    // En hel sektor åt gången till Update: då gör varje write() exakt en
    // flashskrivning, och den kan läggas i ett flashfönster mellan två
    // bildrutor (Leds::flashBegin). Bufferten på heapen — stacken är trång.
    constexpr size_t SECTOR = 4096;
    uint8_t *buf = (uint8_t *)malloc(SECTOR);
    if (!buf) {
        gStatus = "Inget minne för nedladdningen";
        Update.abort();
        http.end();
        return false;
    }

    Stream  *stream   = http.getStreamPtr();
    size_t   fill     = 0;          // byte i buf som inte skrivits än
    size_t   done     = 0;          // byte skrivna till flashen
    uint32_t lastData = millis();
    bool     ok       = true;

    while (done < (size_t)len) {
        const size_t avail = stream->available();
        if (!avail) {
            if (!client.connected() || millis() - lastData > 20000) {
                gStatus = "Nedladdningen bröts efter " + String(done + fill) + " av " +
                          String(len) + " byte";
                ok = false;
                break;
            }
            delay(1);
            continue;
        }

        const size_t room = std::min(SECTOR - fill, (size_t)len - done - fill);
        const size_t want = avail < room ? avail : room;
        const int    n    = stream->readBytes(buf + fill, want);
        if (n <= 0) continue;
        lastData = millis();

        // Hashen räknas på det som kommer över nätet, inte på det som ligger i
        // flashen. Update:s egen bufferthantering är därmed ute ur bilden.
        mbedtls_sha256_update_ret(&sha, buf + fill, (size_t)n);
        fill += (size_t)n;
        if (fill < SECTOR && done + fill < (size_t)len) continue;

        Leds::flashBegin();
        const size_t wrote = Update.write(buf, fill);
        Leds::flashEnd();
        if (wrote != fill) {
            // Inte releaseFault: Update.write() granskar bytes som ännu inte
            // är verifierade (t.ex. image-headern), och dem väljer nätet.
            gStatus = String("Skrivfel mot flashen: ") + Update.errorString();
            ok = false;
            break;
        }
        done += fill;
        fill  = 0;
        showProgress(done, (unsigned int)len);
    }
    free(buf);
    http.end();

    uint8_t digest[32];
    mbedtls_sha256_finish_ret(&sha, digest);
    mbedtls_sha256_free(&sha);

    if (!ok)                              { Update.abort(); return false; }

    if (!hexEquals(digest, rel.sha256Hex)) {
        gStatus = "sha256 stämmer inte — nedladdningen är skadad";
        Update.abort();
        return false;
    }
    Logg.println("[ota] sha256 OK");

    if (!verifySignature(digest, rel.sigB64)) { Update.abort(); return false; }
    Logg.println("[ota] signatur OK");

    // end() skriver de första 16 byten och otadata (en sektorradering).
    Leds::flashBegin();
    const bool ended = Update.end(true);
    Leds::flashEnd();
    if (!ended) {
        gStatus = String("Kunde inte slutföra installationen: ") + Update.errorString();
        releaseFault = true;
        return false;
    }
    return true;
}

bool checkAndApply(const String &source) {
    ReleaseInfo rel;
    noteChecked();
    if (!queryLatest(source, rel)) {
        Logg.printf("[ota] kontroll misslyckades: %s\n", gStatus.c_str());
        return false;
    }

    const String current = normalizeVersion(FW_VERSION);

    // Fail closed innan versionen ens jämförs. En release utan summa eller
    // signaturer är inte "osignerad men okej", den är en release vi inte kan
    // avgöra något om. Det räknas inte heller som ett misslyckande: vem som
    // helst på vägen kan servera ett sådant svar, och det får inte kunna
    // svartlista den äkta releasen med samma nummer. Releaser från före
    // manifest_sig fanns hamnar också här — de är alla äldre än den här.
    if (!verifyManifest(rel)) {
        Logg.printf("[ota] %s: %s\n", rel.version.c_str(), gStatus.c_str());
        Telemetry::event("ota_fail", rel.version + ": " + gStatus);
        return false;
    }

    const OtaPolicy::Verdict verdict =
        OtaPolicy::judge(current.c_str(), rel.version.c_str(), settings.otaBeta);

    if (verdict == OtaPolicy::Verdict::Same) {
        // Versionen står redan på raden ovanför (Firmware). Här räcker domen.
        gStatus = "Senaste versionen körs";
        Logg.printf("[ota] %s\n", gStatus.c_str());
        settings.clearOtaFailures();
        return false;
    }

    // Bara uppåt. En trasig release dras tillbaka genom att en ny, högre
    // version publiceras med den gamla koden — inte genom att lampan tar en
    // äldre, som kan bära fel som sedan dess lagats.
    if (verdict != OtaPolicy::Verdict::Install) {
        gStatus = "Version " + rel.version + " är " + OtaPolicy::describe(verdict) +
                  " (kör " + current + ")";
        Logg.printf("[ota] %s\n", gStatus.c_str());
        return false;
    }

    if (settings.otaBlocked(rel.version)) {
        gStatus = "Version " + rel.version + " misslyckades " + String(settings.otaBadCount) +
                  " gånger — hoppas över";
        Logg.printf("[ota] %s\n", gStatus.c_str());
        return false;
    }

    Logg.printf("[ota] %s → %s\n", current.c_str(), rel.version.c_str());

    const String binUrl = rel.binUrl;
    Logg.printf("[ota] hämtar %s\n", binUrl.c_str());

    gStatus = "Installerar " + rel.version + "…";
    Leds::setUpdateProgress(0);

    bool releaseFault = false;
    if (!downloadAndInstall(binUrl, rel, releaseFault)) {
        Logg.printf("[ota] misslyckades: %s\n", gStatus.c_str());
        if (releaseFault) settings.noteOtaFailure(rel.version);
        Telemetry::event("ota_fail", rel.version + ": " + gStatus);
        Leds::setMode(LED_STANDBY);
        return false;
    }

    // Skriv ner vad vi startar om i, innan vi gör det. Rullar bootloadern
    // tillbaka den är det här den gamla firmwaren läser för att veta vilken
    // version som ska svartlistas. Se serviceOtaValidation() i main.cpp.
    settings.noteOtaPending(rel.version);

    gStatus = "Installerade " + rel.version;
    Logg.println("[ota] klar — startar om i den nya firmwaren, på prov");
    Leds::setUpdateProgress(100);
    delay(200);                           // så rendertasken hinner visa full stapel
    ESP.restart();
    return true;                          // nås aldrig
}

void requestCheck()  { gRequested = true; }
bool checkRequested(){ return gRequested; }
void clearRequest()  { gRequested = false; }

void    scheduleCheckIn(uint32_t ms) { gNextCheck = millis() + ms; }
bool    checkDue()                   { return msUntilCheck() <= 0; }
int32_t msUntilCheck()               { return (int32_t)(gNextCheck - millis()); }

const String &lastResult() { return gStatus; }
time_t        checkedAt()  { return gCheckedAt; }

}  // namespace Updater
