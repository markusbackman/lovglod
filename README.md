# LövGlöd 🍃

**Glöden från läktaren, hemma hos dig.** Lampan andas lugnt en vanlig
måndag, vaknar när pucken släpps och exploderar när Björklöven gör mål.

![LövGlöd — Björklövens löv i ljus](site/assets/hero.webp)

**[Se lampan och filmerna på webbplatsen](https://markusbackman.github.io/lovglod/)** · [Bygg din egen](https://markusbackman.github.io/lovglod/skriv-ut.html) · [Kom igång](https://markusbackman.github.io/lovglod/anvand.html)

LövGlöd är en 3D-utskriven lampa i form av Björklövens löv, 25 cm hög, med en
ESP32 och en adresserbar LED-list bakom klubbmärkets gula band. Den läser
spelschemat och live-ställningen direkt från SHL och visar matchen i ljus. Du
behöver aldrig röra den.

- **Följer varje match.** Spelschema och mål direkt från SHL:s publika API.
  Inga appar, inga konton, ingen mellanserver.
- **Lever med matchen.** Hjärtslag när det står lika i slutminuterna, timglas
  i pausen, dragkamp i övertiden och segerdans vid vinst.
- **Mål som växer med matchen.** Stroboskop och kometer ut från lövets mitt, upp
  till 22 sekunder för det avgörande målet. Kan fördröjas så att tv-sändningen
  hinner ikapp och ingen i rummet får målet avslöjat.
- **Sköter sig själv.** Koppla in med USB-C, ställ in med mobilen. Uppdaterar
  sig över WiFi med signerad firmware.
- **Öppen hela vägen.** Modellerna, byggbeskrivningen och koden ligger här.
  Åtta timmars utskrift, en halvtimmes montering och några lödpunkter.

---

## Ljusspråket

Lampan har ett litet, fast ordförråd. Grönt och gult är lagets färger, rött
betyder att något står i vägen.

| Läge | Ljus |
|---|---|
| **Glöd** | Vardag. Ett långsamt gult andetag på sju sekunder, med organisk variation längs listen. |
| **Vann senast** | Gröna kometer över grön glöd, från vinsten fram till nästa match. |
| **Matchdag** | Från sex timmar före nedsläpp fylls listen som en läktare medan strålkastare sveper. Det mörka är tiden kvar. |
| **Intåget** | Grönt och gult i block, sedan en grön linje från mitten, de sista minuterna före nedsläpp. |
| **Match pågår** | Glöden drar åt bärnsten och andas dubbelt så fort. |
| **Slutspurt** | Tajt i slutet av tredje: hjärtslag vid lika, guldregn när Löven leder, anfallsvågor i underläge. |
| **Paus** | Ett timglas som rinner ut mot mitten av listen. |
| **Övertid** | Dragkamp mellan guld och blåvitt. Skotten flyttar gränsen. |
| **MÅL** | Stroboskop och kometer, från 11 sekunder tidigt i matchen till 22 för det avgörande. |
| **Motståndarmål** | Listen suckar: faller ihop och hämtar sig. |
| **Segerdans** | Guld och grönt jagar ut från mitten när slutsignalen går och Löven vunnit. |
| **Segerläget** | Lugna guldkometer i tre timmar efter vinsten, sedan de gröna kometerna. |
| **Uppdaterar** | En gul stapel som fylls med nedladdningen. |
| **Första starten** | Segerdansen i 25 sekunder, sedan setup. Setup-nätet är öppet hela tiden. |
| **Setup** | Grön puls — anslut med mobilen. |
| **Ingen data** | Svagt rött andetag — SHL svarar inte. |

Mellan matcherna kan glöden bytas mot de gröna kometerna, intågets block
eller linje, eller en växling mellan dem.

Varje läge, och varför det ser ut som det gör, finns i
[Ljusspråket →](docs/GLODEN.md)

---

## Formgiven in i detalj

<p>
  <img src="site/assets/front.webp" width="32%" alt="Lövet framifrån">
  <img src="site/assets/exploded.webp" width="32%" alt="Sprängskiss av lampans delar">
  <img src="site/assets/back.webp" width="32%" alt="Lövet bakifrån, med bakluckans gula kontur">
</p>

- **Färgen sitter i ytan.** Det gula bandet och texten är inlagda i
  flerfärgsutskriften, inte målade. Framsidan är helt plan.
- **Gul eller vit text.** BJÖRKLÖVEN / UMEÅ skrivs ut i gult som i dagens
  märke, eller i vitt som det såg ut innan klubben bytte tillbaka 2022.
- **Jämnt ljus runt om.** LED-listen står på högkant och lyser från sidan in i
  bandet, så det glöder jämnt utan synliga prickar.
- **Lövet på väggen bakom.** Bakluckan har lövets kontur ingjuten i transparent
  gult eller orange.
  Listen lyser igenom den och ritar lövet i full storlek på väggen.
- **Inga synliga skruvar.** Elektroniken bor i sockeln. Framifrån syns bara
  lövet och *SM Guld 1987*.

| | |
|---|---|
| Mått (b × d × h) | 182,6 × 84 × 250,5 mm |
| Material | PLA i grönt, vitt, gult och transparent gult eller orange, 309 g |
| Ljus | WS2812B, SK6812 RGBW eller APA102, 5 V, 50 cm (30 dioder) |
| Styrenhet | ESP32 med WiFi (2,4 GHz) |
| Ström | USB-C i sockelns baksida, 5 V / 3 A |
| Matchdata | SHL:s publika API, live via SSE |
| Uppdateringar | Automatiska över WiFi, RSA-signerade, med stabil- och betakanal |
| Inställningar | Statussida i webbläsaren: ljusstyrka, tv-fördröjning, alltid på / bara match / av, testa målet och matchljuset |

---

## Så fungerar det

```
  SHL:s API ──► ESP32 ──► LED-list bakom det gula bandet
  (schema,       │
   SSE live)     ├──► statussida på http://lovglod.local
                 │
  GitHub ────────┘    signerad firmware, kollas var 12:e timme
  Releases
```

Lampan håller koll på nästa match. När matchfönstret öppnas kopplar den upp mot
SHL:s live-ström och pollar dessutom dagens matcher som skyddsnät. Under
matchen läser den ställning, speltid, pauser och skott, och listen blir mer
intensiv ju tajtare och senare det är. Ett mål läggs i kö, väntar ut din
tv-fördröjning och tänder fyrverkeriet. Dagen efter en vinst glittrar glöden.

---

## Bygg din egen

Fyra guider, i den ordning du troligen behöver dem:

| | Guide | Innehåll |
|---|---|---|
| 🖨️ | [**Montera**](docs/MONTERA.md) | Skriva ut de tre plattorna, inköpslista, montering steg för steg och kopplingen |
| 💾 | [**Installera firmwaren**](docs/INSTALLERA.md) | Flasha en färdig release över USB, första start med mobilen, uppdateringar och betakanalen |
| 💡 | [**Ljusspråket**](docs/GLODEN.md) | Varje läge på listen i detalj, justera glöden och ställa in tv-fördröjningen |
| 🛠️ | [**Bygga projektet**](docs/BYGGA.md) | PlatformIO, kopplingstest, mockserver för labbtest, releaser och signering, SHL-API:t |

---

## Licens

- **Firmware och verktyg** — [MIT](LICENSE).
- **3D-modeller, byggguide och webbplats** (`hardware/`, `docs/MONTERA.md`,
  `site/`) — [CC BY-SA 4.0](hardware/LICENSE).

IF Björklövens namn, klubbmärke och övriga varumärken omfattas inte av någon av
licenserna. De tillhör IF Björklöven. Projektet är inte knutet till eller godkänt av
klubben.
