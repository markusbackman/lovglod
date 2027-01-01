# Bygga projektet

[← Tillbaka till README](../README.md)

För dig som vill bygga firmwaren själv, ändra i koden, testa utan match eller
släppa en ny version. Vill du bara få in en färdig binär i en lampa räcker
[Installera firmwaren](INSTALLERA.md).

- [Kom igång](#kom-igång)
- [Filer](#filer)
- [Labbtest utan match — mockservern](#labbtest-utan-match--mockservern)
- [Släppa en version (OTA)](#släppa-en-version-ota)
- [Datakällan](#datakällan)
- [Driftstatistik](#driftstatistik)
- [Not om TLS](#not-om-tls)

---

## Kom igång

Du behöver [PlatformIO](https://platformio.org/install/cli) (CLI eller
VS Code-tillägget). Verktygskedja och bibliotek (FastLED, ArduinoJson) hämtas
automatiskt vid första bygget.

```bash
pio run                 # bygg
pio run -t upload       # flasha via USB
pio device monitor      # seriell logg, 115200 baud
```

I seriemonitorn styr en bokstav lampan: `i` status, `n` nätverkstest,
`w` glöm WiFi, `r` starta om. `d` listar matchljusets demolägen, med en tangent
var — samma som knapparna på `/ljus` — och `x` avslutar demoläget. `g`, `b` och
`s` spelar ett vanligt mål, ett avgörande mål och en suck. `z` startar
rundturen: alla lägen i tur och ordning, om och om igen (se
[provkörningen](INSTALLERA.md#första-start--setup-portalen)).

Lokala byggen får versionen `1.0.0-dev`, se
[Versionshantering](#versionshantering).

### Byggmiljöer

| Miljö | Vad den bygger |
|---|---|
| `esp32dev` (standard) | Hela firmwaren |
| `esp32dev_wiring` | Kopplingstest för listen — bara hårdvara, inget WiFi och ingen SHL-data |

```bash
pio run -e esp32dev_wiring -t upload && pio device monitor
```

Kör kopplingstestet först när en ny lampa är lödd: fungerar det är felet inte
i kablarna.

### Justera beteendet

Färger, andetag, målfyrverkeri och strömtak sitter i `include/config.h`.
Vad varje värde gör förklaras i [Ljusspråket](GLODEN.md#justera-beteendet).

---

## Koden som delas med Hejaklack

SHL-datan, uppdateringarna, driftstatistiken, nätverkskollen, WiFi-loggen,
skyddet för portalen och de gemensamma inställningarna ligger i
[lovglod-core](https://github.com/markusbackman/lovglod-core), som Hejaklack
också bygger på. `platformio.ini` pekar ut exakt en commit där. Ändra koden i
lovglod-core och flytta sedan pekaren; PlatformIO hämtar den vid nästa bygge.
`beginCore()` i `src/main.cpp` berättar för den att den sitter i en lampa.

Ska du prova en lokal ändring: byt raden mot `symlink:///sökväg/till/lovglod-core`.

---

## Filer

```
platformio.ini          byggkonfiguration: firmware + kopplingstest
include/config.h        all justerbar konfiguration
src/main.cpp            tillståndsmaskin, schemaläggning
src/leds.cpp            effekterna, ritas i egen FreeRTOS-task på kärna 1
src/portal.cpp          captive portal + statussida
src/settings.cpp        lampans egna inställningar i NVS
src/wiring_test.cpp     kopplingstest för listen, egen miljö (esp32dev_wiring)
src/testrigg.cpp        testriggens #-kommandon över seriekabeln, se TESTA.md
include/ota_pubkey.h    publik nyckel för OTA-signaturen
web/                    portalens CSS, logga och ikon (gzippas in vid bygget, se web/README.md)
tools/generate-ota-key.sh  skapar nyckelparet
tools/live.py           följ SHL:s live-ström i terminalen
tools/statistik.py      matchstatistik i terminalen, live eller ur en inspelning
tools/spela_in.py       spela in en match till mock/recordings/
tools/forbehandla.py    städa en inspelning till det lampan läser (lampa.jsonl)
tools/spela_upp.py      spela upp en inspelad match på en lampa
tools/film.py           filmmanus: spelar upp webbplatsens filmer på lampan, på sekunden
tools/telemetri/        mottagaren för driftstatistiken (Cloudflare Worker), README där
tools/render/           webbplatsens produktbilder ur STL-filerna, README där
tools/produktfilm/      renderad produktfilm ur STL-filerna, README där
tools/match-day-movie/  filmerna Matchdag och Derbykvällen (Blender), README där
tools/visionite-arena/  arenan i webbläsaren (three.js) och filmen ur den, README där
tools/matchdag-prototyp/  matchdagens nedräkning som webbsida, för att prova
                        LED_COUNTDOWN innan den skrevs i firmwaren
tools/skarmslackare/    macOS-skärmsläckare av produktfilmen (bygg.sh [--installera])
mock/server.py          mockserver för labbtest, styrsida på /
tools/testrigg/         testriggen: pytest, kamera, smart plugg, soak — se TESTA.md
mock/recordings/        inspelade matcher, en mapp per match (README i de analyserade)
docs/                   guiderna: montera, glöden, installera, bygga
hardware/v2/            STL-filer per utskriftsplatta, plus limfixturen och pucken
site/                   webbplatsen med utskriftsguide, publiceras på GitHub Pages
print/                  Kom igång-bladet som följer med lampan (HTML och PDF)
brand/                  LövGlöds logga i ljus, mörk och enfärgade varianter
.github/workflows/
  release.yml           tagg v* -> bygg -> publicera release
  ci.yml                bygg varje push/PR
  pages.yml             publicera site/ vid push till main
.claude/launch.json     förhandsvisning av site/ och arenan i Claude Code
```

---

## Labbtest utan match — mockservern

Björklöven spelar inte varje dag, och du vill inte vänta till nedsläpp för att se
om målfyrverkeriet tänder. `mock/server.py` ger dig en styrsida där du sätter
matchläget för hand och trycker in det i lampan.

```bash
python3 mock/server.py            # lyssnar på 0.0.0.0:8080
python3 mock/server.py --port 9000 --host 127.0.0.1
```

Servern skriver ut adressen den nås på:

```
── Björklöven mockserver ─────────────────────────────
  Styrsida:   http://192.168.1.42:8080/
  Lampan:     fyll i dess adress på styrsidan och slå på push
```

Bara standardbiblioteket — inget att installera.

### Push, inte pollning

Servern hämtar inte in lampan — den *trycker* matchläget till lampans egen
`/push`. Två steg:

1. På lampans statussida, under **Avancerat**: sätt **Felsökningsläge** till
   *På* och spara.
2. På styrsidan: fyll i lampans adress under **Push till lampan** och slå på.

Raden *Datakälla* byter då till `push från mockservern`, och styrsidan visar om
leveransen går fram.

Felsökningsläget är porten. Är det av svarar `/push` med 404 och lampan hämtar
bara från SHL — annars hade vem som helst på nätet kunnat styra den genom att
posta ett matchläge. Läget ligger i NVS och överlever omstart och OTA, så slå av
det när labbtestet är klart. Slår du av mitt i en pågående push släpps push-läget
direkt och lampan hämtar om från SHL, utan att vänta ut leasen.

Riktningen är vald med flit. Skulle lampan hämta härifrån måste den nå datorn,
och där står brandväggen i vägen — på en jobbdator med central brandvägg
(Check Point, Defender och liknande) blockeras *inkommande* anslutningar oavsett
vad macOS egen brandvägg säger. Fällan är att `curl http://<din-ip>:8080` från
samma dator svarar direkt: den trafiken går över loopback och möter aldrig
filtret, så servern ser frisk ut medan lampan inte kommer fram.

Push går åt andra hållet, som en vanlig utgående anslutning från datorn, och
behöver därför ingenting öppnat. Når den ändå inte fram står det på styrsidan
(*når inte lampan*, med felet efter) — då är det lampans adress eller nätet som
är fel, inte brandväggen.

Servern trycker vid varje ändring plus ett hjärtslag var 20:e sekund. Varje push
förlänger en lease på fem minuter (`PUSH_LEASE_MS` i `include/config.h`). Slutar
servern höra av sig går lampan tillbaka till att hämta från SHL själv — det finns
inget läge att komma ihåg att slå av, och en glömd mockserver låser inte lampan.

Så länge leasen lever hämtar lampan ingenting på egen hand: ingen schemapollning,
ingen SSE-ström.

### Vad du kan ställa in

| På styrsidan | Vad det påverkar i lampan |
|---|---|
| **Push till lampan** | Lampans adress och på/av — allt annat kräver att den är på *och* att lampans felsökningsläge är på |
| Nästa match + nedsläpp | När matchfönstret öppnas (`LED_LIVE` istället för standby) |
| **Starta nu** | Lägger nedsläppet en minut bakåt → fönstret öppnas direkt |
| Mål Björklöven / motståndaren | Målfyrverkeriet / sucken |
| **Spela upp match** | Servern matar ut mål automatiskt tills matchen är slut |
| Vi vann senast / förlorade senast | De gröna kometerna (Vann senast), fram till nästa nedsläpp |
| **Avsluta match** | Skriver ställningen som senaste resultat och flyttar fram nästa match |

Kolumnen *Vad lampan ser* visar om matchfönstret borde vara öppet och när läget
senast levererades. Längst ner loggas händelserna, inklusive när push slutar nå
fram.

**JSON-formatet** — allt är valfritt, det som utelämnas lämnas orört:

```json
{
  "next":  {"home": "IFB", "away": "LHF", "homeIsUs": true, "text": "IFB – LHF  lör 29 aug 19:00"},
  "live":  true,
  "score": {"home": 2, "away": 1},
  "last":  {"won": true, "text": "SAIK 2-4 IFB  (vinst)"}
}
```

`live` styr matchfönstret, `score` jämförs mot förra pushen och tänder
målfyrverkeriet vid ökning, och `last.won` tänder kometerna. Under push äger
mockservern dem helt: firmwaren räknar inte ut något eget fönster utan
gör exakt vad `last.won` säger, så `false` släcker dem även mellan matcher. Första pushen efter
ett lägesbyte kalibrerar bara — annars hade en ny ställning sett ut som ett mål.

Vanlig push styr bara ställningen: listen står i `LED_LIVE` utan slutspurt,
paus eller övertid, eftersom matchläget saknas. Hela matchljuset får du med
`frames` nedan, genom att [spela upp en inspelad
match](#spela-in-och-spela-upp-matcher), eller med knapparna på `/ljus`.

`frames` är till för uppspelning av inspelade matcher. Varje ram har samma
format som SSE-strömmen och går genom samma tolkning som strömmens ramar i
`shl.cpp` i lovglod-core: `liveState`, `gameTime`, skotten och ställningen. Så länge
pushen bär `frames` — även en tom lista — styrs listen av hela matchljuset,
som under en riktig match, i stället för att stå i `LED_LIVE`. Segerdansen
körs vid vinst, men sparas inte som seger.

```json
{"next": {…}, "live": true,
 "frames": [{"liveState": {"liveState": "ongoing"}},
            {"liveEvent": {"type": "goal", "eventId": 7, "eventTeam": {"teamCode": "FBK"},
                           "homeTeam": {"score": 0}, "awayTeam": {"score": 1}}}]}
```

Endpointen har ingen autentisering, precis som resten av portalen. Den hör
hemma på ett labbnät, inte på ett öppet nät.

## Spela in och spela upp matcher

Matcherna i `mock/recordings/` är inspelade med `tools/spela_in.py` och kan
spelas upp på en lampa i efterhand, med hela matchljuset.

```
python3 tools/spela_in.py                                  # matcher på gång, med gameUuid
python3 tools/spela_in.py <gameUuid>                       # 45 min före nedsläpp till 40 min efter slutsignal
python3 tools/forbehandla.py mock/recordings/<match>       # rådata → lampa.jsonl
python3 tools/spela_upp.py <lampans ip> mock/recordings/<match> [--från 17:05] [--fart 2]
```

`forbehandla.py` behåller bara det firmwaren läser, en rad per ram, med
omsändningarna kvar och markerade. `spela_upp.py` trycker ramarna till
`/push` i samma takt som de kom, och game-overview som lampans reservpollning
skulle ha sett den. Felsökningsläget slås på och av av skriptet.

Alla tre har fler flaggor än de som visas här, se `--help` eller docstringen
överst i varje skript.

Mapparna från de första matcherna (2026-09-19 – 2026-10-03) har en README med
vad matchen visade och en `lampa.jsonl`. De senare är bara rådata: kör
`forbehandla.py` på dem innan de spelas upp.

`tools/statistik.py` visar samma match som siffror i terminalen — ställning,
skott, utvisningar, målen med assist och spelarna — live eller ur en
inspelning:

```
python3 tools/statistik.py                                 # dagens match, live
python3 tools/statistik.py mock/recordings/<match> --fart 60
```

---

## Släppa en version (OTA)

### Varför Releases och inte Actions-artifacts

Artifacts går **inte** att hämta från en ESP32. Verifierat:

```
GET https://api.github.com/repos/…/actions/artifacts/<id>/zip   → 401 Unauthorized
GET https://github.com/…/releases/download/v1.2.3/firmware.bin  → 200 OK
```

Artifact-nedladdning kräver en token med `actions:read` **även på publika
repon**, filen är dessutom zippad och gallras automatiskt efter 90 dagar. Att
baka in en PAT i firmwaren vore både osäkert och kortlivat.

Release assets serveras däremot anonymt, via en 302 till
`release-assets.githubusercontent.com` som `httpUpdate` följer.

`ci.yml` laddar ändå upp en artifact vid varje push — den är till för *dig* att
flasha manuellt, inte för enheterna.

### Så här fungerar kedjan

```
  git tag v1.1.0 && git push --tags
            │
            ▼
  .github/workflows/release.yml
    · injicerar FW_VERSION=1.1.0 via PLATFORMIO_BUILD_FLAGS
    · bygger, kontrollerar storlek mot partitionen
    · verifierar att versionen hamnade i binären
    · slår ihop bootloader + partitionstabell + app till lovglod-full.bin
    · publicerar firmware.bin, firmware.json, firmware.sig
      och lovglod-full.bin (+ .sha256) som release
            │
            ▼
  ESP32, var 12:e timme (aldrig under match)
    · GET api.github.com/repos/OWNER/REPO/releases/latest
    · manifestets signatur håller och 1.1.0 > installerad 1.0.0  →  ladda ner
    · progressen visas som stapel på LED-listen
    · omstart in i den nya firmwaren
```

### Assets i en release

| Asset | För vem |
|---|---|
| `firmware.bin` | Enheterna, över OTA. Bara appen, skrivs till 0x10000 |
| `firmware.json` | Enheterna: version, url, sha256, storlek, signaturerna `sig` och `manifest_sig` |
| `firmware.sig` | Signaturen som egen fil, för den som vill verifiera för hand |
| `lovglod-full.bin` | USB-flashning av ett nytt kort. Bootloader + partitionstabell + app, skrivs till 0x0 |
| `lovglod-full.bin.sha256` | Kontrollsumma för bilden ovan |

Den kompletta bilden byggs med `esptool merge_bin` i samma steg som signeringen
och är till för [USB-vägen](INSTALLERA.md#flasha-över-usb). Enheterna hämtar
den aldrig — de tar `firmware.bin` via manifestet, och det är den vägen som är
signerad.

Bilden täcker flashen från 0x0 upp till appens slut och fyller mellanrummen med
0xFF — även NVS på 0x9000. Ett kort som flashas med den **tappar alltså WiFi,
listval och övriga inställningar**. Det är rätt för ett nytt kort; ska en lampa
i drift bara byta version är `firmware.bin` på 0x10000 vägen.

### Källan måste vara publik

Lamporna hämtar releaser anonymt — ingen token, ingen inloggning. Repot är
publikt och ska förbli det. Pekar du en lampa mot ett privat repo svarar GitHub
404 och lampan uppdaterar sig aldrig; det finns medvetet ingen väg runt det.
En PAT i klartext i NVS kan läsas ut av den som har lampan i handen, och en
lampa vars token gått ut kan inte lagas över nätet — lagningen är ju själv en
uppdatering.

### Sätta upp

1. Repot ligger på `markusbackman/lovglod`. Workflowsen är aktiva och
   releaser publiceras där.
2. Öppna lampans statussida, fäll ut **Avancerat** och fyll i
   **Uppdateringskälla**:
   `markusbackman/lovglod` (standardvärdet).
   Kortformen `owner/repo` expanderas automatiskt till Releases-API:t. Vill du
   hosta själv går det lika bra att ange en full URL till ett `firmware.json`.
3. Släpp en version:

```bash
git tag v1.1.0
git push origin v1.1.0
```

Eller kör workflowen manuellt från Actions-fliken med versionen som indata —
då skapas taggen åt dig.

Knappen **"Sök efter uppdatering nu"** på statussidan tvingar fram en kontroll
direkt istället för att vänta på nästa 12-timmarsintervall.

### Betaprogrammet

Välj **Uppdateringskanal: Beta** under **Avancerat** på statussidan för att
skriva in en lampa. Sidan visar då en varning: betan kan göra lampan obrukbar
och den som valt Beta ansvarar själv för att flasha om den via USB.
Valet ligger i NVS och överlever omstart och OTA.

| | Stabil | Beta |
|---|---|---|
| Källa (`owner/repo`) | `/releases/latest` | `/releases?per_page=5`, nyaste som inte är utkast |
| Källa (egen URL) | `…/firmware.json` | `…/firmware-beta.json` |
| Får | bara stabila releaser | pre-releases **och** stabila |
| Kollar | var 12:e timme | var 3:e timme |

Kanalen följer versionen. Taggar du med suffix blir releasen en pre-release och
når bara betalampor:

```bash
git tag v1.2.0-rc1 && git push origin v1.2.0-rc1   # bara beta
git tag v1.2.0     && git push origin v1.2.0       # alla
```

Betalampor tar den nyaste releasen oavsett sort, så när `v1.2.0` publiceras
efter `v1.2.0-rc1` går de över till den stabila och fortsätter därifrån.

**Före en stabil tagg:** kör testriggen mot rc-binären på en bänklampa, med
alla nivåer från röktest till tre dygns soak. Se [TESTA.md](TESTA.md).

**Dra tillbaka en trasig beta:** publicera en ny rc med högre nummer som
lagar felet (eller bär den förra koden). Lampor som redan installerat den
trasiga stannar på den tills något nyare finns; gör den till utkast så att
fler inte hämtar den.

**Gå ur betan:** byt tillbaka till Stabil. Lampan installerar nästa stabila
som är *nyare* än betan den kör — `1.2.0-rc1` går till `1.2.0`, men aldrig
tillbaka till `1.1.x`. Nya NVS-nycklar ska ändå tåla att äldre firmware
ignorerar dem: en USB-flash kan alltid ta lampan bakåt.

### Versionshantering

`FW_VERSION` sätts av CI via `-DFW_VERSION='"1.1.0"'`. `config.h` har ett
`#ifndef`-skydd, så lokala byggen får `1.0.0-dev` — vilket alltid skiljer sig
från en publicerad version och därför alltid uppdaterar vid första kollen.

Enheten uppdaterar bara till en version som är **nyare** (semver: `1.2.0-rc1` <
`1.2.0` < `1.2.1`, och `rc9` < `rc10`). En lampa i stabila kanalen tar
dessutom aldrig en pre-release. Reglerna ligger i `ota_policy.cpp` i
lovglod-core och provas på datorn där, med `pio test -d ci/native`.

Det fanns tidigare en gratis rollback: kryssa i *pre-release* på en trasig
release, så installerade lamporna den förra. Den är borttagen med flit. Samma
väg lät den som sitter mellan lampan och GitHub (lampan kontrollerar inga
certifikat) skicka den till vilken äldre signerad release som helst, med de fel
som lagats sedan dess. **En trasig release dras i stället tillbaka med en ny,
högre version** som bär den förra koden: `git revert` och tagga nästa nummer.

Misslyckas samma version tre gånger slutar enheten försöka (`OTA_MAX_FAILURES`)
— annars skulle en trasig release ladda ner 1 MB var 12:e timme för alltid.
Bara fel som sitter i releasen eller lampan räknas (får inte plats,
installationen går inte att slutföra efter att signaturen hållit, rollback
efter omstart). En avbruten nedladdning eller fel summa kan
vem som helst på vägen ordna, och räknas därför inte — annars gick en äkta
release att svartlista på distans.
Räknaren nollställs så fort en ny version dyker upp.

### Ingen push-OTA

ArduinoOTA-push fanns tidigare och är borttaget med flit. Den vägen gick förbi
signaturkontrollen helt och skyddades bara av ett lösenord som låg i klartext i
det här repot — den var alltså den enda kvarvarande vägen till godtycklig
firmware på en lampa i nätet.

Kvar finns två vägar in, och båda är sådana man kan lita på: **signerad
self-update**, eller **USB**. Den som står vid USB-porten är ändå förbi varje
mjukvaruspärr, så där finns inget att skydda.

Under utveckling är det alltså USB som gäller:

```bash
pio run -t upload
```

### Minne

GitHub-svaret parsas strömmande med ett ArduinoJson-filter, så bara `tag_name`
och asset-namnen behålls. För ett repo med 280 assets krymper svaret från
480 kB till 38 kB; för det här repot är det 308 byte.

Uppdateringskontrollen körs, som allt nätverk, i Arduinos `loopTask`: 16 kB
stack, kärna 1, prioritet 1. Animationerna ligger i en egen task, `leds`
(`LED_TASK_STACK` i `config.h`, 6144 byte), också på kärna 1 men med prioritet 2.
Prioriteten gör att en bildruta går före även mitt i ett CPU-bundet
TLS-handslag, så TLS-pollningar, SSE-återanslutningar, uppdateringskontroller
och telemetri inte längre fryser bilden. Kärna 1 håller tasken borta från kärna
0, där WiFi och lwIP kör, och det är där RMT-avbrottet ligger, eftersom
avbrottet allokeras på den kärna som gör första `FastLED.show()` (i
`Leds::begin()`). LED-tillståndet skyddas av ett enda mutex. Rendertasken
håller det en hel bildruta, inklusive `show()`, så ett anrop från loopen väntar
som mest en bildruta.

Hur mycket av rendertaskens stack som aldrig använts (high-water mark,
`Leds::stackFree()`) syns på två ställen: på statussidan och som `ledStack` i
telemetrin. 6144 är ett
försiktigt startvärde. När fältdata visar god marginal genom mål, dans, live,
paus, övertid, uppdatering och nättest kan `LED_TASK_STACK` sänkas till 4096.

Tasken prenumererar på task-watchdogen. Ett känt FastLED-fel gör att RMT-avbrottet
ibland uteblir och `show()` väntar för evigt. Med låset skulle då loopen hänga på
nästa `Leds::`-anrop och lampan tystna utan spår. `FASTLED_RMT_MAX_TICKS_FOR_GTX_SEM=100`
i `platformio.ini` begränsar hur länge `show()` väntar, och fastnar tasken ändå
startar watchdogen om lampan. Står `task_wdt` som orsak till senaste omstart på
statussidan eller i telemetrin är det alltså i första hand rendertasken som
slutat rita.

### Signerad firmware

Enheten kör `setInsecure()` — inget certifikat valideras, varken mot shl.se
eller GitHub. Certifikatpinning löser det dåligt här: kedjan hoppar mellan
`api.github.com` och `release-assets.githubusercontent.com` och roterar med
jämna mellanrum, så en hårdkodad rot-CA gör bara lampan tyst den dagen den byts.

Lösningen ligger i stället ett lager upp: **binären är signerad, så transporten
spelar ingen roll.** Två kontroller körs, båda innan något committas:

| Kontroll | Fångar | Källa |
|---|---|---|
| Manifestsignatur | omskriven version, summa eller storlek — t.ex. en gammal binär under nytt nummer | `manifest_sig` i `firmware.json` |
| `sha256` | trasig eller avbruten nedladdning | `sha256` i `firmware.json` |
| RSA-2048-signatur | allt annat, inklusive MITM | `sig` i `firmware.json` |

`manifest_sig` är en RSA-signatur över texten

```
lovglod-ota-manifest-v1
version=<version>
sha256=<sha256>
size=<storlek>
```

(med avslutande radbrytning, se `OtaPolicy::manifestMessage()`). Den kontrolleras
innan något laddas ner, och först därefter litar lampan på versionen och
jämför den med sin egen. `sig` behålls: lampor från före `manifest_sig` läser
bara den, och det är så de kommer upp till releasen som inför den. Egna
manifest på en egen webbserver behöver båda fälten.

Ordningen är hela poängen. `Update.end()` sätter boot-partitionen, så allt som
ska kunna säga nej måste säga det före den — därför drivs nedladdningen för hand
i `downloadAndInstall()` i stället för med `httpUpdate`, som committar och
startar om på egen hand. Faller någon kontroll anropas `Update.abort()`, den
gamla partitionen står orörd och lampan fortsätter på nuvarande firmware.

Det **failar stängt**: saknas `sha256`, `sig` eller `manifest_sig` i manifestet, eller går den
publika nyckeln inte att tolka, installeras ingenting. Det finns ingen väg
tillbaka till "osignerat men okej".

#### Sätta upp nyckeln

```bash
./tools/generate-ota-key.sh
gh secret set OTA_SIGNING_KEY < ota_signing_key.pem
```

Skriptet lägger den publika nyckeln i `include/ota_pubkey.h` (committas — en
publik nyckel är publik) och den privata i `ota_signing_key.pem` (`.gitignore`:ad).
CI signerar med secreten och verifierar sedan signaturen mot just den publika
nyckel som ligger i binären, så ett nyckelpar som glidit isär fångas i bygget i
stället för av en flotta lampor som tyst slutar uppdatera sig.

Skriptet går att köra om för att laga en borttappad header utan att byta nyckel.
Byter du nyckel på riktigt måste varje lampa flashas över USB en gång — den
gamla firmwaren litar bara på den gamla nyckeln.

#### Vad detta inte täcker

Webbgränssnittet har medvetet ingen inloggning — lampan är byggd för ett
hemmanät. Vem som helst på nätet kan därför peka om uppdateringskällan, ändra
inställningar eller radera WiFi-uppgifterna. Att de *inte* kan få något
installerat är signaturens förtjänst. Ska lampan stå på ett nät du inte litar
på behöver den HTTP Basic auth (`server.authenticate()`) med lösenord i NVS
och en CSRF-token i formulären.

Notera också vad borttagandet av push kostar: en signerad uppdatering som
startar och sedan visar sig trasig på något annat sätt än nedan kan bara lagas
med en ny release eller över USB.

### Ny firmware på prov

En uppdatering som inte startar ordentligt rullas tillbaka av sig själv.
Arduino-kärnan kvitterar annars en ny firmware redan innan `setup()` körts, och
då fångar bootloaderns rollback bara en binär som inte startar alls.
`verifyRollbackLater()` i `src/main.cpp` skjuter upp kvittensen, och firmwaren
står *på prov* tills den bevisat sig:

- **Frisk** — WiFi har varit uppe och lampan har gått tre minuter utan omstart
  (`OTA_VALIDATE_AFTER_MS`). Då kvitteras den och telemetrin får `ota_ok`.
- **Aldrig frisk** — efter tio minuter (`OTA_VALIDATE_DEADLINE_MS`) startar
  lampan om med flit, och bootloadern går tillbaka till den gamla partitionen.
  Den versionen räknas då som misslyckad (`OTA_MAX_FAILURES`) och installeras
  inte igen, och telemetrin får `ota_rollback`.

Kriteriet kräver medvetet inte att SHL svarar: då rullade en fungerande
firmware tillbaka bara för att routern var nere. Har någon glömt WiFi under
provet kvitteras den ändå när tiden gått, eftersom lampan då väntar på en
människa och inte på firmwaren. Under provet görs ingen nattlig omstart och
ingen ny uppdatering.

---

## Datakällan

Reverse-engineerad från shl.se:s frontend och verifierad mot skarpa svar
2026-08-24. Ingen API-nyckel behövs.

**Björklövens team-UUID: `4519-4519Rdei6`**

| Vad | Anrop |
|---|---|
| Nästa matcher | `GET https://www.shl.se/api/sports-v2/upcoming-games/4519-4519Rdei6?gamePlace=` |
| Spelade matcher | `GET https://www.shl.se/api/sports-v2/played-games/4519-4519Rdei6` |
| Dagens matcher | `GET https://www.shl.se/api/sports-v2/today-games` |
| **Live-ström (SSE)** | `GET https://game-broadcaster.s8y.se/live/game?gameUuid=<uuid>` |
| Hela seriespelet | `GET https://www.shl.se/api/sports-v2/game-schedule?seriesUuid=qQ9-bb0bzEWUk&seasonUuid=ndcf81nlb3&gameTypeUuid=qQ9-af37Ti40B` |

`played-games` ger `homeTeamInfo.status` = `WIN` / `LOSE` — det är den som styr
gnistorna. En vinst glittrar från slutsignalen fram till nästa nedsläpp enligt
`upcoming-games`; saknas nästa match släcker taket `SPARKLE_MAX_GAME_AGE_S`
glittret efter fjorton dygn.

Svaren är ~5,5 kB vardera, vilket är varför enheten klarar att parsa dem direkt
utan mellanserver. Kräver `User-Agent`-header — shl.se svarar 403 utan.

### Live-strömmen

Formatet är verifierat mot riktiga matcher sedan premiären 2026-09-19, och
inspelningarna i `mock/recordings/` är facit: vad strömmen skickar, hur ofta
och hur sent står i [Vad lampan vet om matchen](GLODEN.md#vad-lampan-vet-om-matchen)
och i varje inspelnings README. Ramarna bär bland annat `liveState`,
`gameTime`, skotten och `liveEvent` med `homeTeam.score`/`awayTeam.score`.

Parsningen är ändå tolerant: `findScorePair()` i `shl.cpp` i lovglod-core söker rekursivt
efter flera namnvarianter av ställningen, så att ett byte av fältnamn hos SHL
inte släcker målen. Den senaste råa ramen syns på `http://lovglod.local/debug`.

Som skyddsnät pollar enheten dessutom `today-games` var 45:e sekund under
matchfönstret, så måldetekteringen fungerar även om strömmen tystnar.

---

## Driftstatistik

Lampan skickar hälsorapporter till en Cloudflare Worker, `TELEMETRY_HOST` i
`include/config.h`. `TELEMETRY_KEY` är ingen hemlighet — den ligger i varje
binär och sorterar bara bort slumpmässigt skräp. Vad som skickas och när, och
hur användaren slår av det, står i
[Installera firmwaren](INSTALLERA.md#driftstatistik). Koden ligger i
`telemetry.cpp` i lovglod-core, mottagaren och dess databas i
[tools/telemetri](../tools/telemetri/README.md). En fork som inte ska rapportera
till det här projektet sätter en egen `TELEMETRY_HOST`
som byggflagga; `config.h` har `#ifndef`-skydd runt den. Vad nästa rapport
innehåller syns på `/debug`.

---

## Not om TLS

Enheten kör `setInsecure()` — inget certifikat valideras. shl.se ligger bakom
Cloudflare som roterar certifikatkedjan, och en hårdkodad rot-CA skulle göra
lampan tyst den dagen kedjan byts. Enheten läser bara publik matchdata och
skickar aldrig något känsligt. Vill du ändå ha validering: byt `setInsecure()`
mot `setCACert()` i `shl.cpp` och `updater.cpp` i lovglod-core.

För firmware spelar det mindre roll numera — binären är signerad, se
[Signerad firmware](#signerad-firmware). En angripare som kan byta ut svaret kan
ändå inte producera något enheten installerar.
