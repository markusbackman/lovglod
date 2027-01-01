# Driftstatistik — Cloudflare Worker

Tar emot rapporter från både LövGlöd och
[Hejaklack](https://github.com/markusbackman/bjorkloven-hejaklack). Fältet
`product` (`lovglod` eller `hejaklack`) skiljer dem åt; en rapport utan fältet
kommer från en LövGlöd. Sidan märker varje enhet med sin produkt, och versioner
jämförs bara inom samma produkt, också i veckobrevet.

Tar emot lampornas hälsorapporter (`src/telemetry.cpp` i firmwaren) och sparar
dem i en D1-databas. Worker:n läser aldrig avsändarens IP-adress för
lampornas rapporter och sparar den aldrig. Bara inloggningen och Bearer-anrop
till admin-vägarna läser den, som nyckel när gissningar på `ADMIN_TOKEN` bromsas.

## Driftsätta första gången

```sh
cd tools/telemetri
npm install
npx wrangler login
npx wrangler d1 create lovglod-telemetri      # klistra in database_id i wrangler.toml
npx wrangler d1 execute lovglod-telemetri --remote --file=schema.sql
openssl rand -hex 32 | npx wrangler secret put ADMIN_TOKEN   # minst 32 slumpade byte, för att läsa ut data
npx wrangler deploy
```

`deploy` skriver ut adressen, t.ex. `https://lovglod-telemetri.<konto>.workers.dev`.
Firmwaren pekar redan på projektets Worker:

```c
#define TELEMETRY_HOST "lovglod-telemetri.lovglod.workers.dev"   // include/config.h
```

Har du driftsatt en egen, byt värdnamnet där eller sätt det som byggflagga,
`-DTELEMETRY_HOST='"lovglod-telemetri.<konto>.workers.dev"'`. `TELEMETRY_URL`
byggs av värdnamnet och kan också sättas för sig; båda har `#ifndef`-skydd.

På en befintlig installation: kör `schema.sql` mot D1 igen innan du
driftsätter Worker-versionen med avbrottslogg. Det lägger till saknade tabeller
och index utan att skriva om tidigare rapporter.

## Översiktssidan

`https://lovglod-telemetri.lovglod.workers.dev/` visar flottan: hur många
lampor som finns, vilka som tystnat eller är värda en titt, versionerna, de
senaste händelserna, och för varje lampa kurvor över WiFi-signal och minne.
Logga in med `ADMIN_TOKEN`. Inloggningen blir en session i 90 dagar: cookien
bär ett slumpat ID, aldrig lösenordet, och **Logga ut** gör sessionen ogiltig.
Inloggningar och Bearer-anrop är begränsade till fem i minuten per avsändare
(`LOGIN_LIMIT` i `wrangler.toml`); fler får svar 429. Sidan själv använder
sessionen och räknas inte. Byter du `ADMIN_TOKEN` blir alla gamla sessioner
ogiltiga, och alla måste logga in igen.

**Avbrott** visar rapporterade WiFi- och rapportserveravbrott, med vanligaste
felsteg, uppskattad längd, omstarter och åtgärder i setup-läget. Välj en rad
för detaljerna. Om starttiden saknas och avbrottet började före senaste
omstarten kan den tidigaste kända händelsen bara ge en minsta längd.

En lampa räknas som **tyst** efter två missade rapporter: 12 timmar för en
lampa med utökad statistik, 48 timmar för en med bara grunden. **Titta** betyder onormala omstarter, brownout, krasch eller
watchdog vid senaste starten, signal under −80 dBm eller under 30 kB minne.

Ringer eller mejlar någon om sin lampa, uppger de **lampans kod**, åtta
siffror som `4821-3907`, från statussidan. Sökrutan ovanför tabellen hittar
lampan på koden, med eller utan bindestreck, och också på namn eller ID. Koden
sparas inte: den är lampans ID som tal, modulo 10^8, och räknas fram både i
lampan (`Settings::supportCode`) och på sidan (`supportCode`). Lampor utan
namn heter "Lampa 4821-3907".

Sidan ligger i `src/dashboard.html`. Så här provar du den lokalt:

```sh
npx wrangler d1 execute lovglod-telemetri --local --file=schema.sql
echo ADMIN_TOKEN=test > .dev.vars
npx wrangler dev
```

Testerna (`test/`) körs i Workers-miljön med en lokal D1, och i CI:

```sh
npm test
```

## Signal om nya lampor

När ett okänt lamp-ID rapporterar för första gången skickar Worker:n en
pushnotis via [ntfy](https://ntfy.sh): namn, firmware, antal lysdioder, WiFi och
hur stor flottan nu är. Hitta på ett långt, svårgissat ämne — den som känner
till ämnet kan läsa notiserna — och prenumerera på det i ntfy-appen:

```sh
npx wrangler secret put NTFY_TOPIC    # t.ex. lovglod-7f3c9a1e5b2d
```

Egen ntfy-server: sätt `NTFY_URL` i `wrangler.toml`, och `NTFY_TOKEN` som
hemlighet om servern kräver inloggning. Saknas `NTFY_TOPIC` går signalen som
mejl i stället, om veckobrevet är inställt. En lampa som fabriksåterställts får
nytt ID och räknas alltså som ny.

Nyckeln lamporna skickar är publik, så det finns tak för hela flottan (utan
att läsa IP:n): högst 20 nya lamp-ID per timme tas emot, resten får 429 och
lampan försöker igen om 30 minuter. Högst 10 signaler om nya lampor per dygn;
den elfte blir en sammanfattning, sedan är det tyst tills takten gått ner.
Gränserna står överst i `src/index.js`.

## Veckobrevet

Varje måndag morgon (05:41 UTC) kommer ett mejl om veckan som gått: hur många
lampor som är i drift jämfört med veckan innan, nya lampor, versionerna,
uppdateringar som lyckats och misslyckats — och en lista över lampor att
möjligen agera på:

- tysta sedan mer än 12 timmar (men mindre än 30 dagar — sedan räknas lampan
  som nedplockad och nämns inte längre),
- onormala omstarter, brownout, krasch eller watchdog,
- WiFi under −80 dBm eller under 30 kB minne någon gång under veckan,
- misslyckade eller tillbakarullade uppdateringar,
- stabila lampor som ligger efter den nyaste stabila versionen i flottan.

Mejlet skickas med [Resend](https://resend.com). Skapa ett konto och en
API-nyckel. Utan egen domän går det bara att skicka till adressen kontot är
registrerat på, vilket räcker här; med en verifierad domän sätter du
`MAIL_FROM` i `wrangler.toml`.

```sh
npx wrangler secret put RESEND_API_KEY
npx wrangler secret put MAIL_TO       # flera mottagare: kommaseparerat
npx wrangler deploy
```

Förhandsvisa brevet, eller skicka det direkt för att prova:

```sh
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://…/v1/veckobrev            # HTML
curl -X POST -H "Authorization: Bearer $ADMIN_TOKEN" https://…/v1/veckobrev    # skicka
```

Lokalt: `npx wrangler dev --test-scheduled` och sedan
`curl "localhost:8787/__scheduled?cron=41+5+*+*+1"`.

## Läsa ut

```sh
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://…/v1/lampor
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://…/v1/lampor/<id>
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://…/v1/handelser       # de 50 senaste händelserna
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://…/v1/avbrott        # de 100 senaste avbrotten
```

Eller direkt i SQL:

```sh
npx wrangler d1 execute lovglod-telemetri --remote --command \
  "SELECT name, fw, datetime(last_seen,'unixepoch') FROM lamps"
```

## Testa Worker:n

`npm test` med Node.js 24 eller senare kör Worker- och avbrottstesterna
lokalt utan Cloudflare-konto. Kör bara avbrottstesterna med
`node --test test/outages.node.mjs`.

## Nivåer

| | Grund | Utökad |
|---|---|---|
| När | En gång per dygn | Var 6:e timme |
| Fält | `id`, `fw`, `beta`, `t`, `up`, `boots`, `badBoots`, `reset`, `ota_*`-händelser | Allt nedan |
| Av/på | På från start, ingår i användarvillkoren. Kan slås av under Avancerat | Förkryssad i setup-portalen, går att slå av där och under Avancerat |

`lvl` i rapporten säger vilken det är (saknas i v1, som alltid var utökad).
Knappen **Skicka lampans status till support** på statussidan skickar en hel
rapport en gång, med `support: true`, oavsett nivå. Den får komma en minut
efter förra rapporten och syns som händelsen `support`. En grundrapport har
inget namn, och då tas lampans sparade namn bort.

## Rapporten

```json
{
  "v": 2, "lvl": 2, "id": "3fa1c09e7b2d4410", "name": "Mamma", "fw": "1.4.0", "beta": false,
  "t": 1790619090, "up": 21600, "boots": 12, "badBoots": 0, "reset": "poweron",
  "heap": 121000, "minHeap": 84000, "rssi": -63, "strip": "WS2812B", "leds": 30,
  "bright": 160, "mode": 0, "goalDelay": 0, "shlErr": 2, "sseRe": 0,
  "events": [{ "type": "ota_ok", "t": 1790597700, "up": 190, "detail": "1.4.0" }]
}
```

`shlErr` och `sseRe` räknar sedan lampans start, inte sedan förra rapporten.
En tappad rapport gör därför inget, och skillnaden räknas ut i efterhand.
`t = 0` betyder att lampans klocka inte var synkad. Då räknar Worker:n fram
händelsens tid från upptiden.

Händelser: `boot`, `ota_ok` (ny firmware kvitterad), `ota_fail`,
`ota_rollback`, `support` (läggs till av Worker:n).

## Styra lamporna

Svaret på en rapport får innehålla `interval` (sekunder, 3600–172800) och
`enabled: false`. Båda gäller i lampan fram till nästa omstart. Sätt `INTERVAL_S`
i `wrangler.toml` för att ändra intervallet för alla lampor.

Rapporter äldre än `RETENTION_DAYS` (365) rensas varje natt.
