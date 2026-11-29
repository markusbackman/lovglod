# Matchdag

En reklamfilm för LövGlöd, 70 sekunder: onsdag 30 december i en lägenhet i
Umeå, säsongens andra hemmaderby mot Skellefteå AIK klockan 19. Lampan står på tv-bänken och följer
dagen — de gröna kometerna efter förra vinsten på morgonen, intåget när
sändningen börjar, hjärtat i slutminuten, strobet när pucken går in — och
slutar på lampan ensam i mörkret, under titeln. Filmen säljer den färdiga
lampan: inget om att skriva ut eller bygga den. Allt lampan visar räknas fram
med firmwarens egna ljuslägen, och allt annat i filmen — huset, rummet,
halsdukarna, matchen på tv:n — är byggt i kod.

```
python3 tools/match-day-movie/bygg.py                   # utkast, 960×540
python3 tools/match-day-movie/bygg.py --kvalitet film   # 1080p, 96 sampel
python3 tools/match-day-movie/bygg.py --kvalitet final  # 1080p, slutversionen
python3 tools/match-day-movie/bygg.py --stillbild 571,1781,2431  # bara några rutor
python3 tools/match-day-movie/bygg.py --bara-klipp      # bara titlar, ljud och kodning
python3 tools/match-day-movie/bygg.py --bara-ljud       # bara ljudet, för att lyssna på mixen
python3 tools/match-day-movie/lampljus.py               # ljusspåret som bild, på en sekund
```

Filmen hamnar i `tools/match-day-movie/ut/lovglod-matchdag-<kvalitet>.mp4`.
Filmen är 2 100 rutor i 30 bilder/s. Alla tider i manuset räknas från låtens
början och rutorna numreras därifrån; filmen börjar 16,0 s in (`START_S`, ruta
481) och slutar på 86,0 (ruta 2 580). Renderingstiderna står längst ner.

Kräver Blender 5.2 och ffmpeg med libfreetype:
`brew install --cask blender && brew install ffmpeg`.

## Filerna

| Fil | Vad den gör |
|---|---|
| `manus.py` | Allt som bestämmer filmen: lampans lägen, tagningarna, klockslagen, tv-sändningens bilder, matchresultatet, rekvisitan, rummets lampor, grannarna, titlarna och musiken |
| `lampljus.py` | Kör produktfilmens `ljusspar.py` med det här manuset och ritar `ut/ljusspar.png` och `ut/ljusoversikt.png` |
| `bas.py` | Det som delas: färger, material, objekt, nycklar över tid, bilder i numpy, text och märket rastrerat ur lampans STL-filer |
| `rummet.py` | Lägenheten: vardagsrum, kök, hall, möbler, tv:n, väggklockan och allt som flyttas under dagen |
| `fansaker.py` | Fansakerna: halsdukar, tröjor, muggar, puck, nalle, filt, mössa, banderoll, SM-guldaffischen och spelschemat på kylskåpet |
| `huset.py` | Utsidan: lamellhuset i gult puts, balkongerna, grannarnas fönster, björkarna, bilarna, gatlyktorna och snöfallet |
| `arenan.py` | Arenan i tv-sändningen: isen med linjer, skärsår och märket, sargen med LED-skärmar, glaset, båsen, läktarna med 9 000 åskådare (geometrinoder), målen, mållampan, mediakuben, arenaljuset, strålkastarna och röken |
| `skarmar.py` | Vad LED-skärmarna och projektorerna visar, ruta för ruta: påhittad reklam under spelet, grönt och guld i lampans takt under intåget, blixt och jakt vid målet |
| `spelarna.py` | Spelarna, målvakterna och domarna: skelett med delar, lagens dräkter (Björklöven i grönt, Skellefteå i bortavitt), nummer, klubbor |
| `posera.py` | En pose ur fart, stegets fas och vad spelaren gör (åker, tekar, jublar, står i mål, butterfly); klubban läggs efter ryggen och händerna följer med IK |
| `spelet.py` | Matchen: vem som åker var i varje tagning, puckens väg, och en simulering där alla följer sina mål som skridskoåkare (ren Python) |
| `tv.py` | Matchsändningen: kamerorna, arenans ljus och publik över tid, nycklar för rörelseoskärpa — renderad med Eevee till `ut/tv_ra-<kvalitet>/` |
| `tvgrafik.html`, `tvgrafik.py` | Tv-grafiken (resultatruta, skylten före matchen, MÅL, slutresultatet): Chrome ritar sidan, ffmpeg lägger den på bilderna → `ut/tv-<kvalitet>/` |
| `scen.py` | Sätter ihop allt, sätter solen och himlen efter klockslaget, kamerorna efter manuset och renderar med Cycles |
| `bygg.py` | Kör allt i ordning och klipper ihop med ffmpeg: titlar, musik, tystnaden före dropet, H.264 |
| `musik/` | Ljudspåren (Suno). Filmen använder `euphoric-drop-2.mp3` från början, oklippt |

Typsnitten (Barlow) och logotypen lånas från `tools/produktfilm/`. Tv-grafiken kräver Google Chrome.

## Hur filmen hänger ihop

**Lampan** är produktfilmens: `scen.py` importerar `tools/produktfilm/scen.py`
och `ljusspar.py` och sätter ihop lampan ur samma STL-filer. Skillnaden är att
lampan här ska lysa upp ett rum, så varje diod är en egen punktlampa längs
kärnan, med färg och styrka nycklade ruta för ruta ur ljusspåret. Ljuset tar
sig ut genom det gula fönstret och kärnans baksida — det är skenet på väggen
bakom. Det ska vara mjukt, som från en riktig lampa på 30 dioder (`DIOD_W` i
`scen.py`, 0,6 W per diod; Derbykvällen sänker det till 0,25 W i `kvall.py`);
det är lampan själv som lyser klart. Tv-väggen är målad mörkt
blågrå, så lampan och tv:n bär rummet på kvällen.

I närbilderna lyser ett **fyllkort** — ett mjukt ljus snett framför lampan,
som en reflexskiva vid en produktfotografering — bara på lampan själv
(ljuslänkning i Cycles), så att de gula bokstäverna syns på det gröna lövet
fast rummet är mörkt. Det tänds per tagning med `fyll` (watt) i manuset och
syns aldrig i bild eller på väggen.

**Solen** står där den står i Umeå den 30 december (NOAA:s formel, 63,8° N):
upp kvart i tio, högst 2,9° vid halv tolv, ner tjugo i två. Tidsförloppet
(22,1–26,1 s) kör klockan från 08.50 till 15.00 i en låst bild — från mörker,
genom årets kortaste dag — och solfläcken vandrar över tv-väggen. Huset mitt
emot är lågt och ligger långt bort, annars skymmer det en så låg sol. Fönstrens glas släpper igenom skuggstrålar
(`bas.skugga_genom`), annars kommer inget direkt solljus in.

**Tv:n** visar en sändning som renderas för sig, en bild per filmruta, och
läggs på skärmen som bildsekvens. Därför ligger mållampan i tv:n i samma ruta
som lampans strobe (58,05 s), och sargens skärmar blinkar grönt och guld i
lampans intågstakt. Sändningen lyser också upp rummet. Hur starkt står i
`TV_STYRKA` i `scen.py`: isen ska vara ljus men behålla linjer och sarg, och
lampan ska vara det klaraste i rummet, inte tv:n.

Sändningen är 17 tagningar (`TV` i manuset): uppvärmningen med tele på #87,
intåget i mörker med strålkastare, rök och mobillampor, sargen i isnivå när
skärmarna byter grönt och guld, nedsläppet, spelet från huvudkameran, #87
genom glaskameran, anfallet och målet, kramen i hörnet, slutsignalen och
laget som tackar klacken. Spelarna har bara nummer, inga namn och inga
ansikten i närbild; ingen riktig reklam, inga loggor för liga eller kanal.
Grafiken är en html-sida, så den ser ut som riktig sändningsgrafik utan att
ritas i Blender.

**Grannarna**: sex fönster i huset har också en LövGlöd. De läser samma
ljusspår, men var och en med sin fördröjning — de ser matchen på strömmar som
ligger 4–7 s efter tv:n — så målet går som en våg genom fasaden i tagningen
`hela_huset`.

**Mellandagarna** syns i fönstren: adventsstjärnan i vårt fönster (den
kastar en stjärna i solfläcken på tv-väggen), ljusstaken i köket, och
stjärnor och ljusstakar hos grannarna.

**Matchen** har inga namn och inga ansikten: spelarna bär bara nummer,
Skellefteå syns bara i svart och gult och utan logotyp, och grafiken har
ingen kanal- eller ligalogga.

## Arenaklippet på tv:n

`tvrummet.py` spelar Visionite Arena-simuleringens utvisning och powerplaymål
(`tools/visionite-arena/film/utvisning-och-mal.mp4`, 24,8 s — checkas inte in,
spela in det först i simuleringen, se dess README) på tv:n i
rummet en kväll, med lampan i matchljus och målstroben i samma ruta som
pucken går in. Tre tagningar: över soffan, tv:n och lampan vid målet, lågt
över soffbordet under reprisen. ~7 s/ruta i utkast, ~1,5 h.

```
ffmpeg -i ../visionite-arena/film/utvisning-och-mal.mp4 ut/tvrummet/tv/%04d.png
blender -b --factory-startup -P tools/match-day-movie/tvrummet.py -- --kvalitet utkast
ffmpeg -framerate 30 -i ut/tvrummet/rutor-utkast/%04d.png -c:v libx264 -crf 17 -pix_fmt yuv420p ut/tvrummet/tvrummet-utvisning-och-mal.mp4
```

## Ändra filmen

- **Ljuset**: `LJUS` i `manus.py`, med firmwarens lägesnamn (`vann`, `live`,
  `intag_block`, `intag_linje`, `hjarta`, `mal`, `dans`, `seger`, `av`).
  `tona_s` tonar över från föregående läge. Kör `lampljus.py` och titta i
  `ut/ljusoversikt.png` — där ligger klippen och tv:ns bilder under spåret.
- **Tagningarna**: `TAGNINGAR`. Varje tagning glider från `fran` till `till`
  (kamerans plats, punkten den tittar på) i rummets meter; `lampa(x, y, z)`
  räknar om från lampans millimeter. `stilla` låser kameran, `fokus` drar
  skärpan, `exponering` lyfter eller sänker bilden i steg, `fyll` tänder
  fyllkortet på lampan. `klocka` är
  berättelsens klockslag — solen, himlen, väggklockan och köksljuset följer
  det.
- **Tv:n**: `TV` (tagningarna), `RESULTAT`, `MATCHKLOCKA` och `SLUTSIGNAL_S` i
  manuset; spelet i `spelet.py`, kamerorna och arenans ljus i `tv.py`,
  grafiken i `tvgrafik.html`/`tvgrafik.py`. Släng `ut/tv_ra-*/` och `ut/tv-*/`
  efter en ändring av bilden; efter en ändring av bara grafiken räcker
  `python3 tools/match-day-movie/tvgrafik.py --ra ut/tv_ra-skiss --ut ut/tv-skiss --om`.
  En tagning går att pröva för sig: `blender -b --factory-startup -P
  tools/match-day-movie/tv.py -- --skott anfall --stillbild 57.9s --ut /tmp/tv`.
- **Datumet**: `DAG_PA_ARET` i manuset och spelschemat, `SCHEMA` i
  `fansaker.py`.
- **Rekvisitan**: `REKVISITA` — vad som står var, och när det flyttas.
- **Rummets lampor**: `BELYSNING`, styrka över tid.
- **Musiken**: `MUSIK`. Låten spelas från 0 s; `tysta` är var den dras ner
  till tystnad före dropet och var den slår in igen. `--bara-klipp` räcker.
- **Publiken**: `JUBEL` — publiken på tv:n ovanpå musiken, från riktiga
  ishockeyarenor: intåget (Joe Louis Arena, icmusic), mållampans tuta i samma
  ruta som dropet (Rogers Arena, SEF7) och slutsignalen (Nassau Coliseum,
  the_toilet_guy). Alla från Freesound under CC0. `bygg.py` laddar ner dem
  till `ljud/`, som inte checkas in. `--bara-ljud` gör bara ljudet.
- **Texterna**: `TEXTER`, stilarna i `bygg.py`. `--bara-klipp` lägger på dem
  igen utan att rendera något.

Rutor som redan finns renderas inte om, så ett avbrutet bygge fortsätter där
det slutade. Det betyder också att gamla rutor ligger kvar när manuset
ändrats: kör med `--om` för att börja om i den kvaliteten, och släng
`ut/tv_ra-*/` och `ut/tv-*/` om sändningen ändrats.

En enskild ruta i utkast går på några sekunder och är snabbaste sättet att
pröva en ändring:

```
blender -b --factory-startup -P tools/match-day-movie/scen.py -- --tv tools/match-day-movie/ut/tv-skiss --stillbild 1745 --ut /tmp/prov
```

Lägg till `--spara scen.blend` för att öppna scenen i Blender.

## Tider

M2 Max, Metal:

| Steg | Tid |
|---|---|
| Ljusspåret | någon sekund |
| Tv-sändningen (Eevee, skiss 960×540) | ~4–7 s/ruta, ~2 h |
| Tv-grafiken (Chrome + ffmpeg) | några minuter |
| Scenen byggs | ~25 s per körning |
| Skiss, 640×360 | ~2,5 s/ruta, hela filmen ~1,5 h |
| Utkast, 960×540 | ~10 s/ruta |

## Derbykvällen

En andra film, 57 sekunder, i samma lägenhet: kvällen när Björklöven möter
Skellefteå AIK, sedd som hemma hos någon som bor där. Tv:n visar Visionite
Arena-simuleringen (`tools/visionite-arena`) och lampan svarar på det som
händer i sändningen: standbyglöden i den släckta hallen före matchen,
inmarschen när laget kommer ut och sargen går i grönt och gult (lampan vaknar
i intågslägena), matchglöden vid nedsläppet, powerplayets gröna ton, fyrverkeriet vid 1–1, hjärtslaget i slutminuterna,
strobet vid 2–1 och segerdansen. Ingen person syns i bild: kameran är den som
tittar, och blicken går mellan tv:n och lampan (`blickar()` i `kvall.py`). Granen i hörnet är klädd i grönt och guld. Ingen tagning går nära
tv:n — simuleringen är inte gjord för att synas på nära håll.

```
python3 tools/match-day-movie/tillgangar.py      # möbler och ytor från Poly Haven, en gång
python3 tools/match-day-movie/kvall_tv.py        # tv-bilden ur simuleringens klipp
blender -b --factory-startup -P tools/match-day-movie/kvall.py -- --kvalitet film
python3 tools/match-day-movie/kvall_bygg.py --kvalitet film
```

Filmen hamnar i `ut/kvall/lovglod-derbykvall-<kvalitet>.mp4`. En annan
rutmapp, t.ex. en animatic, klipps med `kvall_bygg.py --rutor <mapp> --fps 10
--ut <fil>`; `--utan-korn` hoppar över filmkornet. 1080p med 26
sampel tar ~22 s/ruta på en M2 Max, ~10 h för de 1 710 rutorna; `--kvalitet
skiss` med `--stillbild` var tredje ruta ger en animatic på ~30 min.

| Fil | Vad den gör |
|---|---|
| `kvall_manus.py` | Kvällens manus: händelsernas sekunder, lampans lägen, tagningarna. Skriver över Matchdags manus innan scenen byggs, och lägger till lägena `suck` (används inte längre) och `pp` (efter `applySigh()` och `tintGreen()` i `src/leds.cpp`) |
| `kvall.py` | Bygger scenen (Matchdags rum, lampa och hus) med `hemmet.py` ovanpå och en lätt handkamera, och renderar |
| `hemmet.py` | Lägenheten inredd på nytt: riktiga ytor (puts, laminat, ull, linne, ek), möbler, hyllan fylld, chips och öl på bordet, praktiska lampor och levande ljus, hatthyllan i hallen, julgranen med kulor och ljusslinga, adventsljusstaken och lyktan |
| `personen.py` | Används inte sedan v4 (`PERSON = False` i `kvall_manus.py`), sparad om den behövs igen. En MakeHuman-person (MPFB) i soffan, med hårstrån som kurvor, tröjan omfärgad till Björklövens grönt och guld, och ställningarna (tillbakalutad, på helspänn, jubel, nöjd) nycklade efter manuset |
| `tillgangar.py` | Hämtar möbler (glTF) och ytor (PBR) från Poly Haven till `tillgangar/` (CC0, inte incheckade) |
| `kvall_tv.py` | Lägger simuleringens klipp som en bildföljd i `ut/kvall/tv/` så att målen hamnar på manusets sekunder |
| `kvall_bygg.py` | Titlar, logga, korn och ljud: inmarschmusiken (`euphoric-drop-3`, dropet när laget kommer ut och lampan vaknar), publiken lågt från tv:n under hela matchen och vrålet vid målen, slutminuternas musik med dropet på 2–1 |

Personen, om `PERSON` slås på igen, kräver MPFB och MakeHumans tillgångar, som
inte checkas in:

```
blender --command extension install-file -r user_default -e add-on-mpfb-v2.0.18.zip   # extensions.blender.org
unzip makehuman_system_assets_cc0.zip -d tools/match-day-movie/tillgangar/mpfb/system_assets
# länka varje katalog i system_assets/ in i MPFB:s datakatalog:
# ~/Library/Application Support/Blender/5.2/extensions/.user/user_default/mpfb/data/
```

Tv-klippen spelas in i simuleringen: starta den, ladda `index.html` och kör
`(await import('/src/clip.js')).derbyKvall()` i konsolen. Klippens händelserutor
(nedsläppet, målen, utvisningen, slutsignalen) loggas där och förs in i `KLIPP`
i `kvall_tv.py`. Inmarschen spelas in på `intro.html` med
`(await import('/src/clip.js')).inmarsch()`; laget kommer ut 5,6 s in, som
`INMARSCH` i manuset.

## Historik

- `PROMPT.md` — den ursprungliga beställningen av Matchdag, som den gavs till
  en Claude-session. Filmen blev 70 s, inte 86 s som där.
- `PLAN-v4.md` — planen för Derbykvällen v4. Genomförd; v4 renderades
  2026-11-20.
- `musik/` har fler låtar än de som används: Matchdag tar `euphoric-drop-2`,
  Derbykvällen `-2` och `-3`. `-0` och `-1` används inte.
- `referens/lampan-vardagsrum.jpg` — foto av den riktiga lampan i ett
  vardagsrum på kvällen, i standby — facit för renderingens ljus.
