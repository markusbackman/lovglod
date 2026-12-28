# Testriggen

Det här prövar en firmware på en riktig lampa på bänken innan den går ut i
flottan. Riggen kopplas in med USB-kabel eller över nätet. En smart plugg kan
läggas till, och utan den hoppas strömtesterna över.

Riggen har ingen kamera. En webbkamera får aldrig rätt bildtakt eller rätt
färger på en LED-list, så den mätte sig själv mer än lampan. Vad lampan ritar
provas i stället med bildrutorna firmwaren själv rapporterar (`render`).

```
  Mac ──USB (data, ingen 5 V)──▶ ESP32 i lampan ◀── 5 V nätdel ◀── smart plugg
   │                                   │                               ▲
   └── HTTP: /push, /settings, OTA-server ◀── WiFi ──┘   HTTP av/på ───┘
```

- [Det här behövs](#det-här-behövs)
- [Kom igång](#kom-igång)
- [Nivåerna — vad som körs när](#nivåerna--vad-som-körs-när)
- [Testerna](#testerna)
- [Långkörningen (soak)](#långkörningen-soak)
- [Riggdatorn](#riggdatorn)
- [Utan kabel: testriggen över nätet](#utan-kabel-testriggen-över-nätet)
- [Protokollet över seriekabeln](#protokollet-över-seriekabeln)
- [Det testriggen inte kan se](#det-testriggen-inte-kan-se)

## Det här behövs

| | Krävs för | Anmärkning |
|---|---|---|
| Lampa med testrigg-firmware | allt | Firmware från och med testrigg-bygget. 1.8.0 klarar bara OTA-testerna. |
| USB-kabel | allt | Kortets auto-reset fungerar inte. Riggen rör inte DTR/RTS. |
| **USB-adapter som bryter VBUS** | strömtesterna | Se nedan. |
| Smart plugg | `power`, OTA-avbrottet | Shelly Plus Plug S rekommenderas: HTTP utan moln, och den mäter effekten. Tasmota, Kasa/Tapo och Home Assistant fungerar också. |
| `gh`, inloggad | `ota` | Hämtar de CI-signerade releaserna. |

**USB och strömmen.** Om ESP32:an också får ström från datorns USB-port
stänger pluggen bara av listen. Kortet fortsätter på USB:ns 5 V och startar
inte om. Sätt en adapter mellan kabeln och lampan som bryter VBUS men släpper
igenom data (sök på "USB power blocker"). Då försvinner serieporten när
pluggen slår av, och riggen öppnar den igen när den kommer tillbaka.
Strömtesterna upptäcker att adaptern saknas och hoppar över sig själva med
den förklaringen.

## Kom igång

```bash
cd tools/testrigg
cp rigg.example.toml rigg.toml       # fyll i plugg och OTA-kandidat
uv sync                              # pyserial, numpy, opencv, pytest
```

Lampan ska köra testrigg-firmware och vara ansluten till WiFi:

```bash
pio run -t upload                    # håll BOOT-knappen
```

Prova riggen själv utan lampa. Den talar då med en låtsaslampa på en
pseudoterminal:

```bash
uv run pytest --sim -m "smoke or render or stress"
```

Varje körning sparas under versionen den provade,
`tools/testrigg/resultat/<firmware>/<tid>/`: `rapport.html`, `session.json`
(samma data), `serie.log` (allt lampan skrev, med tid).
Mätvärdena hamnar dessutom i `resultat/historik.jsonl`, en rad per körning —
se *Mätvärden och jämförelse* nedan. Historiken checkas in (bara mätvärden,
inga loggar, inget nätnamn); körningarna själva stannar på riggens dator.
Körningar mot låtsaslampan går till `historik-sim.jsonl`, som inte checkas in. `RIGG_OPEN=1` öppnar rapporten
när körningen är klar.

## Rapporten

Varje körning ger samma rapport, oavsett vilka tester som kördes. Ett
exempel med påhittade värden ligger i `tools/testrigg/exempel/rapport.html`
(`uv run python exempel.py` skriver om det).

- **Domen** överst: underkänd om ett test föll *eller* om lampan startade om
  utanför ett test som bad om det (`expect_crash`, `power`, `boot`). En omstart mitt
  i ett godkänt test är alltså ändå ett fel.
- **Nyckeltalen**: tester, oväntade omstarter, lägsta heap och största block
  (med testet där det hände), stackmarginalerna, bildtakt och sena
  bildrutor — var och en mot sin gräns ur `[granser]`. Tester märkta
  `low_heap` tömmer heapen med flit och räknas inte in i lägstavärdena.
- **Det som föll**, med en knapp som zoomar tidslinjen till testet.
- **Mätvärden mot förra versionen**: varje mätvärde, värdet förra gången,
  ändringen, bedömningen (sämre, bättre, oförändrat) och en kurva över de
  senaste körningarna. Det som blivit sämre står överst.
- **Tidslinjen**: testerna som en remsa, händelserna (omstarter, krascher,
  ström av, WiFi borta, mål, suckar) och kurvor över heap, bildtakt,
  bildrutans tid, stack och WiFi-signal, alla på samma tidsaxel. Håll
  pekaren över för värdena, klicka på ett test för att zooma in. Föll ett
  test är dess tid skuggad i alla diagram.
- **Testerna** per grupp, med heapkurvan under testet, anteckningar,
  bilder och felutskriften.
- **Rådata**: alla `#status`-prov som tabell, och som CSV.

Kurvorna kommer från `#status` varannan sekund under hela körningen. En
lampa som inte svarar (omstart, strömlös) ger ett hål i kurvan, inte ett
fel — det är testerna som dömer. En firmware utan #-protokollet (1.8.0)
ger rapporten utan kurvor.

## Mätvärden och jämförelse

Varje körning lämnar en uppsättning mätvärden efter sig, och varje ny
körning jämförs med den förra *versionen* — så att en rc som är långsammare
till WiFi, eller har 5 kB mindre heap, syns innan den går ut, även om alla
tester är gröna.

Mätvärdena kommer från två håll. Testerna mäter med fixturen `metric`
(uppstartstider, svarstider, effekt, OTA), och resten räknas ur kurvorna
när körningen är klar (heap i vila, fragmentering, bildtakt, p99 för
bildrutans tid, misslyckade SHL-anrop …). Alla namn, enheter, riktningar och
toleranser står i `tools/testrigg/rigg/matvarden.py`:

| Grupp | Exempel |
|---|---|
| Uppstart | första ljuset, WiFi anslutet, ute ur uppstarten, klockan synkad, schemat hämtat, första OTA-kollen, första rapporten till flottan |
| Ström | ström på → första loggraden / online / webben svarar, effekt i standby och på full vit |
| Minne | heap i vila och efter uppstart, lägsta heap och block, fragmentering, stackmarginaler, lediga NVS-poster, NVS-skrivningar per timme |
| Rendering | bildtakt (median och sämsta procenten), sena bildrutor, p99 för bildrutan och `show()`, CPU-last på kärna 1 |
| Mål | ställning in (`/push`) → mål tänt, median och längsta |
| Nät | schemahämtningens tid, misslyckade SHL-anrop, SSE-återanslutningar, webbens svarstid, tid tillbaka efter WiFi-avbrott, WiFi-avbrott utanför felinjektionen, CPU-last på kärna 0 |
| Flottan | hur lång tid rapporten till telemetri-Workern tar, misslyckade rapporter |
| Uppdatering | OTA knapp → omstart, omstart → kvitterad frisk, firmwarens storlek |
| Stabilitet | oväntade omstarter, krascher, `show()` som hängde, underkända tester |

Uppstarten mäts två gånger om. Lampans egna milstolpar (`#marks`, ms sedan
omstarten) är exakta men finns bara från testrigg-bygget. Loggraderna
(`[wifi] ansluten`, `[shl] nästa`) har funnits sedan 1.8.0 och mäts med
datorns klocka — det är dem, `logg.*`, som jämför bakåt mot 1.8.0.
`test_kallstart` går därför även på 1.8.0.

Några av dem kräver en förklaring:

- **CPU-lasten** räknas av lampan själv: varje tick (1 kHz) noteras om
  kärnans idle-task körde. Kärna 1 bär `loop()` och rendertasken, kärna 0
  WiFi och systemet. Ett stickprov, men CPU:n får sova som vanligt, så
  effektmätningen påverkas inte. Den finns som kurva i tidslinjen.
- **Ställning in → mål tänt** mäts i `test_match`: före varje sändning med
  ett Björklövenmål får lampan landa, sedan tas tiden från `/push` till
  `#evt goal`. Tv-fördröjningen räknas bort. Det är målets väg genom
  firmwaren, inte genom SHL — SSE-strömmens egen fördröjning syns bara i
  telemetrin.
- **NVS-skrivningar per timme** räknas bara i vanlig drift (inte under fel-,
  ström-, uppstarts- eller OTA-testerna) och först efter tio minuter. Flashen
  tål ett begränsat antal raderingar per sektor; en version som sparar vid
  varje mål eller varje hämtning syns här.
- **WiFi-avbrott** räknas utanför felinjektionen. Orsakskoden
  (`wifi_err_reason_t`, t.ex. 201 = nätet hittades inte, 15 = handskakningen
  tog för lång tid) finns per prov i rådatan och summerad i `#status`.

Varje mätvärde har en tolerans (ett absolut golv och en andel; det större
gäller). Rör sig medianen mindre än så är det brus och räknas som
oförändrat. Mätvärden utan riktning (WiFi-signalen, chipets temperatur,
effekten på full vit) beror på rummet och nätdelen, inte på koden, och
visas bara.

```bash
uv run python jamfor.py                    # senaste körningen mot förra versionen
uv run python jamfor.py --mot senaste      # ... mot körningen närmast före
uv run python jamfor.py --mot 1.9.0-rc4    # ... mot en viss version
uv run python jamfor.py --ny 1.9.0-rc5     # en viss versions senaste körning
uv run python jamfor.py --lista            # hela historiken
```

`jamfor.py` skriver en tabell i terminalen och `resultat/jamforelse.html`
med en kurva per mätvärde över alla versioner (medianen av varje versions
körningar), och avslutar med 1 om något blivit sämre — så att den kan stå i
ett releaseskript. pytest gör samma jämförelse själv efter varje körning
(`--jamfor-med` väljer mot vad, som `--mot`) och skriver de försämrade på
sista raden.

Jämförelsen tar i första hand en körning av samma sort (samma `-m`, soak
mot soak): heapen efter tre dygn är inte jämförbar med den under en
stresskörning. Körningar mot låtsaslampan (`--sim`) hålls isär från de
riktiga. Exemplet med påhittad historik ligger i
`tools/testrigg/exempel/jamforelse.html`.

## Nivåerna — vad som körs när

| När | Kommando | Tid | Vad det visar |
|---|---|---|---|
| Medan du bygger | `uv run pytest -m "smoke or boot or render"` | ~12 min | Lampan startar, ritar alla lägen, och bildrutorna stämmer med referenserna. Uppstartstiderna mäts. |
| Varje rc | Riggdatorn, av sig själv: hela sviten (`natt.py -m ""`) | ~2 h | Stress, felinjektion, strömavbrott, svackor under uppstarten, alla inspelade matcher och OTA. Statusen `testrigg` på taggen ska vara grön innan rc:n blir stabil. |
| Före stabil | `uv run python soak.py --timmar 72 --plugg-var 6 --match-var 8 --webb-var 1` | 3 dygn | Heap, stack och omstarter över tid. |
| Efter rc-taggen | Betalamporna, telemetrin | dagar | Det bänken inte har: andra nätverk, andra nätdelar, andra hem. |

Grindar före `vX.Y.Z` (stabil):

1. Alla nivåer ovan gröna mot **samma rc-binär** som ska befordras.
2. rc:n har gått på betalamporna i minst några dagar, utan onormala omstarter i
   telemetrin och med stabil `minHeap`.
3. En ändrad referensbild är ett beslut: se `test_referens` nedan.

## Testerna

### `smoke` — lever den?
`test_smoke.py`: svarar på protokollet, hälsan i vila (heap, stack,
bildrutetider mot gränserna i `rigg.toml`), alla 17 lägen ritar något, ett mål
tänds och tar slut, sucken, webbservern svarar.

### `portal` — webbsidorna som en webbläsare ser dem
`test_portal.py`, körs också med `smoke`. Statussidan, `/ljus`, `/strip` och
`/debug` hämtas hela och ska sluta med `</html>`, så att en sida som kapas
eller får slut på minne medan den byggs syns. Allt sidorna länkar till
(stilmallen, loggan, ikonen) ska svara 200 med rätt typ, och det som kommer
gzippat ska gå att packa upp till en hel SVG eller stilmall. Stilmallens
adress ska bära firmwareversionen, annars visar en uppdaterad lampa förra
versionens cachade CSS. Okända adresser och setup-portalens `/setup` och
`/save` ska svara 404 i stationsläget. Till sist skickas båda
inställningsformulären på statussidan tillbaka precis som sidan fyllt i dem:
inget fält och ingen inställning i `#settings` får ändras. En annan webbplats
får inte styra lampan: POST med främmande `Origin`/`Referer` och anrop under
en annan domän i `Host` (DNS-rebinding) ska svara 403 utan att något ändras.
Samma skydd prövas utan lampa i `test_portalskydd.py`, som körs med `--sim`. Mätvärdet
`nat.portal_byte` är vad ett första besök på statussidan hämtar över nätet.

Setup-portalen i AP-läget täcks inte: riggen skulle behöva koppla upp sig mot
lampans eget nät och tappa kontakten med lampan under tiden.

### `boot` — uppstartens tider
`test_uppstart.py`: tre mjuka omstarter (`#crash restart`) med varje
milstolpe mätt, och (`slow`) från omstart till att första rapporten nått
flottans telemetri-Worker och till första OTA-kollen. Kallstarterna från
smarta pluggen mäts i `test_kallstart` under `power`.

### `render` — vad firmwaren ritar
`test_render.py`. Med fryst klocka (`#clock freeze`) och fast frö
(`#reset 7`) ger samma läge alltid samma bildrutor.

- **`test_deterministisk`**: varje läge ritas två gånger från samma start och
  ska ge samma bild. Faller den läser en effekt tiden eller slumpen förbi
  listens klocka.
- **`test_referens`**: bildrutornas CRC vid steg 1, 60, 240 och 960 jämförs
  mot `referens/<list>-<antal>.json`. Referensen för riggens lampa
  (`WS2812B-30.json`) spelades in från 1.9.0. Det fångar en animation som ändrats
  utan att någon menade det. När ändringen är avsiktlig:
  `uv run pytest -m render --uppdatera-referens` och checka in filen i
  samma commit som ändringen.
- **`test_takten_haller`**: tyngsta matchljuset i 10 s, minst 110 fps.
- **`test_stromtaket`**: full vit, FastLEDs egen strömmodell under
  `LED_MAX_MILLIAMPS`.

### `stress`
`test_stress.py`: 40 mål på fyra sekunder och en överfull målkö, 500
lägesbyten, trasiga och överlånga kommandon, serieflod, `loop()` som
blockerar i 5 s, heapen nästan slut (`#hog`) medan nätverkstestet går,
webbflod från fyra trådar, 300 push i rad. Lampan får gå långsamt men inte
starta om. Heapen ska komma tillbaka efteråt.

### `fault`
`test_faults.py`:

- WiFi borta i 20 s (`#wifi drop`). Lampan ansluter till ett nät som inte
  finns, som när routern är nere, och ska hitta tillbaka utan att gå till
  portalen.
- WiFi borta längre än tidsgränsen (`slow`). Lampan ska visa röd portalpuls
  och sedan lyckas med ett nytt försök.
- Panik, abort, och vakthunden som tar en rendertask som står still på
  låset — samma väg som ett `show()` som hänger. Efter varje omstart ska
  lampan veta varför (`reset`), räkna den som onormal och komma online igen.
- Fem omstarter i rad med inställningarna orörda.

### `power`
`test_power.py`, kräver plugg och att ESP32:an inte matas från USB (VBUS-blockerare,
eller riggen över nätet utan kabel):

- Kallstart, och tid till online.
- Många avbrott från 0,2 s till 8 s, ibland mitt i uppkopplingen. Lampan ska
  komma tillbaka varje gång, och inställningarna ska vara desamma efteråt.
  Korta avbrott (under ~0,5 s) klarar lampan ofta på nätdelens kondensatorer;
  de räknas som "överlevde".
- Ett halvsekundsavbrott 0,5–1,5 s in i uppstarten (`slow`), när nätdelen
  sjunker som djupast. Strömpåslag och brownout godkänns. Med kärnans
  brownoutgräns (nivå 0, ~2,43 V) slutade flashen fungera först och lampan
  hängde tills en vakthund startade om den (`task_wdt`); sedan v1.9.1-rc4 höjs
  gränsen (`BROWNOUT_LEVEL` i config.h), och en `task_wdt` underkänner testet.
  `wdt` noteras men godkänns: bootloaderns vakthund, när strömmen kommer
  tillbaka för tidigt för en ren återställning på EN. Det kräver en
  spänningsvakt på EN, inte firmware; lampan är tillbaka efter ~10 s.
- Avbrott 0–300 ms efter att en inställning sparats. Efteråt ska den vara
  gammal eller ny, aldrig skräp.
- Full vit på högsta ljusstyrkan medan webbservern hamras. Ingen brownout,
  och effekten under `effekt_max_w`. Mäts med pluggen.

### `replay` — inspelade matcher
`test_replay.py` spelar varje inspelning i `mock/recordings/` genom `/push`
och jämför med facit, som räknas ur samma inspelning: varje Björklövenmål
ska ge ett `goal`, varje motståndarmål en `sigh`, och en vinst en segerdans.
Ingenting extra får tändas av omsändningar eller ställningar som går bakåt.

```bash
uv run pytest -m replay                                   # alla, fart 0 (~2 min/match)
uv run pytest -m replay --matcher 2026-09-26-IFB-FBK --fart 1   # en i verklig tid
```

Fart 0 provar tolkningen men inte tiderna i matchljuset. Kör minst en match i
fart 1 före en stabil release. Facit är den högsta ställning strömmen nådde.
Faller ett test, titta först i inspelningens README om något är känt i den
matchen (en straffläggning räknas olika i olika källor).

### `ota` — uppgraderingar
`test_ota.py` startar en uppdateringsserver på datorn och pekar lampans källa
dit så länge testet pågår. Den serverar **de riktiga, CI-signerade
releaserna**, alltså samma filer som flottan får, med binärens adress
omskriven. Lokala byggen går inte att prova så, eftersom de inte är signerade
med CI-nyckeln.

Lampan installerar bara nyare versioner, och versionen är signerad
(`manifest_sig`). Vilka tester som går beror därför på vad lampan kör:

- **Nedgradering och förfalskade manifest** (lampan kör kandidaten): en äldre
  release, en gammal binär under ett nyare nummer och fel sha256 i manifestet.
  Lampan ska vägra innan den laddar ner binären.
- **Trasiga nedladdningar** (lampan kör något äldre): fel i binären, fel
  signatur, avbruten nedladdning. Lampan ska vägra, köra vidare och inte
  svartlista kandidaten.
- **Äldre → kandidat** (`slow`). Det visar att den äldsta versionen i flottan
  kan uppgradera till kandidaten och att inställningarna klarar hoppet. Vägen
  ned går inte längre över OTA: flasha `ota.gammal` över USB först.
- **Strömmen bryts mitt i nedladdningen** (`slow`, plugg, lampan kör något
  äldre). Lampan ska starta i den version den hade.

Test som kräver det andra läget hoppas över med en förklaring.

```bash
uv run pytest -m ota --kandidat v1.9.0-rc6
```

macOS brandvägg frågar första gången om Python får ta emot anslutningar. Svara
ja, annars når lampan inte servern.

## Långkörningen (soak)

```bash
uv run python soak.py --timmar 72 --plugg-var 6 --match-var 8 --webb-var 1
```

En `#status` i minuten i vanlig drift. Med flaggorna läggs påfrestningar in
under tiden: strömavbrott, en inspelad match i verklig tid och en minut av
webbanrop. Rapporten är densamma som för pytest-körningarna: varje
påfrestning blir ett test i tidslinjen, och lutningarna hamnar i ett sista
test, `soak::kurvorna`. Körningen underkänns av en krasch, en onormal
omstart, eller en heap eller ett största block som sjunker mer än 200 B/h
över minst sex timmar sedan senaste omstarten. Den nattliga omstarten ger
heapen en ny start varje natt, men den ska inte vara det enda som håller
lampan frisk.

## Riggdatorn

En egen dator med lampan inkopplad kan prova varje ny pre-release själv.
`vakt.py` frågar GitHub var femtonde minut efter den senaste pre-releasen,
hämtar testriggen, kör **hela sviten** med `natt.py` mot releasen —
långsamma tester och OTA-testerna med, `[vakt] markorer = ""` — och svarar
på två sätt:

- **Statusen `testrigg`** på taggens commit på GitHub: pending medan den kör,
  sedan success eller failure med en rad om vad som hände. Kolla att den är
  grön innan en rc blir stabil.
- **En push-notis** via ntfy.sh, om `[vakt] ntfy` i `rigg.toml` har ett ämne.

Testerna kommer från **rc-taggen**, inte från grenen: vakten checkar ut
taggen i `tools/testrigg/.cache/prov` och kör pytest därifrån, så att tester,
referensbilder och `config.h` hör ihop med firmwaren som provas. Vakten och
`natt.py` själva kommer från grenen i `[vakt] gren`, och `rigg.toml` och
`resultat/` pekas om till riggens egna. En tagg som är äldre än testriggen
provas med grenens tester. För hand: `python natt.py --tester <mapp> v1.9.0-rc9`.

En körning som aldrig kom igång (lampan svarar inte, inget nät) görs om nästa
varv, högst tre gånger per release. Loggen ligger i `resultat/vakt.log`, och
vad som provats i `resultat/vakt.json`.

Riggen i dag är en Mac mini från 2012 med **Omarchy** (Arch Linux). macOS
Catalina var för gammalt för dagens `gh` och `opencv`. Vakten går som en
systemd-timer för användaren; samma skript fungerar på en Mac med LaunchAgents.

Datorn behöver:

1. `git`, `gh` (inloggad med `gh auth login`), PlatformIO i `~/.platformio`
   (för esptool) och en Python med testriggens beroenden, t.ex.
   `uv venv tools/testrigg/.venv`.
2. Åtkomst till serieporten: på Arch är `/dev/ttyUSB0` grupp `uucp`
   (`sudo gpasswd -a $USER uucp`, logga ut och in).
3. Repot klonat, och `tools/testrigg/rigg.toml` med `port` och en
   `[vakt]`-del (se `rigg.example.toml`). `gren` styr vilken gren vakten
   hämtar testriggen från.
4. Sedan, i `tools/testrigg`:

   ```bash
   ./installera-vakt.sh /sökväg/till/python
   ```

   På Linux lägger det in `lovglod-vakt.timer` (två minuter efter start, sedan
   var femtonde minut) och kör vakten under `systemd-inhibit` så att datorn
   inte somnar mitt i. På macOS blir det två LaunchAgents:
   `se.lovglod.vakt` och `se.lovglod.vaken` (`caffeinate`).
   `./installera-vakt.sh --av` tar bort dem.

Att tänka på med Omarchy:

- Disken är krypterad (LUKS), så lösenordet måste skrivas in vid varje
  omstart. Efter ett strömavbrott står riggen still tills någon gör det.
- Brandväggen (ufw) är på. `sudo ufw allow ssh` för att nå riggen utifrån.
- `sudo loginctl enable-linger $USER` om timern ska gå utan att någon är
  inloggad.

`python vakt.py --prova` visar vad nästa varv skulle göra;
`python vakt.py --tagg v1.9.0-rc9` provar en viss release igen.

## Utan kabel: testriggen över nätet

Riggen kan styra lampan helt över nätet, utan USB-kabel. Samma `#`-protokoll
och samma logg som på seriekabeln går då över TCP-port 2323
(`src/netlog.cpp`), och releaser installeras med OTA direkt från GitHub.

1. Slå på kanalen: lampans sida → **Felsökning** → *Slå på testriggen över
   nätet*, eller `curl -X POST -d on=1 http://lovglod.local/testrigg`. Den är av
   som standard och minns valet över omstarter och uppdateringar. Stäng av den
   när lampan inte sitter i en rigg: den kan slå på testläget och krascha
   lampan med flit.
2. I `rigg.toml`: `port = "tcp://lovglod.local:2323"`.

Så skiljer det sig från kabeln:

- **Installationen** pekar lampans uppdateringskälla på releasens
  `firmware.json` på GitHub och trycker på knappen. Lampan hämtar, kollar
  signaturen och installerar själv, så riggen behöver inte kunna nås från
  lampan. `--usb` och lokala byggen går inte; `--github` tvingar samma väg med
  kabel.
- **Loggen** finns i en ringbuffert på 12 kB i lampan. Riggen säger var den
  slutade när den ansluter igen och får resten, och efter en omstart får den
  hela starten från bannern. Det som skrevs innan lampan hade WiFi kommer därför
  fram, men först när den anslutit.
- **Krascher** syns på omstartsorsaken (`[boot] föregående omstart: KRASCH …`),
  inte på panikutskriften, som bara går till kabeln. Backtracen kräver kabeln.
- **Kanalen finns från 1.9.1** (den första rc:n med den). En äldre firmware går
  inte att nå över nätet, och en installation av en äldre release slutar med
  att riggen inte hittar lampan igen.

## Protokollet över seriekabeln

Rader som börjar med `#` hör till testriggen (`src/testrigg.cpp`). De
vanliga entangentskommandona (`i`, `n`, `d` …) fungerar som förut.

```
#status                     → #ok status {"fw":…,"heap":…,"frames":…,…}
#mode nej                   → #err mode okänt läge
                              #evt {"t":…,"ev":"goal","imp":85}
```

| Kommando | |
|---|---|
| `ping`, `status`, `settings`, `frame`, `stats reset`, `marks`, `help` | Läser. Fungerar alltid. `marks` ger uppstartens milstolpar i ms sedan omstarten: `setup`, `leds`, `wifi_start`, `wifi`, `online`, `time`, `schedule` (eller `schedule_fail`), `sse`, `ota_check`, `ota_valid`, `fleet`. |
| `test on` / `test off` | Slår på testläget. Det överlever en mjuk omstart men inte ett strömavbrott. `off` städar upp efter testerna. |
| `mode <läge>` / `mode off` | Låser listen i ett läge (`standby`, `live`, `goal` … se `src/testrigg.cpp`). |
| `mood <ledning> <intensitet> <tryck>` | Matchljuset för `live`, `intermission`, `overtime`. |
| `goal [vikt] [s]`, `sigh`, `dance` | Som i matchen. `s` = tv-fördröjning. |
| `clock freeze` / `run` / `step <n>` | Fryser listens klocka. `step` ritar `n` bildrutor med exakt 1000/120 ms emellan. |
| `reset [frö]` | Nollställer effekternas tillstånd och slumpen. |
| `fill <rrggbb> [lj]`, `px <i> <rrggbb> [lj]`, `pixels <hex> [lj]`, `pattern off` | Testmönster som ersätter effekterna. |
| `bright <n>` | Ljusstyrka tills vidare, sparas inte. |
| `wifi drop <s>` | Routern borta i `s` sekunder. |
| `hog <kB>` | Håller undan heap. `hog 0` lämnar tillbaka den. |
| `stall <ms>` | Låter `loop()` stå still, högst 20 s. |
| `crash panic` / `abort` / `render` / `restart` | Kraschar med flit. `render` låter vakthunden ta rendertasken. |

Allt utom de läsande kommandona kräver `#test on`. Brus på kabeln eller en
råkad tangent kan alltså aldrig krascha en lampa. Händelserna skrivs bara i
testläget. `#settings` och `#status` innehåller varken SSID, lösenord eller
lamp-ID, så en logg från riggen går att lägga i ett ärende.

Testläget kostar inget i vanlig drift. Tiden går genom en funktion som svarar
`millis()` så länge klockan inte är fryst, och händelserna köas men läses
bara av riggen.

## Det testriggen inte kan se

- **Andra nätverk.** Mesh, 5 GHz-band som döljer 2,4 GHz, routrar som
  kastar ut klienter. Det är betalamporna och telemetrin som visar det.
- **Andra nätdelar.** Bänkens nätdel är inte den billigaste i flottan. Mät
  med pluggen även på den nätdel som säljs med lampan.
- **Värme.** En lampa som står i ett fönster i juli. Soaken på bänken
  prövar inte temperatur.
- **Färgen och ljuset som människor ser dem.** Riggen vet vad firmwaren
  skickar till listen, inte vad listen visar: en död diod, fel kanalordning
  eller om gulen är rätt gul. Det får ett öga avgöra mot
  `docs/GLODEN.md`.
