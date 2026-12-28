# Installera firmwaren

[← Tillbaka till README](../README.md)

Hur en färdig LövGlöd-binär hamnar i en ESP32, hur lampan ställs in första
gången och hur den håller sig uppdaterad. Vill du bygga firmwaren själv, se
[Bygga projektet](BYGGA.md).

- [Vilken väg?](#vilken-väg)
- [Flasha över USB](#flasha-över-usb)
- [Första start — setup-portalen](#första-start--setup-portalen)
- [Uppdateringar](#uppdateringar)

---

## Vilken väg?

| Läge | Gör så här |
|---|---|
| Kortet är nytt, eller kör något annat än LövGlöd | [Flasha över USB](#flasha-över-usb), en gång |
| Lampan kör redan LövGlöd | Ingenting — den [uppdaterar sig själv](#uppdateringar) över WiFi |
| En uppdatering gick igenom men är trasig | Flasha över USB igen, se [Tillbaka till en tidigare version](#tillbaka-till-en-tidigare-version) |

Det finns ingen push-OTA: en lampa tar bara emot signerad firmware den själv
hämtat från GitHub, eller det du flashar över USB.

---

## Flasha över USB

### 1. Installera esptool

[esptool](https://docs.espressif.com/projects/esptool/) är Espressifs
flashverktyg. Det behöver Python:

```bash
pip install esptool
```

Koppla in kortet med en USB-kabel som för **data**, inte bara ström. Många
laddkablar gör bara det senare, och då dyker ingen seriell port upp.

### 2. Hämta den kompletta flashbilden

Från [Releases](https://github.com/markusbackman/lovglod/releases),
den version du vill ha — senaste stabila är märkt *Latest*:

| Fil | Vad det är |
|---|---|
| **`lovglod-full.bin`** | Allt ett nytt kort behöver: bootloader, partitionstabell och appen, i en fil |
| `lovglod-full.bin.sha256` | Kontrollsumma för filen ovan |
| `firmware.bin` | Bara appen — för kort som redan kört LövGlöd, och det enheterna hämtar över OTA |
| `firmware.json`, `firmware.sig` | Manifest och signatur, används av OTA |

Kontrollera nedladdningen innan du skriver den till ett kort:

```bash
shasum -a 256 -c lovglod-full.bin.sha256      # macOS/Linux
```

### 3. Skriv till kortet

```bash
esptool.py --chip esp32 --baud 460800 write_flash -z 0x0 lovglod-full.bin
```

Bilden skrivs från flashens början och **nollställer inställningarna** — WiFi,
listval, ljusstyrka och uppdateringskanal. På ett nytt kort finns inget att
förlora, men ska en lampa i drift bara byta version, ta [bara
appen](#bara-appen) i stället.

**Håll in BOOT-knappen** när esptool skriver `Connecting...` — kortet har
trasig auto-reset och kommer annars inte in i nedladdningsläget. Släpp när
skrivningen startat.

esptool hittar porten själv. Har du flera seriella enheter: lägg till
`--port /dev/cu.usbserial-XXXX` (macOS), `/dev/ttyUSB0` (Linux) eller `COM3`
(Windows).

Tryck på EN/RESET när det är klart. Listen ska flöda in i gult och sedan pulsa
grönt — då är kortet igång och väntar på att bli inställt.

### Bara appen

Har kortet redan kört LövGlöd sitter bootloadern och partitionstabellen redan
där. Då räcker `firmware.bin`, som skrivs till appens offset:

```bash
esptool.py --chip esp32 --baud 460800 write_flash -z 0x10000 firmware.bin
```

Det är samma binär som enheterna hämtar över OTA, och den går att kontrollera
mot `sha256` i `firmware.json`.

### Tillbaka till en tidigare version

Samma kommandon med en äldre release. `lovglod-full.bin` fungerar alltid;
`firmware.bin` räcker om kortet redan kör LövGlöd.

`firmware.bin` rör inte inställningarna: WiFi, listval, ljusstyrka och
uppdateringskanal ligger i NVS och står kvar. `lovglod-full.bin` skriver över
NVS och lampan vaknar i setup-portalen, som ett nytt kort.

Vill du tömma allt oavsett väg: kör `esptool.py erase_flash` först.

Observera att en lampa på stabila kanalen installerar senaste stabila release
vid nästa kontroll, även om du nyss flashat en äldre. Ska den stå kvar på en
gammal version, töm **Uppdateringskälla** under **Avancerat** på statussidan.

---

## Första start — setup-portalen

Setup sker i två steg, av två olika personer.

**Administratören — innan lampan lämnas ut:**

1. Starta lampan utan WiFi → **grön puls** och den startar eget nät
   `LövGlöd-Setup-XXXX` (öppet). Innan en list är vald provar lampan de tre
   listtyperna i tur och ordning, tre sekunder var och i var sin färg: **grönt**
   för WS2812B, **vitt** för SK6812 RGBW, **blått** för APA102. Den färg som
   lyser jämnt över hela listen visar vilken list som sitter i; fel typ ger
   brokiga färger, mörka dioder eller ingenting.
2. Anslut med mobilen. Inloggningsrutan poppar upp av sig själv (iOS, Android
   och Windows kontroll-URL:er är hanterade). Gör den inte det: gå till
   `http://192.168.4.1`.
3. Portalen visar bara listvalet: välj **WS2812B**, **SK6812 RGBW** eller **APA102** och antal
   dioder, tryck *Spara list*. Inget WiFi behövs. Pulsen flyttar direkt till
   den valda listen — syns den inte är valet fel.
4. Provkör ljuset, se nedan.
5. Dra ur strömmen och lämna ut lampan.

**Provkörningen — fortfarande utan WiFi.** Tryck **fem gånger snabbt på
LövGlöd-loggan** i portalens gröna list överst (eller gå till
`http://192.168.4.1/ljus`). Det öppnar *Testa ljuset*, samma sida som på
statussidan. Det finns ingen länk dit, så kunden ser den inte.

*Starta rundturen* spelar alla lägen i tur och ordning — uppstart, portalen,
stapellägena, glöden, matchljuset med mål och suck ovanpå, paus, övertid,
segerdans, matchdagen, intåget och helgljusen — på drygt sju minuter, och börjar
sedan om. Titta efter hack i rörelsen, dioder som blinkar eller släcks, och en
färg som saknas längs en del av listen: det är hårdvaran, inte firmwaren. I
setup-läget utan sparat WiFi går rundturen tills du trycker *Tillbaka till
setup* eller drar ur sladden, så den kan stå och gå en hel kväll. Lägena går
också att välja ett och ett. Sparar någon ett WiFi under tiden avbryts
provkörningen och lampan ansluter.

Listvalet ligger i NVS och överlever omstart, OTA och "Glöm WiFi". Ändra det i
efterhand på `http://192.168.4.1/strip` i portalen, eller via *Felsökning* på
statussidan.

**Kunden — hemma:**

1. Kopplar in lampan → grön puls, nätet `LövGlöd-Setup-XXXX` dyker upp.
2. Ansluter med mobilen och ser bara WiFi-formuläret: välj nätverk, skriv
   lösenord, spara.
3. Lampan ansluter och glöden blir gul.

Lampor som uppgraderas över OTA från en version utan listval behåller sin
WS2812B — firmwaren känner igen dem på att WiFi redan är sparat.

Går anslutningen inte igenom öppnas portalen igen. Står portalen öppen utan att
någon gör något provar lampan de sparade uppgifterna på nytt var 5:e minut —
praktiskt om det bara var routern som startade om.

### Nytt WiFi eller ny router

När lampan väl har varit uppkopplad startar setup-nätet aldrig av sig självt
igen. Försvinner nätet pulserar lampan rött och provar det sparade nätet tills
det är tillbaka. Setup-nätet är öppet, och utan den spärren skulle vem som helst
inom radioräckhåll kunna störa ut WiFi en halv minut och ge lampan sitt eget nät.

Byter du nät finns två vägar:

- Gamla nätet fungerar fortfarande: **Glöm WiFi** på statussidan.
- Gamla nätet är redan borta: **dra ur och sätt i sladden tre gånger i rad**,
  med högst tio sekunder mellan gångerna. Tredje gången startar lampan
  setup-nätet med grön puls, och du väljer det nya nätet som vid första start.
  Sparar ingen något provar lampan det gamla nätet igen efter 5 minuter.

### Statussidan

När lampan är online nås den på `http://lovglod.local` eller
enhetens IP. Där finns nästa match, senaste resultat, ljusstyrka, fördröjning
på mål, knappen **Testa ljuset** och "Glöm WiFi". Under **Lampa** väljer du om
den ska glöda dygnet runt, bara tändas kring matcherna eller vara helt släckt —
se [Lampläge](GLODEN.md#lampläge--alltid-bara-match-eller-av). Valet *tänd
före nedsläpp* dyker upp först när *Bara match* är valt. Under **Testa
ljuset** (`/ljus`) kan du visa varje matchläge — slutspurterna, paus, övertid,
segerdans, mål och suck — utan att vänta på en match.

Längst ner ligger **Avancerat**, hopfällt tills man klickar på det. Där finns
det som den som byggt lampan behöver men som den som har den hemma inte ska
behöva se: uppdateringskälla och uppdateringskanal, driftstatistik,
felsökningsläget, knapparna *Hämta matchdata nu* och *Sök efter
uppdatering nu*, en teknisk statustabell (WiFi-signal, minne, upptid,
omstarter, firmware) och länken till *Felsökning*. Sparar man därinne öppnas
sidan utfälld igen (`/?avancerat=1`).

### Lampans kod

Varje lampa har en kod på åtta siffror, till exempel `4821-3907`. Den står i
statustabellen överst på statussidan, och stort i rutan **Hjälp** längre ner.
Koden är bara siffror så att den går att läsa upp i telefon, och den pekar ut
lampan i driftstatistiken även om ingen gett lampan ett namn. Den räknas fram
ur lampans slumpade ID och ändras aldrig, inte heller av "Glöm WiFi" eller en
uppdatering.

I rutan **Hjälp** finns också en länk till [Kom igång](https://markusbackman.github.io/lovglod/anvand.html)
på webbplatsen, med felsökningen. Knappen **Mejla support** öppnar ett mejl med koden i ämnesraden och lampans
namn, firmware, läge, senaste omstart, upptid och WiFi-signal ifyllda. SSID och
IP-adress är inte med. Mottagaren sätts med `SUPPORT_MAIL_USER` och
`SUPPORT_MAIL_HOST` i `include/config.h`, delen före och efter snabel-a:t. Den
står aldrig hel: statussidan sätter ihop den i webbläsaren, så att den inte går
att skrapa. Det är en plusadress (`+lovglod`), så att supportmejlen går att
filtrera. Utan JavaScript öppnas mejlet utan mottagare.

### Nattlig omstart

Lampan startar om sig själv en gång per natt, någon gång mellan 00:00 och
05:00. Varje lampa har sin egen tid, räknad ur MAC-adressen, så att alla
lampor inte startar om och hämtar spelschemat från SHL samtidigt. En och samma
lampa startar om vid samma tid varje natt. Tiden står som *Nattlig omstart* i
statustabellen under **Avancerat**, och efteråt står *nattlig omstart* som
senaste omstart.

Omstarten syns inte: listen visar inte uppstartsflödet, och är den släckt
förblir den släckt. Den görs aldrig under en match eller medan en ny firmware
är på prov, och inte heller om lampan varit igång kortare än fem timmar. Hindras
den görs den när hindret är borta, men aldrig efter 05:00. Upptiden blir
därför sällan längre än ett dygn.

### Driftstatistik

Lampan skickar en liten hälsorapport till den som byggt den, fem minuter efter
start och sedan regelbundet — aldrig under en match. Den finns i två nivåer:

- **Grund** — firmwareversion, kanal, upptid, antal omstarter och orsaken till
  den senaste, och hur uppdateringarna gått. En gång per dygn. Ingår i
  användarvillkoren och är alltid på, men går att slå av under **Avancerat**.
- **Utökad** — allt i grunden, plus **Lampans namn**, ledigt minne,
  WiFi-signal, listtyp och inställningar, och övriga händelser. Var sjätte
  timme. Rutan är förkryssad i setup-portalen, och går att slå av där och
  under **Avancerat**.

Ingen av dem innehåller SSID, IP-adress eller MAC-adress; lampan identifieras
av ett slumpat ID. Knappen **Skicka lampans status till support** under
**Hjälp** på statussidan skickar en utökad rapport en gång, vilken nivå som än
är vald. Under **Felsökning** visas nästa rapport tecken för tecken.
Mottagaren beskrivs i [tools/telemetri](../tools/telemetri/README.md).

---

## Uppdateringar

Lampan kollar GitHub Releases var 12:e timme — aldrig under pågående match —
och installerar själv när en ny version finns. Förloppet syns som en gul stapel
som fylls på listen, sedan startar den om.

Knappen **Sök efter uppdatering nu** under **Avancerat** på statussidan tvingar
fram en kontroll direkt.

Varje binär är signerad. Stämmer inte signaturen eller kontrollsumman
installeras ingenting och lampan fortsätter på den version den har. Hur det
fungerar beskrivs i [Signerad firmware](BYGGA.md#signerad-firmware).

### Uppdateringskälla

Standardvärdet `markusbackman/lovglod` är rätt för alla lampor som ska
följa det här projektet. Ange ett eget `owner/repo` för att följa en fork, eller
en full URL till ett `firmware.json` på en egen webbserver.

Källan måste vara publik: lampan hämtar releaser anonymt, se
[Källan måste vara publik](BYGGA.md#källan-måste-vara-publik).

### Betaprogrammet

Välj **Uppdateringskanal: Beta** under **Avancerat** på statussidan för att få
pre-releaser
(`v1.2.0-rc1`) före alla andra. Betalampor kollar var 3:e timme och tar den
nyaste releasen oavsett sort, så de glider över till stabila versionen när den
släpps.

**Varning.** Betaversioner är otestade. En beta kan göra lampan obrukbar — den
kan sluta svara, tappa WiFi eller fastna vid start. Händer det är det du själv
som ansvarar för att flasha om lampan via USB enligt [Flasha över USB](#flasha-över-usb); den kan
inte räddas över nätet. Statussidan visar samma varning så fort Beta väljs.

Byter du tillbaka till **Stabil** kollar lampan direkt och installerar senaste
stabila — även om den är äldre än betan du kör. Detaljer i
[Betaprogrammet](BYGGA.md#betaprogrammet).
