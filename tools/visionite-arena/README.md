# Visionite Arena – tv-sändning i three.js

Björklöven–Skellefteå AIK i Visionite Arena, i realtid i webbläsaren: arenan med
limträbågar, två läktarplan längs långsidorna och ståplatsläktaren bakom Green Devils-målet, cirka 5 800 åskådare, tolv spelare och fyra domare på
isen, bildregi med repriser, tv-grafik, LED-sarg, målshow och arenaljud.

## Köra

```bash
node tools/visionite-arena/serve.mjs
```

Öppna sedan http://localhost:8770. Inget byggsteg; three.js ligger i `vendor/`.

| Tangent | Gör |
|---|---|
| A | auto-regi (kameran klipps av bildregin) |
| 1–9 | välj kamera själv |
| F | fri kamera: WASD, Q/E ner/upp, Shift fort, mus för att titta |
| G / Shift+G | beställ ett mål av Björklöven / Skellefteå |
| P | beställ en utvisning (2 min, powerplay-klocka) |
| V | vågen |
| M | ljud av/på (ljudet startar vid första klick eller tangent) |
| H | göm panelen |

## Inmarschen (tv-loop)

http://localhost:8770/intro.html visar Björklöven som just kommit ut på isen: hallen släckt, LED-sargen,
balkongbandet och en ljusring på isen i grönt och gult, mobillampor i publiken, rörliga strålkastare och
gröna lasrar ibland (en punkt som far runt sargen, en roterande solfjäder, ett ljusblad längs isen).
Bildregin klipper mellan åtta vida bilder i en slinga på cirka 75 s; ingen bild går närmare än att en
spelare fyller en tiondel av bildhöjden. Klicka en gång för ljud. M ljud, 1–8 välj bild, T utan grafik,
F helskärm. Koden ligger i `src/intro.js`.

## Filklipp för tv (film/)

Klippen hamnar i `film/` som MP4 (1920×1080, 30 fps, utan ljud), renderade med fast tidssteg. De
checkas inte in (`film/*.mp4` i `.gitignore`), så spela in dem själv enligt nedan. Klippen är:
inmarschen (5 s), Skellefteås utvisning (5 s), Björklövens powerplaymål med en repris som följer pucken (20 s)
och de två sista ihop. Målklippet kodas utan bildrutorna 522–658 (den andra reprisvinkeln), skarvat mitt i
de två gröna övertoningarna. Utvisning och mål görs av `src/clip.js` med tv-grafiken inbränd: ladda index.html och kör
`(await import('/src/clip.js')).penaltyAndGoal()` i konsolen; bildrutorna hamnar i `shots/` (pen_*, goal_*)
och sätts ihop med `ffmpeg -framerate 30 -i shots/goal_%04d.jpg -c:v libx264 -pix_fmt yuv420p film/x.mp4`.

### Filmen Visionite Arena

Den 86 s långa filmen om arenan: den tomma hallen, inmarschen, matchen som Löven vinner och
slutskylten. `src/film.js` spelar in de egna scenerna med fast tidssteg, i konsolen:

```js
const f = await import('/src/film.js'); await f.tomArena();    // index.html → shots/va1_*
const f = await import('/src/film.js'); await f.inmarsch();    // intro.html → shots/va2_*
const f = await import('/src/film.js'); await f.slutskylt();   // index.html → shots/va9_*
```

Matchscenerna är Derbykvällens klipp kv2 och kv4 (nedan). Sedan klipper
`python3 tools/visionite-arena/film/bygg_film.py` ihop allt och lägger på ljudet — inmarschlåten
och publiken från `tools/match-day-movie` (`musik/`, och `ljud/` som `match-day-movie/bygg.py`
laddar ner) och målhornet syntetiserat som i `sound.js` — till `film/visionite-arena-film.mp4`
och en mindre `-mobil.mp4`.

### Derbykvällen

`derbyKvall()` i `src/clip.js` spelar in klippen som tv:n visar i filmen
Derbykvällen (`tools/match-day-movie`): kvs matchstarten med nedsläppet, kv1
Skellefteå gör 0–1, kv2 utvisning och 1–1 i powerplay, kv3 slutminuterna, kv4
2–1 och slutsignalen. `inmarsch()` körs på `intro.html` och spelar in kv0:
den släckta hallen, sargen i grönt och gult och laget som kommer ut. Bildrutorna hamnar i
`shots/kv1_0000.jpg` osv. Klippen styr vilket lag som får göra mål med
`game.noGoal` (en lista med lag vars mål blir räddningar), så att matchen går som
manuset. Bara huvudkameran används; närbilderna visas aldrig i filmen.

## Filer

- `index.html`, `src/main.js` – matchsändningen: renderare, efterbehandling och starten av allt nedan
- `intro.html`, `src/intro.js` – inmarschen, laddas i stället för `show.js`
- `overlay.css` – tv-grafiken och panelen, med typsnitten i `assets/fonts/`
- `serve.mjs` – utvecklingsservern: statiska filer och `POST /shot?name=x`, som sparar en bild i `shots/`
- `src/clip.js`, `src/film.js` – inspelning med fast tidssteg, se ovan
- `src/geo.js` – mått, sargens kontur och svepverktyget som bygger sarg, glas och läktare
- `src/stands.js` – läktarnas mått och varje sittplats läge
- `src/arena.js`, `src/rink.js` – huset och rinken
- `src/crowd.js` – publiken (instanser, animerad i vertexshadern)
- `src/players.js` – spelare, målvakter och domare: posen (åkstil, skär, klubba, skott, målgester, domartecken) räknas ur ett litet tillstånd
- `src/body.js` – figurens kropp: ett skinnat nät per figur, byggt i koden
- `src/gait.js` – hållningen (knäböj och framåtlutning) som spelet och posen delar
- `src/players.legacy.js` – den tidigare, enklare spelarmodellen (reserv; byt importen i `show.js` för att använda den)
- `src/game.js` – matchsimuleringen
- `src/show.js` – kameror, bildregi, repriser, grafik, arenans reaktioner
- `src/cube.js` – mediakuben över mittisen: LED-band, upphängning, klubbgrafik, ställning och målgrafik
- `src/reflect.js`, `src/feed.js` – speglingen i isen och mediakubens levande bild
- `src/textures.js`, `src/sound.js` – allt ritat och syntetiserat i koden

## Mätningar och tester

Skripten i `tests/` kör spelet och figurernas pose utan webbläsare (Node 20 eller senare, inga beroenden utöver projektets egna
filer). `register.mjs` löser `three` mot `vendor/` och ger en minimal DOM-stubbe.

```sh
cd tests
node --import ./register.mjs smoke.mjs 3600        # en timmes spel: inga NaN i någon pose
node --import ./register.mjs stats.mjs 60 2026     # matchstatistik för 60 minuter (andra talet är slumpfröet)
node --import ./register.mjs replay.mjs            # reprisen ger samma pose som direktsändningen
node --import ./register.mjs check.mjs 240         # posens mått och hopp ("pops") under 240 s
./quick.sh                                         # glidvinklar, hopp och dynamik i en körning
```

- `r2-measure.mjs`, `r2-dyn.mjs`, `r2-more.mjs`, `r2-slip.mjs`, `r2-boards.mjs` – granskarens mätningar (glid, hållning, tekningar, acceleration, stopp, klubbor genom kroppar).
- `save.mjs` – räddningar: puckens avstånd till närmaste lem. `misc.mjs` – målfasen och trängsel. `off.mjs` – domarnas avstånd till målvakt och spelare.
- `arm.mjs` – hur långt händer och armbågar hamnar över kroppens mittlinje, för båda fattningarna.
- `arm2.mjs` – armar, händer och klubba mot kraven i `docs/arm-requirements.md` (A1–F2): galleriets 31 poser för en vänster- och en
  högerskytt, svep över skärcykeln och varje handlings klocka, och 120 s levande spel. `--table` ger en rad per pose, `--src <mapp>`
  mäter en annan kopia av `src/`, `--json`/`--cmp` ger före- och eftertal. Posernas tillstånd står i `gallery.js`.
- `armsheets.js` – bildarken till samma galleri (`shots/arm2-*.jpg`): i konsolen `await import('/tests/armsheets.js'); __arm.all('arm2-')`
  på en nyladdad sida (levande spel tas först, sedan galleriet, huvudkameran och bildserierna).
- `popsum.js` – sammanfattar hoppen från `check.mjs 240 9999 0 0 | grep '^{"bone"'`.
- `hooks.mjs` – laddas av `register.mjs`: löser `three` mot `vendor/`.
- `helpers.js` – skärmbilder i webbläsaren: `await import('/tests/helpers.js')` i konsolen ger `__sheet`, `__burst`, `__studio`, `__measure` med flera; bilderna sparas i `shots/`.

## Designanteckningar

`docs/` har granskningarna som spelarfigurerna byggdes efter, på engelska: `character-spec.md`
(första kritiken och byggspecen), `character-round2.md` (andra rundan, 2026-11-12) och
`arm-requirements.md` (kraven A1–F2 som `tests/arm2.mjs` mäter mot). De två första är historiska:
siffrorna gäller koden som den såg ut då.

## Bra att veta

- Spelarnas namn och nummer är lagens trupper 2026/27 (Elite Prospects, 2026-11-12); kedjorna är
  satta efter listad position, inte lagens verkliga formationer. Sponsorerna är påhittade och
  Skellefteås märke är ett eget, generiskt.
- Arenan är byggd efter foton, inte ritningar: mått och antal rader är uppskattade.
- Offside, icing, byten (tre kedjor, tre backpar) och utvisningar simuleras.
- `window.__shot('namn')` i konsolen sparar en 1600×900-bild i `shots/`.
